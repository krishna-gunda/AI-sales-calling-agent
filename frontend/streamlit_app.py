"""
streamlit_app.py — AI Sales Agent Frontend Dashboard
======================================================
WHY THIS FILE EXISTS:
  This is the complete user interface for the AI Sales Agent.
  Streamlit turns Python code into a web dashboard with zero HTML/CSS.

PAGES (tabs in sidebar):
  1. 📋 Lead Dashboard   → View all leads, add manually, upload CSV
  2. 📞 Sales Call       → Start AI conversation with a lead
  3. 📅 Meetings         → View scheduled meetings / calendar
  4. 📊 Analytics        → Status distribution charts + stats
  5. 💬 WhatsApp Logs    → History of all WhatsApp messages sent

HOW IT CONNECTS TO BACKEND:
  All data comes from the FastAPI backend at BACKEND_URL.
  Uses requests library for HTTP calls.
  Backend must be running at http://localhost:8000 first.

RUN THIS FILE:
  streamlit run frontend/streamlit_app.py
"""

import streamlit as st
import requests
import pandas as pd
import json
import uuid
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv()

# ─── CONFIGURATION ─────────────────────────────────────────────────────────────

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

# Page config must be the FIRST Streamlit command
st.set_page_config(
    page_title="AI Sales Agent",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ─── CUSTOM CSS ───────────────────────────────────────────────────────────────

st.markdown("""
<style>
    .stChatMessage { border-radius: 10px; margin-bottom: 8px; }
    .status-badge {
        padding: 3px 10px;
        border-radius: 12px;
        font-size: 12px;
        font-weight: bold;
    }
    .metric-card {
        background: #f0f2f6;
        border-radius: 10px;
        padding: 15px;
        text-align: center;
    }
    div[data-testid="stSidebarNav"] { display: none; }
</style>
""", unsafe_allow_html=True)


# ─── HELPER FUNCTIONS ─────────────────────────────────────────────────────────

def api_get(endpoint: str) -> dict:
    """
    Makes a GET request to the backend API.
    Returns the JSON response or an error dict.
    """
    try:
        response = requests.get(f"{BACKEND_URL}{endpoint}", timeout=10)
        return response.json()
    except requests.exceptions.ConnectionError:
        return {"success": False, "message": "❌ Cannot connect to backend. Is it running?", "data": None}
    except Exception as e:
        return {"success": False, "message": f"Error: {str(e)}", "data": None}


def api_post(endpoint: str, payload: dict) -> dict:
    """Makes a POST request to the backend API."""
    try:
        response = requests.post(
            f"{BACKEND_URL}{endpoint}",
            json=payload,
            timeout=30  # Longer timeout for AI responses
        )
        return response.json()
    except requests.exceptions.ConnectionError:
        return {"success": False, "message": "❌ Cannot connect to backend. Is it running?", "data": None}
    except Exception as e:
        return {"success": False, "message": f"Error: {str(e)}", "data": None}


def api_patch(endpoint: str, payload: dict) -> dict:
    """Makes a PATCH request to the backend API."""
    try:
        response = requests.patch(f"{BACKEND_URL}{endpoint}", json=payload, timeout=10)
        return response.json()
    except Exception as e:
        return {"success": False, "message": f"Error: {str(e)}", "data": None}


def api_delete(endpoint: str) -> dict:
    """Makes a DELETE request to the backend API."""
    try:
        response = requests.delete(f"{BACKEND_URL}{endpoint}", timeout=10)
        return response.json()
    except Exception as e:
        return {"success": False, "message": f"Error: {str(e)}", "data": None}


def get_status_color(status: str) -> str:
    """Returns a color hex for a lead status badge."""
    colors = {
        "New": "#6c757d",
        "Interested": "#28a745",
        "Not Interested": "#dc3545",
        "No Answer": "#ffc107",
        "Follow-up Required": "#fd7e14",
        "Meeting Scheduled": "#007bff"
    }
    return colors.get(status, "#6c757d")


def get_status_emoji(status: str) -> str:
    """Returns emoji for lead status."""
    emojis = {
        "New": "🆕",
        "Interested": "✅",
        "Not Interested": "❌",
        "No Answer": "📵",
        "Follow-up Required": "🔄",
        "Meeting Scheduled": "📅"
    }
    return emojis.get(status, "❓")


def check_backend() -> bool:
    """Returns True if backend is reachable."""
    result = api_get("/health")
    return result.get("status") == "healthy"


# ─── SIDEBAR NAVIGATION ───────────────────────────────────────────────────────

with st.sidebar:
    st.title("🤖 AI Sales Agent")
    st.caption("InnovateTech Solutions")
    st.divider()

    page = st.radio(
        "Navigation",
        ["📋 Lead Dashboard", "📞 Sales Call", "📅 Meetings", "📊 Analytics", "💬 WhatsApp Logs"],
        label_visibility="collapsed"
    )

    st.divider()

    # Backend status indicator
    if check_backend():
        st.success("🟢 Backend: Online", icon="✅")
    else:
        st.error("🔴 Backend: Offline", icon="❌")
        st.caption("Run: `uvicorn app:app --reload`\nfrom the backend/ folder")

    st.divider()
    st.caption("AI Sales Agent v1.0")
    st.caption("Powered by GPT-4o-mini")


# ══════════════════════════════════════════════════════════════
# PAGE 1: LEAD DASHBOARD
# ══════════════════════════════════════════════════════════════

if page == "📋 Lead Dashboard":
    st.title("📋 Lead Dashboard")
    st.caption("Manage your sales leads — add manually, import from CSV, or track status.")

    # ── Top action buttons ──────────────────────────────────
    col1, col2, col3 = st.columns([1, 1, 2])

    with col1:
        if st.button("🔄 Refresh Leads", use_container_width=True):
            st.rerun()

    with col2:
        # Export CSV button
        export_resp = api_get("/leads/export/csv")
        if isinstance(export_resp, str):
            st.download_button(
                "⬇️ Export CSV",
                data=export_resp,
                file_name="leads_export.csv",
                mime="text/csv",
                use_container_width=True
            )

    st.divider()

    # ── Two-column layout: Add Lead | Import CSV ─────────────
    add_col, import_col = st.columns(2)

    with add_col:
        with st.expander("➕ Add Lead Manually", expanded=False):
            with st.form("add_lead_form"):
                name = st.text_input("Name *", placeholder="Priya Sharma")
                company = st.text_input("Company", placeholder="TechStartup Pvt Ltd")
                phone = st.text_input("Phone", placeholder="+91 98765 43210")
                email = st.text_input("Email", placeholder="priya@example.com")
                notes = st.text_area("Notes", placeholder="How you know this lead...", height=80)

                submitted = st.form_submit_button("Add Lead", use_container_width=True)
                if submitted:
                    if not name.strip():
                        st.error("Name is required!")
                    else:
                        result = api_post("/leads/", {
                            "name": name, "company": company,
                            "phone": phone, "email": email, "notes": notes
                        })
                        if result.get("success"):
                            st.success(f"✅ Lead '{name}' added!")
                            st.rerun()
                        else:
                            st.error(result.get("message", "Failed to add lead"))

    with import_col:
        with st.expander("📂 Import from CSV", expanded=False):
            st.caption("Upload a CSV with columns: name, company, phone, email, notes")

            # Download sample CSV
            sample_csv = "name,company,phone,email,notes\nJohn Doe,Acme Corp,+1 555-1234,john@acme.com,Sample lead"
            st.download_button(
                "⬇️ Download Sample CSV",
                data=sample_csv,
                file_name="sample_leads.csv",
                mime="text/csv"
            )

            uploaded_file = st.file_uploader("Upload CSV File", type=["csv"])
            if uploaded_file is not None:
                if st.button("Import Leads", use_container_width=True):
                    try:
                        response = requests.post(
                            f"{BACKEND_URL}/leads/import",
                            files={"file": (uploaded_file.name, uploaded_file.getvalue(), "text/csv")},
                            timeout=15
                        )
                        result = response.json()
                        if result.get("success"):
                            data = result.get("data", {})
                            st.success(f"✅ Imported {data.get('imported', 0)} leads!")
                            if data.get("errors"):
                                st.warning(f"⚠️ {len(data['errors'])} rows skipped")
                            st.rerun()
                        else:
                            st.error(result.get("message", "Import failed"))
                    except Exception as e:
                        st.error(f"Import error: {str(e)}")

    st.divider()

    # ── Lead Table ────────────────────────────────────────────
    result = api_get("/leads/")
    if not result.get("success"):
        st.error(result.get("message", "Failed to fetch leads"))
    else:
        leads = result.get("data", {}).get("leads", [])

        if not leads:
            st.info("No leads yet. Add one manually or import a CSV to get started!")
        else:
            # Status filter
            all_statuses = ["All"] + ["New", "Interested", "Not Interested",
                                       "No Answer", "Follow-up Required", "Meeting Scheduled"]
            filter_status = st.selectbox("Filter by Status", all_statuses)

            filtered = leads if filter_status == "All" else [
                l for l in leads if l["status"] == filter_status
            ]

            st.caption(f"Showing {len(filtered)} of {len(leads)} leads")

            # Display each lead as a card row
            for lead in filtered:
                with st.container():
                    col_name, col_company, col_status, col_actions = st.columns([2.5, 2, 1.5, 2])

                    with col_name:
                        st.markdown(f"**{lead['name']}**")
                        st.caption(lead.get('email', '') or lead.get('phone', ''))

                    with col_company:
                        st.markdown(lead.get('company', '—') or '—')

                    with col_status:
                        emoji = get_status_emoji(lead['status'])
                        st.markdown(f"{emoji} **{lead['status']}**")

                    with col_actions:
                        btn_col1, btn_col2 = st.columns(2)
                        with btn_col1:
                            if st.button("📞", key=f"call_{lead['id']}", help="Start Call"):
                                st.session_state["selected_lead"] = lead
                                st.session_state["page_override"] = "📞 Sales Call"
                                st.rerun()
                        with btn_col2:
                            if st.button("🗑️", key=f"del_{lead['id']}", help="Delete Lead"):
                                del_result = api_delete(f"/leads/{lead['id']}")
                                if del_result.get("success"):
                                    st.success("Deleted!")
                                    st.rerun()

                    st.divider()


# ══════════════════════════════════════════════════════════════
# PAGE 2: SALES CALL (AI Chat Interface)
# ══════════════════════════════════════════════════════════════

elif page == "📞 Sales Call":
    st.title("📞 AI Sales Call")
    st.caption("Simulate a real sales call with the AI agent Alex.")

    # ── Lead Selector ─────────────────────────────────────────
    leads_result = api_get("/leads/")
    leads = leads_result.get("data", {}).get("leads", []) if leads_result.get("success") else []

    if not leads:
        st.warning("No leads found. Go to Lead Dashboard to add some leads first.")
        st.stop()

    # Pre-select if navigated from lead dashboard
    preselected_lead = st.session_state.get("selected_lead", None)
    lead_names = [f"{l['name']} — {l.get('company', 'N/A')} [{get_status_emoji(l['status'])} {l['status']}]"
                  for l in leads]

    default_idx = 0
    if preselected_lead:
        for i, l in enumerate(leads):
            if l["id"] == preselected_lead["id"]:
                default_idx = i
                break

    selected_label = st.selectbox("Select Lead", lead_names, index=default_idx)
    selected_idx = lead_names.index(selected_label)
    selected_lead = leads[selected_idx]

    # Display lead info card
    info_col1, info_col2, info_col3 = st.columns(3)
    with info_col1:
        st.metric("Lead", selected_lead["name"])
    with info_col2:
        st.metric("Company", selected_lead.get("company", "N/A") or "N/A")
    with info_col3:
        st.metric("Status", f"{get_status_emoji(selected_lead['status'])} {selected_lead['status']}")

    st.divider()

    # ── Session Management ────────────────────────────────────
    # Each "Start New Call" creates a new session_id
    session_key = f"session_{selected_lead['id']}"
    history_key = f"history_{selected_lead['id']}"

    if st.button("🟢 Start New Call", type="primary"):
        # Call the backend to generate an opening message
        with st.spinner("Connecting to lead..."):
            start_result = api_post(f"/calls/start/{selected_lead['id']}", {})

        if start_result.get("success"):
            data = start_result.get("data", {})
            st.session_state[session_key] = data["session_id"]
            opening = data["opening_message"]

            # Initialize conversation history
            st.session_state[history_key] = [
                {"role": "agent", "content": opening}
            ]
            st.success(f"Call started! Session: {data['session_id'][:8]}...")
            st.rerun()
        else:
            st.error(start_result.get("message", "Failed to start call"))

    # ── Chat Interface ─────────────────────────────────────────
    session_id = st.session_state.get(session_key)
    history = st.session_state.get(history_key, [])

    if not session_id:
        st.info("👆 Click **Start New Call** to begin the AI sales conversation.")
    else:
        st.caption(f"Session ID: `{session_id}`")

        # Render conversation history
        for msg in history:
            if msg["role"] == "agent":
                with st.chat_message("assistant", avatar="🤖"):
                    st.markdown(msg["content"])
            else:
                with st.chat_message("user", avatar="👤"):
                    st.markdown(msg["content"])

        # Chat input for the lead's response
        user_input = st.chat_input("Type the lead's response...")
        if user_input:
            # Show the lead's message immediately
            with st.chat_message("user", avatar="👤"):
                st.markdown(user_input)

            # Get AI response
            with st.spinner("Alex is thinking..."):
                chat_result = api_post("/calls/chat", {
                    "lead_id": selected_lead["id"],
                    "session_id": session_id,
                    "message": user_input,
                    "history": history
                })

            if chat_result.get("success"):
                data = chat_result.get("data", {})
                ai_response = data.get("ai_response", "")
                classification = data.get("classification", {})
                whatsapp_sent = data.get("whatsapp_sent", False)
                new_status = data.get("status_updated_to", selected_lead["status"])

                # Update history
                history.append({"role": "lead", "content": user_input})
                history.append({"role": "agent", "content": ai_response})
                st.session_state[history_key] = history

                # Show AI response
                with st.chat_message("assistant", avatar="🤖"):
                    st.markdown(ai_response)

                # Show classification result in a subtle info box
                if classification:
                    status_emoji = get_status_emoji(classification.get("status", ""))
                    conf = classification.get("confidence", "")
                    reason = classification.get("reason", "")
                    whatsapp_action = classification.get("whatsapp_action", "none")

                    with st.expander(f"📊 Classification: {status_emoji} {classification.get('status', '')} [{conf} confidence]"):
                        st.caption(f"Reason: {reason}")
                        if whatsapp_action != "none":
                            st.caption(f"📱 WhatsApp action: {whatsapp_action}")
                        if whatsapp_sent:
                            st.success(f"✅ WhatsApp {whatsapp_action} message sent (simulated)")

                st.rerun()
            else:
                st.error(chat_result.get("message", "Failed to get AI response"))

        # Scheduling helper
        st.divider()
        with st.expander("📅 Book a Meeting (Manual)", expanded=False):
            st.caption("If the lead agrees to a meeting during the call, book it here.")

            # Get available slots
            slots_result = api_get("/schedule/slots")
            if slots_result.get("success"):
                slots_data = slots_result.get("data", {})
                formatted_slots = slots_data.get("formatted_slots", [])

                if formatted_slots:
                    chosen_slot_str = st.selectbox("Available Slots", formatted_slots)
                    duration = st.selectbox("Duration", [30, 45, 60], index=0, format_func=lambda x: f"{x} minutes")

                    if st.button("📅 Book This Meeting"):
                        # Parse the slot string back to date/time
                        # Format: "Monday Jun 16 at 10:00 AM"
                        try:
                            parts = chosen_slot_str.split(" at ")
                            time_str = parts[1]
                            day_part = parts[0]  # e.g., "Monday Jun 16"

                            # Find the actual date from slots_by_date
                            slots_by_date = slots_data.get("slots_by_date", {})
                            chosen_date = None
                            for date_key, times in slots_by_date.items():
                                if time_str in times:
                                    date_obj = datetime.strptime(date_key, "%Y-%m-%d")
                                    if date_obj.strftime("%A %b %d") == day_part:
                                        chosen_date = date_key
                                        break

                            if chosen_date:
                                book_result = api_post("/schedule/book", {
                                    "lead_id": selected_lead["id"],
                                    "session_id": session_id,
                                    "preferred_date": chosen_date,
                                    "preferred_time": time_str,
                                    "duration_mins": duration
                                })
                                if book_result.get("success") and book_result["data"].get("booked"):
                                    st.success(f"✅ Meeting booked for {chosen_date} at {time_str}!")
                                else:
                                    st.error(book_result.get("message", "Booking failed"))
                            else:
                                st.error("Could not match slot to a date. Try again.")
                        except Exception as e:
                            st.error(f"Slot parsing error: {str(e)}")


# ══════════════════════════════════════════════════════════════
# PAGE 3: MEETINGS
# ══════════════════════════════════════════════════════════════

elif page == "📅 Meetings":
    st.title("📅 Meetings")
    st.caption("View and manage all scheduled meetings.")

    col1, col2 = st.columns([2, 1])

    with col1:
        if st.button("🔄 Refresh", use_container_width=False):
            st.rerun()

    st.divider()

    # ── Available Slots ────────────────────────────────────────
    with st.expander("🗓️ Available Calendar Slots (Next 5 Days)", expanded=True):
        slots_result = api_get("/schedule/slots")
        if slots_result.get("success"):
            slots_by_date = slots_result.get("data", {}).get("slots_by_date", {})

            if slots_by_date:
                slot_cols = st.columns(min(len(slots_by_date), 5))
                for i, (date, times) in enumerate(slots_by_date.items()):
                    with slot_cols[i % 5]:
                        date_obj = datetime.strptime(date, "%Y-%m-%d")
                        st.markdown(f"**{date_obj.strftime('%a, %b %d')}**")
                        for t in times:
                            st.markdown(f"🟢 {t}")
            else:
                st.info("No available slots.")

    st.divider()

    # ── Scheduled Meetings Table ───────────────────────────────
    st.subheader("📋 Scheduled Meetings")

    meetings_result = api_get("/schedule/meetings")
    if not meetings_result.get("success"):
        st.error(meetings_result.get("message", "Failed to fetch meetings"))
    else:
        meetings = meetings_result.get("data", {}).get("meetings", [])

        if not meetings:
            st.info("No meetings scheduled yet. Start a sales call and book a meeting!")
        else:
            for meeting in meetings:
                status_color = "#28a745" if meeting.get("status") == "Confirmed" else "#dc3545"
                with st.container():
                    m_col1, m_col2, m_col3, m_col4 = st.columns([2, 1.5, 1.5, 1])

                    with m_col1:
                        lead_name = meeting.get("lead_name", f"Lead #{meeting['lead_id']}")
                        company = meeting.get("lead_company", "")
                        st.markdown(f"**{lead_name}**")
                        st.caption(company)

                    with m_col2:
                        st.markdown(f"📅 **{meeting.get('scheduled_date', 'TBD')}**")
                        st.caption(f"⏰ {meeting.get('scheduled_time', 'TBD')}")

                    with m_col3:
                        st.markdown(f"⏱️ {meeting.get('duration_mins', 30)} mins")
                        status = meeting.get("status", "Confirmed")
                        st.markdown(f"**Status:** {status}")

                    with m_col4:
                        if meeting.get("status") == "Confirmed":
                            if st.button("❌ Cancel", key=f"cancel_{meeting['id']}"):
                                cancel_result = api_delete(f"/schedule/meetings/{meeting['id']}")
                                if cancel_result.get("success"):
                                    st.success("Meeting cancelled")
                                    st.rerun()

                    st.divider()


# ══════════════════════════════════════════════════════════════
# PAGE 4: ANALYTICS
# ══════════════════════════════════════════════════════════════

elif page == "📊 Analytics":
    st.title("📊 Analytics Dashboard")
    st.caption("Lead pipeline overview and conversion insights.")

    if st.button("🔄 Refresh Data"):
        st.rerun()

    st.divider()

    # ── Stats Cards ───────────────────────────────────────────
    stats_result = api_get("/leads/analytics/stats")
    leads_result = api_get("/leads/")
    meetings_result = api_get("/schedule/meetings")
    whatsapp_result = api_get("/whatsapp/logs") if False else {"data": {"logs": []}}  # Placeholder

    if stats_result.get("success"):
        stats = stats_result.get("data", {}).get("stats", {})
        total = stats.get("total", 0)

        # KPI row
        kpi1, kpi2, kpi3, kpi4, kpi5 = st.columns(5)
        with kpi1:
            st.metric("Total Leads", total)
        with kpi2:
            st.metric("Interested", stats.get("Interested", 0))
        with kpi3:
            st.metric("Meetings Scheduled", stats.get("Meeting Scheduled", 0))
        with kpi4:
            st.metric("Not Interested", stats.get("Not Interested", 0))
        with kpi5:
            meetings_count = meetings_result.get("data", {}).get("count", 0) if meetings_result.get("success") else 0
            st.metric("Total Meetings", meetings_count)

        st.divider()

        # ── Status Distribution Chart ───────────────────────────
        chart_col, detail_col = st.columns([1.5, 1])

        with chart_col:
            st.subheader("Lead Status Distribution")

            # Build data for chart (exclude 'total' key)
            chart_data = {k: v for k, v in stats.items() if k != "total" and v > 0}

            if chart_data:
                try:
                    import plotly.express as px
                    df = pd.DataFrame({
                        "Status": list(chart_data.keys()),
                        "Count": list(chart_data.values())
                    })

                    color_map = {
                        "New": "#6c757d",
                        "Interested": "#28a745",
                        "Not Interested": "#dc3545",
                        "No Answer": "#ffc107",
                        "Follow-up Required": "#fd7e14",
                        "Meeting Scheduled": "#007bff"
                    }

                    fig = px.pie(
                        df, values="Count", names="Status",
                        color="Status", color_discrete_map=color_map,
                        hole=0.4
                    )
                    fig.update_layout(margin=dict(t=20, b=20, l=0, r=0))
                    st.plotly_chart(fig, use_container_width=True)

                except ImportError:
                    # Fallback if plotly not available
                    st.bar_chart(pd.Series(chart_data))
            else:
                st.info("No lead data to visualize yet.")

        with detail_col:
            st.subheader("Status Breakdown")
            for status, count in chart_data.items():
                emoji = get_status_emoji(status)
                pct = round((count / total) * 100, 1) if total > 0 else 0
                st.metric(f"{emoji} {status}", f"{count}", f"{pct}% of total")
                st.progress(pct / 100 if total > 0 else 0)

    else:
        st.error("Failed to load analytics. Is the backend running?")

    st.divider()

    # ── Recent Activity ───────────────────────────────────────
    st.subheader("📋 All Leads Overview")
    leads_result = api_get("/leads/")
    if leads_result.get("success"):
        leads = leads_result.get("data", {}).get("leads", [])
        if leads:
            df = pd.DataFrame(leads)
            display_cols = ["id", "name", "company", "status", "email", "phone", "updated_at"]
            available_cols = [c for c in display_cols if c in df.columns]
            st.dataframe(
                df[available_cols],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "status": st.column_config.TextColumn("Status", width="medium"),
                    "updated_at": st.column_config.TextColumn("Last Updated", width="medium")
                }
            )
        else:
            st.info("No leads in the database yet.")


