# Phase 1 — Auth + RBAC + user admin (2–3 days)

## 1. Objective
Bring real users into the app. Ship JWT-based email/password login, an admin-managed user lifecycle (no self-signup), four roles (Admin / Team Lead / Analyst / Viewer), role-gated React routes, and the audit-log scaffolding every later mutation will plug into. After this phase, every later phase can assume a request has an authenticated user with a known role.

## 2. Prerequisites
- Phase 0 complete — repo, dev processes (api / worker / web), and `/api/health` working natively.
- Decision (already locked in by user): Email + password (JWT) with admin-managed accounts, RBAC = Admin / Team Lead / Analyst / Viewer.

## 3. Scope — In
- **Custom `User` model** with a `role` enum field (`admin` / `lead` / `analyst` / `viewer`).
- **JWT auth** via `djangorestframework-simplejwt` — access + refresh tokens.
- DRF endpoints `POST /api/auth/login`, `POST /api/auth/refresh`, `GET /api/me`.
- **Admin-only user management**:
  - `POST /api/users` create user.
  - `GET /api/users` list.
  - `PATCH /api/users/{id}` change role / disable.
  - Django admin pages also work (admins can create users from `/admin/`).
- **React `AuthProvider`** that:
  - Stores tokens (refresh in `httpOnly` cookie or memory + access in memory).
  - Refreshes access token on 401.
  - Exposes `useAuth()` with `{ user, role, login, logout }`.
- **Protected routes** + **role-gated routes** (e.g. `/admin/*` requires `role === 'admin'`).
- **Admin user-management page** at `/admin/users` (create / disable / change role).
- **Audit-log scaffolding** (`apps/audit/`):
  - `AuditLog` model with `actor`, `action`, `object`, `before`, `after`, `ts`.
  - Django signal handlers (`post_save`, `post_delete`) that write to it.
  - Wired now so every later phase's mutations are logged automatically.

## 4. Scope — Out (deferred)
- Per-project membership permissions (a Lead must be a member of a Project to write its Reports) → Phase 2.
- Audit log *viewer* UI page → Phase 8 (admin dashboard).
- 2FA / SSO / SAML — non-goals for v1.
- Self-signup or password reset email flows — not in v1 (admins reset passwords manually for now).
- Auth rate limiting at nginx → Phase 10.

## 5. Files to create / modify
```
backend/
└── apps/
    ├── accounts/
    │   ├── models.py          # User (custom), Role enum
    │   ├── serializers.py     # UserSerializer, LoginSerializer
    │   ├── views.py           # LoginView, MeView, UsersViewSet
    │   ├── permissions.py     # IsAdmin, IsLeadOrAdmin, etc.
    │   ├── urls.py
    │   └── admin.py
    └── audit/
        ├── models.py          # AuditLog
        ├── signals.py         # post_save / post_delete handlers
        └── apps.py            # connect signals on ready()
backend/vapt_central/
├── settings/base.py           # AUTH_USER_MODEL, simplejwt config
└── urls.py                    # include accounts.urls
frontend/
└── src/
    ├── lib/
    │   ├── api.ts             # axios/fetch client with refresh interceptor
    │   └── auth.tsx           # AuthProvider, useAuth(), <ProtectedRoute>
    ├── router.tsx             # add role-gated route guards
    └── pages/
        ├── Login/             # /login
        └── Admin/Users/       # /admin/users
```

## 6. Data model slice
From `VAPT_plan.pdf` § *Data model (Django)*:
```
User       (custom, role: admin / lead / analyst / viewer)
AuditLog   actor, action, object, before, after, ts
```

## 7. API surface
From `VAPT_plan.pdf` § *Backend API surface (DRF)*:
```
POST   /api/auth/login        email + password  →  access + refresh JWT
POST   /api/auth/refresh
GET    /api/me

# Admin-only
POST   /api/users             create user (admin)
GET    /api/users
PATCH  /api/users/{id}
```

## 8. Frontend routes / components
- `/login` — login form.
- `/admin/users` — user management (admin only).
- Top-level routes guarded by `<ProtectedRoute>` (any authenticated user) or `<RoleGate roles={['admin']}>`.

## 9. External integrations (this phase)
None.

## 10. Acceptance — "Done when"
> Admin can create an Analyst user; that user logs in and can only see analyst-scoped pages.

Sub-criteria:
- `POST /api/auth/login` with valid creds returns `{ access, refresh }`; with bad creds returns 401.
- `GET /api/me` with the access token returns `{ id, email, role, ... }`.
- Refresh interceptor on the frontend transparently retries a request after 401.
- An Analyst hitting `/admin/users` is redirected (no flash of admin UI).
- A row appears in `AuditLog` whenever a User is created, role-changed, or disabled.

## 11. Risks & open questions
- **Token storage trade-off** — refresh in `httpOnly` cookie is more secure but complicates CSRF; refresh in memory survives only the tab. Plan defaults to a sensible choice; document in code.
- **Audit log volume** — once Phase 2+ mutations land, the table grows fast. Consider a retention policy (e.g. 1 year) before Phase 10.

## 12. Cross-references
- `VAPT_plan.pdf` § *Phase 1 — Auth + RBAC + user admin (2–3 days)*
- `VAPT_plan.pdf` § *User decisions (locked in)* — auth + RBAC decisions.
- `VAPT_plan.pdf` § *Data model (Django)* — `User`, `AuditLog`.
- See [INDEX.md](INDEX.md) for cross-cutting references.
