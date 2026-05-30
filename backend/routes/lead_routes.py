"""
lead_routes.py — Lead Management API Endpoints
================================================
WHY THIS FILE EXISTS:
  Routes are the "front door" of the backend.
  When the Streamlit frontend (or Postman) sends an HTTP request,
  a route function receives it, calls the right service, and returns JSON.

  Routes should be THIN:
  - Validate the incoming data
  - Call the service function
  - Return a response
  Routes should NEVER contain business logic or database queries directly.

ARCHITECTURE:
  Streamlit → HTTP Request → lead_routes.py → lead_service.py → SQLite
                             (validate here)   (logic here)     (data here)

ENDPOINTS IN THIS FILE:
  GET    /leads/              → get all leads
  GET    /leads/{id}          → get one lead
  POST   /leads/              → create a lead manually
  PATCH  /leads/{id}/status   → update lead status
  POST   /leads/import        → upload CSV and bulk import
  GET    /leads/export        → download all leads as CSV
  GET    /leads/stats         → get status counts for analytics
  DELETE /leads/{id}          → delete a lead

HOW IT CONNECTS:
  - Imported and mounted by app.py as: app.include_router(lead_router)
  - Calls functions from services/lead_service.py
  - Uses helpers.py for response formatting and validation
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import PlainTextResponse

from database.models import LeadCreate, LeadUpdate
from services import lead_service
from utils.helpers import (
    success_response, error_response,
    validate_lead_status, sanitize_string,
    VALID_STATUSES
)

# Create the router — app.py will mount this under the "/leads" prefix
lead_router = APIRouter(prefix="/leads", tags=["Leads"])


# ─── GET ALL LEADS ─────────────────────────────────────────────────────────────

@lead_router.get("/")
def get_all_leads():
    """
    Returns all leads in the database, newest first.

    Used by:
    - The main "Lead Dashboard" table in Streamlit
    - The lead selector dropdown when starting a call

    Response: list of lead objects
    """
    leads = lead_service.get_all_leads()
    return success_response(
        message=f"Found {len(leads)} leads",
        data={"leads": leads, "count": len(leads)}
    )


# ─── GET ONE LEAD ──────────────────────────────────────────────────────────────

@lead_router.get("/{lead_id}")
def get_lead(lead_id: int):
    """
    Returns a single lead by ID.

    Used when the user clicks on a lead to view their details.

    Raises 404 if lead doesn't exist.
    """
    lead = lead_service.get_lead_by_id(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail=f"Lead with ID {lead_id} not found")

    return success_response(
        message="Lead found",
        data={"lead": lead}
    )


# ─── CREATE A LEAD MANUALLY ────────────────────────────────────────────────────

@lead_router.post("/")
def create_lead(lead_data: LeadCreate):
    """
    Creates a new lead manually (not via CSV upload).

    Request body (JSON):
        {"name": "Priya Sharma", "company": "TechCorp", "phone": "...", "email": "..."}

    Used by the "Add Lead Manually" form in Streamlit.
    """
    # Sanitize all inputs before saving
    new_lead = lead_service.create_lead(
        name=sanitize_string(lead_data.name),
        company=sanitize_string(lead_data.company or ""),
        phone=sanitize_string(lead_data.phone or ""),
        email=sanitize_string(lead_data.email or ""),
        notes=sanitize_string(lead_data.notes or "")
    )

    return success_response(
        message=f"Lead '{new_lead['name']}' created successfully",
        data={"lead": new_lead}
    )


# ─── UPDATE LEAD STATUS ────────────────────────────────────────────────────────

@lead_router.patch("/{lead_id}/status")
def update_lead_status(lead_id: int, update_data: LeadUpdate):
    """
    Updates a lead's status and/or notes.

    This is called:
    1. Automatically by call_routes.py after the AI classifies the conversation
    2. Manually by the user from the Streamlit UI

    Valid statuses: New | Interested | Not Interested | No Answer |
                    Follow-up Required | Meeting Scheduled

    Request body: {"status": "Interested", "notes": "Very engaged"}
    """
    # Validate the status value
    if update_data.status and not validate_lead_status(update_data.status):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status '{update_data.status}'. Valid options: {VALID_STATUSES}"
        )

    # Check the lead exists
    existing = lead_service.get_lead_by_id(lead_id)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")

    # Perform the update
    updated = lead_service.update_lead_status(
        lead_id=lead_id,
        status=update_data.status or existing["status"],
        notes=sanitize_string(update_data.notes or "")
    )

    return success_response(
        message=f"Lead status updated to '{updated['status']}'",
        data={"lead": updated}
    )


# ─── IMPORT FROM CSV ───────────────────────────────────────────────────────────

@lead_router.post("/import")
async def import_leads_csv(file: UploadFile = File(...)):
    """
    Accepts a CSV file upload and bulk-imports leads.

    Expected CSV columns: name, company, phone, email, notes
    (header row required, column names are case-insensitive)

    Used by the "Upload CSV" feature in Streamlit.

    This is an async route because file.read() is an async operation.
    """
    # Validate file type
    if not file.filename.endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail="Only .csv files are accepted. Please upload a CSV file."
        )

    # Read and decode the file content
    try:
        content_bytes = await file.read()
        csv_content = content_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="Could not read the CSV file. Please ensure it's UTF-8 encoded."
        )

    # Pass CSV text to the service layer for parsing and insertion
    result = lead_service.import_leads_from_csv(csv_content)

    return success_response(
        message=f"CSV import complete: {result['imported']} leads imported",
        data=result
    )


# ─── EXPORT TO CSV ─────────────────────────────────────────────────────────────

@lead_router.get("/export/csv")
def export_leads_csv():
    """
    Returns all leads as a downloadable CSV file.

    Used by the "Download Results" button in Streamlit.
    Returns plain text with Content-Type: text/csv.
    """
    csv_content = lead_service.export_leads_to_csv()

    # PlainTextResponse lets us set the content type and headers
    return PlainTextResponse(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=leads_export.csv"}
    )


# ─── LEAD STATISTICS ──────────────────────────────────────────────────────────

@lead_router.get("/analytics/stats")
def get_lead_stats():
    """
    Returns a count of leads grouped by status.
    Used to power the analytics dashboard charts in Streamlit.

    Response example:
        {"Interested": 5, "Meeting Scheduled": 3, "New": 10, "total": 18}
    """
    stats = lead_service.get_lead_stats()
    return success_response(
        message="Lead statistics fetched",
        data={"stats": stats}
    )


# ─── FILTER BY STATUS ─────────────────────────────────────────────────────────

@lead_router.get("/filter/{status}")
def get_leads_by_status(status: str):
    """
    Returns leads filtered by a specific status.
    Used for filtered list views in the analytics tab.

    Args:
        status: One of the VALID_STATUSES values (URL-encoded if needed)
    """
    if not validate_lead_status(status):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Valid options: {VALID_STATUSES}"
        )

    leads = lead_service.get_leads_by_status(status)
    return success_response(
        message=f"Found {len(leads)} leads with status '{status}'",
        data={"leads": leads, "count": len(leads), "status": status}
    )


# ─── DELETE A LEAD ────────────────────────────────────────────────────────────

@lead_router.delete("/{lead_id}")
def delete_lead(lead_id: int):
    """
    Deletes a lead from the database.
    Note: This does NOT delete associated call_logs or meetings.
    In production, you'd want a cascade delete or soft-delete pattern.

    Used by the admin panel in Streamlit (if enabled).
    """
    existing = lead_service.get_lead_by_id(lead_id)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Lead {lead_id} not found")

    from database.db import get_db
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
        conn.commit()
    finally:
        conn.close()

    return success_response(
        message=f"Lead '{existing['name']}' deleted successfully",
        data={"deleted_id": lead_id}
    )
