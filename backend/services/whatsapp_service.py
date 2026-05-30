"""
whatsapp_service.py — WhatsApp Follow-up Message Service
==========================================================
WHY THIS FILE EXISTS:
  After every sales call, we may need to send a WhatsApp follow-up.
  The assignment specifies EXACTLY TWO message types:
    1. Meeting Message  → When a meeting was scheduled during the call
    2. Portfolio Message → When the lead wants more info but no meeting yet

  This service decides WHAT to send and SIMULATES sending it
  (since real WhatsApp API needs a registered business account).
  The architecture is real — swap the _simulate_send() function
  with an actual WhatsApp Cloud API call to go live.

ARCHITECTURE:
  call_routes.py → whatsapp_service.send_whatsapp_message()
                   → Builds the right message based on type
                   → Logs it to the whatsapp_logs table
                   → (Simulates) sending via WhatsApp

HOW IT COMMUNICATES:
  - Input:  lead_id, message_type ("meeting" or "portfolio"), optional meeting_details
  - Output: dict with send status and message preview
  - Database: writes to whatsapp_logs table (for audit trail)

TO GO LIVE (production upgrade):
  Replace _simulate_send() body with:
    import requests
    url = "https://graph.facebook.com/v18.0/{phone_id}/messages"
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
    payload = {"messaging_product": "whatsapp", "to": phone, "text": {"body": message}}
    response = requests.post(url, headers=headers, json=payload)
"""

import os
import sys
from datetime import datetime
from typing import Dict, Optional
from dotenv import load_dotenv

sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from database.db import get_db

load_dotenv()

# ─── MESSAGE TEMPLATES ─────────────────────────────────────────────────────────
# These are the two WhatsApp message templates specified in the assignment.
# In production, these would be pre-approved WhatsApp Business message templates.

MEETING_MESSAGE_TEMPLATE = """
Hi {lead_name}! 👋

This is Alex from InnovateTech Solutions. It was great speaking with you today!

✅ *Meeting Confirmed*
📅 Date: {meeting_date}
⏰ Time: {meeting_time}
⏱️ Duration: {duration} minutes
📍 Format: Video call (link will be sent separately)

We'll discuss how our AI Suite can help {lead_company} reduce manual work by 60-70% and improve operational efficiency.

Please save this time. Looking forward to connecting!

— Alex
InnovateTech Solutions
""".strip()


PORTFOLIO_MESSAGE_TEMPLATE = """
Hi {lead_name}! 👋

Thanks for your time today! As promised, here's an overview of what InnovateTech Solutions offers:

🚀 *InnovateTech AI Suite*
• Smart workflow automation (saves 10+ hours/week)
• AI-powered analytics & reporting
• Seamless CRM integration
• 24/7 AI support assistant

💼 *Why businesses choose us:*
• 500+ companies globally
• ROI typically within 3 months
• 14-day free trial available
• Plans starting at $299/month

📊 *Case Study Highlight:*
A mid-sized logistics company reduced their admin work by 65% in the first 60 days.

Interested in seeing this in action? Just reply to this message and we'll schedule a quick demo at your convenience!

— Alex
InnovateTech Solutions
""".strip()


# ─── CORE FUNCTIONS ────────────────────────────────────────────────────────────

def send_whatsapp_message(
    lead_id: int,
    message_type: str,
    meeting_details: Optional[Dict] = None
) -> Dict:
    """
    Main function — sends the appropriate WhatsApp message to a lead.

    Determines which template to use, builds the message, logs it,
    and simulates (or in production, actually sends) the WhatsApp message.

    Args:
        lead_id:         The lead's database ID
        message_type:    "meeting" or "portfolio"
        meeting_details: Dict with date/time info (only needed for "meeting" type)
                         e.g., {"date": "2025-06-15", "time": "10:00 AM", "duration": 30}

    Returns:
        Dict with:
          - success: bool
          - message_type: which template was used
          - message_preview: first 100 chars of the message
          - status: "Simulated" (or "Sent" in production)
          - log_id: the whatsapp_logs database row ID
    """
    # Step 1: Fetch the lead from the database
    lead = _get_lead(lead_id)
    if not lead:
        return {
            "success": False,
            "message": f"Lead with ID {lead_id} not found",
            "status": "Failed"
        }

    # Step 2: Validate message type
    if message_type not in ["meeting", "portfolio"]:
        return {
            "success": False,
            "message": f"Invalid message_type '{message_type}'. Must be 'meeting' or 'portfolio'.",
            "status": "Failed"
        }

    # Step 3: Build the message based on type
    if message_type == "meeting":
        message_body = _build_meeting_message(lead, meeting_details)
    else:
        message_body = _build_portfolio_message(lead)

    # Step 4: Simulate sending the WhatsApp message
    # In production: replace this with a real API call
    send_result = _simulate_send(
        phone=lead.get("phone", ""),
        message=message_body,
        lead_name=lead.get("name", "")
    )

    # Step 5: Log the message to the database (for audit trail)
    log_id = _log_whatsapp_message(
        lead_id=lead_id,
        message_type=message_type,
        message_body=message_body,
        status=send_result["status"]
    )

    return {
        "success": True,
        "message_type": message_type,
        "lead_name": lead.get("name"),
        "phone": lead.get("phone", "N/A"),
        "message_preview": message_body[:120] + "..." if len(message_body) > 120 else message_body,
        "full_message": message_body,
        "status": send_result["status"],
        "log_id": log_id,
        "sent_at": datetime.now().isoformat()
    }


