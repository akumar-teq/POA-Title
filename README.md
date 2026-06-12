# POA Title — Automated Lien Search Platform

**Developed by:** TeQ Mavens Pvt. Ltd.

---

## Overview

POA Title is a fully automated lien search and document analysis platform for Texas law firms. It integrates with the Applega CRM to receive search requests, scrapes 18 Texas county public records portals, extracts structured lien data using Claude AI, generates Nothing Further Certificates (NFC), and writes results back to Applega.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend API | Python 3.10 + FastAPI |
| Task Queue | Celery + Redis |
| Database | PostgreSQL + SQLAlchemy 2.0 async |
| Scraping | Playwright (headless Chromium) |
| OCR | PyMuPDF + Tesseract (Week 4) |
| AI Extraction | Claude AI — `claude-sonnet-4-6` |
| Document Storage | AWS S3 |
| Email | Gmail SMTP |
| Frontend | Next.js (Week 7) |

---

## Project Structure

```
poa_title/
├── Backend/                    # FastAPI backend (Python)
│   ├── app/
│   │   ├── api/v1/            # API endpoints
│   │   │   └── endpoints/
│   │   │       ├── webhook.py       # Search request intake
│   │   │       ├── inbound_email.py # Email-based trigger
│   │   │       └── health.py
│   │   ├── core/              # Config, DB, Redis, Tenant middleware
│   │   ├── models/            # SQLAlchemy models (Job, Tenant, etc.)
│   │   ├── repositories/      # Data access layer (tenant-scoped)
│   │   ├── scrapers/          # Playwright county scrapers
│   │   │   └── counties/      # One file per Texas county
│   │   ├── services/          # Email, Claude AI, queue services
│   │   └── workers/           # Celery tasks (pipeline)
│   ├── requirements.txt
│   ├── server.py
│   └── .env.example           # Copy to .env and fill in credentials
└── Frontend/                  # Next.js frontend (Week 7)
```

---

## Setup — Local Development

### Prerequisites
- Python 3.10+
- PostgreSQL 14+
- Redis 7+
- Node.js 18+ (for Frontend — Week 7)

### 1. Clone the repo
```bash
git clone https://github.com/akumar-teq/POA-Title.git
cd POA-Title
```

### 2. Set up Backend
```bash
cd Backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

### 3. Configure environment
```bash
cp .env.example .env
# Edit .env and fill in all required values
```

### 4. Create the database
```bash
psql -h 127.0.0.1 -U postgres -c "CREATE DATABASE poa_title_db;"
python create_tables.py
```

### 5. Run the backend

Open **3 separate terminals**, all inside `Backend/` with the venv active:

**Terminal 1 — FastAPI server:**
```bash
cd /var/www/html/poa_title/Backend
source venv/bin/activate
python server.py
```
API available at: `http://localhost:8000`
API docs at: `http://localhost:8000/api/docs`

**Terminal 2 — Celery worker (pipeline):**
```bash
cd /var/www/html/poa_title/Backend
source venv/bin/activate
celery -A app.workers.celery_app worker --loglevel=info
```

**Terminal 3 — Redis (if not running as a service):**
```bash
redis-server
```

---

### 6. Run the frontend (Admin Dashboard)

```bash
cd /var/www/html/poa_title/Frontend/poa-admin
npm install       # first time only
npm run dev
```

Admin dashboard at: `http://localhost:3000`

Pages available:
- `/` — Dashboard (stats + jobs table)
- `/jobs/{id}` — Job detail with lienholders and AI results
- `/billing` — Billing history with monthly breakdown
- `/audit` — Audit log viewer with event/level/job filters

