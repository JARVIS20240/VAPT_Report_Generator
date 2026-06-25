# VAPT Report Generator — Complete Implementation Plan

> **Project:** Internal AI‑assisted VAPT (CERT‑In OLPST) report generator for **Cybersecurity Umbrella Corp.**
> **Owner:** Nilesh Tank, VAPT Team Lead
> **Plan Date:** 2026‑04‑30

---

## 1. Context & Goal

### Problem

CSU produces lengthy CERT‑In OLPST style VAPT reports. Each finding requires a hand‑written professional description, a CVSS vector + score, severity classification, business impact, and remediation. Multiplied across dozens of findings per engagement, this is **days of repetitive write‑up** that pulls senior pentesters away from actual testing.

### Goal

A web tool where a consultant uploads:

- a **proof‑of‑concept screenshot** (Burp request, Nessus output, terminal session, etc.)
- a **rough raw description** (a few lines of notes)

…and receives a polished, editable draft of:

1. Vulnerability **title**
2. Professional **description**
3. **CVSS v3.1 vector + numeric score**
4. **Severity** label (Critical / High / Medium / Low / Informational)
5. **CVE / CWE / OWASP Top 10:2025 / MITRE ATT&CK** mapping
6. **Business impact**
7. **Remediation recommendation**
8. **References**

The consultant edits/approves each finding in a rich‑text UI, then exports the **complete report as a branded `.docx`** matching CSU's existing CERT‑In OLPST format.

### Confirmed Stack (decided 2026‑04‑30)

| Layer           | Choice                                                                                     |
| --------------- | ------------------------------------------------------------------------------------------ |
| Frontend        | **React + Vite** (TypeScript, TipTap rich‑text editor, TanStack Query, shadcn/ui)   |
| Backend         | **Python Django 5.1 + DRF**                                                          |
| Database        | **PostgreSQL 16** (native install on server)                                         |
| AI              | **Gemini 2.0** (`google-generativeai` SDK with structured `responseSchema`)      |
| Word Generation | **`docxtpl`** (Jinja2 templating + `InlineImage`)                                |
| CVSS            | **`cvss`** (RedHat) — recompute score from vector, never trust LLM math           |
| Auth            | **JWT** via `djangorestframework-simplejwt`                                        |
| Deployment      | **Native** — Python venv + gunicorn (systemd) + nginx + Postgres on internal server |

### Reference

The sample `ElentraNode CERT-IN OLPST Report 2026.pdf` lives in this folder. The `.docx` output of the tool **must structurally match it** (cover, confidentiality notice, submission details, ToC, executive summary, manpower table, standards table, master vulnerability list, tools table, detailed findings with the CSU per‑finding key/value table layout).

---

## 2. CERT‑In OLPST Report Structure

```
[Cover Page]              Year • Asset/Client Name • CERT-IN OLPST Report • Date • Prepared By
[Confidentiality Notice]  CSU acceptable-use clause
[Submission Details]      Org code, test duration, test bed, contact person
[Table of Contents]
[Executive Summary]
   1. Overview
      ➢ Summary of Findings
      ➢ Key Observations & Critical Risks
      ➢ Testing Methodology  (6 phases: Pre‑engagement → Recon → Vuln ID → Exploitation → Risk → Reporting)
[Technical Manpower table]    Name • Designation • Mobile
[Standards & Frameworks]      OWASP Testing Guide v4 • NIST SP 800‑115 • CIS • OWASP Top 10:2025 • PTES + CVSS v3.1 + CVE/CWE + MITRE ATT&CK
[Master Vulnerability List]   Grouped by severity:  S.No • Location/Path • Vulnerability Name • CVE/CWE
[Tools Used table]            Recon / Web App / VA / Exploitation / Post‑Ex / PrivEsc / Scripting / Reporting
[Detailed Findings]           Grouped Critical → High → Medium → Low

  Per-finding table layout (must match sample exactly):
    S. No.
    Name of Vulnerability
    Vulnerable Location
    Vulnerable Path / Port / URL
    Vulnerable Parameter
    CVE / CWE
    CVSS / EPSS Score
    Description                  (bulleted)
    Recommendations              (bulleted)
    References
    Additional observations
    Proof of Concept             (screenshots with captions)
```

