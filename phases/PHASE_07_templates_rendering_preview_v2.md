
# Phase 7 v2 — HTML-Canonical Rendering Architecture (5–6 days)

> **Architecture note:** This document supersedes `PHASE_07_templates_rendering_preview.md`. The original Phase 7 designed a DOCX-first pipeline where Word was the canonical rendering engine and HTML Preview was a secondary view. That architecture created systemic problems — Jinja tags breaking inside Word XML, unreliable TOC updates, formatting inconsistencies between Preview and export, and duplicated rendering logic across three output formats. This redesign inverts the pipeline: **HTML becomes the single canonical layout**, PDF is generated from that HTML, and DOCX is produced separately from the same context for clients who need an editable document. The rendering context remains the single source of truth across all three outputs.

---

## 1. Objective

Replace the DOCX-first rendering pipeline with a unified, HTML-canonical architecture that produces three outputs — **browser preview**, **PDF download**, and **editable DOCX download** — from a single rendering context. The preview page becomes the master layout. PDF is generated directly from the preview HTML, guaranteeing pixel-identical output. DOCX is generated from the same context using `docxtpl` for clients who require an editable Word document.

The system must render all data captured in Phases 2–6 (Report, Findings, SharedReportContext, CVSS, CVE/CWE/EPSS enrichment, screenshots) into a professional CERT-IN-style vulnerability report that visually matches the `ElentraNode CERT-IN OLPST Report 2026.pdf` gold-standard sample.

---

## 2. Motivation — Why Replace the Old Architecture

The original Phase 7 pipeline (`docxtpl` → `.docx` → `soffice --convert-to pdf` → HTML preview) encountered the following production issues:

### Jinja Inside Word XML

Microsoft Word internally stores content as Office Open XML. When `docxtpl` processes a `.docx` template, Jinja tags (`{% for %}`, `{{ variable }}`) must survive Word's tendency to split text across multiple XML `<w:r>` (run) elements. Bold a single character inside a Jinja tag, reformat a paragraph, or let Word "auto-correct" syntax, and the tag breaks silently. The rendered document either fails or outputs raw Jinja syntax. Debugging requires unzipping the `.docx` and reading raw XML — a workflow incompatible with non-developer template authors.

### Table of Contents

Word TOC fields require a "field update" on open, which LibreOffice handles inconsistently. TOC page numbers frequently render as `Error! Bookmark not defined` or stale values. There is no reliable programmatic way to force a TOC update from Python without opening the document in a full Word COM automation session, which requires Windows and a licensed Microsoft Office installation.

### Formatting Inconsistency

The HTML preview and the rendered DOCX consumed the same context dictionary but used entirely different presentation logic — a Django template for HTML, Jinja tags inside Word XML for DOCX. Typography, spacing, table widths, severity colors, and page breaks diverged. The promise of "what you see is what you get" was architecturally impossible to keep because two independent templates controlled two independent layouts.

### Duplicated Rendering Logic

Severity grouping, finding ordering, screenshot injection, chart generation, and summary table formatting were computed in the context builder but then re-implemented in presentation logic inside both the HTML template and the DOCX template. Any layout change required updating two templates in two different technologies.

### Maintenance Burden

Modifying the DOCX template required: (1) editing in Microsoft Word, (2) carefully avoiding Word's auto-formatting of Jinja tags, (3) unzipping to verify XML integrity, (4) testing rendering with `docxtpl`, (5) testing LibreOffice PDF conversion, (6) comparing against the HTML preview. Modifying the HTML template required none of this. CSS is a known quantity. HTML is inspectable. Iteration is immediate.

### The Solution

Make HTML the canonical presentation layer. CSS controls typography, page breaks, severity colors, table formatting, and screenshot scaling with precision and debuggability. The Preview page shows the actual report. PDF is rendered from that same HTML, guaranteeing visual identity. DOCX remains available for editable delivery but is treated as a secondary output — not the source of formatting truth.

---

## 3. New Rendering Pipeline

```
                         ┌──────────────────────┐
                         │      Database         │
                         │                       │
                         │  Report               │
                         │  SharedReportContext   │
                         │  Finding[]             │
                         │  FindingScreenshot[]   │
                         └──────────┬─────────────┘
                                    │
                                    ▼
                         ┌──────────────────────┐
                         │   build_context.py    │
                         │  (Single Source of    │
                         │      Truth)           │
                         └──────────┬─────────────┘
                                    │
                                    ▼
                         ┌──────────────────────┐
                         │  validate_context()   │
                         │  validate_template()  │
                         │                       │
                         │  Rendering blocked    │
                         │  if validation fails  │
                         └──────────┬─────────────┘
                                    │
                         ┌──────────┼──────────────────┐
                         │          │                   │
                         ▼          ▼                   ▼
                ┌─────────────┐ ┌──────────────┐ ┌──────────────┐
                │ render_html │ │  render_pdf   │ │ render_docx  │
                │    .py      │ │    .py        │ │    .py       │
                │             │ │              │ │              │
                │  Jinja2 +   │ │ HTML → PDF    │ │ docxtpl +    │
                │  CSS        │ │ (Playwright / │ │ VAPT_Template│
                │             │ │  WeasyPrint)  │ │  .docx       │
                └──────┬──────┘ └──────┬───────┘ └──────┬───────┘
                       │               │                │
                       ▼               ▼                ▼
                ┌─────────────┐ ┌──────────────┐ ┌──────────────┐
                │  Browser    │ │  .pdf file   │ │  .docx file  │
                │  Preview    │ │  download    │ │  download    │
                │  (iframe)   │ │              │ │              │
                └─────────────┘ └──────────────┘ └──────────────┘
```

