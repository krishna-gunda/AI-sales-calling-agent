"""
helpers.py — Shared Utility Functions
========================================
WHY THIS FILE EXISTS:
  Small helper functions that are used across multiple routes or services
  don't belong in any single service. They live here.

  Keeping them separate means:
  - No circular imports between services
  - Easy to test in isolation
  - Single place to update shared logic

WHAT'S IN HERE:
  - success_response() / error_response() → standardized API response builders
  - validate_lead_status()                → checks a status string is valid
  - sanitize_string()                     → cleans user input
  - format_phone()                        → normalizes phone numbers
  - generate_session_id()                 → creates unique conversation IDs

HOW IT COMMUNICATES:
  - Imported by: lead_routes.py, call_routes.py, schedule_routes.py
  - No imports FROM services (avoids circular deps)
"""

import uuid
import re
from typing import Any, Optional

# ─── VALID STATUS LIST ─────────────────────────────────────────────────────────
# Single source of truth for valid lead statuses.
# Defined here (not in models.py) so routes can import it without
# importing the full pydantic models.

VALID_STATUSES = [
    "New",
    "Interested",
    "Not Interested",
    "No Answer",
    "Follow-up Required",
    "Meeting Scheduled"
]


# ─── API RESPONSE BUILDERS ─────────────────────────────────────────────────────

def success_response(message: str, data: Any = None) -> dict:
    """
    Builds a standardized successful API response.

    All our API endpoints return this same shape so the frontend
    always knows what to expect.

    Args:
        message: Human-readable success message
        data:    Any serializable data to include

    Returns:
        {"success": True, "message": "...", "data": ...}

    Example:
        return success_response("Lead created", {"id": 5, "name": "Priya"})
    """
    return {
        "success": True,
        "message": message,
        "data": data
    }


def error_response(message: str, data: Any = None) -> dict:
    """
    Builds a standardized error API response.

    Args:
        message: Human-readable error message
        data:    Optional extra context (e.g., validation errors)

    Returns:
        {"success": False, "message": "...", "data": ...}
    """
    return {
        "success": False,
        "message": message,
        "data": data
    }


# ─── VALIDATION ────────────────────────────────────────────────────────────────

def validate_lead_status(status: str) -> bool:
    """
    Checks if a status string is one of the valid allowed values.

    Used in lead_routes.py before updating a lead's status to prevent
    garbage data getting into the database.

    Args:
        status: The status string to validate

    Returns:
        True if valid, False if not
    """
    return status in VALID_STATUSES


def validate_date_format(date_str: str) -> bool:
    """
    Validates that a date string is in "YYYY-MM-DD" format.

    Used before passing dates to scheduler_service to avoid
    malformed data in the meetings table.

    Args:
        date_str: Date string to validate

    Returns:
        True if valid YYYY-MM-DD format, False otherwise
    """
    pattern = r"^\d{4}-\d{2}-\d{2}$"
    return bool(re.match(pattern, date_str or ""))


def validate_time_format(time_str: str) -> bool:
    """
    Validates that a time string is in "HH:MM AM/PM" format.

    Args:
        time_str: Time string like "10:00 AM"

    Returns:
        True if valid, False otherwise
    """
    pattern = r"^\d{1,2}:\d{2} (AM|PM)$"
    return bool(re.match(pattern, time_str or ""))


# ─── INPUT SANITIZATION ────────────────────────────────────────────────────────

def sanitize_string(value: str, max_length: int = 500) -> str:
    """
    Cleans a string input: strips whitespace and truncates if too long.

    Why? Prevents database errors from excessively long inputs and
    cleans up accidental whitespace from form submissions.

    Args:
        value:      The string to sanitize
        max_length: Maximum allowed length (default 500 chars)

    Returns:
        Cleaned string
    """
    if not value:
        return ""
    return str(value).strip()[:max_length]


def format_phone(phone: str) -> str:
    """
    Normalizes a phone number by removing non-digit characters.

    Examples:
        "+91 98765-43210" → "919876543210"
        "(555) 123-4567"  → "5551234567"

    In production, you'd use a library like 'phonenumbers' for
    international format validation. This is a simple version.

    Args:
        phone: Raw phone string

    Returns:
        Digits-only string, or empty string if input is None/empty
    """
    if not phone:
        return ""
    # Remove everything except digits and leading +
    digits = re.sub(r"[^\d+]", "", phone.strip())
    return digits


# ─── SESSION ID ────────────────────────────────────────────────────────────────

def generate_session_id() -> str:
    """
    Generates a unique session ID for a new conversation.

    Each call session gets its own UUID. This lets us:
    - Group all messages from one conversation together
    - Distinguish between multiple calls to the same lead
    - Link meetings and WhatsApp logs to a specific conversation

    Returns:
        A UUID4 string like "f47ac10b-58cc-4372-a567-0e02b2c3d479"
    """
    return str(uuid.uuid4())


# ─── DISPLAY HELPERS ───────────────────────────────────────────────────────────

def truncate_text(text: str, max_chars: int = 100) -> str:
    """
    Truncates text to a max length with ellipsis.
    Used in API responses where we don't want to return huge message bodies.

    Args:
        text:      The text to truncate
        max_chars: Maximum characters to return

    Returns:
        Truncated string with "..." appended if it was cut
    """
    if not text:
        return ""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "..."


def get_status_emoji(status: str) -> str:
    """
    Returns a visual emoji for a lead status.
    Used in Streamlit frontend for a better visual experience.

    Args:
        status: Lead status string

    Returns:
        Emoji string
    """
    emoji_map = {
        "New": "🆕",
        "Interested": "✅",
        "Not Interested": "❌",
        "No Answer": "📵",
        "Follow-up Required": "🔄",
        "Meeting Scheduled": "📅"
    }
    return emoji_map.get(status, "❓")
