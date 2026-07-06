# Phase 7 — Templates + Word/PDF rendering + preview (4 days)

## 1. Objective

Turn everything captured in Phases 2–6 into the actual deliverable: a **CERT-IN-style Word document and PDF**, visually identical to the existing `ElentraNode CERT-IN OLPST Report 2026.pdf` sample, plus a live HTML preview that mirrors what the rendered document will look like. This is the highest-risk phase in the plan (per Risk #6) — the default `.docx` template must be rebuilt from the sample PDF, and PDF fidelity via LibreOffice has known sharp edges.

## 2. Prerequisites

- Phases 2, 3, 6 — Report, Findings, SharedReportContext all populated.
- Phase 4 — CVSS scores live on Findings (rendered into per-finding pages).
- Phase 5 — CVE/CWE/EPSS enrichment data live on Findings (rendered too).

## 3. Scope — In

- **Default `.docx` template** rebuilt 1:1 from the CERT-IN sample, including:
  - Cover page (logo, project title, dates, contact).
  - Disclaimer / non-disclosure section.
  - **TOC placeholder** — Word's TOC field; LibreOffice updates on PDF conversion.
  - Manpower table.
  - Standards table.
  - Tools table.
  - Summary index of vulnerabilities (table grouped by severity).
  - Per-severity sections (Critical → High → Medium → Low → Info).
  - Per-finding pages — all per-finding fields from `VAPT_plan.pdf` § *Per-finding fields*, with screenshots inline (`InlineImage`), captions, and CVSS / EPSS / CWE blocks.
- **`docxtpl` render service** (`apps/render/`):
  - Builds a context dict from `Report` + `SharedReportContext` + `Finding[]` + `FindingScreenshot[]`.
  - Renders the chosen template with Jinja tags (`{{ report.report_code }}`, `{% for f in findings %}…`, `{% if f.screenshots %}…`).
  - Images injected via `InlineImage`.
- **LibreOffice headless converter** — `soffice --headless --convert-to pdf <file>.docx` invoked as a subprocess from the Celery worker. LibreOffice is installed on the host (verified in Phase 0); no container involved.
- **HTML preview** — `report_preview.html` Django template that consumes the **same context dict** as the docxtpl render (single source of truth → "what you see really is what gets rendered").
- **Template Manager (admin)**:
  - Upload `.docx` template → stored on disk + `ReportTemplate` row.
  - Set default.
  - Validate by listing detected Jinja tags (helpful when admins build new templates).
- **"Generate" UX flow** — finalized button → preview screen → download buttons (Word / PDF).
- **Exports**:
  - `POST /api/reports/{id}/export?format=docx` — synchronous render, returns the file.
  - `POST /api/reports/{id}/export?format=pdf` — Celery task (renders `.docx`, runs `soffice`, returns PDF).
  - `POST /api/reports/{id}/preview` — returns the HTML preview document.

## 4. Scope — Out (deferred)

- AI-generated executive summary text consumed by the template → Phase 9 (Phase 7 just leaves a placeholder text block; if Phase 9 hasn't shipped, it stays a free-text field from Phase 6).
- Customer-facing portals or external sharing links → non-goal.
- Mobile-friendly preview → not in v1.

## 5. Files to create / modify

```
backend/
└── apps/
    ├── templates_admin/
    │   ├── models.py             # ReportTemplate (name, file, is_default, owner)
    │   ├── views.py              # /api/templates list/upload/delete/set-default
    │   ├── services.py           # detect Jinja tags in uploaded .docx
    │   └── urls.py
    └── render/
        ├── services.py           # build_context(report) → dict; render_docx(); render_html()
        ├── tasks.py              # @shared_task render_pdf(report_id)
        ├── views.py              # /api/reports/{id}/preview, /export
        ├── templates/
        │   └── report_preview.html
        └── urls.py
backend/pyproject.toml             # add `docxtpl`, ensure `Pillow`
templates/
└── default/
    └── certin_olpst.docx          # rebuilt from sample (the highest-risk artifact)
# (no container directory — LibreOffice runs from host install verified in Phase 0)
frontend/
└── src/
    └── pages/Reports/ReportEditor/
        ├── PreviewTab/            # /reports/:id/preview (iframe of preview HTML)
        └── ExportTab/             # /reports/:id/export (Word / PDF buttons)
└── src/pages/Admin/
    └── Templates/                 # /admin/templates — upload + set default
```

## 6. Data model slice

From `VAPT_plan.pdf` § *Data model (Django)*:

```
ReportTemplate   name, file (.docx with Jinja tags), is_default, owner
```

Plus the FK from `Report.template` (declared in Phase 2 as forward reference) is now resolved.

## 7. API surface

From `VAPT_plan.pdf` § *Backend API surface (DRF)*:

```
# Templates (admin)
GET/POST/DELETE        /api/templates
POST                   /api/templates/{id}/set-default

# Render
POST   /api/reports/{id}/preview            → HTML preview document
POST   /api/reports/{id}/export?format=docx
POST   /api/reports/{id}/export?format=pdf
```

## 8. Frontend routes / components

From `VAPT_plan.pdf` § *Frontend route map*:

```
/reports/:id/preview      → HTML preview
/reports/:id/export       → download Word/PDF
/admin/templates          → upload .docx templates (admin only)
```

## 9. External integrations (this phase)

- **`docxtpl`:** https://docxtpl.readthedocs.io
- **LibreOffice headless:** `soffice --headless --convert-to pdf <file>.docx` (host-installed; called as a subprocess from the Celery worker — confirm `soffice` is on `PATH` for the worker process).

## 10. Acceptance — "Done when"

> A finalized report from the seeded template visually matches the sample PDF (cover, layout, finding pages).

Sub-criteria:

- Cover page, disclaimer, TOC, manpower / standards / tools tables, summary index, per-severity grouping all render in correct order.
- Word's TOC field is updated by LibreOffice on PDF conversion (verify TOC entries resolve to real page numbers).
- Per-finding pages include: serial no, name, vulnerable path/port/URL, vulnerable parameter, CVE, CWE chips, CVSS vector + base/temporal/environmental, EPSS score + percentile, description, recommendations, references, additional observations, and screenshots with captions in order.
- Admin uploads an alternate `.docx` template, sets it default, regenerates the same report — branding flips, no other field changes (this is part of the end-to-end acceptance test).
- Live HTML preview is byte-pixel-similar (visually) to the rendered Word document (same context dict → same output).

## 11. Risks & open questions

- **Risk #6 — CERT-IN template fidelity (highest-risk task in the plan).** The sample is a PDF; rebuilding it as a proper `.docx` with Jinja tags requires careful work in Word. **Recommend a 1-day buffer.** Lock the template to LibreOffice-friendly constructs (avoid uncommon footer styles, embedded fonts).
- **Risk #3 — PDF fidelity.** LibreOffice produces excellent Word→PDF for our layout, but very complex Word features (some footer styles, embedded fonts) sometimes shift. Visually verify in this phase.
- **TOC update on PDF conversion** — LibreOffice updates TOC fields on `--convert-to pdf` if the field is correctly defined. Verify the seeded template's TOC field works; if not, fall back to building the TOC programmatically.
- **`InlineImage` and screenshot resize** — image was already resized in Phase 3 to ≤1920px; choose a render-time width (e.g. 6 inches at 150 dpi) inside the template so screenshots don't blow past the page margins.

## 12. Cross-references

- `VAPT_plan.pdf` § *Phase 7 — Templates + Word/PDF rendering + preview (4 days)*
- `VAPT_plan.pdf` § *Report rendering pipeline* — diagram of context → docxtpl → docx → soffice → pdf, plus parallel HTML preview.
- `VAPT_plan.pdf` § *Per-finding fields* — exact list to render per finding.
- `VAPT_plan.pdf` § *Critical files to create* — `templates/default/certin_olpst.docx`.
- `ElentraNode CERT-IN OLPST Report 2026.pdf` — visual gold standard.
- See [INDEX.md](INDEX.md).

