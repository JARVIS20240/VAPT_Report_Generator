# VAPT Central

Internal AI-assisted VAPT (CERT-IN OLPST) report generator for **Cybersecurity Umbrella Corp.**

See [`VAPT_plan.md`](VAPT_plan.md) for the full project plan and [`phases/INDEX.md`](phases/INDEX.md) for the per-phase implementation plans.

> **Deployment:** This project does **not** use Docker. Everything runs natively — Python venv, host-installed PostgreSQL / Redis, gunicorn behind nginx, systemd units in production.

---

## Stack

- **Backend:** Django 5 + DRF, Celery (Redis broker), PostgreSQL 17+
- **Frontend:** Vite 7 + React 18 + TypeScript, Tailwind + shadcn/ui, TanStack Query
- **Process orchestration (dev):** `honcho` reading the repo-root `Procfile`
- **Document export:** Google Docs (cloud) — see Phase 7

---

## Prerequisites (macOS)

Install host packages once:

```bash
# Python 3.12+ (3.13 ok)
brew install python@3.13

# PostgreSQL 17+
brew install postgresql@17
brew services start postgresql@17

# Redis (Celery broker)
brew install redis
brew services start redis

# Node.js 20+ (Vite frontend)
brew install node
```

> If you already have an EnterpriseDB PostgreSQL ≥ 17 install (e.g. PG18 at `/Library/PostgreSQL/18/`), you can use that instead — just point `DATABASE_URL` at it.

Verify everything is reachable:

```bash
psql --version              # PostgreSQL 17+ client
redis-cli ping              # → PONG
node --version              # ≥ v20
python3 --version           # ≥ 3.12
```

---

## First-time setup

```bash
git clone <repo-url> "VAPT Report Generator"
cd "VAPT Report Generator"

# 1. Configure environment
cp .env.example .env
# edit .env — set DJANGO_SECRET_KEY, DATABASE_URL, etc.

# 2. Create the database and role (one-time)
psql -U postgres -c "CREATE ROLE vapt_central WITH LOGIN PASSWORD 'vapt_central';"
psql -U postgres -c "CREATE DATABASE vapt_central OWNER vapt_central;"

# 3. Install dependencies (backend venv + frontend npm)
make install

# 4. Apply migrations
make migrate
```

---

## Day-to-day dev

A single command boots **api + worker + beat + web** under `honcho`:

```bash
make dev
```

This starts:

| Process | Command                                             | URL / Port            |
| ------- | --------------------------------------------------- | --------------------- |
| api     | `python manage.py runserver 127.0.0.1:8000`         | http://127.0.0.1:8000 |
| worker  | `celery -A vapt_central worker -l info`             | (Redis broker)        |
| beat    | `celery -A vapt_central beat -l info`               | (Redis broker)        |
| web     | `npm --prefix frontend run dev`                     | http://localhost:5173 |

PostgreSQL and Redis are expected to already be running as host services (`brew services start ...`).

### Smoke test

```bash
curl http://127.0.0.1:8000/api/health
# → {"status": "ok"}
```

Open http://localhost:5173 — the page should display **API OK**.

---

## Project layout

```
VAPT Report Generator/
├── VAPT_plan.md                # Source-of-truth plan
├── phases/                     # Per-phase implementation specs (PHASE_00 … PHASE_10)
├── Procfile                    # honcho process definitions
├── Makefile                    # install / dev / migrate / seed
├── .env.example                # template; .env is gitignored
├── backend/                    # Django project
│   ├── manage.py
│   ├── pyproject.toml
│   ├── vapt_central/
│   │   ├── settings/{base,dev,prod}.py
│   │   ├── urls.py
│   │   └── celery.py
│   └── apps/                   # accounts, clients, reports, findings, … (filled per phase)
├── frontend/                   # Vite + React + TS
│   ├── package.json
│   ├── vite.config.ts          # proxies /api → :8000
│   └── src/
└── templates/
    └── default/                # CERT-IN .docx template lands here in Phase 7
```

---

## Useful Make targets

| Target                  | What it does                                   |
| ----------------------- | ---------------------------------------------- |
| `make install`          | Create venv, install backend + frontend deps   |
| `make dev`              | Boot api + worker + beat + web via honcho      |
| `make migrate`          | Apply Django migrations                        |
| `make makemigrations`   | Generate new migrations                        |
| `make seed`             | Run seed fixtures (no-op until later phases)   |
| `make shell`            | Open Django shell                              |
| `make clean`            | Remove venv + node_modules                     |

---

## Phase status

This repo is currently at **Phase 0 — Project bootstrap**. See [`phases/INDEX.md`](phases/INDEX.md) for what's next.
