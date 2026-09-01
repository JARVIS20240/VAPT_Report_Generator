# Phase 9.5 Architecture & Complete Workflow Guide: AI-Assisted Finding Generation via Screenshot OCR

> **Document Version:** 1.0.0  
> **System:** VAPT Central — Enterprise Vulnerability Assessment & Penetration Testing Report Generation Platform  
> **Module Focus:** Phase 9.5 (AI Finding Generation, Optical Character Recognition (OCR), Multi-Provider Failover & Authoritative Enrichment)

---

## Table of Contents
1. [Executive Summary: Platform Evolution (Phases 1 to 9)](#1-executive-summary-platform-evolution-phases-1-to-9)
2. [Why Phase 9.5? The Motivation for AI Image OCR](#2-why-phase-95-the-motivation-for-ai-image-ocr)
3. [Core Principles & Architectural Guarantees](#3-core-principles--architectural-guarantees)
4. [End-to-End Phase 9.5 Workflow Diagram](#4-end-to-end-phase-95-workflow-diagram)
5. [Detailed Technical Pipeline Walkthrough](#5-detailed-technical-pipeline-walkthrough)
   - [Step 1: Frontend Ingestion & Client-Side Validation](#step-1-frontend-ingestion--client-side-validation)
   - [Step 2: Security, Access Control & Rate Limiting](#step-2-security-access-control--rate-limiting)
   - [Step 3: Local Image Validation & Memory Buffer Slicing](#step-3-local-image-validation--memory-buffer-slicing)
   - [Step 4: Local Tesseract OCR Extraction & Preprocessing](#step-4-local-tesseract-ocr-extraction--preprocessing)
   - [Step 5: Privacy Boundary & PII Redaction Engine](#step-5-privacy-boundary--pii-redaction-engine)
   - [Step 6: Jinja2 Prompt Assembly & Context Injection](#step-6-jinja2-prompt-assembly--context-injection)
   - [Step 7: Multi-Provider AI Fallback Engine (HF → Gemini → Groq)](#step-7-multi-provider-ai-fallback-engine-hf--gemini--groq)
   - [Step 8: Defensive JSON Parsing & Output Sanitization](#step-8-defensive-json-parsing--output-sanitization)
   - [Step 9: Authoritative Metadata Validation (CVSS & NVD Enriched)](#step-9-authoritative-metadata-validation-cvss--nvd-enriched)
   - [Step 10: AICall Audit Trail Logging](#step-10-aicall-audit-trail-logging)
   - [Step 11: Frontend Pre-population & Human-in-the-Loop Review](#step-11-frontend-pre-population--human-in-the-loop-review)
   - [Step 12: Evidence Screenshot Captioning Subsystem](#step-12-evidence-screenshot-captioning-subsystem)
6. [Multi-Provider Failover Architecture & Configuration](#6-multi-provider-failover-architecture--configuration)
7. [Directory Structure & Key File Map](#7-directory-structure--key-file-map)
8. [Conclusion & Summary Matrix](#8-conclusion--summary-matrix)

---

## 1. Executive Summary: Platform Evolution (Phases 1 to 9)

The VAPT Central platform was constructed through a disciplined, phased roadmap to transform unstructured technical penetration testing notes into high-assurance, executive-grade compliance and audit reports.

```mermaid
flowchart LR
    P1[Phase 1:<br/>Auth & RBAC] --> P2[Phase 2:<br/>Clients & Projects]
    P2 --> P3[Phase 3:<br/>Reports & Locks]
    P3 --> P4[Phase 4:<br/>Findings Core]
    P4 --> P5[Phase 5:<br/>CVSS & NVD]
    P5 --> P6[Phase 6:<br/>Doc Templates]
    P6 --> P7[Phase 7:<br/>PDF/DOCX Render]
    P7 --> P8[Phase 8:<br/>Ops Dashboard]
    P8 --> P9[Phase 9:<br/>AI Assist Layer]
    P9 --> P95[Phase 9.5:<br/>OCR & Finding Gen]
```

### Phase Breakdown Summary:

* **Phase 1 — Accounts, RBAC & Core Django Foundation (`apps.accounts`):**
  Established role-based access control (Superadmin, Admin, Lead Analyst, Analyst, Client Viewer), JWT token lifecycle management with automated rotation, and multi-tenant project isolation.
* **Phase 2 — Clients, Projects & Scope Management (`apps.clients`):**
  Structured client organizations, penetration testing projects, target environments (Network, Web, API, Mobile, Cloud), and scoped execution boundaries.
* **Phase 3 — Reports Lifecycle & Immutability (`apps.reports`):**
  Engineered report versioning, review stages (`Draft` $\rightarrow$ `Under Review` $\rightarrow$ `Approved` $\rightarrow$ `Final`), and cryptographic immutability locking preventing unauthorized edits post-approval.
* **Phase 4 — Findings Core & Evidence Management (`apps.findings`):**
  Built the core vulnerability database model: title, descriptions, remediation, severity, CWE IDs, CVE mappings, and secure image evidence handling with automatic resizing and format verification.
* **Phase 5 — CVSS v3.1 Engine & NVD/EPSS Enrichment (`apps.cvss`, `apps.enrichment`):**
  Implemented the authoritative CVSS v3.1 scoring algorithm (Base, Temporal, Environmental metrics) and asynchronous external enrichment with NIST National Vulnerability Database (NVD) and Exploit Prediction Scoring System (EPSS).
* **Phase 6 — Template Administration & Dynamic Layouts (`apps.templates_admin`):**
  Created configurable branding, executive summary placeholders, custom disclaimers, and DOCX/HTML template blueprinting.
* **Phase 7 — High-Fidelity Rendering Engine (`apps.render`):**
  Engineered dual-pipeline document generation producing pixel-perfect PDF (via WeasyPrint) and native Word DOCX files with strict visual parity, dynamic tables, severity heatmaps, and evidence screenshots.
* **Phase 8 — Operations & Management Dashboard (`apps.dashboard`):**
  Real-time KPI metrics, finding distribution statistics, overdue report trackers, and team workload analytics.
* **Phase 9 — Privacy-First AI Assist Layer (`apps.ai`):**
  Introduced AI features (remediation recommendations, description polishing, title suggestions, and executive summaries) supported by token-by-token Server-Sent Events (SSE) streaming, strict rate limiting, PII redaction, and `AICall` compliance auditing.

---

## 2. Why Phase 9.5? The Motivation for AI Image OCR

During an active penetration test, analysts spend significant time taking screenshots from tools like **Burp Suite** (HTTP raw requests/responses), **Nmap/Masscan** (open ports & banner leaks), **Browser DevTools** (DOM/Storage inspection), and **Terminal Exploit PoCs** (SQLMap, Metasploit, Bash).

Manually copying and formatting this data into a formal finding (title, description, impact, remediation, CWEs, CVE, and CVSS vector) takes 15–30 minutes per vulnerability.

**Phase 9.5 bridges this gap:**
Instead of typing everything from scratch, the analyst simply **drags and drops 1 to 5 proof-of-concept screenshots** and types brief rough notes. The backend extracts text via local OCR, scrubs all customer PII, generates a high-quality structured vulnerability draft using AI, authoritatively calculates the CVSS score, validates against NVD, and pre-populates the standard finding form for immediate analyst review.

---

## 3. Core Principles & Architectural Guarantees

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       PHASE 9.5 CORE PRINCIPLES                            │
├────────────────────────────────┬────────────────────────────────────────────┤
│ 1. Human-in-the-Loop           │ AI proposes drafts; humans commit findings.│
│                                │ Zero unreviewed data auto-saves to DB.     │
├────────────────────────────────┼────────────────────────────────────────────┤
│ 2. Privacy Boundary            │ Screenshot pixels never leave the server.   │
│                                │ OCR is run locally; PII is masked first.   │
├────────────────────────────────┼────────────────────────────────────────────┤
│ 3. Authoritative Validation    │ LLM does not determine CVSS scores or CVEs.│
│                                │ apps.cvss and apps.enrichment validate all.│
├────────────────────────────────┼────────────────────────────────────────────┤
│ 4. Multi-Provider Resiliency   │ HF Router ──failover──> Gemini ──> Groq.   │
│                                │ Zero user-facing downtime on provider loss.│
├────────────────────────────────┼────────────────────────────────────────────┤
│ 5. Full Audit Governance       │ Every prompt, token count, provider, model,│
│                                │ and latency is logged in AICall table.     │
└────────────────────────────────┴────────────────────────────────────────────┘
```

---

## 4. End-to-End Phase 9.5 Workflow Diagram

```mermaid
sequenceDiagram
    autonumber
    actor Analyst as Security Analyst
    participant UI as Frontend (AIFindingWizard)
    participant API as Django Backend (AIGenerateFindingView)
    participant OCR as Local OCR Engine (Tesseract)
    participant Redact as PII Redaction Engine
    participant LLM as Multi-Provider AI (HF / Gemini / Groq)
    participant Parser as Finding Parser & Schema Validator
    participant CVSS_NVD as Authoritative CVSS & NVD Engines
    participant Audit as AICall Audit DB

    Analyst->>UI: Uploads 1-5 Screenshots + Optional Notes
    UI->>API: POST /api/ai/generate-finding (Multipart Form)
    
    Note over API: 1. Validate permissions, rate limit & report lock
    API->>OCR: Pass validated in-memory image bytes
    OCR->>OCR: Run OpenCV pre-processing & Tesseract OCR
    OCR-->>API: Return structured OCR evidence blocks
    
    API->>Redact: Pass raw prompt with OCR text & notes
    Redact-->>API: Return sanitized text (IPs, emails, domains masked)
    
    API->>LLM: Dispatch structured chat completion request
    Note over LLM: Automatic failover if primary provider fails (HF -> Gemini -> Groq)
    LLM-->>API: Return strict JSON Finding response
    
    API->>Parser: Parse JSON & strip markdown fences
    Parser-->>API: Normalized finding dictionary
    
    API->>CVSS_NVD: Authoritatively compute CVSS 3.1 & verify CVE candidate
    CVSS_NVD-->>API: Validated CVSS vector, base score, severity & valid CVE
    
    API->>Audit: Record AICall (provider, tokens, latency, input_redacted, output)
    API-->>UI: Return HTTP 200 { draft: validated_draft, ai_call_id: id }
    
    UI->>UI: Populate standard FindingForm with AI draft
    Analyst->>UI: Reviews, tweaks fields & clicks "Create Finding"
    UI->>API: POST /api/reports/{id}/findings/ (Final save to DB)
    API-->>UI: Finding permanently created with screenshots linked
```

---

## 5. Detailed Technical Pipeline Walkthrough

### Step 1: Frontend Ingestion & Client-Side Validation
* **Component:** `frontend/src/components/AIFindingWizard.tsx` & `ScreenshotUploader.tsx`
* **Workflow:**
  1. The analyst navigates to `/reports/{id}/findings/new` and clicks the **"✨ Generate with AI"** tab.
  2. The analyst selects or pastes up to **5 images** (PNG, JPEG, WebP; maximum 5MB each) and optional analyst context notes.
  3. The client verifies MIME types and image count before building a `FormData` payload containing:
     - `report_id`: ID of the parent report
     - `analyst_notes`: Plain text analyst observations
     - `screenshots`: Array of binary image files

### Step 2: Security, Access Control & Rate Limiting
* **Location:** `backend/apps/ai/views.py` (`AIGenerateFindingView`)
* **Checks Executed:**
  1. **Authentication:** User must possess a valid Bearer JWT (`IsAuthenticated`).
  2. **Access Control:** User must be an assigned member of the project (`get_report_or_404_for_member`).
  3. **Report Lock Check:** Locked reports reject modifications with HTTP `409 Conflict` (`ReportLocked`).
  4. **Rate Limiting:** Enforces hourly quotas per user (`apps.ai.rate_limit.check_and_increment_rate_limit`) defaulting to 20 calls/hour to prevent API abuse.

### Step 3: Local Image Validation & Memory Buffer Slicing
* **Location:** `backend/apps/findings/services.py` (`validate_and_resize_image`)
* **Operation:**
  1. Opens raw bytes with Python `Pillow` (`PIL.Image`).
  2. Verifies the header magic bytes (rejects SVG, executable blobs, or renamed scripts).
  3. Strips malicious EXIF metadata and limits dimensions to a maximum resolution of $2048 \times 2048$ pixels to maintain fast OCR processing and bounded RAM usage.
  4. Keeps images in memory buffers (`ContentFile`), keeping screenshot processing strictly ephemeral.

### Step 4: Local Tesseract OCR Extraction & Preprocessing
* **Location:** `backend/apps/ai/ocr.py` & `backend/apps/ai/tesseract_config.py`
* **Under the Hood:**
  1. **Tesseract Discovery:** Discovers the Tesseract binary via configured `TESSERACT_CMD` or system `PATH`.
  2. **OpenCV Image Preprocessing:**
     - Converts image to grayscale.
     - Performs adaptive thresholding and contrast normalization to enhance small font text (e.g. terminal output, HTTP headers).
  3. **Structured Data Extraction:** Calls `pytesseract.image_to_data()` to obtain:
     - Full extracted textual lines.
     - Confidence scores per word/block (filtering out noise with confidence $< 30\%$).
     - Bounding boxes and positional line layout.
  4. **Structure Assembly:** Returns a list of dictionary blocks:
     ```python
     [
         {
             "image_index": 1,
             "filename": "burp_sqli_poc.png",
             "text": "POST /api/v1/users/search HTTP/1.1\nHost: target.internal\nPayload: ' OR 1=1--",
             "confidence_avg": 94.2
         }
     ]
     ```

### Step 5: Privacy Boundary & PII Redaction Engine
* **Location:** `backend/apps/ai/redaction.py` (`redact_sensitive_data`)
* **Privacy Rule:** No client IPs, private hostnames, or corporate emails are ever transmitted to external AI providers or logged in plain text.
* **Regex Pipeline:**
  - **IPv4 & IPv6 Addresses:** Replaced with `[REDACTED_IP]` (e.g. `192.168.1.100` $\rightarrow$ `[REDACTED_IP]`).
  - **Domain Names & Hostnames:** Replaced with `[REDACTED_HOSTNAME]` (e.g. `internal.clientbank.com` $\rightarrow$ `[REDACTED_HOSTNAME]`).
  - **Email Addresses:** Replaced with `[REDACTED_EMAIL]` (e.g. `ciso@clientbank.com` $\rightarrow$ `[REDACTED_EMAIL]`).
  - **Auth Tokens / Hashes:** Replaced with `[REDACTED_SECRET]` (JWTs, Bearer tokens, private keys).
* **Guarantees:** The SHA-256 hash of the redacted prompt is computed as `input_hash` for audit identification without storing sensitive customer data.

### Step 6: Jinja2 Prompt Assembly & Context Injection
* **Location:** `backend/apps/ai/prompt_loader.py` & `backend/apps/ai/prompts/generate_finding/v1.j2`
* **Prompt Construction:**
  Combines:
  1. High-level project testing scope (e.g., `"In-scope: *.target.com, Web App API"`).
  2. Structured OCR text from all uploaded images.
  3. Analyst notes and observations.
  4. Strict JSON output instructions with schema constraints (Title, Severity, Description, Impact, Remediation, CWE IDs, CVE candidate, CVSS v3.1 vector string, Vuln URL/Port, Vuln Parameter).

### Step 7: Multi-Provider AI Fallback Engine (HF → Gemini → Groq)
* **Location:** `backend/apps/ai/services/` (`FallbackAIService`)
* **Execution Flow:**
  - **Primary Provider (Hugging Face Router):** Calls Qwen 3/4B models via OpenAI-compatible endpoints.
  - **Automatic Failover:** If Hugging Face returns `402 (Credits Depleted)`, `401 (Auth Error)`, `429 (Rate Limit)`, or times out, the service automatically and invisibly routes the request to **Google Gemini** (`gemini-3.5-flash`).
  - **Secondary Failover:** If Gemini is unavailable, it cascades to **Groq Cloud** (`qwen/qwen3.8-27b`).
  - The caller view receives a unified `ChatResponse` containing the generated text, latency, token metrics, and the identity of the successful provider.

```mermaid
graph TD
    Request([AI Finding Generation Request]) --> Primary{Hugging Face Router}
    Primary -->|200 OK| Success([Return ChatResponse])
    Primary -->|402 Depleted / 401 / 429 / Timeout| Fallback1{Google Gemini 3.5 Flash}
    Fallback1 -->|200 OK| Success
    Fallback1 -->|Unavailable / Exceeded| Fallback2{Groq Cloud API}
    Fallback2 -->|200 OK| Success
    Fallback2 -->|All Failed| Error([RuntimeError: All AI Providers Failed])
```

### Step 8: Defensive JSON Parsing & Output Sanitization
* **Location:** `backend/apps/ai/finding_parser.py` (`parse_generate_finding_response`)
* **Resilience Measures:**
  - **Markdown Fence Stripping:** Safely strips surrounding ` ```json ... ``` ` or stray backticks.
  - **JSON Recovery:** Locates outermost `{` and `}` boundaries in case of prepended/appended conversational text.
  - **Schema Normalization:** Enforces typed fields:
    - `name` / `title` (String, max 255 chars)
    - `description` (Detailed markdown text)
    - `recommendations` (Actionable remediation steps)
    - `cwe_ids` (List of normalized strings, e.g. `["CWE-89"]`)
    - `cve_id` (String candidate, e.g. `"CVE-2023-34362"`)
    - `cvss_v3_vector` (String vector, e.g. `"CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"`)

### Step 9: Authoritative Metadata Validation (CVSS & NVD Reconciliation)
* **Location:** `backend/apps/ai/finding_validation.py` (`validate_finding_metadata`)
* **Guiding Rule:** **The LLM *proposes* CVE/CVSS metadata. NVD enrichment and the CVSS engine provide the authoritative validation and calculation.** A mathematically valid CVSS vector is not automatically a semantically correct CVSS assessment.

* **Decision Tree (Phase 9.5 hardened):**

  ```
  LLM proposes CVE candidate + CVSS vector candidate
       ↓
  NVD validates CVE (apps.enrichment.services_nvd)
       ↓
  Does NVD provide a CVSS v3.1 vector for this CVE?
  ├── YES → authoritative NVD vector REPLACES the LLM vector
  │         score calculated by CVSS engine from NVD vector
  │         (example: LLM proposes 9.8 Critical for CVE-2016-2107;
  │          NVD says 5.9 Medium → final result is 5.9 Medium)
  └── NO  → LLM candidate vector is passed to CVSS engine
            (score always calculated by engine, never from LLM's numeric field)
       ↓
  apps.cvss.services calculates the final score
       ↓
  Severity derived mathematically from score (never from LLM severity string)
  ```

  ```
  ┌────────────────────────────────────────────────────────────────────────┐
  │              AUTHORITATIVE VALIDATION PIPELINE (Phase 9.5 Fix)         │
  ├───────────────────────────────┬────────────────────────────────────────┤
  │ CVE Candidate Validation      │ LLM CVE candidate is queried via       │
  │                               │ apps.enrichment.services_nvd (NVD).   │
  │                               │ Invalid/fabricated CVEs are cleared.  │
  │                               │ NVD CWEs replace AI-proposed CWEs.    │
  ├───────────────────────────────┼────────────────────────────────────────┤
  │ NVD CVSS Precedence           │ When NVD provides a CVSS v3.1 vector, │
  │ (KEY FIX)                     │ it REPLACES the LLM-proposed vector.  │
  │                               │ This prevents incorrect AI scores      │
  │                               │ from being accepted as authoritative. │
  ├───────────────────────────────┼────────────────────────────────────────┤
  │ CVSS Score Calculation        │ apps.cvss.services ALWAYS calculates  │
  │                               │ the score from the final accepted      │
  │                               │ vector. LLM numeric scores are never  │
  │                               │ trusted or preserved.                 │
  ├───────────────────────────────┼────────────────────────────────────────┤
  │ Severity Derivation           │ Severity bucket (Critical/High/Medium/│
  │                               │ Low/Info) is derived mathematically   │
  │                               │ from the final calculated score.      │
  │                               │ LLM severity strings are discarded.  │
  └───────────────────────────────┴────────────────────────────────────────┘
  ```

### Step 10: AICall Audit Trail Logging
* **Location:** `backend/apps/ai/models.py` (`AICall`)
* **Compliance Record:**
  An immutable `AICall` entry is created with:
  - `actor`: Requesting user
  - `feature`: `"generate_finding"`
  - `provider`: Resolved provider (`"huggingface"`, `"gemini"`, or `"groq"`)
  - `model`: Exact model name used (e.g. `"gemini-3.5-flash"`)
  - `prompt_version`: `"v1"`
  - `input_hash`: SHA-256 hash of the redacted input
  - `input_redacted`: Scrubbed prompt sent to the LLM
  - `output`: Complete raw response from the LLM
  - `tokens_in` / `tokens_out`: Token consumption statistics
  - `latency_ms`: Total execution time in milliseconds
  - `succeeded`: `True` / `False`

### Step 11: Frontend Pre-population & Human-in-the-Loop Review
* **Location:** `frontend/src/components/FindingForm.tsx` & `AIFindingWizard.tsx`
* **Interaction:**
  1. The API responds with `{ draft: {...}, ai_call_id: 42 }`.
  2. The UI automatically switches from the Wizard view to the standard `FindingForm`.
  3. Every form field (Title, Severity, Description, Remediation, CVSS vector, CWE, CVE, Vuln Path) is pre-filled with the AI proposal.
  4. The uploaded screenshots are automatically transferred to the finding's **Screenshot Gallery** ready for persistence.
  5. The analyst reviews, edits, and explicitly clicks **"Create finding"**.
  6. The standard API `POST /api/reports/{id}/findings/` saves the verified finding to PostgreSQL.

### Step 12: Evidence Screenshot Captioning Subsystem
* **Location:** `backend/apps/ai/caption.py` & `backend/apps/ai/views.py` (`AIGenerateCaptionView`)
* **Purpose:** Allows generating concise, evidence-grounded captions (under 300 characters) for individual screenshots attached to a finding.
* **Mechanism:**
  - Extracts OCR text from the specific screenshot.
  - Passes the OCR evidence + finding context to the AI model.
  - Validates constraints: single paragraph, no markdown headings, no bullet lists, strict length limit $\le 300$ chars.
  - Automatically fills the caption input under the screenshot preview.

---

## 6. Multi-Provider Failover Architecture & Configuration

The AI layer supports three distinct providers configured via `.env`:

```env
# --- Primary Provider: Hugging Face Router ---
HF_TOKEN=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

# --- Secondary Fallback Provider: Google Gemini ---
GEMINI_API_KEY=AQ.Ab8RN6KITH8gioDrN43oQZ0C4nPZA_tEUivj2no_f2JN4BnENA
GEMINI_MODEL=gemini-3.5-flash

# --- Tertiary Fallback Provider: Groq Cloud ---
# GROQ_API_KEY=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
# GROQ_MODEL=qwen/qwen3.8-27b

# --- Active Strategy ---
AI_PROVIDER=fallback
```

### Provider Matrix:

| Provider | Endpoint Type | Default Model | Typical Latency | Key Strengths |
| :--- | :--- | :--- | :--- | :--- |
| **Hugging Face Router** | OpenAI Compatible | `Qwen/Qwen3-4B-Instruct-2507` | 1500–2500ms | Open-weights, self-hostable |
| **Google Gemini** | OpenAI Compatible | `gemini-3.5-flash` | 600–1100ms | Extremely high throughput, rich context window |
| **Groq Cloud** | OpenAI Compatible | `qwen/qwen3.8-27b` | 300–600ms | Ultra-low latency inference via LPUs |

---

## 7. Directory Structure & Key File Map

```
VAPT Report Generator/
├── backend/
│   ├── apps/
│   │   ├── ai/
│   │   │   ├── services/
│   │   │   │   ├── base.py               # Provider-agnostic AIService ABC & ChatResponse
│   │   │   │   ├── fallback.py           # Multi-provider automatic failover engine
│   │   │   │   ├── gemini.py             # Google Gemini OpenAI-compatible client
│   │   │   │   ├── groq.py               # Groq Cloud high-speed inference client
│   │   │   │   ├── huggingface.py        # Hugging Face Router client
│   │   │   │   └── __init__.py           # get_ai_service() provider resolution factory
│   │   │   ├── prompts/
│   │   │   │   └── generate_finding/
│   │   │   │       └── v1.j2             # Finding generation prompt template
│   │   │   ├── caption.py                # Screenshot captioning engine & validation
│   │   │   ├── finding_parser.py         # JSON schema parser & markdown fence stripper
│   │   │   ├── finding_validation.py     # Authoritative CVSS & NVD verification pipeline
│   │   │   ├── models.py                 # AICall governance & audit logging model
│   │   │   ├── ocr.py                    # Local Tesseract OCR & image pre-processing
│   │   │   ├── redaction.py              # PII scrubbing engine (IPs, emails, domains)
│   │   │   ├── rate_limit.py             # User hourly rate limiting
│   │   │   ├── views.py                  # AIGenerateFindingView & AIGenerateCaptionView
│   │   │   └── tests_*.py                # 241 unit, integration & failover tests
│   │   ├── cvss/services.py              # Authoritative CVSS v3.1 mathematical engine
│   │   └── enrichment/services_nvd.py    # NIST NVD official CVE lookup engine
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── AIFindingWizard.tsx       # AI Finding Generation modal & wizard
│   │   │   ├── FindingForm.tsx           # Standard Finding entry form with AI prefill
│   │   │   └── ScreenshotUploader.tsx    # Screenshot dropzone & caption triggers
│   │   ├── lib/
│   │   │   └── ai.ts                     # API client for /api/ai/generate-finding
│   │   └── pages/
│   │       └── Reports/Findings/New.tsx  # New Finding page with AI/Manual toggle
└── Flow of Phase 09.5.md                 # This architecture & workflow reference document
```

---

## 8. Conclusion & Summary Matrix

Phase 9.5 upgrades the VAPT Report Generator from a manual reporting platform to an **AI-augmented security engineering suite**. 

By coupling **local OCR extraction**, **strict PII redaction**, **multi-provider failover resiliency**, and **authoritative mathematical validation**, the system eliminates repetitive drafting overhead while preserving **100% human oversight, data privacy, and CVSS mathematical integrity**.
