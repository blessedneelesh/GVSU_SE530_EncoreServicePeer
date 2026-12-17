# Encore Backend (`GVSU_SE530_EncoreServicePeer`)

Backend REST API and full-stack Docker orchestration for **Encore** — a community-driven concert marketplace and social discovery platform built for GVSU SE 530 (Software Construction and Delivery).

---

## Features

- **Authentication & Security:** User registration, login, short-lived JWT access tokens, rotating hashed refresh tokens, token revocation on logout, Argon2 password hashing, and strong password complexity rules (8+ characters with uppercase, lowercase, number, and special character).
- **User Profile Management:** View/edit name, username, email, and bio; change password; permanently delete account (safely restoring reserved seat counts on other shows and cascading cleanup across owned concerts, reservations, comments, ratings, and tokens).
- **Concert Management:** Create, list (with optional `owner_id` filter), read, edit (owner-only), and cancel shows. Supports organizer-defined `max_seats_per_user`, custom cover images (URL or compressed Base64 data URL), and mood tags (`Happy`, `Sad`, `Angry`).
- **Seat Reservations:** Race-condition-safe seat booking using PostgreSQL row-level locking (`SELECT ... FOR UPDATE`), enforcing per-show capacity, per-user seat limits, cancellation checks, and past-date prevention.
- **Community Ratings & Comments:** 0–5 star event ratings in `0.5` increments (restricted to users who reserved the event) with automatic average rating & count aggregation, plus persistent newest-first comment threads.
- **External Integrations:** Free venue geocoding and Google Maps URL generation via OpenStreetMap Nominatim, paired with live venue weather via Open-Meteo.
- **Automated CI/CD:** GitHub Actions runs PostgreSQL 15 migrations, `pytest` with coverage, and Docker build checks on every push/PR, then automatically publishes production Docker images to GitHub Container Registry (`ghcr.io`).

---

## Tech Stack

- **Framework:** FastAPI + Uvicorn (Python 3.12)
- **Database & Migrations:** PostgreSQL 15, SQLAlchemy 2.0, Alembic
- **Validation & Auth:** Pydantic v2, Argon2 (`argon2-cffi`), PyJWT
- **Testing:** `pytest`, `pytest-cov`, `httpx`, FastAPI `TestClient`
- **Containerization & Delivery:** Docker, Docker Compose, GitHub Actions, GitHub Container Registry (`ghcr.io`)

---

## Running the Entire App on Another Computer (Docker — Recommended)

Anyone can run the **entire Encore stack** (PostgreSQL + Backend API + Frontend Web App) directly from the pre-built Docker images published by our GitHub CD pipelines — **no Python, Node.js, npm, or local PostgreSQL installation required**.

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running.
- Git (or a downloaded copy of this repository containing `docker-compose.yml` and `.env.example`).

### Step-by-Step Setup

1. **Clone this repository and enter the directory:**
   ```bash
   git clone https://github.com/blessedneelesh/GVSU_SE530_EncoreServicePeer.git
   cd GVSU_SE530_EncoreServicePeer
   ```

2. **Create a `.env` file from the example:**
   ```bash
   cp .env.example .env
   ```
   Open `.env` and fill in your local password and a random JWT secret key (keep the password consistent between `POSTGRES_PASSWORD` and `DATABASE_URL`):
   ```env
   POSTGRES_USER=postgres
   POSTGRES_PASSWORD=mysecretpassword
   POSTGRES_DB=encore_db

   DATABASE_URL=postgresql+psycopg2://postgres:mysecretpassword@localhost:5433/encore_db

   JWT_SECRET_KEY=replace-with-a-long-random-secret-key
   ```

3. *(Only if the GitHub Packages are set to Private)* **Log in to GitHub Container Registry:**
   ```bash
   echo <YOUR_GITHUB_PAT> | docker login ghcr.io -u <YOUR_GITHUB_USERNAME> --password-stdin
   ```
   *(If both packages are Public on GitHub, skip this step.)*

4. **Pull the latest CD-published images and start all three containers:**
   ```bash
   docker compose pull
   docker compose up -d
   ```
   This starts:
   - **`db`** (`postgres:15`) — PostgreSQL database on port `5433` (waits until healthy via `pg_isready`).
   - **`api`** (`ghcr.io/blessedneelesh/gvsu_se530_encoreservicepeer:latest`) — automatically runs `alembic upgrade head` and launches FastAPI on port `8000`.
   - **`frontend`** (`ghcr.io/blessedneelesh/gvsu_se530_encorefrontend:latest`) — Nginx serving the compiled React app on port `5173`.

5. **Open Encore in your browser:**
   - **Web App (Frontend):** http://localhost:5173
   - **Interactive API Docs (Swagger):** http://127.0.0.1:8000/docs
   - **Health Check:** http://127.0.0.1:8000/health

### Helpful Docker Commands
- **Check running containers:** `docker compose ps`
- **View backend logs:** `docker compose logs -f api`
- **Pull newer CD releases and restart:** `docker compose pull && docker compose up -d`
- **Stop everything (keeps database data):** `docker compose down`
- **Stop everything and wipe database data:** `docker compose down -v`

> **Note on data across computers:** Each computer running `docker compose up -d` gets its own isolated local PostgreSQL volume (`postgres_data`). To share one database across multiple machines, point `DATABASE_URL` in `.env` at a single hosted PostgreSQL instance (e.g., Neon, Supabase, or Render Postgres).

---

## Local Development Setup (Running Python Directly)

If you are developing on the backend locally and want hot-reload with `uvicorn`:

