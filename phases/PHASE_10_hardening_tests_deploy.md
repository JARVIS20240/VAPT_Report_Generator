# Phase 10 — Hardening, tests, deploy (2–3 days)

> **Deployment note:** The source `VAPT_plan.pdf` proposes `docker-compose.prod.yml` for production. **VAPT Central deploys natively** — gunicorn behind nginx, Celery worker + beat as systemd units, host-installed PostgreSQL / Redis / LibreOffice / Ollama. This phase is rewritten accordingly; tests / hardening / backups are unchanged in spirit, only the deploy section differs.

## 1. Objective
Make the tool production-ready. The functional surface is complete after Phase 9; this phase adds the test suite, security hardening, backups, and the deploy runbook so the VAPT team can actually ship the tool internally and trust it. Closing checkpoint for the entire plan: "test suite green, end-to-end Playwright run produces a downloadable Word + PDF, deploy runbook tested on a clean machine."

## 2. Prerequisites
- Phases 0–9 — full feature set in place.

## 3. Scope — In

### Tests
- **Backend tests** — `pytest` + `pytest-django`:
  - Auth (login, refresh, role gates).
  - Permissions (project-membership writes, locked-final reports).
  - CVSS scoring (server-side `cvss` lib parity with the TS implementation; reuse fixture vectors).
  - Enrichment caching (NVD / EPSS hit/miss/stale paths; mock the external HTTP).
  - Render service (snapshot test on the rendered context dict for finding 1 of the sample report).
- **Frontend tests**:
  - **Vitest** — `cvssV31.spec.ts` (vector parsing + score across ~30 reference vectors from FIRST.org).
  - A few **React Testing Library** component tests (FindingForm, CvssCalculator basic interactions).
  - **Playwright smoke test** — automates the full create-report → generate flow (the 10-step verification in `VAPT_plan.pdf`).

