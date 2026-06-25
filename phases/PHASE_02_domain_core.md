# Phase 2 — Domain core: Client / Project / Report (3 days)

## 1. Objective
Stand up the engagement hierarchy that everything else hangs off of: **Client → Project (Engagement) → Report**. Without this phase, there's nowhere for findings, screenshots, CVSS scores, or rendered documents to live. Phase 2 also introduces project membership (lead + members) so per-report permissions can be enforced from this point on.

## 2. Prerequisites
- Phase 0 (dev processes + app skeletons).
- Phase 1 (`User`, roles, JWT, `AuditLog` signals already wired — every mutation here is logged for free).

## 3. Scope — In
- **Models + migrations** for `Client`, `Project`, `Report`.
- **DRF viewsets** + serializers + URL routing for each.
- **Django admin pages** for all three.
- **Project membership** — `Project.lead` (FK User) and `Project.members[]` (M2M User). Permissions on Report read/write enforce membership.
- **Report status flow** — `draft → preview → final`. The `final` status locks editing (server-side validation rejects writes; UI hides edit affordances).
- **React pages**:
  - `/clients` — list (admin / lead).
  - `/clients/:id` — projects under a client.
  - `/projects/:id` — reports under a project.
  - `/reports/:id` — report editor *shell* (tabs filled in by later phases).

## 4. Scope — Out (deferred)
- `Finding` model and editor → Phase 3.
- `SharedReportContext` (the per-report shared data like manpower / standards / "Vulnerable Location") → Phase 6.
- `ReportTemplate` (admin uploads `.docx` templates) → Phase 7.
- Rendering / preview / export → Phase 7.
- Dashboards over this data → Phase 8.

## 5. Files to create / modify
```
backend/
└── apps/
    ├── clients/
    │   ├── models.py          # Client, Project
    │   ├── serializers.py
    │   ├── views.py           # ClientViewSet, ProjectViewSet
    │   ├── permissions.py     # IsProjectMember, etc.
    │   ├── admin.py
    │   └── urls.py
    └── reports/
        ├── models.py          # Report (status enum), no SharedReportContext yet
        ├── serializers.py
        ├── views.py           # ReportViewSet (status transitions, lock-on-final)
        ├── permissions.py
        ├── admin.py
        └── urls.py
frontend/
└── src/
    └── pages/
        ├── Clients/           # /clients, /clients/:id
        ├── Projects/          # /projects/:id
        └── Reports/           # /reports/:id (editor shell with tabs)
```

## 6. Data model slice
From `VAPT_plan.pdf` § *Data model (Django)*:
```
Client     name, code, contact_email, logo
Project    client, name, scope, start_date, end_date, lead, members[]
Report     project, title, report_code, type (CERT-IN OLPST / generic),
           submitter, submitted_on, test_start, test_end,
           testbed_description, contact_person,
           status (draft / preview / final),
           template (FK ReportTemplate)   # FK target arrives in Phase 7
```

Note: `Report.template` is an FK to a model that doesn't exist yet — declare nullable with a forward reference (`'templates_admin.ReportTemplate'`) and resolve it when Phase 7 lands.

## 7. API surface
From `VAPT_plan.pdf` § *Backend API surface (DRF)*:
```
GET/POST/PATCH/DELETE  /api/clients
GET/POST/PATCH/DELETE  /api/projects
GET/POST/PATCH/DELETE  /api/reports
```
Permission rules:
- `GET /api/clients` — admin / lead see all; analysts see only clients of projects they're members of.
- `POST /api/clients` — admin / lead only.
- `POST /api/projects` — admin / lead only; lead must be the assigned `lead` or admin.
- `POST /api/reports` — any project member.
- Mutations on a Report with `status='final'` → 409 Conflict.

## 8. Frontend routes / components
From `VAPT_plan.pdf` § *Frontend route map*:
```
/clients              → list (admin/lead)
/clients/:id          → projects under client
/projects/:id         → reports under project
/reports/:id          → report editor shell
```
Editor shell exposes tab placeholders that later phases fill in:
- `/reports/:id/context` (Phase 6)
- `/reports/:id/findings` (Phase 3)
- `/reports/:id/preview` (Phase 7)
- `/reports/:id/export` (Phase 7)

## 9. External integrations (this phase)
None.

## 10. Acceptance — "Done when"
> A lead can create Client → Project → Report and assign analysts.

Sub-criteria:
- Lead user can `POST /api/clients` → `POST /api/projects` (with themselves as lead, analysts as members) → `POST /api/reports`.
- Analysts assigned to the project can `GET /api/reports/{id}`; analysts NOT assigned get 403.
- Setting `status='final'` on a Report blocks subsequent `PATCH`es.
- Audit log records every create / update / delete with actor + diff.
- React pages render the lists and the report shell with empty tabs.

## 11. Risks & open questions
- **Lead reassignment** — if a project's `lead` is later changed, ensure existing reports they own re-evaluate permissions correctly (they should — the check is membership, not ownership).
- **Cascading deletes** — deleting a Client cascades to Projects and Reports. Decide whether to soft-delete (recommended for an audit-heavy tool) or hard-delete. Plan defaults to hard-delete; revisit if compliance pushes back.

## 12. Cross-references
- `VAPT_plan.pdf` § *Phase 2 — Domain core: Client / Project / Report (3 days)*
- `VAPT_plan.pdf` § *Data model (Django)* — `Client`, `Project`, `Report`.
- `VAPT_plan.pdf` § *Backend API surface (DRF)* — `/api/clients|projects|reports`.
- See [INDEX.md](INDEX.md).
