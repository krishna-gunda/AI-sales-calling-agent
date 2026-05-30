"""
scheduler_service.py — Meeting Scheduling & Calendar Logic
============================================================
WHY THIS FILE EXISTS:
  When a lead agrees to a meeting during the AI conversation,
  we need to:
    1. Check if a time slot is available (calendar check)
    2. Book the meeting in our database
    3. Return confirmation details

  In a real system, this would connect to Google Calendar API.
  Here, we SIMULATE availability — the architecture is identical,
  just the backend is a local "available slots" list instead of
  a real API call.

ARCHITECTURE:
  This is a clean simulation layer. To integrate Google Calendar later:
    1. Replace check_calendar_availability() with a real API call
    2. Replace book_slot() with calendar.events().insert()
    3. Everything else (routes, frontend) stays the same

HOW IT COMMUNICATES:
  - schedule_routes.py calls these functions
  - database/db.py is used to store meetings
  - Returns meeting dicts for API responses
"""

import sys
import os
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import uuid

sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from database.db import get_db


# ─── SIMULATED CALENDAR ───────────────────────────────────────────────────────
# In production: fetch this from Google Calendar API
# Here: hardcoded available time slots for the next 7 days
# Format: {"YYYY-MM-DD": ["10:00 AM", "2:00 PM", ...]}

def get_simulated_available_slots() -> Dict[str, List[str]]:
    """
    Generates simulated available time slots for the next 5 working days.
    
    Why simulate? The assignment says "check calendar availability before
    confirming meetings" — this demonstrates the logic without needing
    a real Google Calendar account.
    
    Returns:
        Dict mapping date strings to lists of available time slots
    """
    slots = {}
    today = datetime.now()
    
    # Generate slots for the next 5 weekdays
    days_added = 0
    current = today + timedelta(days=1)  # Start from tomorrow
    
    while days_added < 5:
        # Skip weekends (Saturday=5, Sunday=6)
        if current.weekday() < 5:
            date_str = current.strftime("%Y-%m-%d")
            
            # Alternate slot availability to make it realistic
            # Not all days have all slots (simulates real calendar)
            if days_added % 2 == 0:
                slots[date_str] = ["10:00 AM", "2:00 PM", "4:00 PM"]
            else:
                slots[date_str] = ["11:00 AM", "3:00 PM"]
            
            days_added += 1
        current += timedelta(days=1)
    
    return slots


# ─── CALENDAR CHECK ────────────────────────────────────────────────────────────

def check_calendar_availability(requested_date: str = None,
                                requested_time: str = None) -> Dict:
    """
    Checks if the requested date/time is available.
    
    If no specific date/time requested, returns all available slots.
    This mimics checking Google Calendar for free/busy status.
    
    Args:
        requested_date: "YYYY-MM-DD" format, or None to get all slots
        requested_time: "10:00 AM" format, or None
    
    Returns:
        Dict with:
          - available: bool
          - slots: dict of all available slots (if no specific request)
          - message: human-readable message
    """
    available_slots = get_simulated_available_slots()
    
    # If no specific slot requested, return all available slots
    if not requested_date or not requested_time:
        return {
            "available": True,
            "slots": available_slots,
            "message": "Here are all available meeting slots"
        }
    
    # Check if the requested date exists in our calendar
    if requested_date not in available_slots:
        # Find nearest available date
        nearest_date = list(available_slots.keys())[0] if available_slots else None
        return {
            "available": False,
            "slots": available_slots,
            "requested_date": requested_date,
            "requested_time": requested_time,
            "message": f"No availability on {requested_date}. Nearest available: {nearest_date}",
            "suggestion": {
                "date": nearest_date,
                "time": available_slots.get(nearest_date, ["10:00 AM"])[0]
            }
        }
    
    # Check if the requested time is available on that date
    day_slots = available_slots[requested_date]
    if requested_time not in day_slots:
        # Suggest another time on the same day
        return {
            "available": False,
            "slots": available_slots,
            "requested_date": requested_date,
            "requested_time": requested_time,
            "message": f"{requested_time} is not available on {requested_date}. Other times: {', '.join(day_slots)}",
            "suggestion": {
                "date": requested_date,
                "time": day_slots[0]
            }
        }
    
    # Requested slot is available!
    return {
        "available": True,
        "slots": available_slots,
        "requested_date": requested_date,
        "requested_time": requested_time,
        "message": f"✅ {requested_date} at {requested_time} is available!"
    }


# ─── MEETING BOOKING ───────────────────────────────────────────────────────────

def book_meeting(lead_id: int, session_id: str,
                 scheduled_date: str, scheduled_time: str,
                 duration_mins: int = 30, notes: str = "") -> Dict:
    """
    Books a meeting by saving it to the database.
    
    In production: This would ALSO create a Google Calendar event via API
    and send calendar invites to both parties.
    
    Args:
        lead_id:        Which lead this meeting is for
        session_id:     The conversation session ID
        scheduled_date: "YYYY-MM-DD"
        scheduled_time: "10:00 AM"
        duration_mins:  Meeting length (default 30 min)
        notes:          Any notes from the conversation
    
    Returns:
        The booked meeting as a dict
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO meetings
                (lead_id, session_id, scheduled_date, scheduled_time,
                 duration_mins, status, notes)
            VALUES (?, ?, ?, ?, ?, 'Confirmed', ?)
        """, (lead_id, session_id, scheduled_date, scheduled_time,
              duration_mins, notes))
        
        conn.commit()
        meeting_id = cursor.lastrowid
        
        # Fetch and return the booked meeting
        cursor.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,))
        row = cursor.fetchone()
        return dict(row)
    
    finally:
        conn.close()


def get_meetings_for_lead(lead_id: int) -> List[Dict]:
    """
    Returns all meetings scheduled for a specific lead.
    Used to show meeting history in the frontend.
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM meetings WHERE lead_id = ? ORDER BY scheduled_date ASC",
            (lead_id,)
        )
        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_all_meetings() -> List[Dict]:
    """Returns all scheduled meetings — used for the calendar/analytics view."""
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT m.*, l.name as lead_name, l.company as lead_company
            FROM meetings m
            JOIN leads l ON m.lead_id = l.id
            ORDER BY m.scheduled_date ASC, m.scheduled_time ASC
        """)
        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_available_slots_formatted() -> List[str]:
    """
    Returns available slots as a flat list of human-readable strings.
    Used by the AI agent to suggest times to the lead.
    
    Example output:
        ["Monday Jun 16 at 10:00 AM", "Monday Jun 16 at 2:00 PM", ...]
    """
    slots = get_simulated_available_slots()
    formatted = []
    
    for date_str, times in slots.items():
        try:
            date_obj = datetime.strptime(date_str, "%Y-%m-%d")
            day_name = date_obj.strftime("%A %b %d")
            for time in times:
                formatted.append(f"{day_name} at {time}")
        except ValueError:
            continue
    
    return formatted