### Security hardening
- **HTTPS termination at nginx** (Let's Encrypt or internal CA cert).
- **CSP headers** set in nginx and/or Django middleware.
- **File-type validation** on uploads (already present from Phase 3 — re-verify).
- **Audit log** on every mutation (already wired by Phase 1 signals — re-verify coverage).
- **Rate limit on auth** endpoints — nginx `limit_req` on `/api/auth/login` + DRF throttling as defence-in-depth.

### Backups
- Nightly `pg_dump` script (cron).
- Media (screenshots) backup script (cron) — rsync `MEDIA_ROOT` to backup destination.
- Document the restore procedure in the runbook.

### Native deploy (no Docker)
- **systemd units** under `/etc/systemd/system/` (or generated from `infra/systemd/` in repo):
  - `vapt-api.service` — `gunicorn vapt_central.wsgi:application --bind 127.0.0.1:8000 --workers <N>` running under a dedicated `vapt` user, in the project venv.
  - `vapt-worker.service` — `celery -A vapt_central worker -l info`.
  - `vapt-beat.service` — `celery -A vapt_central beat -l info`.
  - `vapt-ollama.service` — runs the Ollama daemon (Phase 9; required only if `AI_PROVIDER=ollama`).
- All units use `Restart=always`, depend on `postgresql.service` + `redis.service` via `After=`, and load env vars from `/etc/vapt/vapt.env` (root-owned, `0640`, group `vapt`).
- **PostgreSQL 17** and **Redis** run as their own host packages — managed by their own systemd units, not ours.
- **nginx config** (`/etc/nginx/sites-available/vapt`):
  - Listens 80 (redirects to 443) + 443 (TLS).
  - Serves `frontend/dist/` (output of `npm --prefix frontend run build`) as static files.
  - `location /api { proxy_pass http://127.0.0.1:8000; ... }` → gunicorn.
  - `location /media { ... }` serves uploaded screenshots (read-only, with auth check via `auth_request` if needed — or proxy through Django for stricter access).
  - CSP, HSTS, X-Frame-Options headers.
  - `limit_req_zone` for `/api/auth/*`.
- **Cron jobs** for `backup_pg.sh` and `backup_media.sh` (nightly).
- **Deploy runbook** in `README.md`:
  1. Install host packages (Python 3.12+, PostgreSQL 17, Redis, LibreOffice, Node 20+, nginx, Ollama if used).
  2. Create `vapt` system user, clone repo to `/opt/vapt`, create venv, `pip install -e backend/`.
  3. `npm --prefix frontend ci && npm --prefix frontend run build` → produces `frontend/dist/`.
  4. Create DB + role; copy `.env.example` → `/etc/vapt/vapt.env` and fill in.
  5. Run migrations + `seed_cwe` + create admin superuser.
  6. Upload default `.docx` template via Django admin (or `manage.py loaddata`).
  7. `systemctl enable --now postgresql redis vapt-api vapt-worker vapt-beat [vapt-ollama]`.
  8. `systemctl reload nginx` after dropping in the site config + cert.
  9. Smoke test: hit `https://<host>/api/health`, log in, create a report end-to-end.

## 4. Scope — Out (deferred)
- Cloud deployment recipes (AWS/GCP/Azure) — internal network on-prem is the target per *Working assumptions*.
- Configuration management (Ansible / Salt / Chef) — runbook is manual; templating it later is fine.
- Centralized log aggregation (ELK / Loki) — non-goal for v1; `journalctl -u vapt-*` + audit log are sufficient.
- Real-time monitoring / alerting — non-goal for v1.

## 5. Files to create / modify
```
backend/
└── tests/
    ├── test_auth.py
    ├── test_permissions.py
    ├── test_cvss.py             # parity with frontend cvssV31.spec.ts vectors
    ├── test_enrichment.py       # NVD/EPSS hit/miss/stale, mock httpx
    └── test_render.py           # snapshot of context dict for sample finding
frontend/
└── tests/
    ├── cvssV31.spec.ts          # already created in Phase 4 — extended here
    ├── components/
    │   ├── FindingForm.spec.tsx
    │   └── CvssCalculator.spec.tsx
    └── e2e/
        └── create_report.spec.ts  # Playwright 10-step flow
infra/
├── systemd/
│   ├── vapt-api.service
│   ├── vapt-worker.service
│   ├── vapt-beat.service
│   └── vapt-ollama.service       # only if AI_PROVIDER=ollama
└── nginx/
    └── vapt.conf                  # site config (TLS, static, /api proxy, rate limits)
scripts/
├── deploy.sh                      # idempotent: pull, install deps, build frontend, migrate, restart units
├── backup_pg.sh                   # nightly pg_dump
└── backup_media.sh                # nightly rsync of MEDIA_ROOT
README.md                          # full native-deploy runbook
```

## 6. Data model slice
None — no new models. Test fixtures may seed `AuditLog`, `CVECache`, etc. for repeatable tests.

## 7. API surface
None new. Existing endpoints get auth rate limits applied at the nginx layer; DRF throttling can also be enabled on `/api/auth/*`.

## 8. Frontend routes / components
None new. `npm run build` output (`frontend/dist/`) is served by nginx as static files; no dev server in production.

## 9. External integrations (this phase)
- LibreOffice (Phase 7) — already integrated; verified by the Playwright e2e flow on the production host.
- Optional NVD API key — confirm the `NVD_API_KEY` env var path works when loaded from `/etc/vapt/vapt.env`.
- Ollama (Phase 9) — its systemd unit is added here.

## 10. Acceptance — "Done when"
> Test suite green, end-to-end Playwright run produces a downloadable Word + PDF, deploy runbook tested on a clean machine.

Sub-criteria:
- `pytest backend/tests` — all green.
- `vitest run` — all green.
- `playwright test` — the 10-step flow produces a `.docx` and `.pdf` matching the sample's structure.
- HTTPS works via nginx; HTTP requests redirect to HTTPS.
- CSP header present and not breaking the React app.
- Auth rate limit triggers after N failed logins / minute (verify by hitting `/api/auth/login` repeatedly and observing 429).
- `backup_pg.sh` produces a restorable dump; `backup_media.sh` archives `MEDIA_ROOT`.
- Following the README on a clean Linux VM (or fresh macOS dev machine), `systemctl status vapt-*` shows all units active and the app is reachable end-to-end.

## 11. Risks & open questions
- **Audit log retention** — at production volumes the table grows quickly. Decide on a retention policy (e.g. 1 year, archive older to cold storage) and document in the runbook.
- **Backup destination** — `pg_dump` and media backups need somewhere off-host. v1 documents the script; the SRE team chooses the destination (NAS / S3-compatible / etc.).
- **Risk #5 revisited — image storage growth.** Backup script in scope here. If storage becomes an issue, the swap to MinIO via `django-storages` is a settings change, no code.
- **Playwright stability with LibreOffice** — PDF render takes a few seconds and is async via Celery. The e2e test must poll/await the export task properly to avoid flakes.
- **systemd unit user/permissions** — the `vapt` user needs read on `/opt/vapt`, write on `MEDIA_ROOT`, and read on `/etc/vapt/vapt.env`. Document the `chown`/`chmod` set explicitly in the runbook.
- **Single-host vs. multi-host** — v1 assumes everything (api, worker, db, redis, ollama, libreoffice) on one box. If the team later scales horizontally, Celery worker on a second box is a one-line change (point at the same Redis); nothing else needs containerizing.

## 12. Cross-references
- `VAPT_plan.pdf` § *Phase 10 — Hardening, tests, deploy (2–3 days)* (note: source assumes Docker Compose; this file replaces that with systemd + nginx).
- `VAPT_plan.pdf` § *Verification (end-to-end acceptance test)* — the 10-step flow Playwright automates.
- `VAPT_plan.pdf` § *Risks & open questions* — items #5 (storage) and #3 (PDF fidelity) close out here.
- See [INDEX.md](INDEX.md).
