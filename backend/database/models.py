"""
models.py — Data Models (Schemas)
===================================
WHY THIS FILE EXISTS:
  When data moves between the frontend → API → database, it needs
  a consistent shape. These dataclasses define exactly what each
  object looks like. Think of them as "blueprints" for your data.

  We use Python dataclasses (not SQLAlchemy ORM) to keep it simple
  and beginner-friendly. Pydantic models are used by FastAPI for
  request validation.

ARCHITECTURE:
  Pydantic BaseModel  → Used for FastAPI request/response bodies
  @dataclass          → Used internally for data transfer between services

HOW IT COMMUNICATES:
  - Routes import these to validate incoming JSON
  - Services import these to return structured data
  - Frontend receives JSON that matches these shapes
"""

from pydantic import BaseModel
from typing import Optional, List
from dataclasses import dataclass, field
from datetime import datetime


# ══════════════════════════════════════════════════════════════════════
# PYDANTIC MODELS — Used by FastAPI to validate request/response bodies
# FastAPI automatically reads these and generates API docs
# ══════════════════════════════════════════════════════════════════════

class LeadCreate(BaseModel):
    """
    Schema for creating a new lead via API.
    All fields except name are optional so leads can be partial.
    """
    name: str
    company: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    notes: Optional[str] = None


class LeadUpdate(BaseModel):
    """
    Schema for updating an existing lead's status or notes.
    All fields optional — only update what's provided.
    """
    status: Optional[str] = None
    notes: Optional[str] = None


class ChatMessage(BaseModel):
    """
    Schema for a single message in the AI sales conversation.
    
    lead_id    → which lead this conversation is for
    session_id → groups messages into one conversation (UUID)
    message    → what the human/lead typed
    history    → previous messages in this session (for context)
    """
    lead_id: int
    session_id: str
    message: str
    history: Optional[List[dict]] = []  # [{"role": "agent"|"lead", "content": "..."}]


class MeetingRequest(BaseModel):
    """
    Schema for scheduling a meeting.
    Used when the AI determines the lead wants to book a meeting.
    """
    lead_id: int
    session_id: str
    preferred_date: Optional[str] = None   # "2025-06-15"
    preferred_time: Optional[str] = None   # "10:00 AM"
    duration_mins: Optional[int] = 30


class WhatsAppRequest(BaseModel):
    """
    Schema for sending a WhatsApp message.
    message_type is auto-decided by classification_service.
    """
    lead_id: int
    message_type: str   # "meeting" or "portfolio"
    meeting_details: Optional[dict] = None  # Only needed for meeting messages


# ══════════════════════════════════════════════════════════════════════
# DATACLASSES — Internal data transfer objects (DTOs)
# Used within services to pass data without raw dict access
# ══════════════════════════════════════════════════════════════════════

@dataclass
class Lead:
    """
    Represents a complete lead object from the database.
    Used internally when services fetch and return lead data.
    """
    id: int
    name: str
    company: str = ""
    phone: str = ""
    email: str = ""
    status: str = "New"
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""


@dataclass
class CallLog:
    """Represents one message turn in a conversation."""
    id: int
    lead_id: int
    session_id: str
    role: str        # "agent" or "lead"
    message: str
    timestamp: str


@dataclass
class Meeting:
    """Represents a scheduled meeting."""
    id: int
    lead_id: int
    session_id: str
    scheduled_date: str
    scheduled_time: str
    duration_mins: int = 30
    status: str = "Confirmed"
    notes: str = ""


# ══════════════════════════════════════════════════════════════════════
# RESPONSE MODELS — Standardized API response shapes
# Every API endpoint returns one of these for consistency
# ══════════════════════════════════════════════════════════════════════

class APIResponse(BaseModel):
    """
    Wrapper for all API responses.
    Ensures consistent JSON structure across all endpoints.
    
    Example:
        {"success": true, "message": "Lead created", "data": {...}}
        {"success": false, "message": "Lead not found", "data": null}
    """
    success: bool
    message: str
    data: Optional[dict] = None


# Valid lead status values (used for validation)
VALID_STATUSES = [
    "New",
    "Interested",
    "Not Interested",
    "No Answer",
    "Follow-up Required",
    "Meeting Scheduled"
]
