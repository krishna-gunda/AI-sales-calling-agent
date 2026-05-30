"""
call_routes.py — AI Sales Conversation Endpoints
==================================================
WHY THIS FILE EXISTS:
  This is the CORE of the entire application.
  Every AI conversation message flows through here.

  The full call workflow per message turn:
    1. Receive the lead's message + conversation history
    2. Call llm_service to get the AI's response
    3. Save both messages to call_logs (database)
    4. Call classification_service to analyze the conversation
    5. Update the lead's status based on classification
    6. If WhatsApp action needed → call whatsapp_service
    7. Return everything the frontend needs

ARCHITECTURE:
  Streamlit → POST /calls/chat → call_routes.py
                                  ├── llm_service.run_sales_conversation()
                                  ├── lead_service.update_lead_status()
                                  ├── classification_service.classify_conversation()
                                  └── whatsapp_service.send_whatsapp_message()

ENDPOINTS:
  POST /calls/start/{lead_id}  → Start a new conversation (generates opening message)
  POST /calls/chat             → Send a message and get AI response
  GET  /calls/history/{lead_id} → Get full call history for a lead
  GET  /calls/session/{session_id} → Get messages for one specific session
  POST /calls/classify         → Manually trigger classification on a conversation
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from fastapi import APIRouter, HTTPException
from datetime import datetime

from database.models import ChatMessage
from database.db import get_db
from services import llm_service, lead_service, classification_service, whatsapp_service
from utils.helpers import success_response, error_response, generate_session_id

# Mount under /calls prefix
call_router = APIRouter(prefix="/calls", tags=["Calls"])


# ─── START A NEW CALL ─────────────────────────────────────────────────────────

@call_router.post("/start/{lead_id}")
def start_call(lead_id: int):
    """
    Starts a new AI sales conversation for a given lead.

    What this does:
    1. Verifies the lead exists
    2. Generates a unique session_id for this conversation
    3. Calls the LLM to create a warm opening message
    4. Saves that opening message to call_logs
    5. Returns the session_id + opening message to the frontend

    The frontend stores the session_id and sends it with every
    subsequent message so we can group the conversation correctly.

    Response:
        {session_id, opening_message, lead_name, lead_company}
    """
    # Step 1: Verify lead exists
    lead = lead_service.get_lead_by_id(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")

    # Step 2: Generate a unique session ID for this conversation
    session_id = generate_session_id()

    # Step 3: Generate the opening message from the AI
    opening_message = llm_service.generate_opening_message(
        lead_name=lead["name"],
        lead_company=lead.get("company", "")
    )

    # Step 4: Save the opening message to the database
    _save_message(
        lead_id=lead_id,
        session_id=session_id,
        role="agent",
        message=opening_message
    )

    # Step 5: Update lead status to "Interested" if still "New"
    # (Starting a call means we're actively engaging)
    if lead.get("status") == "New":
        lead_service.update_lead_status(lead_id, "New")  # Keep as New until we know more

    return success_response(
        message="Call started successfully",
        data={
            "session_id": session_id,
            "lead_id": lead_id,
            "lead_name": lead["name"],
            "lead_company": lead.get("company", ""),
            "opening_message": opening_message,
            "started_at": datetime.now().isoformat()
        }
    )


# ─── SEND A CHAT MESSAGE ──────────────────────────────────────────────────────

@call_router.post("/chat")
def send_chat_message(chat: ChatMessage):
    """
    THE MAIN ENDPOINT — Processes one turn of the AI sales conversation.

    This is called every time the lead types a message in the chat UI.

    Full workflow per call:
      1. Validate lead exists
      2. Save the lead's message to call_logs
      3. Call LLM to generate AI response
      4. Save the AI's response to call_logs
      5. Run classification on the full conversation so far
      6. Update lead status based on classification
      7. If WhatsApp needed → send it
      8. Return AI response + classification + any WhatsApp info

    Request body (ChatMessage):
        {
          "lead_id": 1,
          "session_id": "uuid-here",
          "message": "What does your product do?",
          "history": [{"role": "agent", "content": "..."}, ...]
        }
    """
    # Step 1: Validate the lead exists
    lead = lead_service.get_lead_by_id(chat.lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {chat.lead_id} not found")

    # Step 2: Save the lead's incoming message
    _save_message(
        lead_id=chat.lead_id,
        session_id=chat.session_id,
        role="lead",
        message=chat.message
    )

    # Step 3: Get the AI's response from LLM service
    # history is the conversation so far (sent by frontend, not fetched from DB)
    # This keeps the API stateless — the frontend maintains the chat history
    ai_response = llm_service.run_sales_conversation(
        lead_name=lead["name"],
        lead_company=lead.get("company", ""),
        history=chat.history or [],
        user_message=chat.message
    )

    # Step 4: Save the AI's response
    _save_message(
        lead_id=chat.lead_id,
        session_id=chat.session_id,
        role="agent",
        message=ai_response
    )

    # Step 5: Build updated history for classification
    # We append the new exchange to the existing history for classification
    updated_history = list(chat.history or []) + [
        {"role": "lead", "content": chat.message},
        {"role": "agent", "content": ai_response}
    ]

    # Step 6: Run classification on the updated conversation
    classification = classification_service.classify_conversation(updated_history)

    # Step 7: Update lead status based on classification
    new_status = classification.get("status", lead["status"])
    if new_status != lead["status"]:  # Only update if status changed
        lead_service.update_lead_status(
            lead_id=chat.lead_id,
            status=new_status,
            notes=classification.get("reason", "")
        )

    # Step 8: Handle WhatsApp action if needed
    whatsapp_result = None
    whatsapp_action = classification.get("whatsapp_action", "none")

    if whatsapp_action in ["meeting", "portfolio"]:
        # For meeting messages, look up the most recent meeting
        meeting_details = None
        if whatsapp_action == "meeting":
            meeting_details = _get_latest_meeting(chat.lead_id, chat.session_id)

        whatsapp_result = whatsapp_service.send_whatsapp_message(
            lead_id=chat.lead_id,
            message_type=whatsapp_action,
            meeting_details=meeting_details
        )

    # Step 9: Return everything the frontend needs
    return success_response(
        message="Message processed",
        data={
            "ai_response": ai_response,
            "session_id": chat.session_id,
            "lead_id": chat.lead_id,
            "classification": classification,
            "status_updated_to": new_status,
            "whatsapp_sent": whatsapp_result is not None,
            "whatsapp_result": whatsapp_result,
            "timestamp": datetime.now().isoformat()
        }
    )


# ─── GET CALL HISTORY FOR A LEAD ──────────────────────────────────────────────

@call_router.get("/history/{lead_id}")
def get_call_history(lead_id: int):
    """
    Returns the full conversation history for a lead (all sessions).

    Used to show the call log in the lead detail view.
    Grouped by session_id so multi-turn conversations are clear.
    """
    lead = lead_service.get_lead_by_id(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")

    history = _get_call_logs(lead_id=lead_id)

    # Group messages by session_id for easier frontend rendering
    sessions = {}
    for msg in history:
        sid = msg["session_id"]
        if sid not in sessions:
            sessions[sid] = []
        sessions[sid].append(msg)

    return success_response(
        message=f"Found {len(history)} messages across {len(sessions)} sessions",
        data={
            "lead_id": lead_id,
            "lead_name": lead["name"],
            "total_messages": len(history),
            "sessions": sessions,
            "session_ids": list(sessions.keys())
        }
    )


# ─── GET A SINGLE SESSION ─────────────────────────────────────────────────────

@call_router.get("/session/{session_id}")
def get_session_messages(session_id: str):
    """
    Returns all messages for a specific conversation session.

    Used when the frontend wants to reload a previous conversation.
    """
    messages = _get_call_logs(session_id=session_id)

    if not messages:
        raise HTTPException(
            status_code=404,
            detail=f"No messages found for session {session_id}"
        )

    # Convert to frontend-friendly format
    formatted = [
        {"role": msg["role"], "content": msg["message"], "timestamp": msg["timestamp"]}
        for msg in messages
    ]

    return success_response(
        message=f"Found {len(formatted)} messages",
        data={
            "session_id": session_id,
            "messages": formatted,
            "count": len(formatted)
        }
    )


# ─── MANUAL CLASSIFY ──────────────────────────────────────────────────────────

@call_router.post("/classify/{lead_id}")
def classify_lead_conversation(lead_id: int, session_id: str = None):
    """
    Manually triggers classification on a lead's conversation.

    Useful for:
    - Re-classifying a conversation after manual review
    - Testing the classification service
    - The analytics tab "Re-classify" button

    If session_id is provided, only classifies that session.
    Otherwise, classifies all messages for the lead.
    """
    lead = lead_service.get_lead_by_id(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")

    # Fetch the conversation messages
    messages = _get_call_logs(lead_id=lead_id, session_id=session_id)
    if not messages:
        return success_response(
            message="No conversation found to classify",
            data={"classification": {"status": "New", "whatsapp_action": "none"}}
        )

    # Build history in the format classification_service expects
    history = [
        {"role": msg["role"], "content": msg["message"]}
        for msg in messages
    ]

    classification = classification_service.classify_conversation(history)

    # Update the lead status
    lead_service.update_lead_status(
        lead_id=lead_id,
        status=classification.get("status", lead["status"]),
        notes=f"Re-classified: {classification.get('reason', '')}"
    )

    return success_response(
        message="Classification complete",
        data={"classification": classification, "lead_id": lead_id}
    )


# ─── PRIVATE HELPERS ──────────────────────────────────────────────────────────

def _save_message(lead_id: int, session_id: str, role: str, message: str):
    """
    Saves a single conversation message to the call_logs table.

    Args:
        lead_id:    Which lead this message belongs to
        session_id: The conversation session UUID
        role:       "agent" or "lead"
        message:    The actual message text
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO call_logs (lead_id, session_id, role, message)
            VALUES (?, ?, ?, ?)
        """, (lead_id, session_id, role, message))
        conn.commit()
    finally:
        conn.close()


def _get_call_logs(lead_id: int = None, session_id: str = None) -> list:
    """
    Fetches call log messages, filtered by lead_id and/or session_id.

    At least one filter should be provided for sensible results.
    """
    conn = get_db()
    try:
        cursor = conn.cursor()

        if lead_id and session_id:
            cursor.execute(
                "SELECT * FROM call_logs WHERE lead_id = ? AND session_id = ? ORDER BY timestamp ASC",
                (lead_id, session_id)
            )
        elif lead_id:
            cursor.execute(
                "SELECT * FROM call_logs WHERE lead_id = ? ORDER BY timestamp ASC",
                (lead_id,)
            )
        elif session_id:
            cursor.execute(
                "SELECT * FROM call_logs WHERE session_id = ? ORDER BY timestamp ASC",
                (session_id,)
            )
        else:
            cursor.execute("SELECT * FROM call_logs ORDER BY timestamp ASC")

        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def _get_latest_meeting(lead_id: int, session_id: str) -> dict:
    """
    Returns the most recently booked meeting for a lead+session.
    Used to populate the WhatsApp meeting confirmation message.
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM meetings
            WHERE lead_id = ? AND session_id = ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (lead_id, session_id))
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()
