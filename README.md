# SmartBiz

An AI-powered business process automation and Human-in-the-Loop (HITL) verification platform built using **Python**, **Flask**, **SQLAlchemy**, **SQLite**, **Google Gemini API**, and **Bootstrap 5**.

---

## Features

- **Department Workspaces & RBAC**: Role-based isolation across 5 departments (*Finance*, *HR*, *Sales*, *Support*, *Compliance*) and 9 sub-departments, plus admin user and audit-log management.
- **Invoice Processing & Financial Audit**: Multi-format document parsing (`PDF`, `DOCX`, `TXT`, `PNG`, `JPG`), AI field extraction, arithmetic checks, and duplicate invoice detection.
- **B2B Lead Scoring & Contract Operations**: Automated lead scoring (`0–100`) into **HOT**, **WARM**, and **COLD** tiers with sales routing and contract proposal tracking.
- **AI Resume Screening & HR Onboarding**: Batch resume screening against job descriptions with skill-match breakdowns, candidate ranking, interview scheduling, and employee document tracking.
- **Support Ticket Triage & AI Copilot**: NLP ticket categorization, priority/sentiment detection, draft response verification, FAQ management, and a document-aware AI Copilot (`Google Gemini` with heuristic fallback).
- **Human-in-the-Loop (HITL) Queue & Analytics**: Confidence-threshold review queue, visual workflow tracking, Chart.js analytics, global search, and real-time notifications.

---

## File Structure

```text
smartbiz Department/
├── app.py                              # Flask app factory, blueprints, error handlers, DB auto-seeding
├── config.py                           # App config, upload limits, AI settings, thresholds, departments
├── requirements.txt                    # Python dependencies
├── .env.example                        # Environment variable template
├── test_smartbiz.py                    # RBAC and department isolation unit tests
├── README.md                           # Project documentation
├── database/
│   └── seed_data.py                    # Initial demo data seeder (roles, departments, sample records)
├── models/
│   ├── __init__.py
│   └── models.py                       # SQLAlchemy ORM models
├── routes/
│   ├── __init__.py
│   ├── analytics.py                    # Analytics dashboard & metrics API
│   ├── api.py                          # Global search, notifications, document summary & AI Copilot APIs
│   ├── auth.py                         # Login, logout, and session management
│   ├── dashboard.py                    # Main overview dashboard routes
│   ├── departments.py                  # Department workspaces, sub-departments, and admin routes
│   ├── hitl.py                         # Human-in-the-Loop verification queue
│   ├── invoices.py                     # Invoice upload, extraction, and audit routes
│   ├── leads.py                        # Lead scoring and routing routes
│   ├── resumes.py                      # Job descriptions and resume screening routes
│   ├── settings.py                     # Threshold configuration and AI connection test
│   ├── support.py                      # Support ticket triage and response review routes
│   └── workflows.py                    # Visual workflow pipeline metrics
├── services/
│   ├── ai_service.py                   # Google Gemini integration & fallback heuristic engines
│   ├── hitl_service.py                 # HITL escalation and resolution sync
│   ├── invoice_service.py              # Invoice validation and duplicate detection
│   ├── lead_service.py                 # Lead scoring and tier assignment
│   ├── resume_service.py               # Resume parsing and candidate matching
│   └── support_service.py              # Ticket classification and response drafting
├── utils/
│   ├── __init__.py
│   ├── file_parser.py                  # Text extraction for PDF, DOCX, TXT, and images
│   └── helpers.py                      # RBAC decorators, activity logging, and notifications
├── templates/                          # Jinja2 HTML templates (core views, admin/, departments/)
├── static/
│   ├── css/style.css                   # Custom application styling
│   └── js/
│       ├── dashboard.js                # Dashboard charts and interactive widgets
│       └── main.js                     # Global search, notifications, and UI helpers
└── uploads/
    └── samples/                        # Sample invoices and resume test files
```

---

## Setup & Usage

1. **Create and activate a virtual environment**
   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # macOS / Linux
   source venv/bin/activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```
   Add your `GEMINI_API_KEY` in `.env` (if left blank, SmartBiz falls back to its built-in heuristic engines).

4. **Run the application**
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

5. **Run tests**
   ```bash
   python -m unittest test_smartbiz.py
   ```

---

## Demo Accounts

All official demo accounts use the password **`smartbiz123`**:

| Role | Email | Focus |
|---|---|---|
| **Admin** | `admin@smartbiz.local` | Full access, user/department admin, thresholds |
| **Finance** | `finance@smartbiz.local` | Invoices, Accounts Payable, Payroll & Expenses |
| **HR** | `hr@smartbiz.local` | Resume screening, Talent Acquisition, Onboarding |
| **Sales** | `sales@smartbiz.local` | Lead scoring, Lead Management, Contract Operations |
| **Support** | `support@smartbiz.local` | Ticket triage, Response Automation, FAQs |
| **Compliance** | `compliance@smartbiz.local` | HITL verification queue, Audit & Governance |
