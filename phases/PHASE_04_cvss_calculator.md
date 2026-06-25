# Phase 4 — CVSS v3.1 calculator (3 days)

## 1. Objective
Replace the team's current "open NVD calculator in another tab and copy-paste the score" workflow with an embedded, NVD-style CVSS v3.1 calculator inside every finding. Math runs client-side (instant feedback) and server-side (defense-in-depth, no client tampering). Hits the user's locked-in decision: CVSS v3.1 only — v4.0 is later.

## 2. Prerequisites
- Phase 3 — `Finding` model exists with `cvss_vector`, `cvss_base`, `cvss_temporal`, `cvss_environmental` columns.

## 3. Scope — In
- **TS module `frontend/src/lib/cvssV31.ts`** implementing the official FIRST.org formulae for:
  - **Base Score** — 8 metrics (Attack Vector, Attack Complexity, Privileges Required, User Interaction, Scope, Confidentiality Impact, Integrity Impact, Availability Impact).
  - **Temporal Score** — 3 metrics (Exploit Code Maturity, Remediation Level, Report Confidence).
  - **Environmental Score** — 14 metrics (CIA Requirements + Modified Base metrics).
  - Vector serialization / parsing (round-trip): e.g. `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:N`.
- **Unit tests** (Vitest) — verify against ~30 reference vectors from the FIRST.org spec.
- **`<CvssCalculator />` React component** — three accordions matching https://nvd.nist.gov/vuln-metrics/cvss/v3-calculator:
  1. Base Score (mandatory, 8 metrics).
  2. Temporal Score (optional, 3 metrics).
  3. Environmental Score (optional, 14 metrics).
  - Live vector string display.
  - Live numeric base / temporal / environmental scores + severity badge.
  - "Paste vector" input that parses an existing string into the form.
- **Server-side validation/scoring** — Django app `apps/cvss/` using the [`cvss`](https://pypi.org/project/cvss/) PyPI library (FIRST.org-aligned). On finding save, recompute scores from the vector and reject mismatched payloads.
- **Persist** `cvss_vector`, `cvss_base`, `cvss_temporal`, `cvss_environmental` on `Finding`.
- API helper endpoints:
  - `POST /api/cvss/score` — `{ vector }` → `{ base, temporal, environmental, severity }`.
  - `GET /api/cvss/parse?vector=...` — server-side parse for round-trip safety.

## 4. Scope — Out (deferred)
- CVSS v4.0 / v2.0 — explicit non-goal.
- Auto-prefill of vector from CVE — that's Phase 5 (NVD enrichment merges into the calculator).
- AI-suggested vector ("here's a recommended CVSS based on your description") — not in v1.

## 5. Files to create / modify
```
backend/
└── apps/
    └── cvss/
        ├── services.py        # wraps the `cvss` PyPI lib: score(), parse()
        ├── views.py           # /api/cvss/score, /api/cvss/parse
        ├── serializers.py
        └── urls.py
backend/pyproject.toml         # add `cvss` dependency
frontend/
└── src/
    ├── lib/
    │   └── cvssV31.ts          # scoring math, unit-tested
    └── components/
        └── CvssCalculator/
            ├── index.tsx       # accordion shell, paste-vector input
            ├── BaseSection.tsx
            ├── TemporalSection.tsx
            └── EnvironmentalSection.tsx
frontend/tests/
└── cvssV31.spec.ts            # ~30 reference vectors
```

## 6. Data model slice
No new models — only the columns on `Finding` from Phase 3 get populated:
```
cvss_vector, cvss_base, cvss_temporal, cvss_environmental
```

## 7. API surface
From `VAPT_plan.pdf` § *Backend API surface (DRF)*:
```
POST   /api/cvss/score       { vector }  →  { base, temporal, environmental, severity }
GET    /api/cvss/parse?vector=...
```

## 8. Frontend routes / components
- The `<CvssCalculator />` component is mounted inside the Finding editor at `/reports/:id/findings/:fid` (page from Phase 3).
- It controls the form state for the four CVSS columns on the Finding.

## 9. External integrations (this phase)
- **CVSS v3.1 spec:** https://www.first.org/cvss/v3.1/specification-document
- **NVD CVSS v3 calculator (UI reference only):** https://nvd.nist.gov/vuln-metrics/cvss/v3-calculator
- **`cvss` PyPI library:** https://pypi.org/project/cvss/

## 10. Acceptance — "Done when"
> Vectors from the sample report's findings (e.g. `CVE-2024-23897 → 9.8`) match exactly.

Sub-criteria:
- Pasting `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` parses every metric correctly and shows base = 9.8.
- ~30 reference vectors from the FIRST.org spec all pass `vitest run`.
- Submitting a finding with a forged `cvss_base` (vector and score don't match) is rejected by the server.
- The severity badge in the UI matches the derivation rule from Phase 3.

## 11. Risks & open questions
- **Spec edge cases** — Environmental score has interactions with Modified-Base metrics. Cover these explicitly in the unit-test fixture set, not just "happy path" vectors.
- **Client/server drift** — both sides implement the same math. Any future spec patch must update both `cvssV31.ts` and the server validator. Document in code.

## 12. Cross-references
- `VAPT_plan.pdf` § *Phase 4 — CVSS v3.1 calculator (3 days)*
- `VAPT_plan.pdf` § *CVSS v3.1 calculator (frontend)*
- `VAPT_plan.pdf` § *Per-finding fields*
- See [INDEX.md](INDEX.md).
