# Phase 0 — Project bootstrap (1 day)

> **Deployment note:** The source `VAPT_plan.pdf` proposes Docker Compose for both dev and prod. **VAPT Central will not use Docker** — everything runs natively (Python venv, host-installed PostgreSQL / Redis / LibreOffice / Ollama, gunicorn behind nginx, systemd units in production). This phase is the most affected by that change.

## 1. Objective
Stand up the empty repository, the monorepo layout (`frontend/` + `backend/` + `templates/`), and a dev-process orchestration so every later phase has a working API + Vite dev server + Celery worker on a single dev machine. Nothing user-visible ships in this phase — its only job is to make Phases 1–10 buildable.

## 2. Prerequisites
- A Git host (GitHub / internal GitLab) for the initial repo.
- Host packages installed:
  - **Python 3.12+** (for `venv`).
  - **PostgreSQL 17** (running locally; create the `vapt_central` DB + role).
  - **Redis** (default port 6379, used as Celery broker).
  - **Node.js 20+** + npm (for Vite frontend).
  - **LibreOffice** (`brew install --cask libreoffice` on macOS / `apt install libreoffice` on Debian/Ubuntu) — verify `soffice --version` works. Used in Phase 7.
- Decision on Vite major version (see Risk #1) — pin at the end of this phase.

## 3. Scope — In
- Initialize git repo. (Source plan referenced `D:\CSU_Internship\VAPTCENTRAL`; on macOS/Linux equivalent is the developer's projects directory.)
- `VAPT_plan.md` lives in repo root as the project's source of truth.
- Scaffold the layout:
  - `frontend/` — Vite + React 18 + TypeScript.
  - `backend/` — Django 5 project named `vapt_central`, with the app split listed in §5.
  - `templates/default/` — placeholder for the CERT-IN `.docx` template (rebuilt in Phase 7).
- **Python venv** at `backend/.venv`, dependencies in `backend/pyproject.toml` (`pip install -e .`).
- **`.env` file** at repo root (gitignored) for: `DATABASE_URL`, `REDIS_URL`, `DJANGO_SECRET_KEY`, `DEBUG`, etc. Use `django-environ` or `pydantic-settings` to read it.
- **Dev orchestration** via a `Procfile` + `honcho` (or `just`/`make`): a single command starts every dev process.
  - `api` — `gunicorn vapt_central.wsgi --bind 127.0.0.1:8000 --reload` (or `python manage.py runserver` in dev).
  - `worker` — `celery -A vapt_central worker -l info`.
  - `beat` — `celery -A vapt_central beat -l info` (scheduled tasks; can come later but wire the binding now).
  - `web` — `npm --prefix frontend run dev` (Vite on port 5173).
  - PostgreSQL and Redis run as host services (started independently — `brew services start postgresql@17` / `systemctl --user start redis`, etc.).
- **Makefile** convenience targets:
  - `make install` — creates venv, installs Python deps, installs npm deps.
  - `make dev` — `honcho start` (boots api + worker + beat + web).
  - `make migrate` — `python manage.py migrate`.
  - `make seed` — runs seed fixtures (no-op now; grows per phase).
- A trivial `GET /api/health` endpoint that returns `{ "status": "ok" }`.

## 4. Scope — Out (deferred)
- Authentication / users → Phase 1.
- Domain models (Client, Project, Report) → Phase 2.
- Any UI beyond the Vite default page → Phase 1+.
- Production process supervision (systemd units, nginx HTTPS) → Phase 10.
- Ollama install + systemd unit → Phase 9.

## 5. Files to create / modify
```
VAPTCENTRAL/
├── VAPT_plan.md
├── README.md                     # install + dev quickstart (native, no Docker)
├── Procfile                      # honcho process definitions
├── Makefile                      # install / dev / migrate / seed
├── .env.example                  # template; .env is gitignored
├── backend/
│   ├── manage.py
│   ├── pyproject.toml            # gunicorn, celery, redis, django, DRF, etc.
│   ├── .venv/                    # gitignored
│   ├── vapt_central/
│   │   ├── settings/{base.py, dev.py, prod.py}
│   │   ├── urls.py
│   │   └── celery.py
│   └── apps/                     # empty stubs created here, fleshed out per phase
│       ├── accounts/             (Phase 1)
│       ├── clients/              (Phase 2)
│       ├── reports/              (Phase 2)
│       ├── findings/             (Phase 3)
│       ├── enrichment/           (Phase 5)
│       ├── cvss/                 (Phase 4)
│       ├── templates_admin/      (Phase 7)
│       ├── render/               (Phase 7)
│       ├── ai/                   (Phase 9)
│       ├── dashboard/            (Phase 8)
│       └── audit/                (Phase 1)
├── frontend/
│   ├── package.json
│   ├── vite.config.ts            # proxy /api → http://127.0.0.1:8000
│   └── src/
│       ├── main.tsx, App.tsx, router.tsx   # router stub only
│       └── styles/
└── templates/
    └── default/                  # placeholder; certin_olpst.docx added in Phase 7
```

(No `infra/` directory, no Dockerfiles, no `docker-compose.yml` — those are not used.)

## 6. Data model slice
None in this phase — the database is up but empty (no migrations beyond Django defaults).

## 7. API surface
Only one endpoint:
```
GET /api/health   →  200 { "status": "ok" }
```
All other endpoints listed in `VAPT_plan.pdf` § *Backend API surface (DRF)* are stubs deferred to later phases.

## 8. Frontend routes / components
Vite default page or a minimal `App.tsx` reading `GET /api/health` and showing "API OK". Router (`react-router-dom` v6) is wired but only has `/` for now. Tailwind + shadcn/ui scaffolding goes in here so Phase 1 can use it immediately. Vite dev server proxies `/api/*` to `http://127.0.0.1:8000` so the frontend can call the API without CORS configuration in dev.

## 9. External integrations (this phase)
None — no NVD, EPSS, CWE, LibreOffice, or AI calls yet. (LibreOffice is *installed* in this phase but not invoked until Phase 7.)

## 10. Acceptance — "Done when"
A new dev clones the repo, runs `make install` then `make dev`, and:
- API responds: `curl http://127.0.0.1:8000/api/health` → 200 `{"status":"ok"}`.
- Frontend loads at `http://localhost:5173`.
- Celery worker connects to Redis (no broker errors in logs).
- Postgres connection works (`make migrate` runs cleanly against the `vapt_central` DB).
- README documents the host-package install steps + the 3 dev commands.

## 11. Risks & open questions
- **Risk #1 — Vite version pinning.** User asked for "Vite 8 latest". At install time we pick the current latest (likely 6 / 7 / 8 depending on release date). Confirm during this phase and pin in `package.json`. Re-verify other React-ecosystem libs (`react-router-dom`, `@tanstack/react-query` v5, shadcn/ui) are compatible with the chosen Vite major.
- **Process orchestration choice** — `honcho` (Python) vs. `just` vs. `tmuxinator` vs. multiple terminals. Pick one and document it; consistency across the team matters more than the choice itself.
- **Verify LibreOffice install now**, even though it's unused until Phase 7 — `soffice --headless --convert-to pdf <some.docx> --outdir /tmp` saves a debug cycle later. Same for `redis-cli ping` and `psql` connectivity.

## 12. Cross-references
- `VAPT_plan.pdf` § *Phase 0 — Project bootstrap (1 day)* (note: source assumes Docker; this file replaces that with native deployment).
- `VAPT_plan.pdf` § *Critical files to create* (full tree; this phase scaffolds it minus the `infra/` Docker bits).
- `VAPT_plan.pdf` § *Tech stack (frozen)* — minus the "Container: Docker Compose" row.
- See [INDEX.md](INDEX.md) for the cross-cutting risk list.
