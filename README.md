# AI-Based Business Management and Work Progress Monitoring System

A workshop-ready order and progress management app for **Shiva Shakthi Engineering Works**, Kaggadasapura, C. V. Raman Nagar, Bengaluru - 560093. Contact: **D. Lakshmanan · +91 99009 97849**.

The project is self-contained in this folder and does not change the existing PaperFlow application. It uses FastAPI, SQLAlchemy, SQLite by default, and a dependency-free HTML/CSS/JavaScript frontend.

## Features

- Fabrication orders across Steel Windows, Doors, Staircases, Railings, Rolling Shutters, Collapsible Gates, Truss Works, and S.S. Works.
- Sequential seven-stage progress timeline with optional JPG/PNG/WebP photo (up to 5 MB) and timestamped, append-only updates.
- Client email on order creation and on every stage/progress-note update. Each delivery attempt is recorded per order. Without SMTP credentials, the message is logged as a dry run.
- Username/password login for separately configured owner and employee accounts. Signed, HttpOnly sessions expire after 8 hours; owner/employee permissions are enforced by the API. Client `/track/<token>` links remain public and omit client contact details, site address, and quoted amount.
- Search/filter, workshop KPIs, delivery schedule, and quick stage advancement.
- Role-based owner and employee views. Owners manage complete order details, completed-work search, and warranty countdowns; employees see active orders and can post progress updates, without financial data or warranty controls.
- Owner-only employee account management. Create employee usernames and temporary passwords, copy credentials for sharing, list accounts, and revoke or restore login access.
- Order details include warranty start and duration. Expiry is calculated from the start date and displayed with an updating remaining-time/expiring/expired status.
- Database-grounded assistant for order questions, client update drafts, and site measurement extraction. Set an OpenAI-compatible API key for live AI; otherwise deterministic mock mode is available.
- Four sample orders are seeded on the first launch, spanning rolling shutters, S.S. works, collapsible gates, and steel windows.

## Requirements

- Python 3.10 or newer
- PowerShell on Windows (commands below); the app also runs on macOS/Linux with equivalent shell commands
- Gmail App Password and an AI API key are optional

## Install and configure

From the `shiva-shakthi-management` folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` before the first sign-in:

- `DATABASE_URL` defaults to a local SQLite database. PostgreSQL works with a `postgresql+psycopg://...` URL.
- `APP_BASE_URL` is used to create client tracking links; for local use it should match the frontend URL.
- `API_BASE_URL` is used for progress-photo URLs.
- `SMTP_EMAIL` and `SMTP_APP_PASSWORD` enable outgoing Gmail. To create an App Password, enable 2-Step Verification on the Google account, then create an App Password in the Google Account security settings. Use that generated password—not the account password. Leave both blank to use the email dry-run log. Port `465` uses SSL; port `587` uses STARTTLS.
- `AI_API_KEY` enables live assistant responses. `AI_API_URL` and `AI_MODEL` can point to another OpenAI-compatible chat-completions provider. Leave the key blank for mock mode.
- `OWNER_USERNAME` / `OWNER_PASSWORD` configure the required owner login. `EMPLOYEE_USERNAME` / `EMPLOYEE_PASSWORD` optionally configure a default employee login; additional employee accounts can be created by the owner from the dashboard. Use distinct usernames and passwords of at least 12 characters; there are no default credentials.
- `SESSION_SECRET` signs the 8-hour session cookies. Generate a unique value with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Use HTTPS in production; the session cookie is Secure on HTTPS requests.

Never commit `.env` or use a real secret in source control.

## Initialize and run

Database tables and demo seed data are created automatically when the backend starts. To initialize explicitly (without starting the server):

```powershell
python -c "from backend.db import Base, engine; import backend.models; Base.metadata.create_all(engine)"
```

Run each server in a separate terminal, from this project folder:

```powershell
# Terminal 1 — API and database
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
# Terminal 2 — frontend with /track/<token> route fallback
.\.venv\Scripts\Activate.ps1
python frontend\serve.py
```

Open [http://localhost:5173](http://localhost:5173). The API documentation is at [http://localhost:8000/docs](http://localhost:8000/docs). The dashboard also works when served at the backend origin on port 8000.

## API outline

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/api/auth/login` | Sign in and establish a role session |
| `GET` | `/api/auth/me` | Return the authenticated account and role |
| `POST` | `/api/auth/logout` | Clear the browser session cookie |
| `GET` | `/api/orders` | List/search/filter orders (`q`, `stage`, `category`) |
| `POST` | `/api/orders` | Create order and send/log confirmation |
| `PUT` | `/api/orders/{order_id}` | Edit order, client, pricing, schedule, and warranty details |
| `GET` | `/api/orders/{order_id}` | Admin order detail, progress timeline, email log |
| `POST` | `/api/orders/{order_id}/progress` | Multipart stage/note/photo update; sends/logs client email |
| `GET` | `/api/track/{token}` | Public, passwordless order status and progress history |
| `POST` | `/api/assistant` | Database-aware assistant (`ask`, `draft`, `measurements`) |
| `GET` | `/api/health` | Health check |

Progress updates are append-only through the API. A stage can remain unchanged for a note or advance by exactly one step; a request cannot skip stages.

## Tests

```powershell
python -m pytest tests -q
```
