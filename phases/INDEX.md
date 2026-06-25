# VAPT Central — Phase Plan Index

**Project:** VAPT Central — internal CERT-IN-style vulnerability report generator
(Django 5 + DRF, React 18 + Vite + TS, PostgreSQL 17, Celery + Redis, docxtpl + LibreOffice, optional Ollama / Claude / Gemini AI).

**Deployment:** native — Python venv, host-installed PostgreSQL / Redis / LibreOffice / Ollama, gunicorn behind nginx, systemd units. **No Docker.** Source plan (`VAPT_plan.pdf`) lists Docker Compose in the frozen tech stack; that's been replaced — see each phase for the native equivalent.

**Source of truth:** [`../VAPT_plan.pdf`](../VAPT_plan.pdf) — these per-phase reports expand its terse phase-plan section into self-contained Markdown briefs.

**Total estimated duration:** ~28–34 working days (sum of phase ranges).

---

## Phase table

| #  | Phase | Duration | Depends on | File |
|----|-------|----------|------------|------|
| 0  | Project bootstrap | 1 day | — | [PHASE_00_project_bootstrap.md](PHASE_00_project_bootstrap.md) |
| 1  | Auth + RBAC + user admin | 2–3 days | 0 | [PHASE_01_auth_rbac.md](PHASE_01_auth_rbac.md) |
| 2  | Domain core: Client / Project / Report | 3 days | 1 | [PHASE_02_domain_core.md](PHASE_02_domain_core.md) |
| 3  | Findings + screenshots | 3 days | 2 | [PHASE_03_findings_screenshots.md](PHASE_03_findings_screenshots.md) |
| 4  | CVSS v3.1 calculator | 3 days | 3 | [PHASE_04_cvss_calculator.md](PHASE_04_cvss_calculator.md) |
| 5  | Enrichment: NVD + EPSS + CWE | 2–3 days | 3, 4 | [PHASE_05_enrichment_nvd_epss_cwe.md](PHASE_05_enrichment_nvd_epss_cwe.md) |
| 6  | Report shared context + summary tables | 2 days | 2 | [PHASE_06_shared_context_summary_tables.md](PHASE_06_shared_context_summary_tables.md) |
| 7  | Templates + Word/PDF rendering + preview | 4 days | 3, 4, 5, 6 | [PHASE_07_templates_rendering_preview.md](PHASE_07_templates_rendering_preview.md) |
| 8  | Dashboards + analytics | 2 days | 2, 3 | [PHASE_08_dashboards_analytics.md](PHASE_08_dashboards_analytics.md) |
| 9  | AI Assist Layer (v1 Tier 1) | 4–5 days | 3, 6 | [PHASE_09_ai_assist_layer.md](PHASE_09_ai_assist_layer.md) |
| 10 | Hardening, tests, deploy | 2–3 days | all | [PHASE_10_hardening_tests_deploy.md](PHASE_10_hardening_tests_deploy.md) |

---

## Cross-cutting references

- **VAPT_plan.pdf** — master plan (project root). All phase files quote it verbatim.
- **plan.md** / **plan.pdf** — earlier draft of the same plan (project root). Newer is `VAPT_plan.pdf`.
- **AI_FEATURES.md** — referenced by Phase 9 for the full AI roadmap and redaction layer design (file does not yet exist; create alongside Phase 9).
- **ElentraNode CERT-IN OLPST Report 2026.pdf** — gold-standard sample report. Phase 7 must visually match it; Phase 4 vector check uses its `CVE-2024-23897 → 9.8` finding.
- **CVSS v3.1 spec:** https://www.first.org/cvss/v3.1/specification-document
- **NVD CVSS v3 calculator:** https://nvd.nist.gov/vuln-metrics/cvss/v3-calculator
- **NVD API 2.0:** https://services.nvd.nist.gov/rest/json/cves/2.0
- **FIRST EPSS API:** https://api.first.org/data/v1/epss
- **CWE catalog download:** https://cwe.mitre.org/data/downloads.html
- **cvss Python package:** https://pypi.org/project/cvss/
- **docxtpl:** https://docxtpl.readthedocs.io
- **LibreOffice headless:** `soffice --headless --convert-to pdf <file>.docx`

