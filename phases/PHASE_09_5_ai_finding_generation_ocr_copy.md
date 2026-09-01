# PHASE 9.5 — AI-Assisted Finding Generation using Screenshot OCR

> **Status:** ARCHITECTURE & IMPLEMENTATION PLAN — DO NOT IMPLEMENT YET (DOCUMENTATION ONLY)
> **Target Version:** Phase 9.5
> **Scope:** AI-Assisted Single Finding Generation from Screenshots + Analyst Notes with OCR & Validation

---

## 1. Executive Summary & Objective

In modern penetration testing workflows, security analysts frequently capture screenshots from tools such as Burp Suite (HTTP requests/responses), Nmap/Masscan terminal outputs, browser developer consoles, or vulnerability scanners. 

**Phase 9.5** introduces an **AI-Assisted Finding Draft Creation mode** within the existing `FindingForm` workflow:
1. The analyst uploads **1 to 5 screenshots** (and optionally provides rough notes / context).
2. The backend performs **local OCR text extraction** using the Tesseract OCR engine with OpenCV image preprocessing.
3. The extracted text and analyst notes are passed through our **redaction pipeline** to mask sensitive customer data (IPs, emails, hostnames).
4. A dedicated LLM prompt analyzes the structured evidence and produces a **strict JSON finding candidate**.
5. The backend validates and enriches the candidate:
   - **CVE Candidate Validation:** Validated against the **existing NVD enrichment service** (`apps.enrichment.services_nvd`).
   - **CVSS Vector Calculation & Severity Derivation:** Authoritatively computed via the **existing CVSS calculator** (`apps.cvss.services`).
6. The resulting finding draft is returned to the frontend and **pre-populates the existing `FindingForm`**.
7. The analyst reviews, adjusts, and explicitly clicks **"Create finding"** or **"Save"**. No unreviewed data is ever auto-committed into the database.

---

## 2. Core Constraints & Guiding Principles

### 2.1 Human-in-the-Loop & No Auto-Commit
- The AI endpoint only generates a draft proposal. The analyst retains 100% control over reviewing, modifying, and saving the finding.
- The AI generation endpoint (`POST /api/ai/generate-finding`) must **NOT** directly create the final `Finding` database row.
- The existing Finding creation API (`POST /api/reports/{id}/findings/`) remains the sole authoritative persistence path.

### 2.2 Preservation of the Default Manual Flow
- The manual `FindingForm` creation path remains the default, unchanged workflow.
- Phase 9.5 introduces a clear mode toggle on the New Finding page:
  - **[ ✍️ Manual Entry ]** (Default)
  - **[ ✨ Generate with AI ]** (Assisted Draft Mode)
- Single finding scope only: bulk / batch generation is explicitly deferred to future phases.

### 2.3 Analyst Evidence vs. AI Interpretation
- **Analyst-Provided Facts:** User-provided, authoritative context and confirmed test observations.
- **OCR-Extracted Text:** Purely visible character extraction from tool outputs. OCR answers *"What text is visible?"* but does *not* determine whether a vulnerability exists or its true risk.
- **AI-Generated Interpretation:** Analytical synthesis based on the provided evidence.
- **Rule:** AI must **not** strengthen an observation beyond what the supplied evidence demonstrates.
  - *Example:* If the analyst note states `"Successfully executed whoami"`, the AI must **NOT** extrapolate this to `"Complete system compromise with administrative takeover"` unless the supplied evidence explicitly establishes that claim.

### 2.4 Authoritative Validation Engines (No Duplication)
- **CVE Identification (Candidate, then Validation):**
  - The LLM is allowed to propose a CVE candidate, but the LLM is **NOT** an authoritative CVE source.
  - Every CVE candidate must be validated through the **existing NVD enrichment service** (`apps.enrichment.services_nvd`) before it can populate the final CVE field.
  - Invalid, nonexistent, malformed, or unvalidated CVE candidates must be discarded (set to `""`).
  - The system must never invent or trust a fabricated CVE.
  - If no CVE can be validated confidently, leave the CVE field empty and allow analyst review.
  - No second CVE database will be created.