---

## 3. Architecture

### 3.1 Monorepo Layout

```
vapt-report-generator/
├── .env.example
├── README.md
├── plan.md                        # this file
│
├── backend/
│   ├── pyproject.toml             # uv / poetry
│   ├── requirements.txt
│   ├── manage.py
│   ├── config/                    # Django project
│   │   ├── settings/{base,dev,prod}.py
│   │   ├── urls.py
│   │   └── wsgi.py / asgi.py
│   ├── apps/
│   │   ├── accounts/              # Custom User, JWT auth, roles
│   │   ├── engagements/           # Engagement (per client)
│   │   ├── reports/               # Report, Finding, Screenshot, ReportManpower, ReportTool, ReportStandard
│   │   ├── ai/                    # Gemini client, prompts, structured-output post-processing
│   │   ├── exporting/             # docxtpl renderer, HTML→docx RichText converter, charts
│   │   ├── catalogs/              # CWE list, OWASP Top 10:2025, MITRE ATT&CK
│   │   └── common/                # base models, perms, audit middleware
│   ├── templates/docx/
│   │   └── csu_report_template.docx     # branded template
│   ├── media/                     # uploaded screenshots
│   └── tests/
│
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── api/                   # axios client + react-query hooks
│       ├── auth/                  # JWT context, route guards
│       ├── routes/
│       ├── features/
│       │   ├── engagements/
│       │   ├── reports/
│       │   ├── findings/          # FindingEditor, AIGenerateButton, DiffView
│       │   └── editor/            # TipTap wrapper
│       ├── components/            # shadcn/ui
│       └── lib/
│
└── ops/
    ├── nginx/vapt.conf            # nginx server block
    ├── systemd/                   # gunicorn.service, gunicorn.socket
    │   ├── vapt-gunicorn.service
    │   └── vapt-gunicorn.socket
    └── backup/pg_backup.sh        # cron-driven pg_dump
```

### 3.2 Database ERD

```
User (extends AbstractUser)
  id, username, email, role[admin|consultant|reviewer|viewer]
  full_name, designation, mobile

Engagement
  id, client_name, client_org_code, scope_summary, test_bed_details
  contact_person(FK User), start_date, end_date, status, created_at

Report
  id, engagement(FK), title, version
  report_type[OLPST|VAPT|WebApp|Network|Mobile|API]
  executive_overview, key_observations, summary_of_findings   (text)
  status[draft|in_review|approved|exported]
  exported_docx(File, nullable), exported_at
  created_by(FK User), created_at, updated_at

ReportManpower      id, report(FK), user(FK), order_index
ReportTool          id, report(FK), category, tools, purpose, order_index
ReportStandard      id, report(FK), framework, severity_system, references, order_index

Finding
  id, report(FK), order_index
  severity[Critical|High|Medium|Low|Informational]
  title
  vulnerable_location, vulnerable_path_url, vulnerable_parameter
  cve_id, cwe_id, owasp_category
  mitre_attack(JSON list of technique IDs)
  cvss_vector, cvss_score(decimal 3,1), epss_score(decimal 5,4, nullable)
  raw_description(text)                  # consultant input → AI
  description_html(text)                 # AI output, then edited (TipTap)
  recommendation_html(text)
  business_impact_html(text)
  references_text(text)
  additional_observations(text)
  ai_generated_payload(JSON)             # raw model output kept for audit
  ai_generated_at, last_edited_by(FK User)
  status[draft|approved], created_at, updated_at

Screenshot
  id, finding(FK), image(File), caption
  sha256, order_index, uploaded_at

# Phase 5
FindingTemplate    Reusable library across reports
AuditLog           Who edited what, JSON diff
```