**Critical invariant:** All three outputs consume the same validated context object. No renderer creates its own context, computes its own severity counts, groups its own findings, or resolves its own screenshot paths. `build_context()` is the only function that touches the database for rendering purposes.

---

## 4. Folder Structure

```
backend/
└── apps/
    └── render/
        ├── __init__.py
        ├── apps.py
        ├── urls.py
        ├── views.py                 # ReportPreviewView, TaskStatusView,
        │                            #   ReportDownloadPDFView, CleanupFileResponse
        ├── services.py              # Orchestrator: preview(), export_pdf(), export_docx()
        ├── build_context.py         # build_context(report) → validated dict
        ├── validate_template.py     # validate_docx_template(), validate_context()
        ├── render_html.py           # render_report_html(context) → HTML string
        ├── render_pdf.py            # render_report_pdf(html, output_path) → PDF file
        ├── render_docx.py           # render_report_docx(context, template, output) → DOCX file
        ├── charts.py                # generate_severity_chart(context) → PNG bytes
        ├── context_schema.json      # JSON Schema for validation
        ├── tasks.py                 # Celery: render_pdf_task()
        ├── tests.py
        │
        ├── templates/
        │   ├── report_preview.html  # Canonical Jinja2 HTML report template
        │   └── preview.css          # A4 print-ready CSS (page breaks, typography)
        │
        └── static/
            └── render/
                └── assets/          # Logos, watermarks, static images

backend/
└── media/
    └── templates/
        └── VAPT_Template.docx       # DOCX template for docxtpl
```

Each rendering concern lives in exactly one file. `services.py` coordinates the pipeline — it calls `build_context()`, `validate_context()`, then delegates to the appropriate renderer. No renderer imports from another renderer.

---

## 5. Rendering Flow — Step by Step

### 5.1 Context Building

1. `services.py` receives a `Report` instance (from a view or a Celery task).
2. It calls `build_context(report)` which queries `Report`, `Report.context` (SharedReportContext), `Report.findings.all()` (with `prefetch_related("screenshots")`), and `Report.project.client`.
3. The function returns a single Python dict conforming to `context_schema.json`.
4. This dict is the **only** data structure any renderer ever sees.

### 5.2 Validation

1. `validate_context(context_dict)` checks the dict against `context_schema.json` — required keys, type conformance, non-empty findings array where expected.
2. For DOCX: `validate_docx_template(template_path)` checks loop integrity (matching `{% for %}`/`{% endfor %}` counts), detects leftover static placeholders, and warns about unmapped Jinja variables.
3. If validation fails, rendering is blocked and a structured error is returned to the caller.

### 5.3 HTML Rendering

1. `render_html.py` loads `report_preview.html` via `jinja2.Environment` with `FileSystemLoader`.
2. It renders the template with the context dict's inner `report` object as template variables.
3. It reads `preview.css` and inlines it into the HTML via a `<style>` tag (required because the frontend serves the HTML inside an iframe via `srcDoc`, where external CSS links do not resolve).
4. If charts are enabled, `charts.py` generates chart images and base64-encodes them into `<img>` tags within the HTML.
5. The result is a self-contained HTML string suitable for both browser preview and PDF conversion.

### 5.4 Preview

1. The frontend `PreviewTab` calls `POST /api/reports/{id}/preview/`.
2. `ReportPreviewView` builds context, validates it, calls `render_report_html(context)`, and returns `{"html": "<full document>"}`.
3. The frontend renders this inside `<iframe srcDoc={html} sandbox="allow-same-origin" />`.
4. The preview is not a simplified summary — it is the complete, A4-paginated, print-ready report with identical typography, severity colors, tables, screenshots, page breaks, and section ordering as the PDF.

### 5.5 PDF Generation

1. The frontend `ExportTab` calls `POST /api/reports/{id}/export?format=pdf`.
2. `ReportExportAPIView` dispatches a Celery task (`render_pdf_task`).
3. The task builds context, renders the HTML (same function as preview), then passes the HTML to `render_pdf.py`.
4. `render_pdf.py` converts the HTML to PDF using a headless browser engine.
5. Because the PDF is rendered from the same HTML as the preview, the output is visually identical — same CSS, same layout, same page breaks.

### 5.6 DOCX Generation