- **CVSS Calculator is Authoritative:**
  - The LLM-generated numeric severity is advisory only.
  - Never trust an LLM-generated numeric CVSS score directly.
  - If a CVSS v3.1 vector is suggested, validate it with the **existing CVSS service** (`apps.cvss.services`).
  - The existing CVSS calculator is authoritative. Severity must be derived from the calculated CVSS result.
  - If the vector is invalid or required metrics are unavailable, leave the CVSS fields incomplete rather than inventing values.
  - The analyst can correct or complete CVSS information in the existing `FindingForm`.
  - No second CVSS engine will be created.
- **No Duplicate Subsystems:** Reuses existing rate limiting (`apps.ai.rate_limit`), redaction (`apps.ai.redaction`), audit logging (`apps.ai.models.AICall`), and image sanitization (`apps.findings.services.validate_and_resize_image`).

### 2.5 Privacy Boundary & Ephemeral Screenshot Processing
- **Local OCR Execution:** Screenshot image bytes are processed locally for OCR extraction and are **never** transmitted to external AI providers.
- **Redaction Before Transmission:** All OCR text and analyst notes must pass through `redact_sensitive_data()` before being sent to the AI model or logged in `AICall`.
- **Raw OCR Privacy:** Raw OCR output must **NOT** be persisted in `AICall` and must **NOT** be sent to the external provider. `AICall.input_redacted` stores only the redacted prompt, and `AICall.input_hash` is its SHA-256 hash. Do not introduce a `raw_ocr` field solely for AI auditing.
- **Ephemeral Storage:** During AI generation, uploaded screenshots are handled in temporary/in-memory buffers. If the analyst cancels or discards the draft, no permanent files remain. Screenshots are only saved to `MEDIA_ROOT` as `FindingScreenshot` records when the analyst explicitly creates the finding.

### 2.6 Image Description / Vision Scope (Phase 9.5 v1)
- **OCR vs. Vision Understanding:**
  - **OCR:** Answers *"What text is visible in this screenshot?"* (Mandatory in Phase 9.5).
  - **Vision/Image Understanding:** Answers *"What does the screenshot appear to demonstrate?"* (Optional / Deferred).
- **Text Model Compatibility:** The first implementation works strictly with OCR text + analyst notes using the existing text-based language model (`Qwen/Qwen3-4B-Instruct-2507:nscale`).
- Do **NOT** assume the current Hugging Face model supports direct image inputs, and do **NOT** send screenshots directly to a provider that cannot process images.
- Multi-modal vision analysis will only be introduced if provider/model support is verified in a future phase.

---

## 3. End-to-End Architecture & Workflow

