"""
schedule_routes.py — Meeting Scheduling API Endpoints
=======================================================
WHY THIS FILE EXISTS:
  Handles everything related to meetings and calendar scheduling.
  Provides REST endpoints for:
    - Checking calendar availability (simulated)
    - Booking a meeting for a lead
    - Viewing all meetings or meetings per lead
    - Cancelling/rescheduling meetings

ARCHITECTURE:
  Streamlit → HTTP Request → schedule_routes.py → scheduler_service.py → SQLite

  This follows the same thin-routes pattern as lead_routes.py:
    Routes = validate + call service + return response
    NO business logic or DB queries inside routes.

ENDPOINTS:
  GET  /schedule/slots                     → Get all available calendar slots
  GET  /schedule/check                     → Check a specific date/time availability
  POST /schedule/book                      → Book a meeting for a lead
  GET  /schedule/meetings                  → Get all scheduled meetings (dashboard)
  GET  /schedule/meetings/{lead_id}        → Get meetings for a specific lead
  DELETE /schedule/meetings/{meeting_id}   → Cancel a meeting

HOW IT CONNECTS:
  - Mounted in app.py as: app.include_router(schedule_router)
  - Calls functions from services/scheduler_service.py
  - Reads lead data via lead_service (to verify lead exists)
  - Uses helpers.py for response formatting
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from fastapi import APIRouter, HTTPException, Query
from typing import Optional

from database.models import MeetingRequest
from database.db import get_db
from services import scheduler_service, lead_service
from utils.helpers import (
    success_response,
    error_response,
    validate_date_format,
    validate_time_format,
    generate_session_id
)

# Mount under /schedule prefix
schedule_router = APIRouter(prefix="/schedule", tags=["Scheduling"])


# ─── GET ALL AVAILABLE SLOTS ──────────────────────────────────────────────────

@schedule_router.get("/slots")
def get_available_slots():
    """
    Returns all available meeting time slots for the next 5 working days.

    This simulates a Google Calendar free/busy check.
    In production: this would call the Google Calendar API.

    Used by:
    - The Streamlit scheduling UI to show available times
    - The AI agent to suggest times to leads during conversation

    Response example:
        {
          "2025-06-16": ["10:00 AM", "2:00 PM", "4:00 PM"],
          "2025-06-17": ["11:00 AM", "3:00 PM"]
        }
    """
    availability = scheduler_service.check_calendar_availability()

    # Also return a formatted flat list for easy frontend display
    formatted_slots = scheduler_service.get_available_slots_formatted()

    return success_response(
        message="Available slots fetched successfully",
        data={
            "slots_by_date": availability.get("slots", {}),
            "formatted_slots": formatted_slots,
            "total_slots": len(formatted_slots)
        }
    )


# ─── CHECK A SPECIFIC DATE/TIME ───────────────────────────────────────────────

@schedule_router.get("/check")
def check_slot_availability(
    date: Optional[str] = Query(None, description="Date in YYYY-MM-DD format"),
    time: Optional[str] = Query(None, description="Time in HH:MM AM/PM format")
):
    """
    Checks whether a specific date/time slot is available.

    If no date/time provided, returns all available slots.

    Query params:
        date: "2025-06-16"
        time: "10:00 AM"

    Used by:
    - Frontend booking form to validate before submitting
    - The AI to confirm a time the lead mentioned

    Response:
        {available: true/false, message: "...", suggestion: {...}}
    """
    # Validate date format if provided
    if date and not validate_date_format(date):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid date format '{date}'. Use YYYY-MM-DD (e.g., 2025-06-16)"
        )

    # Validate time format if provided
    if time and not validate_time_format(time):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid time format '{time}'. Use HH:MM AM/PM (e.g., 10:00 AM)"
        )

    result = scheduler_service.check_calendar_availability(
        requested_date=date,
        requested_time=time
    )

    return success_response(
        message=result.get("message", "Availability checked"),
        data=result
    )


# ─── BOOK A MEETING ───────────────────────────────────────────────────────────

@schedule_router.post("/book")
def book_meeting(meeting_req: MeetingRequest):
    """
    Books a meeting for a lead after confirming calendar availability.

    This is the full booking flow:
      1. Verify the lead exists
      2. Validate date/time formats
      3. Check calendar availability for requested slot
      4. If available → book it in the database
      5. If not → return suggestion for alternative slot
      6. Update lead status to "Meeting Scheduled"

    Request body (MeetingRequest):
        {
          "lead_id": 1,
          "session_id": "uuid-here",
          "preferred_date": "2025-06-16",
          "preferred_time": "10:00 AM",
          "duration_mins": 30
        }

    Called by:
    - Streamlit booking form
    - call_routes.py when AI conversation leads to meeting booking
    """
    # Step 1: Verify lead exists
    lead = lead_service.get_lead_by_id(meeting_req.lead_id)
    if not lead:
        raise HTTPException(
            status_code=404,
            detail=f"Lead {meeting_req.lead_id} not found"
        )

    # Step 2: Validate date format
    if meeting_req.preferred_date and not validate_date_format(meeting_req.preferred_date):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid date format. Use YYYY-MM-DD"
        )

    # Step 3: Validate time format
    if meeting_req.preferred_time and not validate_time_format(meeting_req.preferred_time):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid time format. Use HH:MM AM/PM (e.g., 10:00 AM)"
        )

    # Step 4: Check calendar availability for this slot
    availability = scheduler_service.check_calendar_availability(
        requested_date=meeting_req.preferred_date,
        requested_time=meeting_req.preferred_time
    )

    # Step 5: If not available, return suggestion without booking
    if not availability.get("available", False):
        suggestion = availability.get("suggestion", {})
        return success_response(
            message=availability.get("message", "Slot not available"),
            data={
                "booked": False,
                "reason": "Slot not available",
                "suggestion": suggestion,
                "all_slots": availability.get("slots", {})
            }
        )

    # Step 6: Book the meeting — save to database
    # Use provided session_id or generate a new one
    session_id = meeting_req.session_id or generate_session_id()

    meeting = scheduler_service.book_meeting(
        lead_id=meeting_req.lead_id,
        session_id=session_id,
        scheduled_date=meeting_req.preferred_date,
        scheduled_time=meeting_req.preferred_time,
        duration_mins=meeting_req.duration_mins or 30,
        notes=f"Booked via API for {lead['name']} ({lead.get('company', '')})"
    )

    # Step 7: Update lead status to "Meeting Scheduled"
    lead_service.update_lead_status(
        lead_id=meeting_req.lead_id,
        status="Meeting Scheduled",
        notes=f"Meeting on {meeting_req.preferred_date} at {meeting_req.preferred_time}"
    )

    return success_response(
        message=f"Meeting booked for {lead['name']} on {meeting_req.preferred_date} at {meeting_req.preferred_time}",
        data={
            "booked": True,
            "meeting": meeting,
            "lead_name": lead["name"],
            "lead_company": lead.get("company", ""),
            "session_id": session_id
        }
    )


# ─── GET ALL MEETINGS ─────────────────────────────────────────────────────────

@schedule_router.get("/meetings")
def get_all_meetings():
    """
    Returns all scheduled meetings across all leads.

    Used by:
    - The "Meetings Calendar" view in the analytics dashboard
    - Admin overview of upcoming meetings

    Response includes lead name and company joined from the leads table.
    """
    meetings = scheduler_service.get_all_meetings()

    return success_response(
        message=f"Found {len(meetings)} scheduled meetings",
        data={
            "meetings": meetings,
            "count": len(meetings)
        }
    )


# ─── GET MEETINGS FOR ONE LEAD ────────────────────────────────────────────────

@schedule_router.get("/meetings/{lead_id}")
def get_meetings_for_lead(lead_id: int):
    """
    Returns all meetings scheduled for a specific lead.

    Used in:
    - Lead detail view to show their meeting history
    - The "Meetings" tab in the Streamlit lead panel

    Raises 404 if the lead doesn't exist.
    """
    # Verify lead exists first
    lead = lead_service.get_lead_by_id(lead_id)
    if not lead:
        raise HTTPException(
            status_code=404,
            detail=f"Lead {lead_id} not found"
        )

    meetings = scheduler_service.get_meetings_for_lead(lead_id)

    return success_response(
        message=f"Found {len(meetings)} meetings for {lead['name']}",
        data={
            "lead_id": lead_id,
            "lead_name": lead["name"],
            "meetings": meetings,
            "count": len(meetings)
        }
    )


# ─── CANCEL A MEETING ─────────────────────────────────────────────────────────

@schedule_router.delete("/meetings/{meeting_id}")
def cancel_meeting(meeting_id: int):
    """
    Cancels a meeting by updating its status to 'Cancelled'.

    This is a soft delete — we keep the record for audit purposes
    but mark it as Cancelled so it no longer appears as active.

    In production: this would also cancel the Google Calendar event.

    Used in:
    - The meetings list where admins can cancel bookings
    """
    conn = get_db()
    try:
        cursor = conn.cursor()

        # Check the meeting exists
        cursor.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,))
        row = cursor.fetchone()

        if not row:
            raise HTTPException(
                status_code=404,
                detail=f"Meeting {meeting_id} not found"
            )

        meeting = dict(row)

        # Soft delete: update status to 'Cancelled'
        cursor.execute(
            "UPDATE meetings SET status = 'Cancelled' WHERE id = ?",
            (meeting_id,)
        )
        conn.commit()

    finally:
        conn.close()

    return success_response(
        message=f"Meeting {meeting_id} cancelled successfully",
        data={"cancelled_meeting_id": meeting_id, "lead_id": meeting.get("lead_id")}
    )