1. The frontend `ExportTab` calls `POST /api/reports/{id}/export?format=docx`.
2. `ReportExportAPIView` builds context, validates the DOCX template, then calls `render_docx.py`.
3. `render_docx.py` uses `docxtpl.DocxTemplate` to render `VAPT_Template.docx` with the same context dict.
4. Screenshots are converted to `docxtpl.InlineImage` objects at render time.
5. The DOCX output should closely resemble the HTML preview but is accepted as an approximation — Word imposes its own pagination and font rendering. The data and ordering are guaranteed identical; pixel-identical layout is not a goal for DOCX.

---

## 6. Context Builder — `build_context.py`

### Responsibilities

`build_context(report)` is the **only** function that queries the database for rendering purposes. It returns a dict with the following shape (defined by `context_schema.json`):

```
{
  "report": {
    "company_name": str,          # from settings.COMPANY_NAME or env
    "report_title": str,          # Report.title
    "report_date_month": str,     # from Report.submitted_on
    "report_date_day": str,
    "report_date_year": str,
    "project_code": str,          # Report.report_code
    "report_version": str,        # derived or from context
    "client_name": str,           # Report.project.client.name
    "client_contact_name": str,   # SharedReportContext fields
    "client_contact_title": str,
    "client_contact_email": str,
    "lead_tester_name": str,
    "lead_tester_title": str,
    "lead_tester_email": str,
    "assessment_start_date": str, # Report.test_start formatted
    "assessment_end_date": str,   # Report.test_end formatted
    "testing_duration": str,
    "penetration_tests": [        # One entry per assessment type
      {
        "type": str,
        "scope_details": str,
        "scope_exclusions": [str],
        "client_allowances": [str],
        "testing_activities": [str],
        "finding_categories": [str],
        "severity_counts": {
          "critical": int, "high": int, "medium": int, "low": int, "info": int
        },
        "findings": [
          {
            "finding_id": str,      # e.g. "PTT-001"
            "finding_name": str,    # Finding.name
            "description": str,
            "affected_endpoint": str, # Finding.vuln_path_port_url
            "severity": str,
            "cvss_score": str,
            "cve_cwe": str,         # concatenated CVE + CWE IDs
            "remediation": str,     # Finding.recommendations
            "references": str,
            "status": str,
            "screenshots": [
              { "file_path": str, "file_url": str, "caption": str }
            ],
            # Extended fields preserved from Phase 3/4/5
            "vuln_parameter": str,
            "cvss_vector": str,
            "cvss_base": float,
            "cvss_temporal": float,
            "cvss_environmental": float,
            "epss_score": float,
            "epss_percentile": float
          }
        ]
      }
    ],
    "appendices": [
      { "title": str, "content": str, "image": str|null }
    ]
  }
}
```

### Design Constraints

- **No database queries outside `build_context()`** in any renderer.
- **No hardcoded values.** `company_name` comes from `settings.COMPANY_NAME` (env var with fallback). `report_version` is derived from report data or defaults to `"1.0"`. Dates are formatted from model fields.
- **Severity counts are computed once** during context building, not re-derived in templates.
- **Screenshot paths are resolved once** — the context contains both `file_path` (for server-side use in DOCX `InlineImage`) and `file_url` (for HTML `<img>` tags).
- The existing flat fields from `SharedReportContext` (scope_exclusions, testing_activities, etc.) are mapped into the nested `penetration_tests` structure that the HTML template expects. Since the database currently has no `PenetrationTest` model, all findings are wrapped into a single penetration test entry.

---

## 7. HTML Template — The Master Report

The HTML template (`report_preview.html`) is the canonical visual representation of the report. It is a Jinja2 template (not a Django template) rendered by `jinja2.Environment`.

### Design Principles

- **A4 simulation.** Each logical page is a `<div class="page">` styled to 210mm × 297mm with 2.54cm padding, matching standard Word margins. The CSS uses `page-break-after: always` for print and PDF.
- **Word-accurate typography.** CSS uses `font-family: 'Calibri', 'Arial', sans-serif` at `11pt` with `line-height: 1.15`, matching Word's default document style.
- **Semantic color mapping.** Severity colors match the DOCX template exactly: Critical `#C00000`, High `#FF0000`, Medium `#FFC000`, Low `#00B050`, Informational `#0070C0`.
- **Print-ready.** The `@media print` block strips page shadows and borders for clean PDF output.
- **Self-contained.** The CSS is inlined at serve time. No external dependencies, no CDN fonts, no JavaScript.

### Sections (matching CERT-IN sample)

1. Cover page (company name, report title, date, project code, version).
2. Table of Contents (HTML-generated, not a Word field).
3. Confidentiality Statement + Disclaimer + Contact Information.
4. Assessment Overview + Assessment Components.
5. Finding Severity Ratings (CVSS v3 table).
6. Scope + Scope Exclusions + Client Allowances.
7. Executive Summary + Scoping and Time Limitations + Testing Summary.
8. Vulnerability Summary & Report Card (severity count badges + finding summary table).
9. Technical Findings (per-finding detail pages with description, endpoint, severity, CVSS, CVE/CWE, remediation, references, proof-of-concept screenshots).
10. Appendices.