# ══════════════════════════════════════════════════════════════
# PAGE 5: WHATSAPP LOGS
# ══════════════════════════════════════════════════════════════

elif page == "💬 WhatsApp Logs":
    st.title("💬 WhatsApp Message Logs")
    st.caption("All WhatsApp messages sent (simulated) as follow-ups after calls.")

    if st.button("🔄 Refresh"):
        st.rerun()

    # Fetch all leads and display their WhatsApp logs
    leads_result = api_get("/leads/")
    if not leads_result.get("success"):
        st.error("Could not fetch leads.")
        st.stop()

    leads = leads_result.get("data", {}).get("leads", [])

    # Collect all WhatsApp logs across all leads
    all_logs = []
    for lead in leads:
        logs_result = api_get(f"/leads/{lead['id']}/whatsapp")  # We'll add this endpoint
        if logs_result.get("success"):
            logs = logs_result.get("data", {}).get("logs", [])
            for log in logs:
                log["lead_name"] = lead["name"]
                log["lead_company"] = lead.get("company", "")
                all_logs.append(log)

    if not all_logs:
        # Alternative: show a message with instructions
        st.info("""
        📱 No WhatsApp messages logged yet.
        
        Messages are automatically sent when:
        - A **meeting is scheduled** → Meeting confirmation message
        - A lead **requests portfolio info** → Portfolio details message
        
        Start a sales call to see messages appear here!
        """)

        # Show example of what the messages look like
        st.divider()
        st.subheader("📝 Message Templates")

        msg_col1, msg_col2 = st.columns(2)

        with msg_col1:
            st.markdown("**📅 Meeting Confirmation Message**")
            st.code("""Hi [Lead Name]! 👋

This is Alex from InnovateTech Solutions. 
It was great speaking with you today!

✅ Meeting Confirmed
📅 Date: [Date]
⏰ Time: [Time]
⏱️ Duration: 30 minutes
📍 Format: Video call

Looking forward to connecting!

— Alex
InnovateTech Solutions""", language="text")

        with msg_col2:
            st.markdown("**🚀 Portfolio Message**")
            st.code("""Hi [Lead Name]! 👋

Thanks for your time today! Here's 
an overview of InnovateTech Solutions:

🚀 InnovateTech AI Suite
• Smart workflow automation
• AI-powered analytics
• Seamless CRM integration
• 24/7 AI support

💼 Why businesses choose us:
• 500+ companies globally
• ROI within 3 months
• 14-day free trial
• Plans from $299/month

— Alex, InnovateTech Solutions""", language="text")

    else:
        # Sort by newest first
        all_logs.sort(key=lambda x: x.get("sent_at", ""), reverse=True)

        st.caption(f"Total messages sent: {len(all_logs)}")
        st.divider()

        for log in all_logs:
            msg_type = log.get("message_type", "unknown")
            type_icon = "📅" if msg_type == "meeting" else "🚀"
            status = log.get("status", "Simulated")

            with st.expander(
                f"{type_icon} {msg_type.capitalize()} message → {log.get('lead_name', 'Unknown')} "
                f"({log.get('lead_company', 'N/A')}) — {log.get('sent_at', '')[:19]}"
            ):
                st.caption(f"Status: {status} | Lead: {log.get('lead_name')}")
                st.text(log.get("message_body", "No message body available"))