### 3.3 Key API Endpoints

```
POST   /api/auth/login/                               JWT pair
POST   /api/auth/refresh/
POST   /api/auth/logout/

GET/POST   /api/engagements/
GET/POST   /api/engagements/{id}/reports/
GET/PATCH  /api/reports/{id}/
GET/POST   /api/reports/{id}/findings/
PATCH/DELETE  /api/findings/{id}/
POST   /api/findings/{id}/screenshots/                multipart
DELETE /api/screenshots/{id}/
POST   /api/findings/reorder/

POST   /api/findings/{id}/generate/                   call Gemini, return suggested fields
POST   /api/findings/{id}/regenerate/
POST   /api/reports/{id}/export/                      build .docx
GET    /api/reports/{id}/export/{export_id}/download/
```

### 3.4 Gemini 2.0 Integration

**System prompt (sketch):**

> You are a senior penetration tester producing CERT‑In OLPST style finding write‑ups for Cybersecurity Umbrella, an Indian VAPT firm. Given a proof‑of‑concept screenshot and rough field notes, return a polished, vendor‑neutral finding. Be precise; if the evidence does not support a claim, omit it. Use OWASP Top 10:2025 categories and MITRE ATT&CK techniques where applicable. Output must conform exactly to the JSON schema provided.

**Few‑shot exemplars (3, drawn from sample report):**

1. Jenkins Script Console RCE (Critical, CVSS 9.8)
2. LDAP anonymous bind credential exposure (High, CVSS 7.5, CWE‑287)
3. Weak SSH MAC algorithms (Medium, CVSS 5.3)

**Structured output schema (`response_schema`):**

```python
{
  "type": "OBJECT",
  "properties": {
    "title":                {"type": "STRING"},
    "vulnerable_location":  {"type": "STRING"},
    "vulnerable_path_url":  {"type": "STRING"},
    "vulnerable_parameter": {"type": "STRING"},
    "description":          {"type": "STRING"},   # markdown
    "severity":             {"type": "STRING",
                             "enum": ["Critical","High","Medium","Low","Informational"]},
    "cvss_vector":          {"type": "STRING"},   # CVSS:3.1/AV:.../A:...
    "cvss_score":           {"type": "NUMBER"},
    "cve_id":               {"type": "STRING"},
    "cwe_id":               {"type": "STRING"},
    "owasp_category":       {"type": "STRING"},
    "mitre_attack":         {"type": "ARRAY", "items": {"type": "STRING"}},
    "business_impact":      {"type": "STRING"},
    "recommendation":       {"type": "STRING"},
    "references":           {"type": "ARRAY", "items": {"type": "STRING"}},
    "additional_observations": {"type": "STRING"}
  },
  "required": ["title","description","severity","cvss_vector","cvss_score","recommendation"]
}
```

**Server‑side post‑processing:**

1. Parse `cvss_vector` with `cvss.CVSS3(vector)`; recompute `base_score`.
2. If model's `cvss_score` differs by > 0.1 from computed, **override with computed**, log in `ai_generated_payload`.
3. Map computed score → severity using v3.1 ranges (`0.0` None, `0.1‑3.9` Low, `4.0‑6.9` Medium, `7.0‑8.9` High, `9.0‑10.0` Critical); override `severity` if mismatched.
4. Run all generated HTML through `bleach` allowlist sanitizer.
5. Cache result by `sha256(image_bytes + raw_description)` to avoid duplicate API spend on retries.

**CVSS v3.1 severity table:**

| Score range | Severity |
| ----------- | -------- |
| 0.0         | None     |
| 0.1 – 3.9  | Low      |
| 4.0 – 6.9  | Medium   |
| 7.0 – 8.9  | High     |
| 9.0 – 10.0 | Critical |

### 3.5 Word Template Approach