---

## 8. Preview

The Preview page is no longer a simplified HTML summary. It is the exact report — the same HTML that produces the PDF.

### Guarantees

- Same data as PDF and DOCX (single context).
- Same CSS as the PDF source HTML.
- Same page dimensions, typography, colors, table widths.
- Same screenshot rendering (images loaded via `file_url` in HTML, identical resolution).
- Same section ordering and page-break behavior.
- Updated on every "Refresh Preview" click (re-queries the database, rebuilds context).

### Frontend Integration

The `PreviewTab` component (already implemented) calls `POST /api/reports/{id}/preview/`, receives `{ html: string }`, and renders it in an `<iframe srcDoc={html}>`. No frontend changes are required — the API contract remains identical.

---

## 9. PDF Generation

### Architecture

PDF is generated by rendering the canonical HTML through a headless browser engine. This guarantees the PDF is visually identical to the browser preview — same CSS, same fonts, same page breaks.

### Technology Evaluation

| Engine                          | Fidelity                            | CSS Support                     | Page Breaks                    | Speed  | Complexity                             |
| ------------------------------- | ----------------------------------- | ------------------------------- | ------------------------------ | ------ | -------------------------------------- |
| **Playwright** (Chromium) | Excellent — full browser rendering | Complete CSS3                   | `page-break-after` respected | ~2–5s | Medium — requires Chromium binary     |
| **WeasyPrint**            | Good — CSS Paged Media spec        | Good, some gaps in flexbox/grid | `@page` rules                | ~1–3s | Low — pure Python                     |
| **wkhtmltopdf**           | Adequate                            | Limited CSS3                    | Partial                        | ~1–2s | Low — single binary, but unmaintained |

**Recommended: WeasyPrint** (preferred) or **Playwright** (alternative).

- WeasyPrint is the preferred engine because it natively supports CSS Paged Media — specifically named `@page` rules and the `page:` property. This is critical for §9A's requirement of three distinct page treatments (cover, body, back cover) where the last page must have no header, no footer, and no page number. Playwright's `page.pdf({ displayHeaderTemplate, footerTemplate })` applies templates uniformly to every page with no built-in way to skip header/footer on specific pages, making it unsuitable for this requirement without complex workarounds.
- Playwright remains a viable alternative if the per-page header/footer requirement is relaxed. It provides the highest-fidelity Chromium rendering but requires a ~200MB binary and lacks native named-page support.

### Pipeline