```
┌───────────────────────────────────────────────────────────────────────────────────┐
│                                  USER / ANALYST                                   │
└─────────────────────────────────────────┬─────────────────────────────────────────┘
                                          │ 1. Clicks "Generate with AI" on New Finding
                                          │    Uploads 1-5 Screenshots + Notes
                                          ▼
┌───────────────────────────────────────────────────────────────────────────────────┐
│                         FRONTEND: FindingNewPage / AIFindingWizard                │
│  - Client-side file validation (PNG/JPEG, <= 5MB)                                 │
│  - Multi-part POST /api/ai/generate-finding                                       │
└─────────────────────────────────────────┬─────────────────────────────────────────┘
                                          │ 2. Multipart Form Request
                                          ▼
┌───────────────────────────────────────────────────────────────────────────────────┐
│                      BACKEND: AIGenerateFindingView (Django)                      │
│                                                                                   │
│  1. Check User Hourly Rate Limit (apps.ai.rate_limit)                             │
│  2. Verify Report Existence & Project Membership                                  │
│  3. Verify Report is not locked (status != final)                                 │
│  4. Validate images using existing validate_and_resize_image()                     │
│                                                                                   │
│  [ Step A: Local OCR Extraction Layer ]                                           │
│  - Verify Tesseract OCR binary availability via TESSERACT_CMD                     │
│  - Preprocess images with OpenCV (grayscale, adaptive threshold, de-noise)        │
│  - Run pytesseract on each image -> structured evidence mapping                   │
│                                                                                   │
│  [ Step B: Context Assembly & Redaction Boundary ]                                │
│  - Load Jinja2 prompt: generate_finding.v1.md                                     │
│  - Assemble context (OCR text snippets, analyst notes, report scope/context)      │
│  - Apply redact_sensitive_data() to mask IPs, hostnames, emails                   │
│                                                                                   │
│  [ Step C: LLM Inference (Text Model) ]                                           │
│  - Call HuggingFaceAIService.chat() with low temperature (0.2 - 0.3)              │
│  - Expect strict structured JSON response containing finding candidate fields     │
│                                                                                   │
│  [ Step D: Parsing & Validation Pipeline ]                                        │
│  - Extract JSON object from LLM response                                          │
│  - Normalize fields (title, description, recommendations, etc.)                   │
│  - CVE Candidate Validation:                                                      │
│    Evidence -> LLM proposes CVE candidate -> Existing NVD/CVE enrichment         │
│    validation -> Validated CVE -> Populate final finding draft                    │
│    (Invalid/unverified candidate -> discarded, set to "")                         │
│  - CVSS Vector Validation & Calculation:                                          │
│    LLM -> Optional CVSS v3.1 vector suggestion -> Existing CVSS parser/          │
│    calculator -> Calculated score -> Calculated severity -> Finding draft         │
│    (Invalid/missing vector -> discarded, leave for analyst manual input)          │
│                                                                                   │
│  [ Step E: Audit Logging (AICall Lifecycle) ]                                     │
│  - Finalize generation result with validated findings                             │
│  - Create AICall record (feature="generate_finding", report=report)               │
│  - Store redacted prompt (input_redacted) & SHA-256 hash (input_hash)             │
│  - Store LLM response (output), latency_ms, token counts                          │
│  - finding remains NULL (finding not yet created)                                 │
│  - accepted remains NULL until user finalizes finding                             │
│                                                                                   │
│  [ Step F: Return Draft Response ]                                                │
│  - Return JSON { draft: {...}, ai_call_id: ... }                                  │
└─────────────────────────────────────────┬─────────────────────────────────────────┘
                                          │ 3. Returns Structured Finding Draft
                                          ▼
┌───────────────────────────────────────────────────────────────────────────────────┐
│                     FRONTEND: FindingForm (Pre-filled State)                      │
│  - Switches to FindingForm with pre-filled state:                                 │
│    * Title / Name                                                                 │
│    * Severity & CVSS Vector / Base Score (Authoritatively calculated)             │
│    * Description (Markdown)                                                       │
│    * Recommendations (Actionable Remediation)                                     │
│    * Vulnerable Path / URL & Parameter                                            │
│    * CVE ID (Validated only) & CWE IDs                                            │
│    * References & Observations                                                    │
│  - Analyst inspects, adjusts CVSS or wording                                      │
│  - Analyst clicks "Create finding" (POST /api/reports/{id}/findings/)             │
│  - Optional: Uploaded screenshots are persisted as FindingScreenshot PoC rows     │
└───────────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Detailed Component Specifications

### 4.1 OCR Extraction Layer & Dependencies (`backend/apps/ai/ocr.py`)

#### Dependency Architecture:
It is critical to distinguish between the Python library and the system binary:
- **Python Dependency:** `pytesseract>=0.3.13` (Python wrapper).
- **System Dependency:** Tesseract OCR Engine 5.x executable (must be installed separately on host/container).
- **Configuration Setting:** `TESSERACT_CMD` in Django settings (read from `.env`).
  - Windows default: `C:\Program Files\Tesseract-OCR\tesseract.exe` (configurable per environment).
  - Linux/Container default: `/usr/bin/tesseract` or system PATH.
- **Graceful Error Handling:** If the Tesseract binary is missing, misconfigured, or fails to execute, the application must catch the exception and return a descriptive configuration error (`500` or `503` with actionable message), rather than crashing.

#### Image Preprocessing & Evidence Structure:
Cybersecurity tool screenshots often contain high-contrast dark themes (e.g. Burp Suite Dark, terminal consoles). Preprocessing normalizes the input:
1. Grayscale conversion.
2. Background color detection; if dark background, invert pixels so text is black on white.
3. Contrast-Limited Adaptive Histogram Equalization (CLAHE).
4. Text extraction with page segmentation configuration.

#### Structured Evidence Mapping:
To preserve the 1-to-1 relationship between screenshots and extracted text, the OCR layer outputs a structured evidence mapping:
```python
# Conceptual evidence structure
evidence_item = {
    "evidence_id": 1,           # Internal sequential evidence ID
    "image_index": 1,           # Order in user upload
    "text": "POST /api/login...", # Extracted text
}
```
*Note:* Internal local filenames are not exposed to the external LLM prompt to prevent unintentional leakage of local file system structures.

```python
# backend/apps/ai/ocr.py
from __future__ import annotations

