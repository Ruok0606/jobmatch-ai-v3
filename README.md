# JobMatch AI v3 — Resume-to-Apply Pipeline

## Architecture Overview

```
jobmatch-ai-v3/
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI app factory + middleware
│   ├── config.py                # Pydantic settings
│   ├── database.py              # SQLAlchemy engine + session
│   │
│   ├── api/                     # Route layer (thin controllers)
│   │   ├── __init__.py
│   │   ├── health.py
│   │   ├── jobs.py              # Job search + discovery
│   │   ├── resumes.py           # Upload, parse, list, compare
│   │   ├── matches.py           # Matching engine endpoints
│   │   ├── optimization.py      # Resume optimization + cover letters
│   │   ├── applications.py      # Application tracking
│   │   └── exports.py           # CSV export
│   │
│   ├── core/                    # Shared utilities
│   │   ├── __init__.py
│   │   ├── rate_limiter.py
│   │   ├── dependencies.py      # FastAPI Depends (db, auth, rate limit)
│   │   ├── skills_taxonomy.py   # Canonical skill list + synonyms + categories
│   │   └── exceptions.py
│   │
│   ├── models/                  # SQLAlchemy ORM models
│   │   ├── __init__.py
│   │   ├── job.py
│   │   ├── resume.py
│   │   ├── match.py
│   │   ├── cover_letter.py
│   │   ├── application.py
│   │   └── optimization.py      # NEW: stores bullet-point rewrites + approvals
│   │
│   ├── schemas/                 # Pydantic request/response models
│   │   ├── __init__.py
│   │   ├── jobs.py
│   │   ├── resumes.py
│   │   ├── matches.py
│   │   ├── optimization.py
│   │   └── applications.py
│   │
│   └── services/                # Business logic (the engine)
│       ├── __init__.py
│       ├── parser.py            # Resume Intelligence (PDF/DOCX → structured JSON)
│       ├── scraper.py           # Automated Job Discovery (JobSpy + mock)
│       ├── matcher.py           # The Matching Engine (Jobscan-style scoring)
│       ├── optimizer.py         # NEW: Agentic bullet-point rewriter
│       ├── cover_letter.py      # Cover letter generation
│       ├── comparison.py        # Resume-vs-resume comparison
│       └── email.py             # Notifications
│
├── tests/
├── static/                      # Frontend SPA
├── alembic.ini
├── migrations/
├── requirements.txt
└── .env.example
```

## What Changed from v2 → v3

| Area | v2 | v3 |
|------|----|----|
| Structure | Flat `main.py` (460 lines) | Modular: api/, services/, models/, schemas/ |
| Matching | Basic skill overlap | Weighted ATS simulation (5 axes + explanations) |
| Skills | Static list, substring match | Taxonomy with categories, synonyms, fuzzy match |
| Resume Optimization | None | Agentic bullet-point rewriter with HITL approval |
| Cover Letters | Good | Same + brand voice profiles |
| Human-in-the-Loop | None | Approval queue for optimized bullets |
| ATS Transparency | Basic breakdown | Full scoring weights visible to user |
| Scraping Ethics | Rate limit only | Polite headers + exponential backoff + API-first |

## Getting Started

```bash
# Install
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env with your ANTHROPIC_API_KEY

# Run
uvicorn app.main:app --reload --port 8000

# Test
pytest tests/ -v
```

## Core Pipeline Flow

```
[Upload Resume] → Parser → Structured JSON Profile
                                    ↓
[Search Jobs] → Scraper → Job Listings ←──────────────────┐
                                    ↓                      │
                            Matching Engine                 │
                          (ATS Simulation)                  │
                                    ↓                      │
                         Scored + Ranked Matches            │
                                    ↓                      │
                    ┌───────────────┴───────────────┐      │
                    ↓                               ↓      │
            Resume Optimizer              Cover Letter Gen  │
          (Bullet Rewriter)             (Brand Voice AI)    │
                    ↓                               ↓      │
            HITL Approval Queue              Generated CL   │
                    ↓                               ↓      │
            Optimized Resume ──────→ Application Tracker ───┘
```
