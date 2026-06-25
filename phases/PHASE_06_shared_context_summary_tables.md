# Phase 6 — Report shared context + summary tables (2 days)

## 1. Objective
Capture all the "report-level" fields that appear *once* in a CERT-IN report but apply to every finding — most importantly the **Vulnerable Location** (entered once, referenced by all findings, per the user's explicit "user gives it only once" requirement) and the manpower / standards / tools tables that fill the front matter of the rendered Word document. Without this phase, Phase 7 (rendering) has nothing to put on the cover page or the front-matter sections.

## 2. Prerequisites
- Phase 2 — `Report` model exists; this phase adds a 1:1 sibling.

## 3. Scope — In
- **`SharedReportContext` model** (1:1 with `Report`):
  - Vulnerable Location (single field referenced by every finding).
  - Test bed description.
  - Test start / end dates (if not already on Report — keep one source of truth).
  - Contact person.
  - **Manpower table** — list of `{ name, role }` rows.
  - **Standards table** — list of `{ standard, version, applicability }` rows (e.g. CERT-IN, OWASP ASVS).
  - **Tools table** — list of `{ tool, version, purpose }` rows (e.g. Burp, Nmap, Nuclei).
  - Key observations — multi-paragraph free text (executive-summary precursor).
- **DRF endpoints** to read/write the context.
- **React page** at `/reports/:id/context` — form with sections for each of the above.
- **"Vulnerable Location" reference** — Finding form (Phase 3) reads from this single field; the finding's `vuln_path_port_url` and `vuln_parameter` remain per-finding.
- AI integration **placeholder** for the executive summary button — actual streaming generation lands in Phase 9. Phase 6 reserves the field and the UI slot.

## 4. Scope — Out (deferred)
- AI-generated executive summary streaming → Phase 9.
- Rendering these tables into the Word/PDF template → Phase 7 (the data is captured here; the `.docx` Jinja tags consume it there).
- Versioning of context history (audit log already records edits via Phase 1 signals).

## 5. Files to create / modify
```
backend/
└── apps/
    └── reports/
        ├── models.py          # add SharedReportContext (1:1 to Report)
        ├── serializers.py     # add SharedReportContextSerializer (nested tables)
        ├── views.py           # add ReportContextViewSet
        └── migrations/        # new migration
frontend/
└── src/
    └── pages/Reports/
        └── ReportEditor/
            └── ContextTab/    # /reports/:id/context — form
                ├── index.tsx
                ├── ManpowerTable.tsx
                ├── StandardsTable.tsx
                ├── ToolsTable.tsx
                └── KeyObservations.tsx
```

## 6. Data model slice
From `VAPT_plan.pdf` § *Data model (Django)*:
```
SharedReportContext   report (1:1) — shared "Vulnerable Location" + executive summary text
                      + key observations + tools used + manpower
```
The PDF also lists these on `Report` itself: `testbed_description`, `contact_person`, `test_start`, `test_end`. Decide locality — recommended split: dates + contact stay on `Report` (lifecycle data); tables + free-text blocks live on `SharedReportContext` (content data).

## 7. API surface
From `VAPT_plan.pdf` § *Backend API surface (DRF)*:
```
GET/PATCH    /api/reports/{id}/context
```

## 8. Frontend routes / components
From `VAPT_plan.pdf` § *Frontend route map*:
```
/reports/:id/context     → shared context tab (location, exec summary, tools, manpower)
```

## 9. External integrations (this phase)
None.

## 10. Acceptance — "Done when"
> Editing context updates the upcoming preview/exports.

Sub-criteria:
- `PATCH /api/reports/{id}/context` persists all four tables + free-text blocks.
- "Vulnerable Location" entered here shows up (read-only) on the Finding form.
- Audit log records every context edit with before/after diffs.
- The data dict produced by the context serializer is the **single source of truth** consumed by both the docxtpl render and the HTML preview (Phase 7 will rely on this).

## 11. Risks & open questions
- **Schema vs. UX flexibility for the tables** — JSONField vs. proper child models. Plan defaults to JSONField (simpler, the tables are display-only); revisit if filtering/reporting on individual rows ever becomes needed.
- **Empty-state rendering** — if Phase 7 finds context tables empty, the rendered `.docx` should suppress those sections rather than print empty headers. Coordinate the Jinja `{% if %}` guards now.

## 12. Cross-references
- `VAPT_plan.pdf` § *Phase 6 — Report shared context + summary tables (2 days)*
- `VAPT_plan.pdf` § *Per-finding fields* — note that "Vulnerable Location" is shared at the report level.
- `VAPT_plan.pdf` § *Data model (Django)* — `SharedReportContext`.
- `ElentraNode CERT-IN OLPST Report 2026.pdf` — manpower / standards / tools tables to copy structure from.
- See [INDEX.md](INDEX.md).