The branded `csu_report_template.docx` is opened in **Microsoft Word** and Jinja2 placeholders are typed directly into document text and table cells — preserving CSU's fonts, colours, page margins, headers/footers, and the per‑finding key/value table layout.

```jinja
Client: {{ engagement.client_name }}     Code: {{ engagement.client_org_code }}
Test Duration: {{ engagement.start_date|date:"d.m.Y" }} – {{ engagement.end_date|date:"d.m.Y" }}

{%p for f in findings %}
S. No. {{ loop.index }}
Name of Vulnerability: {{ f.title }}
Vulnerable Location: {{ f.vulnerable_location }}
Vulnerable Path / Port / URL: {{ f.vulnerable_path_url }}
Vulnerable Parameter: {{ f.vulnerable_parameter }}
CVE/CWE: {{ f.cve_cwe_combined }}
CVSS / EPSS Score: {{ f.cvss_score }}
Description: {{ f.description_rt }}        # RichText (bold/italic preserved)
Recommendations: {{ f.recommendation_rt }}
References: {{ f.references_text }}
Additional observations: {{ f.additional_observations }}
Proof of concept:
{% for s in f.screenshots %}
{{ s.image }}                              # InlineImage(tpl, path, width=Mm(140))
Figure: {{ s.caption }}
{% endfor %}
{%p endfor %}
```

A small **HTML → docx RichText** converter walks TipTap output and emits Word runs (bold, italic, lists, code). Embedded images and tables are deliberately disabled in the editor — screenshots stay as separate `Screenshot` records to keep the converter simple and reliable.

---

## 4. Phased Implementation

### Phase 0 — Bootstrap (2–3 days)

**Deliverables**

- Local dev setup: Postgres 16 installed natively (Homebrew on macOS / apt on Linux), `createdb vapt_dev`
- Backend: Python 3.12 venv (`python -m venv .venv`), Django 5.1 + DRF + simplejwt + psycopg3 + django‑environ; `manage.py runserver` on `:8000`
- Frontend: Vite + React 18 + TS + TanStack Query + react‑hook‑form + zod; `npm run dev` on `:5173` proxying `/api` to `:8000`
- Pre‑commit (ruff, black, mypy, eslint, prettier) + GitHub Actions CI
- `.env.example`: `DATABASE_URL` (e.g. `postgres://vapt:vapt@localhost:5432/vapt_dev`), `DJANGO_SECRET_KEY`, `GEMINI_API_KEY`, `JWT_SIGNING_KEY`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS=http://localhost:5173`
- Healthcheck endpoint `/api/healthz` returning 200
- `README.md` with one‑page setup: clone → install Postgres → venv → migrate → runserver

**Risks**

- CORS misconfiguration is the #1 onboarding bug — wire it up day 1
- Pin Postgres major version in README so dev/prod don't drift

---

### Phase 1 — Auth & Data Model (3–4 days)

**Deliverables**

- Custom `User` set as `AUTH_USER_MODEL` **before first migration** (migrating later is painful)
- All core models migrated: Engagement, Report, Finding, Screenshot, ReportManpower, ReportTool, ReportStandard
- JWT login/refresh/logout with rotation + blacklist
- Roles: admin / consultant / reviewer / viewer
- `IsOwnerOrAdmin` permission; consultant can see only their own engagements
- Django admin enabled for ops

**Risks**

- Refresh token storage: prefer httpOnly cookie over localStorage; document the trade‑off

---

### Phase 2 — Finding CRUD + Rich‑Text Editor (5–6 days)

**Deliverables**

- React routes: Login → Engagements → Engagement detail → Report detail → Finding editor
- DRF ViewSets + nested screenshot upload (multipart, max 5 MB, server‑side resize ≤ 1600 px wide via Pillow)
- TipTap (`@tiptap/react`, StarterKit, Link, Lists, Code, **no embedded Image/Table**) for `description_html`, `business_impact_html`, `recommendation_html`
- Drag‑drop screenshot upload with caption + reorder (`react-dropzone`)
- All fields manually editable end‑to‑end (no AI yet — proves the data model & UX)
- Autosave with 2 s debounce + optimistic updates via TanStack Query

