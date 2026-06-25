# Phase 9 — AI Assist Layer (v1 Tier 1) (4–5 days)

## 1. Objective
Eliminate the three biggest writing chores in a VAPT report: turning rough analyst notes into professional prose, drafting recommendations from a finding's description + CVE / CWE context, and writing the executive summary from all findings in a report. Provider-agnostic by design: default `Ollama` (self-hosted on the host machine, nothing leaves the network) for client-confidential engagements; `Anthropic Claude` or `Google Gemini` selectable per deployment for higher-quality output. Every cloud call passes through a redaction layer first.

> Detailed design lives in `AI_FEATURES.md`. This phase ships the three Tier 1 features.

## 2. Prerequisites
- Phase 3 — `Finding` (description, recommendations) populated.
- Phase 6 — `SharedReportContext` (executive summary slot).
- Phase 1 — `User` + audit-log scaffolding (extends here with `AICall`).

## 3. Scope — In
- **New Django app `apps/ai/`** with the layered structure:
  - `services/base.py` — `AIService` interface (`chat`, `stream`, `embed`).
  - `services/ollama.py`, `services/claude.py`, `services/gemini.py` — provider implementations.
  - `prompts/` — versioned prompt templates: `recommendations.v1.md`, `polish_description.v1.md`, `executive_summary.v1.md`.
  - `models.py` — `AICall` audit log.
  - `tasks.py` — Celery tasks (streaming via SSE / chunked responses).
  - `views.py` — DRF endpoints (rate-limited per user via `AI_RATE_LIMIT_PER_HOUR`).