1. `render_pdf.py` receives the rendered HTML string (output of `render_html.py`).
2. It writes the HTML to a temporary file (or passes it directly via the engine's API).
3. It invokes the chosen engine to produce a PDF at the specified output path.
4. PDF options: A4 paper size, print backgrounds enabled (for severity colors), margins matching the CSS `@page` rule.

### What This Replaces

The old pipeline was: `docxtpl` → `.docx` → `soffice --headless --convert-to pdf`. LibreOffice is no longer required for PDF generation. This eliminates Risk #3 (PDF fidelity with LibreOffice) and the TOC update problem entirely.

> **Note:** LibreOffice remains installed on the host (Phase 0 prerequisite) and can serve as an emergency fallback for PDF conversion from DOCX if needed. But it is no longer on the critical path.

---

## 9A. Running Headers, Footers, and Pagination

This section defines the three distinct page treatments required for the report's header, footer, and page numbering. Not every page carries the same chrome — the last page (back cover) must have no header, no footer, and no page number.

### Page Types

| Page(s)                                               | Header                         | Footer                                          |
| ----------------------------------------------------- | ------------------------------ | ----------------------------------------------- |
| Cover (page 1)                                        | CSU logo + report-name heading | Page number                                     |
| Body pages (2–N-1, everything except cover and last) | CSU logo + report-name heading | Page number                                     |
| Last page (back cover)                                | (none)                         | (none) — just the fixed company logo, centered |

### CSS — Named `@page` Rules (WeasyPrint)

Three named CSS page types via WeasyPrint's `@page` rules and the `page:` property:

- `@page cover` — used only by the cover page (`<div class="page cover">`).
- `@page body` — used by all interior pages (TOC through end of Technical Findings).
- `@page backcover` — used only by the final page.

```css
@page body {
  size: A4;
  margin: 2.5cm 2cm 2.5cm 2cm;
  @top-left  { content: element(header-logo); }
  @top-center { content: element(header-title); }
  @bottom-center { content: "Page " counter(page) " of " counter(pages); }
}

@page cover {
  size: A4;
  margin: 2.5cm 2cm 2.5cm 2cm;
  @top-left  { content: element(header-logo); }
  @top-center { content: element(header-title); }
  @bottom-center { content: "Page " counter(page) " of " counter(pages); }
}

@page backcover {
  size: A4;
  margin: 0;
  /* no @top/@bottom rules — no header, no footer, no page number */
}

.page.cover      { page: cover; }
.page.body-page  { page: body; }
.page.backcover  { page: backcover; }

/* running elements, defined once near the top of the document */
#header-logo  { position: running(header-logo); }
#header-title { position: running(header-title); }
```

### HTML — Running Elements

Defined once near the top of `report_preview.html`, before any `<div class="page">` blocks:

```html
<div id="header-logo">
  <img src="{{ logo_url }}" alt="CSU Logo" style="height: 1.2cm;" />
</div>
<div id="header-title">
  {{ report.report_title }}
</div>
```

### Content Rules

- **Header logo** — static company logo, identical across all reports; comes from `apps/render/static/render/assets/`, not from the context dict.
- **Header title** — bound to `context.report.report_title` (dynamic per report, matches the report-specific heading that changes according to the report name).
- **Footer page number** — `counter(page)` / `counter(pages)`, automatic, no context field needed.
- **Cover page** — carries the same header/footer as body pages (the header and footer appear starting from page 1).
- **Last page** — explicitly `@page backcover`: no header, no footer, no page number. Content is just the fixed company logo image, centered, full-bleed if desired.

### DOCX Equivalent

`docxtpl`/python-docx: set a normal Word header (logo + `{{ report.report_title }}` field) and footer (Word's built-in `PAGE`/`NUMPAGES` fields) on the main section, then insert a **section break** before the final page and set "different footer/header" on that last section so it has none. This is standard python-docx (`document.sections[-1]`, `different_first_page_header_footer` / linked-to-previous = False) — no new library needed.

### Validation Addition

`validate_context()` should also assert `report.report_title` is non-empty (it now drives a running header on every page, not just the cover).

---

## 10. DOCX Generation

### Purpose

DOCX remains a supported output because clients may require an editable report document. The DOCX is generated from the same rendering context as the HTML and PDF, ensuring data consistency.

### Architecture

`render_docx.py` uses `docxtpl` with `VAPT_Template.docx` — the same approach as the original Phase 7, but with critical constraints:

- The DOCX renderer **consumes the validated context dict** from `build_context()`. It does not query the database, compute severity counts, or group findings independently.
- Screenshot injection uses `docxtpl.InlineImage` with the `file_path` values from the context dict.
- The DOCX template (`VAPT_Template.docx`) contains only presentation markup — Jinja tags for loops and variable substitution. No business logic lives inside the Word template.
- **No unsupported Word XML manipulation.** No regex replacement of `document.xml`. No manual editing of Word runs. No programmatic TOC insertion. Only `docxtpl` supported features.

### Fidelity Expectation

The DOCX output should closely resemble the HTML preview in terms of content ordering, section structure, and data. However, exact visual parity is **not** a goal — Word imposes its own pagination, font metrics, and table sizing. The acceptance criteria for DOCX are:

- All findings present in correct order.
- All severity counts and groupings match.
- All screenshots embedded with captions.
- All metadata fields populated.
- Document opens without errors in Microsoft Word and LibreOffice Writer.

### Trade-offs

| Consideration   | Decision                                                                                               |
| --------------- | ------------------------------------------------------------------------------------------------------ |
| TOC             | Omit from the template or use a simple heading-based list. Do not rely on Word's`TOC` field update.  |
| Charts          | Insert as images (same PNG generated by`charts.py`), not as native Word chart objects.               |
| Page breaks     | Use`docxtpl` page-break primitives where available; accept that Word paginates differently than CSS. |
| Severity colors | Apply via`docxtpl` conditional formatting using the pre-computed severity from the context.          |

---

## 11. Charts

Charts (severity distribution, vulnerability summary) must not rely on native Microsoft Word chart objects. They are generated once and consumed by all three renderers.

### Pipeline

1. `charts.py` exposes `generate_severity_chart(severity_counts) → bytes (PNG)`.
2. The function uses `matplotlib` (already available as a `Pillow` dependency chain) or a lightweight charting library to produce a severity distribution bar chart or pie chart.
3. The PNG bytes are:
   - **HTML/PDF:** base64-encoded and embedded as `<img src="data:image/png;base64,...">` in the HTML.
   - **DOCX:** saved to a temp file and injected via `docxtpl.InlineImage`.

### Constraint

One chart function. Three consumers. No chart logic inside templates.

---

## 12. Screenshots

Screenshots follow a single pipeline shared across all output formats.

### Context Preparation

`build_context()` resolves screenshot data for each finding:

```python
{
  "file_path": "/absolute/path/to/image.jpg",   # for docxtpl InlineImage
  "file_url": "/media/finding_screenshots/...",  # for HTML <img> tags
  "caption": "Figure 1: Jenkins admin console"
}
```

### HTML/PDF Rendering

The HTML template renders screenshots as:

```html
<div class="screenshot">
  <img src="{{ screenshot.file_url }}" alt="{{ screenshot.caption }}">
  <p class="screenshot-caption">{{ screenshot.caption }}</p>
</div>
```

CSS constrains images to `max-width: 15cm` with `height: auto` for consistent scaling across page widths.

### DOCX Rendering

`render_docx.py` converts each screenshot to a `docxtpl.InlineImage`:

```python
from docx.shared import Inches
inline = docxtpl.InlineImage(doc, file_path, width=Inches(6))
```

### Missing File Handling

If a screenshot file does not exist on disk, the renderer logs a warning and skips it. Validation (§13) checks for missing files before rendering and surfaces warnings to the user.

---

## 13. Validation

Validation runs before any rendering attempt. If validation fails, the renderer returns a structured error — no partial output is produced.

### Context Validation (`validate_context`)

- Required keys present (per `context_schema.json`).
- Type conformance (strings, integers, arrays).
- At least one `penetration_tests` entry exists.
- `report.report_title` is non-empty (it drives the running header on every page per §9A, not just the cover).
- `severity_counts` values are non-negative integers.
- All `finding_id` values are unique.

### Template Validation (`validate_docx_template`)

- File is a valid `.docx` (ZIP with `word/document.xml`).
- Jinja `{% for %}` / `{% endfor %}` counts match.
- No leftover static placeholders (e.g. `[Client Name]`).
- All template variables map to known context keys or loop-local variables.

### Screenshot Validation

- Every `file_path` in the context points to an existing file on disk.
- Warn (do not block) if screenshots are missing — the report still renders, just without the missing images.

### Rendering Validation

- After HTML rendering: the output is non-empty and contains expected structural markers (e.g. `<div class="page">`, `<h2>Technical Findings</h2>`).
- After PDF rendering: the output file exists and has non-zero size.
- After DOCX rendering: the output file is a valid ZIP (basic `.docx` integrity check).

---

## 14. APIs

No API contracts change. The existing endpoints continue to work identically from the frontend's perspective.

```
POST   /api/reports/{id}/preview/           → { "html": "<full document>" }
POST   /api/reports/{id}/export?format=docx → binary .docx download
POST   /api/reports/{id}/export?format=pdf  → { "task_id": "...", "status_url": "..." }
GET    /api/tasks/{task_id}/                → { "status": "...", "result": {...} }
GET    /api/reports/download-pdf/?task_id=  → binary .pdf download
```

**What changes internally:**

| Endpoint               | Old Behavior                                             | New Behavior                                            |
| ---------------------- | -------------------------------------------------------- | ------------------------------------------------------- |
| `preview/`           | Django`render_to_string` with `report_preview.html`  | Jinja2 render with`report_preview.html` + inlined CSS |
| `export?format=pdf`  | `docxtpl` → `.docx` → `soffice --convert-to pdf` | `render_html()` → headless browser → `.pdf`       |
| `export?format=docx` | `docxtpl` with old context builder                     | `docxtpl` with new unified `build_context()`        |

The frontend `PreviewTab` and `ExportTab` components require **zero changes** — they consume the same API responses.

---

## 15. Frontend

### Preview Tab

- Calls `POST /api/reports/{id}/preview/`.
- Receives `{ html: string }` — a self-contained HTML document with inlined CSS.
- Renders via `<iframe srcDoc={html} />`.
- "Refresh Preview" re-fetches from the API (rebuilds context from latest database state).
- **No changes** to the existing `PreviewTab` component.

### Export Tab

- DOCX: Calls `POST /api/reports/{id}/export?format=docx`, receives a binary blob, triggers download.
- PDF: Calls `POST /api/reports/{id}/export?format=pdf`, receives a task ID, polls `GET /api/tasks/{id}/` until success, then downloads via `GET /api/reports/download-pdf/?task_id=`.
- **No changes** to the existing `ExportTab` component.

---

## 16. Acceptance Criteria

> A finalized report renders identically in Preview and PDF, with correct data in DOCX, all from a single rendering context.

### Data Consistency

- [ ] Preview HTML, PDF, and DOCX all contain the same findings in the same order.
- [ ] Severity counts match across all three outputs.
- [ ] Screenshot count per finding matches across all three outputs.
- [ ] All metadata fields (client name, dates, tester info, project code) are identical across outputs.
- [ ] Charts show the same data across all three outputs.

### Visual Fidelity

- [ ] Preview and PDF are visually identical — same CSS, same typography, same colors, same page breaks.
- [ ] DOCX contains all sections from the CERT-IN sample: cover, disclaimer, TOC, assessment overview, severity ratings, scope, executive summary, vulnerability summary, technical findings, appendices.
- [ ] Severity colors in all outputs match: Critical `#C00000`, High `#FF0000`, Medium `#FFC000`, Low `#00B050`, Info `#0070C0`.

### Architecture

- [ ] Only one context builder function exists (`build_context()`).
- [ ] No renderer queries the database directly.
- [ ] No rendering logic is duplicated across renderers.
- [ ] Charts are generated by a single function and consumed by all renderers.
- [ ] Screenshots are resolved once in the context builder and consumed by all renderers.
- [ ] Validation runs before every render attempt.
- [ ] Rendering stops with a structured error if validation fails.

### Compatibility

- [ ] All existing API endpoints return the same response shapes.
- [ ] Frontend `PreviewTab` and `ExportTab` work without modification.
- [ ] Authentication, permissions, and database schema are unchanged.
- [ ] Existing models, serializers, and migrations are not modified.
- [ ] Template upload and management (`/api/templates`) continue working for DOCX templates.

### Export Functionality

- [ ] DOCX opens without errors in Microsoft Word and LibreOffice Writer.
- [ ] PDF opens in any PDF viewer and is searchable (text is selectable, not rasterized).
- [ ] PDF file size is reasonable (< 20MB for a 30-finding report with screenshots).
- [ ] DOCX screenshots are embedded, not linked.

### Header / Footer / Pagination (§9A)

- [ ] Header logo + report title appear on every page except the last.
- [ ] Footer page number ("Page X of Y") appears on every page except the last.
- [ ] Last page has no header, no footer, no page number — only the fixed company logo.
- [ ] Cover page header/footer match body pages exactly (same position, same styling).

### Visual QA Checklist

- [ ] Each of the 12 sample-page layouts has a corresponding page/section in `report_preview.html`, verified individually against the sample PDF.
- [ ] Fixed pages (TOC, Confidentiality Statement, Finding Severity Ratings table, Assessment Overview phase image) render byte-for-byte identically across two different test reports — only client name / dates / dynamic fields differ.
- [ ] Severity count table (page 9) numbers match the actual per-finding severity counts for a report with a known mix (e.g. 5 Critical, 3 High, 2 Medium).
- [ ] Chart colors match the table's severity colors exactly (no palette drift between `charts.py`'s chosen colors and the CSS severity color constants).

---

## 17. Risks, Limitations, and Future Improvements

### Risks

| Risk                                                                       | Impact                                                                               | Mitigation                                                                                                                                  |
| -------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------- |
| **Chromium binary size** (Playwright)                                | ~200MB added to deployment                                                           | WeasyPrint as a lighter alternative; or accept the size for production-grade fidelity.                                                      |
| **Font rendering differences** between Playwright and user's browser | Minor typography shifts in PDF vs. what the user sees in their specific browser      | Pin fonts via CSS`@font-face` with locally-hosted font files.                                                                             |
| **DOCX visual drift from HTML**                                      | DOCX will never be pixel-identical to the PDF                                        | Accepted trade-off. DOCX is an editable deliverable, not a visual match. Data consistency is the contract.                                  |
| **WeasyPrint CSS gaps**                                              | Some advanced CSS (flexbox inside tables,`calc()` in print context) may not render | Keep the HTML template CSS simple: no flexbox, no grid, table-based layout for maximum compatibility.                                       |
| **Screenshot disk I/O during rendering**                             | Large reports with many screenshots may be slow                                      | Screenshots are already resized to ≤1920px (Phase 3). Consider lazy loading or parallel image processing for reports with 50+ screenshots. |

### Limitations

- **DOCX TOC is static.** The Table of Contents in the DOCX output is a plain heading list, not a Word TOC field. Users must manually insert a Word TOC field if they need auto-updating page numbers.
- **DOCX charts are images.** Charts embedded in DOCX are PNG images, not native Excel chart objects. They are not editable within Word.
- **Single penetration test grouping.** The current database schema does not support multiple penetration test types per report. All findings are wrapped into a single `penetration_tests` entry. Multi-PT support requires a future `PenetrationTest` model.

### Future Improvements

- **Template versioning.** Track which version of `report_preview.html` and `VAPT_Template.docx` was used to render each report. Store a hash or version number on the rendered output.
- **Multi-PT model.** Add a `PenetrationTest` model (FK to Report) so findings can be grouped by test type (e.g. internal network PT, web application PT) within a single report.
- **Collaborative preview.** Real-time preview updates via WebSocket when any team member edits findings or context.
- **PDF/A compliance.** Generate PDF/A-2b for long-term archival compliance, required by some regulatory frameworks.

---

## 18. Timeline — Implementation Roadmap

Phase 7 v2 is broken into sub-phases. Each sub-phase is independently verifiable.

| Sub-phase     | Description                                               | Estimated Effort | Depends On         |
| ------------- | --------------------------------------------------------- | ---------------- | ------------------ |
| **7.1** | Context Builder                                           | 0.5 day          | Phases 2, 3, 6     |
| **7.2** | Validation                                                | 0.5 day          | 7.1                |
| **7.3** | HTML Template + CSS (incl. §9A header/footer/pagination) | 1.5–2 days      | 7.1                |
| **7.4** | HTML Renderer + Preview Integration                       | 0.5 day          | 7.2, 7.3           |
| **7.5** | PDF Renderer (Playwright or WeasyPrint)                   | 1 day            | 7.4                |
| **7.6** | DOCX Renderer                                             | 0.5 day          | 7.1, 7.2           |
| **7.7** | Charts                                                    | 0.5 day          | 7.1                |
| **7.8** | Integration + Services Orchestration                      | 0.5 day          | 7.4, 7.5, 7.6, 7.7 |
| **7.9** | Testing + Final Acceptance                                | 1 day            | 7.8                |

**Total: 5–6 working days** (1–2 days more than the original Phase 7 estimate, justified by the PDF engine integration and the higher-quality output).

### Sub-phase Details

**7.1 — Context Builder.** Consolidate `build_context.py` as the single context source. Ensure it produces a dict conforming to `context_schema.json`. Write unit tests that assert all required keys, correct severity counts, and proper screenshot resolution.

**7.2 — Validation.** Implement `validate_context()` and `validate_docx_template()`. Write tests with intentionally broken contexts and templates to verify error reporting.

**7.3 — HTML Template + CSS.** Finalize `report_preview.html`, `preview.css`, and the named-page rules from §9A. Highest-effort task — budget 1.5–2 days, not 1.

Break into three checkpoints, each independently verifiable against the sample:

1. **Structural pass (half day).** All 10 sections present, correct order, correct page breaks (`page-break-after`/named `@page` assignment per section). No visual polish yet — verify structure only (right number of pages for a report with a known finding count, right section boundaries).
2. **Visual pass (half–1 day).** Typography (Calibri/Arial 11pt), severity colors (#C00000 / #FF0000 / #FFC000 / #00B050 / #0070C0), table borders/widths, the severity-count 2×5 table (page 9), and the chart. Compare side-by-side against `ElentraNode CERT-IN OLPST Report 2026.pdf` page by page, not just at the end — check page 1 before moving to page 2, etc. Catching a font-size mismatch on page 3 is cheap; catching it after all 12 pages are built is expensive.
3. **Header/footer/pagination pass (half day, per §9A).** Verify: header appears correctly on pages 1–N-1, absent on the last page; footer page numbers are correct and sequential; report title in the header matches `report.report_title` for at least two differently-named test reports (catches hardcoded text mistakes).

**7.4 — HTML Renderer + Preview.** Implement `render_html.py`. Update `ReportPreviewView` to use the Jinja2 renderer with inlined CSS. Verify the preview renders correctly in the frontend iframe.

**7.5 — PDF Renderer.** Install the chosen engine (Playwright or WeasyPrint). Implement `render_pdf.py`. Update the Celery task to use HTML→PDF instead of DOCX→LibreOffice. Verify PDF output matches the preview.

**7.6 — DOCX Renderer.** Extract DOCX rendering into `render_docx.py`. Ensure it consumes the unified context dict. Verify the DOCX opens cleanly in Word and LibreOffice Writer.

**7.7 — Charts.** Implement `charts.py` with severity distribution chart generation. Integrate into HTML and DOCX renderers.

**7.8 — Integration.** Wire all renderers through `services.py`. Ensure the export view dispatches to the correct renderer based on `format=` parameter. End-to-end test: preview → PDF → DOCX from the same report.

**7.9 — Testing.** Update `apps/render/tests.py` with comprehensive tests: context shape, validation errors, HTML structure, PDF generation, DOCX integrity. Run the full end-to-end acceptance test from `INDEX.md` §*End-to-end acceptance test*.

---

## 19. Cross-References

- `VAPT_plan.pdf` § *Phase 7 — Templates + Word/PDF rendering + preview (4 days)* — original specification; this document replaces its architecture.
- `VAPT_plan.pdf` § *Report rendering pipeline* — the old context → docxtpl → docx → soffice → pdf diagram; this document replaces that flow.
- `VAPT_plan.pdf` § *Per-finding fields* — the full list of fields rendered per finding (unchanged).
- `ElentraNode CERT-IN OLPST Report 2026.pdf` — visual gold standard for all three outputs.
- [PHASE_00_project_bootstrap.md](PHASE_00_project_bootstrap.md) — LibreOffice installation (remains as DOCX fallback; no longer on PDF critical path).
- [PHASE_02_domain_core.md](PHASE_02_domain_core.md) — `Report`, `Report.template` FK to `ReportTemplate`.
- [PHASE_03_findings_screenshots.md](PHASE_03_findings_screenshots.md) — `Finding`, `FindingScreenshot`, severity derivation rule, image resize pipeline.
- [PHASE_04_cvss_calculator.md](PHASE_04_cvss_calculator.md) — CVSS vector, base/temporal/environmental scores rendered per finding.
- [PHASE_05_enrichment_nvd_epss_cwe.md](PHASE_05_enrichment_nvd_epss_cwe.md) — CVE/CWE/EPSS data rendered per finding.
- [PHASE_06_shared_context_summary_tables.md](PHASE_06_shared_context_summary_tables.md) — `SharedReportContext` (manpower, standards, tools, scope, executive summary).
- [PHASE_08_dashboards_analytics.md](PHASE_08_dashboards_analytics.md) — severity distribution chart logic may be shared with `charts.py`.
- [PHASE_09_ai_assist_layer.md](PHASE_09_ai_assist_layer.md) — AI-generated executive summary text consumed by the HTML template.
- [PHASE_10_hardening_tests_deploy.md](PHASE_10_hardening_tests_deploy.md) — Playwright e2e test, deploy runbook, systemd units; PDF engine binary must be included in deployment.
- [INDEX.md](INDEX.md) — phase table, risk list, end-to-end acceptance test.
