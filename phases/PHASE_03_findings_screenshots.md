# Phase 3 — Findings + screenshots (3 days)

## 1. Objective

Give analysts the actual primary work surface: a finding form they can fill in repeatedly per report, with all the per-finding text fields from the CERT-IN sample, plus screenshot uploads (Proof of Concept). This is the highest-volume page in the app — every report has ~10–30 findings. Drag-and-drop reorder of findings + screenshots, server-side image validation/resize, and severity-from-CVSS derivation (with override) all land here.

## 2. Prerequisites

- Phase 2 — `Report` exists, so a `Finding` has somewhere to attach.
- Phase 1 — auth + audit log signals.

## 3. Scope — In

- **`Finding` model + serializer + viewset.**
- **`FindingScreenshot` model**:
  - Multipart upload via `POST /api/reports/{id}/findings/{fid}/screenshots`.
  - Pillow validation (real PNG/JPG, not a renamed file).
  - **Max 5 MB** per upload.
  - **Server-side resize** to ≤ 1920px wide (preserves aspect ratio, re-encodes to JPEG/PNG).
  - `caption` + `order` fields.
- **Drag-and-drop reorder** for findings within a report and screenshots within a finding (frontend uses dnd-kit or similar; backend persists `order` on save).
- **Severity derivation rule** (computed property):
  - `0.0` → Info, `0.1–3.9` → Low, `4.0–6.9` → Medium, `7.0–8.9` → High, `9.0–10.0` → Critical.
  - Manual override field on the finding wins if set.
- **Auto-numbered `serial_no`** — assigned per-report on creation, recomputed on reorder.
- **Frontend Finding form** with all per-finding fields enumerated in §6, minus the CVSS calculator (Phase 4) and CVE/CWE/EPSS auto-fetch (Phase 5).

## 4. Scope — Out (deferred)

- The CVSS v3.1 calculator widget itself → Phase 4 (the model fields exist now; the form just shows a plain text input or vector field).
- CVE / CWE / EPSS auto-fetch → Phase 5.
- AI Assist buttons on Description / Recommendations → Phase 9.
- Rendering screenshots into Word/PDF → Phase 7.

## 5. Files to create / modify

```
backend/
└── apps/
    └── findings/
        ├── models.py          # Finding, FindingScreenshot
        ├── serializers.py
        ├── views.py           # FindingViewSet, ScreenshotUploadView
        ├── services.py        # severity_from_cvss(score), resize_image(file)
        ├── permissions.py     # write requires report not 'final'
        ├── admin.py
        └── urls.py
frontend/
└── src/
    └── components/
        ├── FindingForm/       # text fields, severity badge, reorder hooks
        └── ScreenshotUploader/  # drag-drop, captions, reorder
        # routes /reports/:id/findings, /reports/:id/findings/new,
        # /reports/:id/findings/:fid live in pages/Reports/ from Phase 2 shell
```

## 6. Data model slice

From `VAPT_plan.pdf` § *Data model (Django)*:

```
Finding             report, serial_no, name, severity (derived/override),
                    vuln_path_port_url, vuln_parameter,
                    description, recommendations, references_text,
                    additional_observations,
                    cve_id, cwe_ids[], cvss_vector, cvss_base, cvss_temporal,
                    cvss_environmental, epss_score, epss_percentile,
                    epss_fetched_at, nvd_fetched_at
FindingScreenshot   finding, image, caption, order
```

(CVSS / CVE / EPSS columns are added now but populated only from Phase 4/5 onward.)

Severity mapping (verbatim from PDF):

> Severity derivation (CVSS v3.1 base score): 0.0 = Info, 0.1–3.9 = Low, 4.0–6.9 = Medium, 7.0–8.9 = High, 9.0–10.0 = Critical.

## 7. API surface

From `VAPT_plan.pdf` § *Backend API surface (DRF)*:

```
GET/POST/PATCH/DELETE  /api/reports/{id}/findings
POST                   /api/reports/{id}/findings/{fid}/screenshots   (multipart)
```

## 8. Frontend routes / components

From `VAPT_plan.pdf` § *Frontend route map*:

```
/reports/:id/findings        → list with drag-reorder
/reports/:id/findings/new    → blank Finding form
/reports/:id/findings/:fid   → Finding editor (CVSS calc + CVE fields + screenshots)
                                — CVSS calc / CVE fields wire in Phase 4 / 5
```

## 9. External integrations (this phase)

None — no NVD / EPSS yet. Storage is local disk via `MEDIA_ROOT` (per *Working assumptions*).

## 10. Acceptance — "Done when"

> Analyst creates a finding with text fields + 2 screenshots and they round-trip cleanly.

Sub-criteria:

- `POST /api/reports/{id}/findings` with all CERT-IN fields persists and returns the created finding.
- Two screenshot uploads (≤5 MB each) succeed; oversized uploads are rejected with a clear error.
- Uploaded images are resized server-side to ≤1920px wide.
- Drag-reorder of findings persists across reload (`serial_no` re-assigned, `order` updated).
- Severity badge in UI reflects the derivation rule; manual override wins over the derived value.
- Cannot edit a finding when its parent Report is `status='final'`.

## 11. Risks & open questions

- **Risk #5 — image storage growth.** Screenshots add up fast. Plan keeps Phase 10 backup script in scope; if storage becomes an issue later, swap to MinIO via `django-storages` (no code change, just settings).
- **EXIF / sensitive metadata** — server-side resize naturally strips most EXIF on re-encode; explicitly verify GPS / device info doesn't leak through.
- **Concurrent edits** — per *Working assumptions*, "another user is editing" is a soft warning, not real-time. Findings list endpoint should expose `updated_at` so the frontend can surface conflict notifications.

## 12. Cross-references

- `VAPT_plan.pdf` § *Phase 3 — Findings + screenshots (3 days)*
- `VAPT_plan.pdf` § *Per-finding fields (matches the sample report exactly)* — full enumeration of UI fields.
- `VAPT_plan.pdf` § *Data model (Django)* — `Finding`, `FindingScreenshot`.
- `VAPT_plan.pdf` § *Working assumptions* — local disk storage, soft concurrent-edit warning.
- See [INDEX.md](INDEX.md).