import logging
import os
import shutil
import cv2
import numpy as np
import pytesseract
from PIL import Image
from django.conf import settings

logger = logging.getLogger(__name__)


class OCREngineError(RuntimeError):
    """Raised when Tesseract OCR binary is missing or fails."""
    pass


def get_tesseract_cmd() -> str:
    """Resolve Tesseract executable path from settings or system PATH."""
    cmd = getattr(settings, "TESSERACT_CMD", "")
    if cmd and os.path.exists(cmd):
        return cmd
    which_cmd = shutil.which("tesseract")
    if which_cmd:
        return which_cmd
    raise OCREngineError(
        "Tesseract OCR executable is not installed or discoverable. "
        "Please install Tesseract OCR and set TESSERACT_CMD in your environment."
    )


def preprocess_image_for_ocr(pil_image: Image.Image) -> np.ndarray:
    """Preprocess screenshot for optimal OCR accuracy on tool/terminal UIs."""
    img_arr = np.array(pil_image.convert("RGB"))
    gray = cv2.cvtColor(img_arr, cv2.COLOR_RGB2GRAY)
    
    # Invert dark themes
    if np.mean(gray) < 127:
        gray = cv2.bitwise_not(gray)
        
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    return enhanced


def extract_text_from_screenshot(image_file, evidence_id: int = 1) -> dict:
    """Extract text from uploaded screenshot and return structured evidence item."""
    cmd = get_tesseract_cmd()
    pytesseract.pytesseract.tesseract_cmd = cmd
        
    try:
        pil_img = Image.open(image_file)
        processed = preprocess_image_for_ocr(pil_img)
        text = pytesseract.image_to_string(processed, lang="eng", config="--psm 3")
        return {
            "evidence_id": evidence_id,
            "image_index": evidence_id,
            "text": text.strip(),
        }
    except OCREngineError:
        raise
    except Exception as exc:
        logger.warning(f"OCR extraction failed for evidence #{evidence_id}: {exc}")
        return {
            "evidence_id": evidence_id,
            "image_index": evidence_id,
            "text": "",
            "error": str(exc),
        }
```

---

### 4.2 OCR Error Handling & Partial Results

The backend must handle all potential OCR failure modes robustly:
- **Corrupted / Unsupported Image:** Caught during initial `validate_and_resize_image()` check -> returns HTTP 400 with specific file error.
- **Unreadable Screenshot (Empty OCR):** If OCR yields no text for a given image, the evidence item records `text: ""` with a logged warning.
- **Partial Failure:** If 3 images are uploaded and 1 fails OCR while 2 succeed, the successful OCR texts are preserved and utilized.
- **Total Empty Evidence:** If all screenshots yield empty OCR and no analyst notes are provided, the API rejects the request with HTTP 400 (`"Could not extract readable text from images and no analyst notes were provided."`).
- **Missing OCR Binary:** Returns HTTP 503 (`"OCR service is unavailable: Tesseract executable not configured."`).

---

### 4.3 AI Prompt Engineering & Schema (`prompts/generate_finding.v1.md`)

```jinja2
# ROLE
You are a principal cybersecurity consultant and senior VAPT technical report author.

