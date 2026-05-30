"""
db.py — Database Connection & Table Setup
==========================================
WHY THIS FILE EXISTS:
  Every time the app starts, we need a database ready to use.
  This file handles:
    1. Creating/connecting to the SQLite database file
    2. Creating all tables if they don't exist yet
    3. Providing a reusable get_db() function for routes/services

ARCHITECTURE NOTE:
  SQLite is a file-based database — perfect for local development.
  No server needed. The file "sales_agent.db" is auto-created.
  In production, you'd swap this for PostgreSQL/Supabase by changing
  only this file. That's the beauty of modular architecture.

HOW IT COMMUNICATES:
  - Called by: services (lead_service, scheduler_service, etc.)
  - Returns: a sqlite3 Connection object
  - Tables created: leads, call_logs, meetings, whatsapp_logs
"""

import sqlite3
import os

# Path to the SQLite database file
# It will be created automatically if it doesn't exist
DB_PATH = os.path.join(os.path.dirname(__file__), "sales_agent.db")


def get_db() -> sqlite3.Connection:
    """
    Returns a database connection with row_factory set.
    
    row_factory = sqlite3.Row means query results behave like
    dictionaries: row["name"] instead of row[0].
    This makes code more readable and less error-prone.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # Access columns by name, not index
    return conn


def init_db():
    """
    Creates all database tables if they don't already exist.
    Called once when the FastAPI app starts up.
    
    Tables:
      leads        — stores lead contact info + current status
      call_logs    — stores each message in every conversation
      meetings     — stores scheduled meeting details
      whatsapp_logs — stores WhatsApp messages sent
    """
    conn = get_db()
    cursor = conn.cursor()

    # ── TABLE 1: leads ──────────────────────────────────────────────────────
    # Stores one row per lead (person we're trying to sell to)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS leads (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL,
            company     TEXT,
            phone       TEXT,
            email       TEXT,
            status      TEXT DEFAULT 'New',
            notes       TEXT,
            created_at  TEXT DEFAULT (datetime('now')),
            updated_at  TEXT DEFAULT (datetime('now'))
        )
    """)
    # STATUS can be: New | Interested | Not Interested | No Answer
    #                Follow-up Required | Meeting Scheduled

    # ── TABLE 2: call_logs ─────────────────────────────────────────────────
    # Stores the full conversation transcript for each call session
    # One lead can have MANY call_log rows (multi-turn conversation)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS call_logs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id     INTEGER NOT NULL,
            session_id  TEXT NOT NULL,        -- UUID for the conversation session
            role        TEXT NOT NULL,        -- 'agent' or 'lead'
            message     TEXT NOT NULL,
            timestamp   TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (lead_id) REFERENCES leads(id)
        )
    """)

    # ── TABLE 3: meetings ──────────────────────────────────────────────────
    # Stores meetings that were scheduled during a call
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS meetings (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id         INTEGER NOT NULL,
            session_id      TEXT,
            scheduled_date  TEXT,             -- e.g. "2025-06-15"
            scheduled_time  TEXT,             -- e.g. "10:00 AM"
            duration_mins   INTEGER DEFAULT 30,
            status          TEXT DEFAULT 'Confirmed',
            notes           TEXT,
            created_at      TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (lead_id) REFERENCES leads(id)
        )
    """)

    # ── TABLE 4: whatsapp_logs ─────────────────────────────────────────────
    # Tracks every WhatsApp message sent (for audit + analytics)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS whatsapp_logs (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id      INTEGER NOT NULL,
            message_type TEXT NOT NULL,       -- 'meeting' or 'portfolio'
            message_body TEXT NOT NULL,
            sent_at      TEXT DEFAULT (datetime('now')),
            status       TEXT DEFAULT 'Simulated',  -- Simulated | Sent | Failed
            FOREIGN KEY (lead_id) REFERENCES leads(id)
        )
    """)

    conn.commit()
    conn.close()
    print("✅ Database initialized successfully.")