**Login:** Enter your tenant API key in the login box.
To get the test API key from the database:
```bash
cd /var/www/html/poa_title/Backend
source venv/bin/activate
python -c "
from app.core.database import SyncSessionLocal
from app.models.tenant import Tenant
with SyncSessionLocal() as s:
    for t in s.query(Tenant).all():
        print(f'Firm: {t.firm_id}  →  API Key: {t.api_key}')
"
```

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/v1/health` | Health check |
| POST | `/api/v1/webhook/search` | Submit NFC search request |
| GET | `/api/v1/webhook/status/{reference_id}` | Get job status |
| POST | `/api/v1/email/inbound-email` | Inbound email trigger (SendGrid/Mailgun) |
| GET | `/api/v1/admin/stats` | Dashboard stats (completed/active/failed counts) |
| GET | `/api/v1/admin/jobs` | List jobs with pagination + filters |
| GET | `/api/v1/admin/jobs/{job_id}` | Job detail with lienholders + AI results |
| GET | `/api/v1/admin/jobs/{job_id}/nfc` | Download NFC PDF |
| GET | `/api/v1/cms/tenant` | Tenant profile + config |
| GET | `/api/v1/cms/billing` | Billing records with monthly breakdown |
| GET | `/api/v1/cms/audit-logs` | Paginated audit log viewer |
| GET | `/api/v1/cms/pipeline-health` | Error rate, avg completion time, status counts |

### Authentication
All endpoints require the `x-api-key` header with the tenant API key.

### Example — Submit Search
```bash
curl -X POST http://localhost:8000/api/v1/webhook/search \
  -H "Content-Type: application/json" \
  -H "x-api-key: your-tenant-api-key" \
  -d '{
    "matter_id": "MATTER-001",
    "account_id": "ACC-001",
    "file_number": "FN-2024-001",
    "homeowner_name": "John Smith",
    "property_address": "123 Main St, Austin TX 78701",
    "county": "Travis",
    "firm_id": "FIRM-001"
  }'
```

---

## County Coverage

| Week | Batch | Counties |
|---|---|---|
| Week 2 ✅ | Batch 1 | Atascosa, Bexar, Brewster, Collin, Comal, Dallas |
| Week 3 | Batch 2 | Ellis, Guadalupe, Harris, Kendall, Medina, Nueces |
| Week 4 | Batch 3 | San Patricio, Tarrant, Travis, Webb, Williamson + 1 |

---

## Pipeline (Full Flow)

```
Search Request (Email or Webhook)
    ↓
Job created in PostgreSQL (status: QUEUED)
    ↓
Celery worker picks up job
    ↓
SCRAPING — Playwright downloads Deed + Deed of Trust PDFs from county portal
    ↓
OCR_PROCESSING — PyMuPDF extracts text from scanned PDFs (Week 4)
    ↓
AI_ANALYSIS — Claude AI extracts 8 structured fields + lien type (Week 5)
    ↓
GENERATING_NFC — Nothing Further Certificate PDF generated (Week 6)
    ↓
WRITING_BACK — Results written to Applega CRM, emails sent (Week 7)
    ↓
COMPLETED
```

---

## Environment Variables

Copy `Backend/.env.example` to `Backend/.env` and configure:

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL async connection string |
| `REDIS_URL` | Redis connection string |
| `ANTHROPIC_API_KEY` | Claude AI API key (console.anthropic.com) |
| `SMTP_EMAIL` | Gmail address for sending emails |
| `SMTP_PASSWORD` | Gmail app password |
| `AWS_ACCESS_KEY_ID` | AWS S3 access key |
| `AWS_SECRET_ACCESS_KEY` | AWS S3 secret key |

---

## Weekly Progress

- [x] **Week 1** — FastAPI foundation, multi-tenancy, webhook API, email service
- [x] **Week 2** — Celery queue, 6 county scrapers (Batch 1), S3 storage
- [x] **Week 3** — County scrapers Batch 2 (Ellis, Guadalupe, Harris, Kendall, Medina, Nueces)
- [x] **Week 4** — All 18 counties complete + OCR pipeline (PyMuPDF + Tesseract fallback)
- [x] **Week 5** — Claude AI integration (lien extraction + LienResult/LienHolder DB models)
- [x] **Week 6** — Lien detection engine + NFC PDF generator (reportlab)
- [x] **Week 7** — Applega CRM writeback + Admin panel + Next.js frontend (poa-admin)
- [x] **Week 8** — CMS (billing + audit logs + pipeline health) + test suite + UAT runner
- [ ] **Week 9** — Final QA + go-live

---

## Running Tests (Week 8)

```bash
cd Backend
source venv/bin/activate
pytest tests/ -v --cov=app --cov-report=term-missing
```

## UAT Runner

Submit test cases against the live API:

```bash
cd Backend
source venv/bin/activate

# Quick smoke test (10 cases)
python tests/uat_runner.py --count 10 --api-key your-api-key

# Full 100-case UAT
python tests/uat_runner.py --count 100 --delay 2.0 --api-key your-api-key

# Point at production server
python tests/uat_runner.py --count 100 --api-url https://api.poatitle.com --api-key your-api-key
```

Results are saved to `uat_results_YYYYMMDD_HHMMSS.json`.

---

## License

Proprietary — TeQ Mavens Pvt. Ltd. All rights reserved.