1. **Create and activate a Python 3.12 virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate   # On Windows PowerShell: .venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements-dev.txt
   ```

3. **Create `.env`** (see Step 2 above) and start **only** PostgreSQL:
   ```bash
   docker compose up -d db
   ```

4. **Apply database migrations:**
   ```bash
   alembic upgrade head
   ```

5. **Start the FastAPI dev server:**
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

---

## Running Automated Tests (`pytest`)

Tests run against a real PostgreSQL database named **`encore_test`** (separate from `encore_db`) inside the same Postgres container. `tests/conftest.py` automatically swaps your `.env` database name to `encore_test` (and refuses to run against any DB not ending in `_test`), applies Alembic migrations once, rolls back each test transaction automatically, and runs real multi-threaded row-lock concurrency tests.

1. **One-time setup** (with `docker compose up -d db` running):
   ```bash
   pip install -r requirements-dev.txt
   docker compose exec db createdb -U postgres encore_test
   ```

2. **Run the full test suite:**
   ```bash
   pytest -v
   ```
   Or with code coverage:
   ```bash
   pytest -v --cov=app --cov-report=term-missing
   ```

---

## API Endpoints Overview

All v1 routes are prefixed with `/api/v1`:

| Area | Method & Path | Description |
| --- | --- | --- |
| **Health** | `GET /health` | Service health check (`{"status": "ok"}`) |
| **Auth** | `POST /api/v1/auth/register` | Register a new user account |
| | `POST /api/v1/auth/login` | Log in and receive access + refresh tokens |
| | `POST /api/v1/auth/refresh` | Rotate refresh token and issue new access token |
| | `POST /api/v1/auth/logout` | Revoke access JWT and refresh token |
| **Users** | `GET /api/v1/users/me` | Get authenticated user's profile |
| | `PATCH /api/v1/users/me` | Update name, username, email, or bio |
| | `PUT /api/v1/users/me/password` | Change password (verifies current password) |
| | `DELETE /api/v1/users/me` | Permanently delete account and related data |
| | `GET /api/v1/users/{user_id}` | View a user's public profile |
| | `GET /api/v1/users/{user_id}/activity` | View a user's public comment history |
| **Concerts** | `GET /api/v1/concerts/` | List concerts (optional `?owner_id=` filter) with rating stats |
| | `POST /api/v1/concerts/` | Create a concert (authenticated) |
| | `GET /api/v1/concerts/{concert_id}` | Get concert details with rating stats |
| | `PUT` / `PATCH /api/v1/concerts/{concert_id}` | Edit a concert (owner only) |
| | `PATCH /api/v1/concerts/{concert_id}/cancel` | Cancel a concert (owner only) |
| | `GET /api/v1/concerts/{concert_id}/location-weather` | Live venue coordinates, Google Maps link, and weather |
| **Reservations** | `POST /api/v1/concerts/{concert_id}/reservations` | Reserve seats (enforces capacity & `max_seats_per_user`) |
| | `GET /api/v1/concerts/{concert_id}/attendees` | List attendees and seats booked |
| | `GET /api/v1/users/me/reservations` | List logged-in user's reservations + rating summary |
| **Comments** | `GET /api/v1/concerts/{concert_id}/comments` | Paginated newest-first comments |
| | `POST /api/v1/concerts/{concert_id}/comments` | Post a comment (authenticated) |
| **Ratings** | `GET /api/v1/concerts/{concert_id}/rating` | Get concert average rating & count |
| | `PUT` / `POST /api/v1/concerts/{concert_id}/rating` | Submit/update 0–5 half-star rating (reserved attendees only) |

---

## Project Structure

```text
GVSU_SE530_EncoreServicePeer/
├── .github/workflows/
│   ├── ci.yml                # Postgres 15 service + Alembic + pytest + Docker build check
│   └── cd.yml                # Publishes verified Docker image to ghcr.io after CI passes
├── alembic/                  # Database migration scripts
├── app/
│   ├── api/
│   │   ├── deps.py           # JWT authentication dependency (get_current_user)
│   │   └── v1/
│   │       ├── router.py     # Registers all v1 routers
│   │       └── endpoints/    # auth, users, concerts, invoices, comments, ratings
│   ├── core/security.py      # Argon2 hashing, JWT & refresh token utilities
│   ├── db/                   # SQLAlchemy base, session, reference schema.sql
│   ├── models/               # ORM models (User, Concert, Invoice, Comment, Rating, Auth)
│   ├── schemas/              # Pydantic request/response schemas & validators
│   └── services/             # Business logic + Nominatim/Open-Meteo integrations
├── tests/                    # Integration, concurrency, and mocked integration tests
├── Dockerfile                # Production Python 3.12 container image
├── docker-compose.yml        # Full-stack Compose (Postgres + Backend CD + Frontend CD)
├── requirements.txt          # Production Python dependencies
└── requirements-dev.txt      # Development & test dependencies (pytest, httpx)
```

---

## CI/CD Pipeline

- **CI (`.github/workflows/ci.yml`):** Triggers on every push and pull request to `main`. Spins up a PostgreSQL 15 container (`encore_test`), installs `requirements-dev.txt`, verifies `alembic upgrade head`, runs `pytest -v --cov=app`, and verifies `Dockerfile` builds cleanly (`docker-build-check`).
- **CD (`.github/workflows/cd.yml`):** Triggers automatically only when `CI` succeeds on `main`. Checks out the exact verified commit SHA, builds the production Docker image, and pushes `ghcr.io/blessedneelesh/gvsu_se530_encoreservicepeer:latest` and `:sha-<commit>` to GitHub Container Registry.
