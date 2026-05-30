"""
lead_service.py — Lead Management Business Logic
==================================================
WHY THIS FILE EXISTS:
  This service handles everything related to leads:
    - Creating new leads
    - Reading leads from the database
    - Updating lead status
    - Importing leads from a CSV file (the upload feature)
    - Exporting lead data to outputs.csv

  The routes file should NEVER touch the database directly.
  Routes → Services → Database. Always this flow.

ARCHITECTURE:
  lead_routes.py calls functions here.
  Functions here use db.py to talk to SQLite.
  Returns clean Python dicts (not SQLite Row objects).

HOW IT COMMUNICATES:
  - lead_routes.py imports and calls these functions
  - database/db.py is imported for database connection
  - Returns dicts that are JSON-serializable for API responses
"""

import csv
import io
import sqlite3
from datetime import datetime
from typing import List, Dict, Optional

# Import our database connector
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from database.db import get_db


def row_to_dict(row: sqlite3.Row) -> Dict:
    """
    Converts a SQLite Row object to a regular Python dictionary.
    
    Why? SQLite Row objects can't be directly returned as JSON.
    dict(row) converts it to a format FastAPI can serialize.
    """
    return dict(row)


def get_all_leads() -> List[Dict]:
    """
    Fetches ALL leads from the database, newest first.
    
    Returns:
        List of lead dicts, each with all fields from the leads table
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        # ORDER BY created_at DESC = newest leads first
        cursor.execute("SELECT * FROM leads ORDER BY created_at DESC")
        rows = cursor.fetchall()
        return [row_to_dict(row) for row in rows]
    finally:
        conn.close()  # Always close connection to prevent leaks


def get_lead_by_id(lead_id: int) -> Optional[Dict]:
    """
    Fetches a single lead by its ID.
    
    Returns:
        Lead dict if found, None if not found
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
        row = cursor.fetchone()
        return row_to_dict(row) if row else None
    finally:
        conn.close()


def create_lead(name: str, company: str = "", phone: str = "",
                email: str = "", notes: str = "") -> Dict:
    """
    Creates a new lead in the database.
    
    Args:
        name:    Lead's full name (required)
        company: Their company name
        phone:   Phone number
        email:   Email address
        notes:   Any notes from CSV or manual entry
    
    Returns:
        The newly created lead as a dict (including auto-assigned ID)
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO leads (name, company, phone, email, notes, status)
            VALUES (?, ?, ?, ?, ?, 'New')
        """, (name, company, phone, email, notes))
        
        conn.commit()
        
        # Fetch and return the newly created lead
        new_id = cursor.lastrowid
        return get_lead_by_id(new_id)
    finally:
        conn.close()


def update_lead_status(lead_id: int, status: str, notes: str = None) -> Optional[Dict]:
    """
    Updates a lead's status (and optionally their notes).
    Called after classification determines the outcome of a call.
    
    Args:
        lead_id: Which lead to update
        status:  New status string (must match VALID_STATUSES)
        notes:   Optional additional notes to append
    
    Returns:
        Updated lead dict, or None if lead not found
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        
        if notes:
            cursor.execute("""
                UPDATE leads
                SET status = ?, notes = ?, updated_at = ?
                WHERE id = ?
            """, (status, notes, now, lead_id))
        else:
            cursor.execute("""
                UPDATE leads
                SET status = ?, updated_at = ?
                WHERE id = ?
            """, (status, now, lead_id))
        
        conn.commit()
        
        # Return updated lead
        return get_lead_by_id(lead_id)
    finally:
        conn.close()


def import_leads_from_csv(csv_content: str) -> Dict:
    """
    Parses a CSV string and bulk-inserts leads into the database.
    
    This is called when the user uploads a CSV file from the Streamlit UI.
    
    Expected CSV columns (case-insensitive):
        name, company, phone, email, notes
    
    Args:
        csv_content: Raw CSV text as a string
    
    Returns:
        Dict with "imported" count and "errors" list
    """
    imported = 0
    errors = []
    
    try:
        # Use StringIO to treat the string as a file for csv.DictReader
        reader = csv.DictReader(io.StringIO(csv_content))
        
        # Normalize column headers to lowercase for case-insensitive matching
        if reader.fieldnames is None:
            return {"imported": 0, "errors": ["CSV file is empty or malformed"]}
        
        for row_num, row in enumerate(reader, start=2):  # start=2 because row 1 = header
            # Normalize keys to lowercase and strip whitespace
            normalized = {k.strip().lower(): v.strip() for k, v in row.items() if k}
            
            # name is required
            name = normalized.get("name", "").strip()
            if not name:
                errors.append(f"Row {row_num}: Missing 'name' field, skipped")
                continue
            
            # Optional fields
            company = normalized.get("company", "")
            phone   = normalized.get("phone", "")
            email   = normalized.get("email", "")
            notes   = normalized.get("notes", "")
            
            # Insert into database
            create_lead(name=name, company=company, phone=phone,
                       email=email, notes=notes)
            imported += 1
    
    except Exception as e:
        errors.append(f"CSV parsing error: {str(e)}")
    
    return {"imported": imported, "errors": errors}


def export_leads_to_csv() -> str:
    """
    Exports all leads to CSV format.
    Used for the "Download Results" feature in the frontend.
    
    Returns:
        CSV content as a string
    """
    leads = get_all_leads()
    
    if not leads:
        return "name,company,phone,email,status,notes,created_at\n"
    
    output = io.StringIO()
    fieldnames = ["id", "name", "company", "phone", "email",
                  "status", "notes", "created_at", "updated_at"]
    
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction='ignore')
    writer.writeheader()
    writer.writerows(leads)
    
    return output.getvalue()


def get_leads_by_status(status: str) -> List[Dict]:
    """
    Filters leads by their current status.
    Useful for the analytics view in the frontend.
    
    Args:
        status: e.g., "Interested", "Meeting Scheduled"
    
    Returns:
        List of leads matching that status
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM leads WHERE status = ? ORDER BY updated_at DESC",
            (status,)
        )
        return [row_to_dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_lead_stats() -> Dict:
    """
    Returns aggregate statistics about all leads.
    Used in the analytics dashboard.
    
    Returns:
        Dict with total counts by status
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT status, COUNT(*) as count
            FROM leads
            GROUP BY status
        """)
        rows = cursor.fetchall()
        
        # Convert to a clean dict: {"Interested": 5, "Meeting Scheduled": 3, ...}
        stats = {row["status"]: row["count"] for row in rows}
        
        # Add total
        stats["total"] = sum(stats.values())
        
        return stats
    finally:
        conn.close()