# TASK
Analyze the provided evidence (OCR-extracted text from proof-of-concept screenshots and analyst notes) and generate a single, highly accurate, professional vulnerability finding draft in strict JSON format.

# CONSTRAINTS & RULES
1. Output ONLY a valid JSON object wrapped in ```json ... ``` code blocks.
2. Ground all statements strictly in the provided evidence.
3. Do NOT extrapolate or strengthen findings beyond what the evidence demonstrates (e.g. executing `whoami` does not imply full domain compromise).
4. If details (such as vulnerable parameter or path) are missing from the evidence, leave the field as an empty string. Do not hallucinate values.
5. Title must be an industry-standard vulnerability title (3 to 10 words, e.g. "SQL Injection in User Authentication Endpoint").
6. Description must be concise (3 to 5 clear sentences) explaining the vulnerability, affected component, and direct security impact.
7. Recommendations must contain 3 to 5 numbered, actionable mitigation steps. Each step must be direct and under 40 words.
8. Suggest a candidate CVSS v3.1 vector string only if the vulnerability characteristics are clearly supported. If uncertain, provide an empty string.
9. Propose a candidate CVE ID (e.g. "CVE-YYYY-NNNN") only if explicitly identified in tool outputs or evidence.

# EVIDENCE

{% if analyst_notes %}
## Analyst Notes (Authoritative Context):
{{ analyst_notes }}
{% endif %}

{% if project_scope %}
## Assessment Context:
{{ project_scope }}
{% endif %}

## Screenshot OCR Extractions:
{% for item in ocr_data %}
### Screenshot Evidence #{{ item.image_index }}:
```text
{{ item.text }}
```
{% endfor %}

# JSON RESPONSE STRUCTURE
```json
{
  "name": "Standard Vulnerability Title",
  "vuln_path_port_url": "/path or URL if seen in evidence",
  "vuln_parameter": "parameter name if seen in evidence",
  "description": "3-5 sentence concise professional description.",
  "recommendations": "1. First mitigation step.\n2. Second mitigation step.\n3. Third mitigation step.",
  "cve_candidate": "CVE-YYYY-NNNN or empty string",
  "cwe_ids": ["CWE-XXX"],
  "cvss_vector_candidate": "CVSS:3.1/AV:... or empty string",
  "references_text": "Reference URL or standard guideline",
  "additional_observations": "Any specific contextual note observed in the evidence"
}
```
```

---

### 4.4 Authoritative Validation & Post-Processing Pipeline

The backend executes strict validation before returning the draft to the frontend:

```
                  ┌─────────────────────────────────────┐
                  │    Raw LLM JSON Candidate Output    │
                  └──────────────────┬──────────────────┘
                                     │
                 ┌───────────────────┴───────────────────┐
                 │                                       │
                 ▼                                       ▼
    ┌──────────────────────────┐            ┌──────────────────────────┐
    │      CVE Candidate       │            │   CVSS Vector Candidate  │
    └────────────┬─────────────┘            └────────────┬─────────────┘
                 │                                       │
                 ▼                                       ▼
    ┌──────────────────────────┐            ┌──────────────────────────┐
    │ Validate via NVD Service │            │ Parse via CVSS3 Service  │
    │ (apps.enrichment.        │            │ (apps.cvss.services.     │
    │  services_nvd)           │            │  score())                │
    └────────────┬─────────────┘            └────────────┬─────────────┘
                 │                                       │
        ┌────────┴────────┐                     ┌────────┴────────┐
        ▼                 ▼                     ▼                 ▼
   [Is Valid]       [Is Invalid]           [Is Valid]       [Is Invalid]
   Populate         Discard CVE            Compute Base,    Discard Vector
   CVE field        (cve_id = "")          Temp, Env &      & Score
                                           derive Severity  (Let user edit)