---

## Risks & open questions (apply across multiple phases)

Verbatim from `VAPT_plan.pdf` § *Risks & open questions*:

1. **Vite version** — user said "Vite 8 latest"; at install time we'll pick the actual current latest (likely 6/7/8 depending on release date). Will confirm during Phase 0 and pin in `package.json`.
2. **NVD rate limits on shared corporate IP** — recommend obtaining an NVD API key and setting it via env var. Caching mitigates most of this. *(Phase 5)*
3. **PDF fidelity** — LibreOffice produces excellent Word→PDF for our layout, but very complex Word features (some footer styles, embedded fonts) sometimes shift. Lock the template to LibreOffice-friendly constructs and visually verify in Phase 7.
4. **Concurrent edits** — v1 uses "last-saved wins" with a soft "X is editing" warning. If real conflicts emerge, upgrade to CRDT/Yjs in a later phase.
5. **Image storage growth** — screenshots add up fast. Phase 9 *(sic — Phase 10 in this doc set)* includes a media backup script; if storage becomes an issue, swap to MinIO via `django-storages` (no code change, just settings).
6. **CERT-IN template fidelity** — we need to rebuild the sample as a proper `.docx` template (the original is a PDF). This work happens in Phase 7 and is the highest-risk task in the plan; we may want a dedicated 1-day buffer.
7. **AI data privacy** — VAPT findings contain client IPs, hostnames, credentials. Default provider is self-hosted Ollama so nothing leaves the network; Claude / Gemini paths add a redaction layer (regex scrub of IPs, emails, hostnames) before any external call, plus a per-engagement opt-in toggle. Detailed mitigation in `AI_FEATURES.md`. *(Phase 9)*
8. **AI output quality on small local models** — a 7–8B Ollama model produces "good enough" recommendations but loses to frontier models on nuance. The provider-agnostic design lets the team upgrade to a 70B local model (if GPU is available) or to Claude / Gemini without rewriting features. *(Phase 9)*

---

## End-to-end acceptance test (lives across Phase 7 & Phase 10)

From `VAPT_plan.pdf` § *Verification* — reproduce against the existing sample as the gold standard:

1. Log in as an analyst seeded by an admin.
2. Create Client "Cybersecurity Umbrella" → Project "ElentraNode CERT-IN OLPST" → Report (type = CERT-IN OLPST, dates 2026-04-20 → 2026-04-22, contact = Nilesh Tank).
3. Fill shared context with the test bed text from the sample (LDAP / Jenkins / SSH summary).
4. Add finding 1 — paste `CVE-2024-23897`. Confirm description + CVSS vector pre-fill, EPSS score appears, CVSS base = 9.8. Upload `master.key` screenshot. Save.
5. Add 2 more findings (one without a CVE — e.g. "Jenkins Script Console RCE"; one CWE-only — e.g. CWE-269).
6. Open Preview — verify cover page, manpower table, standards table, summary index, per-finding pages match sample layout.
7. Export Word — open in MS Word; verify TOC updates, screenshots inline, captions render.
8. Export PDF — verify the PDF is consistent with the Word output.
9. Switch to admin user, upload an alternate `.docx` template, set as default, regenerate the same report — verify new branding flows through with no other field changes.
10. Audit log shows every mutation with actor + before/after diffs.

**Automated coverage:**
- `pytest backend/tests` — unit + integration, including a snapshot test on rendered context dict for finding 1.
- `vitest run frontend/tests/cvssV31.spec.ts` — vector parsing + score for ~30 reference vectors.
- `playwright test` — the 10-step flow above, automated.