**Risks**

- Sanitize TipTap HTML on render before persisting to docx; use `bleach`
- Enforce image size & resolution limits early

---

### Phase 3 — Gemini 2.0 Integration (4–5 days)

**Deliverables**

- `apps/ai/gemini_client.py` wrapping `google-generativeai` with `response_schema` + `tenacity` retry on 429/5xx
- `apps/ai/prompts.py` — system prompt + 3 in‑house few‑shot exemplars derived from the sample report so output matches CSU style
- Endpoint `POST /api/findings/{id}/generate/` accepting screenshots + raw_description
- CVSS post‑processing (vector parse → recompute → severity override, see §3.4)
- `bleach` sanitizer over generated HTML
- SHA‑256 result cache to avoid redundant API spend
- Frontend "**Generate with AI**" button + per‑field accept/reject diff view (so consultant sees what AI suggested vs current)

**Risks**

- Hallucinated CVSS vectors / scores → always recompute; never trust the model's number
- Prompt injection from text inside screenshots (OCR'd by model) → treat AI output as untrusted, sanitize
- **Indian data residency** — Gemini sends data to Google. Confirm with CSU compliance lead whether public Gemini API is acceptable or whether **Vertex AI with India region** is required. Document in DPA. Per‑engagement opt‑in toggle.

---

### Phase 4 — Word Export (5–7 days)

**Deliverables**

- Build `csu_report_template.docx` from the sample PDF (CSU cover, confidentiality notice, exec‑summary boilerplate, manpower/standards/tools tables, the per‑finding key/value table)
- `apps/exporting/renderer.py`: `docxtpl` render with `InlineImage` for screenshots, `RichText` for HTML formatting
- HTML → docx converter for TipTap output (bold, italic, lists, code) — small + well‑tested
- Auto‑generated executive summary: severity counts, top critical findings, methodology boilerplate (editable)
- Endpoint `POST /api/reports/{id}/export/` persists to `Report.exported_docx`
- **Golden‑file test:** render against a fixture report and assert structural diff against expected docx

**Risks**

- Word silently corrupts Jinja placeholders when copy‑pasted from rich sources → edit only in plain Word; commit template to git; render‑on‑PR smoke test
- Long screenshots overflow page → constrain via `Mm(140)` width
- Headers / footers with placeholders need a second `tpl.render()` pass

---

### Phase 5 — Polish (5–7 days)

- Severity distribution **donut chart** via matplotlib → PNG → `InlineImage`
- Risk‑over‑time chart across engagement history
- `FindingTemplate` model + library UI ("Insert from library")
- Local CWE catalog JSON + OWASP Top 10:2025 + MITRE ATT&CK auto‑suggest
- Bulk re‑generate findings with AI
- Audit log middleware (CRUD diffs)
- (Stretch) PDF export via headless LibreOffice (`soffice --headless --convert-to pdf`)

---

### Phase 6 — Deployment (Native, 3–4 days)

**Target server:** Ubuntu LTS or Debian on CSU's internal network. Single host. No containers.

**Stack on the server**

- **Postgres 16** — installed via apt, dedicated DB user, listening only on `127.0.0.1`
- **Python 3.12 venv** at `/opt/vapt/backend/.venv` — `pip install -r requirements.txt`; static collected via `python manage.py collectstatic`
- **gunicorn** (Django, 3 workers × 2 threads) bound to a unix socket at `/run/vapt/gunicorn.sock`, managed by **systemd** (`vapt-gunicorn.service` + `vapt-gunicorn.socket`)
- **nginx** — TLS termination, serves React production build (`npm run build` → `frontend/dist/` → `/var/www/vapt/`), reverse‑proxies `/api/` and `/media/` to the gunicorn socket
- **HTTPS** via internal CA or Let's Encrypt (Certbot) on the internal hostname
- **Cron** on the host runs `ops/backup/pg_backup.sh` daily — `pg_dump` to `/var/backups/vapt/`, optional offsite copy via `rclone` to CSU's storage

**Files to author**

- `ops/nginx/vapt.conf` — server block with `client_max_body_size 25m`, gzip, security headers
- `ops/systemd/vapt-gunicorn.service` and `.socket`
- `ops/backup/pg_backup.sh`
- `DEPLOY.md` runbook — step‑by‑step server setup, secret rotation, log locations, restart commands

**Deployment workflow**

```
ssh server
cd /opt/vapt
git pull
source backend/.venv/bin/activate
pip install -r backend/requirements.txt
python backend/manage.py migrate
python backend/manage.py collectstatic --noinput
cd frontend && npm ci && npm run build
sudo systemctl restart vapt-gunicorn
sudo systemctl reload nginx
```

A small `deploy.sh` wraps the above. CI/CD (GitHub Actions → SSH deploy) can be added later if desired, but a manual `git pull` + restart is fine for an internal team tool.

**Hardening**

- Secrets in `/etc/vapt/.env` mode `0640`, owned `vapt:vapt`; never committed; never logged
- UFW: allow only 22, 80, 443; restrict 22 to office IPs if practical; SSH key‑only
- fail2ban on sshd
- Run gunicorn under a dedicated unprivileged `vapt` system user
- Postgres bound to localhost; DB password in `.env` only
- Document Gemini API key rotation procedure in `DEPLOY.md`
- UFW + fail2ban + SSH key‑only
- Documented Gemini API key rotation procedure

**Total effort:** ~27–36 developer‑days end‑to‑end.

---

## 5. Critical Files to Create

| File                                                                                                                | Purpose                                                     |
| ------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| `backend/apps/reports/models.py`                                                                                  | Engagement / Report / Finding / Screenshot / Report* models |
| `backend/apps/ai/gemini_client.py`                                                                                | Gemini wrapper with structured output                       |
| `backend/apps/ai/prompts.py`                                                                                      | System prompt + 3 few‑shot exemplars                       |
| `backend/apps/exporting/renderer.py`                                                                              | docxtpl renderer + HTML→RichText converter                 |
| `backend/templates/docx/csu_report_template.docx`                                                                 | Branded Word template                                       |
| `backend/apps/catalogs/{cwe.json,owasp_top10_2025.json,mitre_attack.json}`                                        | Reference catalogs                                          |
| `frontend/src/features/findings/FindingEditor.tsx`                                                                | Per‑finding edit page                                      |
| `frontend/src/features/findings/AIGenerateButton.tsx`                                                             | "Generate with AI" + diff view                              |
| `frontend/src/features/editor/TipTap.tsx`                                                                         | TipTap configuration                                        |
| `ops/nginx/vapt.conf`, `ops/systemd/vapt-gunicorn.{service,socket}`, `ops/backup/pg_backup.sh`, `DEPLOY.md` | Native deployment                                           |

---

## 6. Top 5 Risks & Mitigations

| # | Risk                                                                | Mitigation                                                                                                                                            |
| - | ------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 | Gemini returns confidently wrong CVSS vector or severity            | Always recompute base score from vector with `cvss` lib; show LLM vs computed diff in UI; require human approval before export                      |
| 2 | Word template fragility (Word silently corrupts Jinja placeholders) | Edit only in plain Word; commit template to git; render‑on‑PR smoke test against fixture report                                                     |
| 3 | Sensitive client data leaving India via Gemini                      | Per‑engagement opt‑in toggle; redact client identifiers before sending; log every AI call. Evaluate Vertex AI India region if compliance demands it |
| 4 | TipTap HTML → docx conversion edge cases                           | Constrain editor (no embedded images/tables); golden‑file tests on the converter                                                                     |
| 5 | Screenshot storage growth                                           | Resize on upload, SHA‑256 dedupe; plan move to MinIO / S3 by Phase 6                                                                                 |

---

## 7. MVP Cut‑Line (Demoable in ~7–10 days)

If timeline pressure hits, ship this slice end‑to‑end first:

1. **Phase 0** minus CI niceties — Django (`manage.py runserver`) + Vite dev server + native Postgres on a laptop
2. **Phase 1** with `User`, `Report`, `Finding`, `Screenshot` only — defer Engagement / Manpower / Tools
3. **Phase 2** with plain `<textarea>` (no TipTap) + screenshot upload
4. **Phase 3 lite** — single endpoint that calls Gemini and returns JSON
5. **Phase 4 lite** — one hardcoded Word template, no charts, no exec‑summary auto‑gen, just loop findings
6. Login = Django session auth (skip JWT for demo)

That demos: **login → create report → add finding → upload screenshot → click "AI Generate" → edit → click "Export" → get a Word doc**. JWT, roles, audit log, charts, library, CERT‑In appendix all defer.

---

## 8. Verification — End‑to‑End Test Plan

1. **Phase 0–1:** activate venv → `python manage.py migrate` → `manage.py runserver` & `npm run dev`; hit `http://localhost:8000/api/healthz` → 200; load `/admin` → log in.
2. **Phase 2:** create an Engagement → Report → Finding manually; upload 2 screenshots; refresh page; data persisted.
3. **Phase 3:** click "AI Generate" on a finding with raw notes "Jenkins script console accessible without auth at /script" + a Burp screenshot → returns severity Critical, CVSS ~9.8, recommendation mentions disabling/restricting Script Console. Verify computed CVSS matches vector.
4. **Phase 4:** export the report → opens in Word without errors → cover page, ToC, exec summary, manpower/tools/standards tables, per‑finding tables, screenshots all present and styled per CSU branding. **Diff against the sample `ElentraNode` report structurally.**
5. **Phase 5:** insert a finding from the library; re‑export; severity donut chart appears in exec summary.
6. **Phase 6:** deploy to staging; HTTPS works; `pg_dump` cron writes a backup; large 10 MB screenshot upload succeeds.

---

## 9. Open Questions to Confirm Before Phase 4

1. **Branded template** — do you have an existing `.docx` template (CSU header / footer / fonts) we should base the docxtpl template on, or should we rebuild it from the sample PDF's visual styling?
2. **Master Vulnerability List** — should the table on page 7 of reports be **auto‑generated** from findings, or stay manually edited?
3. **Gemini API region / data residency** — public Generative Language API or **Vertex AI with India region** for CERT‑In compliance? (Will affect billing, latency, SDK config.)
4. **Multi‑tenant?** Will CSU ever resell this tool to clients, or will it always remain internal? If multi‑tenant in the future, build org‑scoped permissions from Phase 1 instead of bolting on later.

---

## 10. Recommended Library Versions

| Backend                        | Version        |
| ------------------------------ | -------------- |
| Python                         | 3.12           |
| Django                         | 5.1.x          |
| djangorestframework            | 3.15.x         |
| djangorestframework‑simplejwt | 5.3.x          |
| psycopg                        | 3.2.x (binary) |
| google‑generativeai           | 0.8+           |
| docxtpl                        | 0.16+          |
| python‑docx                   | 1.1+           |
| cvss                           | 3.x            |
| Pillow                         | 10.x           |
| bleach                         | 6.x            |
| tenacity                       | 8.x            |
| matplotlib                     | 3.8+           |

| Frontend                | Version                                            |
| ----------------------- | -------------------------------------------------- |
| React                   | 18.3                                               |
| Vite                    | 6.x (latest stable, "vite8" interpreted as latest) |
| TypeScript              | 5.5+                                               |
| TipTap                  | 2.6+                                               |
| TanStack Query          | 5.x                                                |
| react‑hook‑form + zod | latest                                             |
| shadcn/ui               | latest                                             |
| react‑dropzone         | latest                                             |
