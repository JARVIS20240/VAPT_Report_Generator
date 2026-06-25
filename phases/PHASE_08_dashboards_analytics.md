# Phase 8 — Dashboards + analytics (2 days)

## 1. Objective
Give every role a landing page worth opening. Analysts need a quick view of *their* open work; Leads need workload across their team; Admins need tool-wide stats and the audit log viewer. Without dashboards the app is a forms-and-lists tool — with them it's actually navigable.

## 2. Prerequisites
- Phase 2 — Clients / Projects / Reports exist to count.
- Phase 3 — Findings exist to chart by severity.
- Phase 1 — `AuditLog` table populated by signals (admin viewer reads from it).

## 3. Scope — In
- **Per-user dashboard** (any authenticated role at `/`):
  - My projects.
  - My open reports (status `draft` or `preview`, not `final`).
  - Severity distribution of my findings (chart).
  - Recent activity (from audit log, scoped to actions by/affecting me).
- **Lead dashboard** (lead/admin):
  - Team workload — reports per analyst, open vs. final.
  - Overdue reports — reports past `test_end + N days` still in `draft`/`preview`.
- **Admin dashboard** (admin only):
  - Tool-wide stats (total clients, projects, reports, findings, by severity).
  - **Audit log viewer** — filter by actor / object / action / date range.
- DRF endpoints `GET /api/dashboard/me` (current user scope) and `GET /api/dashboard/team` (lead/admin scope).
- Admin audit page at `/admin/audit`.

## 4. Scope — Out (deferred)
- Cross-engagement vulnerability trend analysis ("we've seen this CVE in 3 of the last 5 engagements") — nice-to-have, not in v1.
- Email / Slack notifications for overdue reports — non-goal.
- Export dashboards to PDF — non-goal.
- AI-generated weekly digests — not in v1.

## 5. Files to create / modify
```
backend/
└── apps/
    └── dashboard/
        ├── views.py             # /api/dashboard/me, /api/dashboard/team
        ├── services.py           # severity_distribution(), workload(), overdue()
        └── urls.py
backend/apps/audit/
├── views.py                      # /api/audit (admin) — list with filters
└── urls.py
frontend/
└── src/
    └── pages/
        ├── Dashboard/             # / — switches view by role
        │   ├── AnalystDashboard.tsx
        │   ├── LeadDashboard.tsx
        │   └── AdminDashboard.tsx
        └── Admin/Audit/           # /admin/audit — table + filters
```

## 6. Data model slice
No new models — this phase reads aggregates over Phases 2/3/4/5 data and the `AuditLog` from Phase 1.

## 7. API surface
From `VAPT_plan.pdf` § *Backend API surface (DRF)*:
```
# Dashboard
GET /api/dashboard/me           scoped to current user
GET /api/dashboard/team         lead/admin only
```
(The audit log list endpoint is implied by the admin audit page; expose `GET /api/audit` admin-only with filters by `actor`, `object_type`, `action`, `ts`.)

## 8. Frontend routes / components
From `VAPT_plan.pdf` § *Frontend route map*:
```
/                       → user dashboard (open reports, recent activity, severity chart)
/admin/audit            → audit log (admin only)
```
Charting: any tiny chart lib that ships with shadcn/Tailwind (Recharts is the default in shadcn examples).

## 9. External integrations (this phase)
None.

## 10. Acceptance — "Done when"
> Each role sees an appropriately scoped dashboard.

Sub-criteria:
- Logged in as Analyst → "My open reports" lists only reports where the user is on a project's `members[]`.
- Logged in as Lead → "Team workload" lists every analyst on projects they lead, with counts.
- Logged in as Admin → audit log viewer paginates, filters work, and clicking a row shows the before/after diff.
- Severity chart counts match a hand-aggregated query against the DB.

## 11. Risks & open questions
- **Audit log query performance** — for a tool that records every mutation, the table will grow. Add indexes on `(actor, ts)` and `(object_type, ts)` from the start; revisit retention in Phase 10.
- **"Overdue" definition** — define the threshold (e.g. 7 days past `test_end`) as a setting, not a magic number, so leads can tune it.

## 12. Cross-references
- `VAPT_plan.pdf` § *Phase 8 — Dashboards + analytics (2 days)*
- `VAPT_plan.pdf` § *Frontend route map* — `/` and `/admin/audit`.
- `VAPT_plan.pdf` § *Data model (Django)* — `AuditLog`.
- See [INDEX.md](INDEX.md).