- **Native Ollama install** — install Ollama on the host (`brew install ollama` on macOS / `curl -fsSL https://ollama.com/install.sh | sh` on Linux), pull the chosen model with `ollama pull <model>`, and run it as a systemd unit (Linux) or `brew services start ollama` (macOS dev). Default model: a 7–8B instruct model — exact pick at install time based on hardware. App talks to it on `http://127.0.0.1:11434`.
- **Settings** — env vars: `AI_PROVIDER` (`ollama`|`claude`|`gemini`|`disabled`), `AI_MODEL`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `AI_RATE_LIMIT_PER_HOUR`.
- **Pre-call redaction layer** (regex-based) — when `AI_PROVIDER` is a cloud provider, raw IPs / hostnames / emails are masked before leaving the network. The redacted prompt is stored on `AICall.input_redacted` for audit.
- **Frontend `<AIAssist />` component** — single button + streaming output panel, reused in three places:
  1. Finding form → "Generate recommendations" (Tier 1 #1).
  2. Finding form Description field → "Polish my notes" (Tier 1 #2).
  3. Report Context page → "Generate executive summary" (Tier 1 #3).
- Output streams into the field as editable text. Analyst clicks **Keep** or **Discard** — `AICall.accepted` records the choice.
- **Audit log entry on every AI call** — input hash, output, accepted, tokens in/out, latency.

## 4. Scope — Out (deferred to Tier 2/3 in `AI_FEATURES.md`)
- Whole-finding generation from a screenshot ("here's a screenshot of a vulnerable response — write the finding").
- Cross-engagement vulnerability deduplication or trend analysis.
- Auto-suggest CVSS vector from description.
- Embedding-based semantic search over past findings.

## 5. Files to create / modify
```
backend/
└── apps/
    └── ai/
        ├── services/
        │   ├── base.py            # AIService interface
        │   ├── ollama.py
        │   ├── claude.py
        │   └── gemini.py
        ├── prompts/
        │   ├── recommendations.v1.md
        │   ├── polish_description.v1.md
        │   └── executive_summary.v1.md
        ├── redaction.py           # IP / hostname / email regex scrub
        ├── models.py              # AICall
        ├── tasks.py               # streaming Celery tasks
        ├── views.py               # /api/ai/* endpoints, SSE responses
        ├── permissions.py         # rate limit per user/hour
        ├── admin.py               # /admin/ai-calls (also see /admin/audit alignment)
        └── urls.py
backend/vapt_central/settings/base.py   # AI_PROVIDER, AI_MODEL, *_API_KEY, AI_RATE_LIMIT_PER_HOUR
scripts/install_ollama.sh               # one-shot install + model pull (idempotent)
infra/systemd/ollama.service            # production unit (created in Phase 10 alongside other systemd units)
AI_FEATURES.md                           # full AI roadmap (referenced by source plan; create here)
frontend/
└── src/
    └── components/AIAssist/
        ├── index.tsx               # button + streaming panel
        ├── streaming.ts            # SSE consumer
        └── KeepDiscard.tsx         # accept/reject UX
        # mounted inside FindingForm (Recommendations + Description) and ContextTab (Exec Summary)
```

## 6. Data model slice
From `VAPT_plan.pdf` § *Data model (Django)*:
```
AICall   actor, feature (recommendations / polish / exec_summary),
         provider (ollama / claude / gemini), model, prompt_version,
         input_hash, input_redacted, output, accepted (bool),
         tokens_in, tokens_out, latency_ms, ts
```

## 7. API surface
From `VAPT_plan.pdf` § *Backend API surface (DRF)*:
```
# AI Assist (v1 — Tier 1 features)
POST   /api/ai/recommendations            { finding_id }              → streamed recommendations text
POST   /api/ai/polish-description         { finding_id, raw_text }    → streamed polished prose
POST   /api/ai/executive-summary          { report_id }               → streamed exec summary blocks
GET    /api/ai/status                                                  → { provider, model, healthy }
GET    /api/ai/calls?finding_id=...                                    → audit history (admin/lead)
```

## 8. Frontend routes / components
- No new top-level routes — `<AIAssist />` is mounted inside existing pages:
  - `/reports/:id/findings/:fid` — recommendations + polish description buttons.
  - `/reports/:id/context` — generate executive summary button.
- `/admin/ai-calls` (or extend `/admin/audit` with a feature filter) — admin viewer of AI call history.

## 9. External integrations (this phase)
- **Ollama** — self-hosted on the host machine (no container). Default 7–8B instruct model. Endpoint: `http://127.0.0.1:11434`.
- **Anthropic Claude API** — when `AI_PROVIDER=claude`, requires `ANTHROPIC_API_KEY`.
- **Google Gemini API** — when `AI_PROVIDER=gemini`, requires `GEMINI_API_KEY`.

## 10. Acceptance — "Done when"
> With `AI_PROVIDER=ollama`, all three buttons produce sensible streamed text in under 15 s on a CPU-only dev machine; switching to `AI_PROVIDER=claude` or `AI_PROVIDER=gemini` works without code changes; every call appears in `/admin/ai-calls`.

Sub-criteria:
- "Polish my notes" — paste rough bullets, output reads as professional prose, analyst can Keep/Discard.
- "Generate recommendations" — uses CVE/CWE/CVSS context from the finding to produce remediation steps.
- "Generate executive summary" — pulls every finding in the report, returns a multi-block summary that fits the CERT-IN exec-summary slot.
- Switching `AI_PROVIDER` env var and restarting requires zero code changes — interface is the same.
- A cloud-provider call shows masked IPs / hostnames / emails in `AICall.input_redacted`.
- Per-user rate limit (`AI_RATE_LIMIT_PER_HOUR`) returns 429 cleanly when exceeded.

## 11. Risks & open questions
- **Risk #7 — AI data privacy.** VAPT findings contain client IPs, hostnames, credentials. Default provider is self-hosted Ollama so nothing leaves the network; Claude / Gemini paths add the redaction layer plus a per-engagement opt-in toggle. Detailed mitigation in `AI_FEATURES.md`. **Implementation note:** redaction is regex-based — verify against a fixture of "real-looking" findings before shipping.
- **Risk #8 — AI output quality on a small local model.** A 7–8B Ollama model produces "good enough" recommendations but loses to frontier models on nuance. The provider-agnostic design lets the team upgrade to a 70B local model (if GPU is available) or to Claude / Gemini without rewriting features.
- **Streaming over Celery** — DRF streaming responses are tricky with Celery; common pattern is SSE over a Redis pub/sub channel keyed by task id. Decide pattern before implementation.
- **Prompt versioning** — every prompt change bumps the `vN` filename; `AICall.prompt_version` records which one ran. Don't edit prompts in place.

## 12. Cross-references
- `VAPT_plan.pdf` § *Phase 9 — AI Assist Layer (v1 Tier 1) (4–5 days)*
- `VAPT_plan.pdf` § *Goals* — describes AI Assist v1 with provider-agnostic design.
- `VAPT_plan.pdf` § *Data model (Django)* — `AICall`.
- `AI_FEATURES.md` — full AI roadmap and detailed design (created in this phase).
- See [INDEX.md](INDEX.md).