def get_whatsapp_logs_for_lead(lead_id: int) -> list:
    """
    Returns all WhatsApp messages sent to a specific lead.
    Used in the frontend to show communication history.

    Args:
        lead_id: The lead's database ID

    Returns:
        List of log dicts from the whatsapp_logs table
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM whatsapp_logs WHERE lead_id = ? ORDER BY sent_at DESC",
            (lead_id,)
        )
        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_all_whatsapp_logs() -> list:
    """
    Returns all WhatsApp messages ever sent (across all leads).
    Used in the analytics dashboard.
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT w.*, l.name as lead_name, l.company as lead_company
            FROM whatsapp_logs w
            JOIN leads l ON w.lead_id = l.id
            ORDER BY w.sent_at DESC
        """)
        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


# ─── PRIVATE HELPER FUNCTIONS ──────────────────────────────────────────────────
# These are internal to this module — not meant to be called from outside.

def _get_lead(lead_id: int) -> Optional[Dict]:
    """Fetches a lead by ID. Returns dict or None."""
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _build_meeting_message(lead: Dict, meeting_details: Optional[Dict]) -> str:
    """
    Fills in the MEETING_MESSAGE_TEMPLATE with lead and meeting info.

    If meeting_details is missing, uses placeholder text.
    This handles edge cases gracefully.
    """
    # Provide safe defaults if meeting_details is missing or incomplete
    if not meeting_details:
        meeting_details = {}

    return MEETING_MESSAGE_TEMPLATE.format(
        lead_name=lead.get("name", "there"),
        lead_company=lead.get("company", "your company"),
        meeting_date=meeting_details.get("date", meeting_details.get("scheduled_date", "TBD")),
        meeting_time=meeting_details.get("time", meeting_details.get("scheduled_time", "TBD")),
        duration=meeting_details.get("duration_mins", 30)
    )


def _build_portfolio_message(lead: Dict) -> str:
    """
    Fills in the PORTFOLIO_MESSAGE_TEMPLATE with lead info.

    The portfolio message is largely generic but personalized with the name.
    """
    return PORTFOLIO_MESSAGE_TEMPLATE.format(
        lead_name=lead.get("name", "there"),
        lead_company=lead.get("company", "your company")
    )


def _simulate_send(phone: str, message: str, lead_name: str) -> Dict:
    """
    SIMULATES sending a WhatsApp message.

    In production: replace this entire function body with a real
    WhatsApp Cloud API / Twilio WhatsApp API call.

    Why simulate?
    - No real API credentials needed for development
    - Architecture stays identical when going to production
    - Logs still record everything for the demo

    Args:
        phone:     Recipient's phone number
        message:   Full message text
        lead_name: For logging purposes

    Returns:
        Dict with status and any error info
    """
    # Simulate a phone number check
    if not phone or phone.strip() == "":
        # No phone number — log it but still count as "simulated"
        print(f"⚠️  WhatsApp: No phone number for {lead_name} — message not sent (no phone)")
        return {"status": "Simulated", "note": "No phone number on file"}

    # In a real implementation, this is where you'd make the API call:
    # response = requests.post(WHATSAPP_API_URL, headers=headers, json=payload)
    # return {"status": "Sent"} if response.ok else {"status": "Failed"}

    # For simulation: always succeed
    print(f"📱 WhatsApp [SIMULATED] → Sending '{message[:50]}...' to {lead_name} ({phone})")
    return {"status": "Simulated"}


def _log_whatsapp_message(
    lead_id: int,
    message_type: str,
    message_body: str,
    status: str
) -> int:
    """
    Saves a record of this WhatsApp message to the whatsapp_logs table.

    This creates an audit trail — useful for:
    - Preventing duplicate messages
    - Analytics (how many meeting vs portfolio messages?)
    - Support / debugging

    Returns:
        The new log row's ID
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO whatsapp_logs (lead_id, message_type, message_body, status)
            VALUES (?, ?, ?, ?)
        """, (lead_id, message_type, message_body, status))
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()
