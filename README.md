# AI Sales Calling Agent

An AI-powered sales outreach demo that imports leads, runs conversational sales calls, classifies outcomes, schedules meetings, logs CRM activity, and simulates WhatsApp follow-ups.

## Project structure

```text
ai-sales-agent/
├── backend/
├── frontend/
├── data/
├── README.md
├── .env
└── docker-compose.yml
```

## What was restored from the uploaded file

The following implementation files were reconstructed directly from the provided `project.txt`:

- `backend/app.py`
- `backend/database/*`
- `backend/routes/*`
- `backend/services/*`
- `backend/utils/*`
- `backend/prompts/sales_prompt.txt`
- `backend/requirements.txt`
- `frontend/streamlit_app.py`
- `data/leads.csv`
- `.env`

## Added missing files

These files were not fully present as standalone project files in the uploaded text, so they were created to make the repo runnable:

- `README.md`
- `docker-compose.yml`
- `data/outputs.csv`
- `frontend/components/.gitkeep`
- `backend/__init__.py`
- `frontend/__init__.py`

## Local run

### 1) Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

### 2) Frontend

In a new terminal:

```bash
streamlit run frontend/streamlit_app.py
```

## Docker

```bash
docker compose up --build
```

- Backend: `http://localhost:8000`
- Frontend: `http://localhost:8501`

## Notes

- The current implementation simulates WhatsApp sending.
- Calendar availability is simulated inside `scheduler_service.py`.
- To go live, replace the simulated layers with real Google Calendar and WhatsApp integrations.