```

1. **CVE Candidate Validation (Candidate, then Validation):**
   - The LLM returns a `cve_candidate` string.
   - The backend passes this candidate to `get_cve_enrichment(cve_candidate)`.
   - If NVD confirms the CVE exists, `draft["cve_id"]` is populated with the canonical CVE ID and CWE metadata is backfilled if missing.
   - If the CVE is invalid, nonexistent, malformed, or unverified, `draft["cve_id"]` is set to `""`. Fabricated CVEs are never accepted.
2. **CVSS Vector Validation & Calculation (Existing Calculator is Authoritative):**
   - The LLM returns a `cvss_vector_candidate` string.
   - The backend validates the vector using `apps.cvss.services.score(vector)`.
   - The calculated base score, temporal score, environmental score, and derived severity bucket are assigned from the calculator output.
   - If the vector is malformed or missing, `cvss_vector` and scores remain empty, allowing the analyst to use the manual CVSS calculator in `FindingForm`.

---

### 4.5 AICall Audit Lifecycle (`apps/ai/models.py`)

The `AICall` audit record represents the complete AI generation operation and its result:

#### Audit Step-by-Step Lifecycle:
1. Build structured evidence (`ocr_data`).
2. Build prompt from template (`generate_finding.v1.md`).
3. Redact prompt via `redact_sensitive_data()`.
4. Compute SHA-256 hash of the redacted prompt (`input_hash`).
5. Start AI generation via `HuggingFaceAIService.chat()`.
6. Capture provider response, latency, and token counts.
7. Parse and validate JSON output.
8. Validate CVE candidate against NVD service.
9. Validate and calculate CVSS metrics via CVSS service.
10. Finalize generation result.
11. Persist/update `AICall` audit row:
    - `actor = request.user`
    - `feature = AICall.Feature.GENERATE_FINDING` ("generate_finding")
    - `report = report`
    - `finding = None` (remains NULL while user is reviewing draft)
    - `accepted = None` (remains NULL until analyst explicitly accepts/creates result)
    - `input_redacted = redacted_prompt`
    - `input_hash = input_hash`
    - `output = response_content`
    - `succeeded = True/False`
    - `error_message = str(err)`
    - `latency_ms = latency`
    - `tokens_in = prompt_tokens`, `tokens_out = completion_tokens`
12. Return finding draft to frontend.

---

### 4.6 PoC Screenshot Persistence

- **Generation Session (Ephemeral):**
  ```
  Uploaded Screenshot -> Temporary In-Memory Buffer -> OCR Extraction -> AI Draft
  ```
- **Creation Session (Permanent PoC Evidence):**
  - If the analyst accepts the draft and submits the form, the wizard optionally attaches the selected screenshots as permanent `FindingScreenshot` records using the existing `validate_and_resize_image()` pipeline.
  - If the analyst discards the draft or cancels the wizard, the screenshots are cleared from memory and **never** become permanent database records.

---

### 4.7 Frontend Architecture & User Experience

#### 1. FindingNewPage Mode Toggle (`frontend/src/pages/Reports/Findings/New.tsx`)
- Displays segmented mode toggle:
  - **[ ✍️ Manual Entry ]** (Default)
  - **[ ✨ Generate with AI ]**
- When draft generation succeeds, it transitions directly to `<FindingForm initial={draft} />`.

#### 2. `AIFindingWizard` Component (`frontend/src/components/AIFindingWizard.tsx`)
- **Dropzone:** Multi-file drag-and-drop supporting 1 to 5 screenshots (PNG/JPEG, max 5MB).
- **Notes Input:** Textarea for analyst observations.
- **Progress Stepper:**
  - 1. Extracting text from screenshots (OCR)...
  - 2. Analyzing vulnerability evidence...
  - 3. Validating CVE and calculating CVSS metrics...
- **PoC Attachment Checkbox:** Option to retain uploaded screenshots as finding PoC attachments upon creation.

---

## 5. Performance Measurement

> [!NOTE]
> Performance targets must be established through systematic implementation benchmarking rather than assumed in advance.

During Phase 9.5 test execution, the following metrics will be measured and recorded across sample workloads (1, 3, and 5 screenshots):
- `t_image_val`: Time to validate and resize uploaded images.
- `t_ocr_per_screenshot`: Time for OpenCV preprocessing + Tesseract OCR per screenshot.
- `t_ocr_total`: Total cumulative OCR time.
- `t_prompt_redact`: Time to render Jinja2 prompt and execute regex redactions.
- `t_llm_chat`: Network latency and generation time for LLM completion.
- `t_cve_validation`: Time to query/cache NVD enrichment.
- `t_cvss_calc`: Time for local CVSS calculation.
- `t_total_request`: End-to-end endpoint response time.

Actual measured values will be recorded during verification and reported in the Walkthrough document. Unmeasured estimates must not be treated as acceptance criteria.

---

## 6. Verification & Test Plan

### 6.1 Backend Tests (`apps/ai/tests_generate_finding.py`)

#### OCR Tests:
- `test_ocr_light_theme_screenshot`: Verify OCR text extraction on standard light UI.
- `test_ocr_dark_mode_screenshot`: Verify inverted color preprocessing on dark terminal / Burp Suite screenshot.
- `test_ocr_multiple_screenshots`: Verify structured evidence array preserves image indices.
- `test_ocr_unreadable_screenshot`: Verify graceful handling of blank/low-contrast image.
- `test_ocr_corrupted_image`: Verify HTTP 400 rejection on invalid image files.
- `test_ocr_missing_binary`: Verify clear `OCREngineError` if Tesseract is not installed.

#### CVE Validation Tests:
- `test_cve_validation_valid`: Candidate `CVE-2021-44228` verified against NVD cache -> populated in draft.
- `test_cve_validation_invalid`: Fake candidate `CVE-9999-99999` -> discarded, set to `""`.
- `test_cve_validation_none`: No CVE candidate -> leaves `cve_id` empty.

#### CVSS Calculation Tests:
- `test_cvss_calculation_valid`: Valid vector `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` -> score computed as `9.8`, severity `Critical`.
- `test_cvss_calculation_invalid`: Malformed vector -> vector discarded, scores set to `None`.
- `test_cvss_ignores_llm_numeric_score`: Only calculated score from authoritative service is accepted.

#### Privacy & Redaction Tests:
- `test_redaction_before_prompt`: Verify IPv4 addresses, internal hostnames, and emails are masked in `AICall.input_redacted`.
- `test_raw_ocr_not_persisted`: Verify unredacted text is never written to DB.
- `test_input_hash_matches_redacted`: Verify SHA-256 hash corresponds to redacted prompt.

#### Audit & Authorization Tests:
- `test_generate_requires_auth`: 401 for unauthenticated requests.
- `test_generate_requires_project_membership`: 404 for non-members.
- `test_generate_locked_report`: 400 when report is finalized.
- `test_generate_rate_limit`: 429 when hourly quota is exceeded.
- `test_aicall_created_on_success`: `AICall` row created with `feature="generate_finding"` and `accepted=None`.

### 6.2 Frontend Tests (`frontend/src/components/__tests__/AIFindingWizard.test.tsx`)
- `test_mode_toggle_renders_correctly`: Toggling switches between `FindingForm` and `AIFindingWizard`.
- `test_screenshot_upload_and_preview`: Dropzone renders thumbnails with remove buttons.
- `test_successful_draft_prefills_form`: Generated draft populates all input fields in `FindingForm`.
- `test_cancel_resets_to_manual_mode`: Cancel button returns to manual entry.

---

## 7. Open Review Questions for User

1. **Tesseract OCR System Deployment Strategy:**
   - In deployment/production (Docker/Linux), should Tesseract be packaged in the base container image with language packs (`tesseract-ocr tesseract-ocr-eng`), while development on Windows relies on `TESSERACT_CMD`?
2. **OCR Configuration Tuning:**
   - The default page segmentation mode (`--psm 3`) handles general layout analysis. Should we provide specialized PSM presets (e.g. `--psm 6` for uniform code/request blocks) if tool screenshots require it?
3. **Future Multi-Modal Vision Roadmap:**
   - Phase 9.5 uses local OCR + text LLM. When multi-modal models are verified in our provider stack, should a Phase 9.6 introduce optional direct vision capabilities?

---

## 8. Implementation Roadmap (Post-Approval)

> [!CAUTION]
> **Do not implement any of these steps during the planning phase. This plan is documentation only.**

| Step | Component | Description |
|---|---|---|
| **Step 1** | OCR System Dependency & Settings | Add `pytesseract` to `requirements.txt`; configure `TESSERACT_CMD` in `settings/base.py`. |
| **Step 2** | OCR Extraction Layer | Implement `backend/apps/ai/ocr.py` with OpenCV preprocessing and error handling. |
| **Step 3** | Structured Evidence Representation | Structure extracted text per screenshot preserving `evidence_id` and `image_index`. |
| **Step 4** | Prompt Template & JSON Parser | Create `backend/apps/ai/prompts/generate_finding.v1.md`; register `generate_finding` in `prompt_loader.py`. |
| **Step 5** | CVE Candidate Validation | Wire candidate CVE verification to `apps.enrichment.services_nvd.get_cve_enrichment()`. |
| **Step 6** | CVSS Vector Validation | Wire candidate CVSS vector calculation to `apps.cvss.services.score()`. |
| **Step 7** | AICall Integration & Audit Lifecycle | Add `GENERATE_FINDING` to `AICall.Feature` choices; execute Django migration. |
| **Step 8** | Backend Generate-Finding Endpoint | Implement `AIGenerateFindingView` in `apps/ai/views.py`. |
| **Step 9** | Frontend AI Finding Wizard | Create `frontend/src/components/AIFindingWizard.tsx` with dropzone and progress stepper. |
| **Step 10** | FindingNewPage Integration | Wire `New.tsx` mode toggle and pre-fill draft into existing `FindingForm`. |
| **Step 11** | PoC Attachment Integration | Wire optional screenshot attachment to created finding records via existing PoC pipeline. |
| **Step 12** | End-to-End Verification | Run test suites, measure performance benchmarks, and document findings in Walkthrough. |

---

## 9. Acceptance Criteria

- [ ] **Local OCR Extraction:** OCR extracts text locally using Tesseract without transmitting image binaries to external providers.
- [ ] **Privacy Boundary:** Raw OCR text is redacted before external LLM transmission; unredacted OCR and raw screenshot bytes are not logged in `AICall`.
- [ ] **Candidate-to-Validated CVE:** LLM proposes candidate CVE; only NVD-validated CVEs populate the final draft; unverified candidates are discarded.
- [ ] **Authoritative CVSS Scoring:** CVSS score and severity are computed authoritatively by `apps.cvss.services.score()`; LLM numeric scores are ignored.
- [ ] **Human-in-the-Loop:** Draft pre-populates existing `FindingForm`; user must explicitly click create/save to persist.
- [ ] **Preserved Manual Flow:** Manual `FindingForm` flow remains the default, unchanged path.
- [ ] **PoC Attachment System Reused:** Uploaded screenshots remain ephemeral during generation and only persist if the analyst creates the finding.
- [ ] **Complete AICall Lifecycle:** `AICall` logs `feature="generate_finding"` linked to report with `accepted=None` and redacted prompt.
- [ ] **Single Finding Scope:** Phase 9.5 is scoped to single finding generation; bulk generation is deferred.
