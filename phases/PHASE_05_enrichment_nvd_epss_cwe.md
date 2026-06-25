# Phase 5 — Enrichment: NVD + EPSS + CWE (2–3 days)

## 1. Objective
Eliminate the "go look up the CVE on NVD, copy-paste the description, copy the vector, then check EPSS, then look up the CWE name" toil. When an analyst types a CVE ID and tabs out, the tool auto-fetches description + CVSS vector (NVD), EPSS probability + percentile (FIRST.org), and CWE titles (from a bundled local catalog), pre-fills the Finding form, and never overwrites analyst edits. Caching keeps the team within rate limits even on a shared corporate IP.

## 2. Prerequisites
- Phase 3 — Finding form exists with the columns to fill in.
- Phase 4 — CVSS calculator exists; the auto-fetched vector is parsed straight into it.

## 3. Scope — In
- **`apps/enrichment/`** Django app with cache models + Celery tasks + DRF endpoints.
- **CWE catalog seed**:
  - Bundle MITRE `cwec_latest.xml.zip` as a fixture.
  - Management command `./manage.py seed_cwe` populates `CWECatalog`.
  - No external call at runtime — purely local lookup.
- **Celery tasks**:
  - `fetch_nvd(cve_id)` — calls NVD API 2.0, stores in `CVECache`.
  - `fetch_epss(cve_id)` — calls FIRST.org EPSS API, stores in `EPSSCache`.
  - Both implement caching + back-off. **TTLs:** NVD 24h, EPSS daily.
  - On 429, return cached value with a `stale: true` flag (don't fail).
- **DRF endpoints**:
  - `GET /api/enrich/cve/{cve_id}` — checks `CVECache`; fresh hit returns immediately, miss queues task and returns when done (or returns stale flag).
  - `GET /api/enrich/epss/{cve_id}` — same caching pattern.
  - `GET /api/enrich/cwe/{cwe_id}` — local lookup, no external call.
- **Frontend pre-fill flow** with **non-destructive merge**:
  - User types `CVE-2024-23897`, tabs out → frontend calls `/api/enrich/cve/...`.
  - Frontend pre-fills: description, CVSS vector (parsed into the calculator), CWE chips.
  - Pre-fill never overwrites analyst edits — only fills empty fields.
  - CWE chip click → tooltip with CWE name + short description from the bundled catalog.
- **Rate-limit configuration** — Celery worker rate limit honors NVD's 5 req / 30s anonymous (or 50 req / 30s with API key). Env var `NVD_API_KEY`.

## 4. Scope — Out (deferred)
- CVSS v4.0 vectors from NVD (when NVD adds them) — non-goal for v1.
- ATT&CK / OWASP enrichment — those stay free-text in the References field on the Finding.
- AI-generated descriptions when no CVE exists → Phase 9.

## 5. Files to create / modify
```
backend/
└── apps/
    └── enrichment/
        ├── models.py             # CVECache, EPSSCache, CWECatalog
        ├── services_nvd.py       # NVD API 2.0 client
        ├── services_epss.py      # FIRST.org EPSS client
        ├── tasks.py              # @shared_task fetch_nvd, fetch_epss
        ├── views.py              # /api/enrich/cve|epss|cwe
        ├── serializers.py
        ├── management/commands/
        │   └── seed_cwe.py       # parses cwec_latest.xml into CWECatalog
        ├── fixtures/
        │   └── cwec_latest.xml.zip   # bundled MITRE catalog
        └── urls.py
backend/pyproject.toml             # add `requests` (or httpx) for HTTP clients
frontend/
└── src/
    └── components/FindingForm/
        └── enrichment.ts          # tab-out hook, non-destructive merge
```

## 6. Data model slice
From `VAPT_plan.pdf` § *Data model (Django)*:
```
CVECache    cve_id (PK), description, cvss_vector, cvss_base,
            published_at, last_modified_at, refreshed_at
EPSSCache   cve_id (PK), score, percentile, refreshed_at
CWECatalog  cwe_id (PK), name, description, weakness_abstraction
```

## 7. API surface
From `VAPT_plan.pdf` § *Backend API surface (DRF)*:
```
# Enrichment (cached via Celery, returns immediately if cached)
GET /api/enrich/cve/{cve_id}   →  { description, cvss_vector, base, severity, cwes[] }
GET /api/enrich/epss/{cve_id}  →  { score, percentile, refreshed_at }
GET /api/enrich/cwe/{cwe_id}   →  { name, description }
```

## 8. Frontend routes / components
- No new routes — the enrichment hook lives inside `FindingForm/` (Phase 3) and pipes into `<CvssCalculator />` (Phase 4).
- TanStack Query (React Query v5) caches responses on the client too.

## 9. External integrations (this phase)
- **NVD API 2.0:** `https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=...`
  - Free, optional API key for higher rate limits.
  - Anonymous: 5 req / 30s. With API key: 50 req / 30s.
- **FIRST EPSS API:** `https://api.first.org/data/v1/epss?cve=...`
- **CWE catalog (local):** `https://cwe.mitre.org/data/downloads.html` — `cwec_latest.xml.zip` bundled at build time.

## 10. Acceptance — "Done when"
> Typing `CVE-2024-23897` in a finding pre-fills description, vector `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`, and an EPSS score appears.

Sub-criteria:
- First lookup hits NVD; second lookup within 24h returns from `CVECache` (no external call).
- The pre-filled vector is parsed into the calculator and base score = 9.8 matches.
- A CWE chip clicked shows the bundled catalog name + description tooltip.
- An NVD 429 response returns the cached row with `stale: true`; UI surfaces a non-blocking warning.
- Editing the pre-filled description and then re-fetching the CVE does NOT overwrite the analyst's edit (non-destructive merge).

## 11. Risks & open questions
- **Risk #2 — NVD rate limits on shared corporate IP.** Recommend obtaining an NVD API key and setting `NVD_API_KEY` env var. Caching mitigates most of this. Document in README.
- **Initial `seed_cwe` runtime** — parsing the full MITRE XML may take 30–60s. Run during deploy, not on the request path.
- **EPSS daily refresh** — EPSS changes daily; cache TTL = 24h. Consider a nightly Celery beat task to refresh hot CVEs proactively (optional optimization).

## 12. Cross-references
- `VAPT_plan.pdf` § *Phase 5 — Enrichment: NVD + EPSS + CWE (2–3 days)*
- `VAPT_plan.pdf` § *CVE / CWE / EPSS enrichment flow* — full sequence diagram in prose.
- `VAPT_plan.pdf` § *External integrations / references* — URLs.
- See [INDEX.md](INDEX.md).
