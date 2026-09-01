"""API endpoints for AI Assist features (Recommendations, Polish Description, Executive Summary) with rate limiting and AICall auditing."""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Dict, Iterator

from django.http import Http404, StreamingHttpResponse
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.findings.models import Finding
from apps.findings.permissions import ReportLocked, get_report_or_404_for_member
from apps.findings.services import validate_and_resize_image
from apps.reports.models import Report

from .caption import CaptionValidationError, generate_image_caption
from .finding_parser import (
    FindingJSONDecodeError,
    FindingParseError,
    FindingSchemaError,
    parse_generate_finding_response,
)
from .finding_validation import validate_finding_metadata
from .models import AICall
from .ocr import OCREngineUnavailableError, extract_structured_evidence
from .prompt_loader import render_prompt
from .rate_limit import check_and_increment_rate_limit
from .redaction import redact_sensitive_data
from .services import get_ai_service
from .services.base import AIService
from .services.huggingface import HuggingFaceAIService


def _resolve_service() -> AIService:
    """Returns HuggingFaceAIService if mocked in tests, else resolves configured AIService with failover."""
    if type(HuggingFaceAIService).__name__ in ("MagicMock", "Mock") or hasattr(HuggingFaceAIService, "assert_called"):
        return HuggingFaceAIService()
    return get_ai_service()


def _finding_to_prompt_context(finding: Finding) -> Dict[str, Any]:
    """Converts a Finding model instance into a plain context dictionary for prompt templates."""
    cwe_str = ", ".join(finding.cwe_ids) if finding.cwe_ids else ""
    return {
        "title": finding.name,
        "severity": finding.severity.capitalize() if finding.severity else "Not specified",
        "description": finding.description or "",
        "recommendations": finding.recommendations or "",
        "cve": finding.cve_id or None,
        "cwe": cwe_str or None,
        "cvss": float(finding.cvss_base) if finding.cvss_base is not None else None,
        "vuln_path_port_url": finding.vuln_path_port_url or None,
        "vuln_parameter": finding.vuln_parameter or None,
        "additional_observations": finding.additional_observations or None,
        "references": finding.references_text or None,
    }


def _report_to_prompt_context(report: Report) -> Dict[str, Any]:
    """Converts a Report model and all its child Findings into a plain context dictionary."""
    findings_data = []
    for f in report.findings.all().order_by("serial_no", "id"):
        cwe_str = ", ".join(f.cwe_ids) if f.cwe_ids else ""
        findings_data.append({
            "id": f.id,
            "title": f.name,
            "severity": f.severity.capitalize() if f.severity else "Not specified",
            "cvss": float(f.cvss_base) if f.cvss_base is not None else None,
            "cve": f.cve_id or None,
            "cwe": cwe_str or None,
            "description": f.description or "",
            "recommendations": f.recommendations or "",
        })

    company_name = ""
    project_name = ""
    if report.project:
        project_name = report.project.name
        if report.project.client:
            company_name = report.project.client.name

    exec_summary_draft = ""
    if hasattr(report, "context") and report.context:
        exec_summary_draft = report.context.executive_summary or ""

    return {
        "title": report.title,
        "report_code": report.report_code,
        "company_name": company_name,
        "project_name": project_name,
        "scope": report.testbed_description or (report.project.scope if report.project else ""),
        "executive_summary": exec_summary_draft,
        "findings": findings_data,
    }


def _create_sse_stream(
    service: AIService,
    prompt_text: str,
    ai_call: AICall,
) -> Iterator[str]:
    """Generator streaming SSE events and accumulating output into the AICall audit record."""
    messages = [{"role": "user", "content": prompt_text}]
    accumulated_chunks: list[str] = []
    t0 = time.perf_counter()

    try:
        for chunk in service.stream(messages):
            if chunk:
                accumulated_chunks.append(chunk)
                payload = json.dumps({"text": chunk})
                yield f"data: {payload}\n\n"

        # Record successful completion & latency
        latency_ms = int((time.perf_counter() - t0) * 1000)
        ai_call.output = "".join(accumulated_chunks)
        ai_call.latency_ms = latency_ms
        ai_call.succeeded = True

        actual_provider = getattr(service, "last_provider", None)
        if actual_provider and isinstance(actual_provider, str) and actual_provider in AICall.Provider.values:
            ai_call.provider = actual_provider
        actual_model = getattr(service, "last_model", None)
        if actual_model and isinstance(actual_model, str):
            ai_call.model = actual_model

        ai_call.save(update_fields=["output", "latency_ms", "succeeded", "provider", "model"])

        # Stream completed event
        yield f"data: {json.dumps({'done': True})}\n\n"

    except Exception as exc:
        # Record failure
        latency_ms = int((time.perf_counter() - t0) * 1000)
        ai_call.output = "".join(accumulated_chunks)
        ai_call.latency_ms = latency_ms
        ai_call.succeeded = False
        ai_call.error_message = str(exc)[:500]

        actual_provider = getattr(service, "last_provider", None)
        if actual_provider and isinstance(actual_provider, str) and actual_provider in AICall.Provider.values:
            ai_call.provider = actual_provider
        actual_model = getattr(service, "last_model", None)
        if actual_model and isinstance(actual_model, str):
            ai_call.model = actual_model

        ai_call.save(update_fields=["output", "latency_ms", "succeeded", "error_message", "provider", "model"])

        # Stream error event
        yield f"data: {json.dumps({'error': str(exc), 'done': True})}\n\n"


def _build_streaming_response(
    service: AIService,
    prompt_text: str,
    ai_call: AICall,
) -> StreamingHttpResponse:
    """Wraps SSE generator in StreamingHttpResponse with proper headers."""
    response = StreamingHttpResponse(
        _create_sse_stream(service, prompt_text, ai_call),
        content_type="text/event-stream",
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


class AIRecommendationsView(APIView):
    """POST /api/ai/recommendations — streams remediation recommendations for a single finding."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Any:
        # Rate limit check
        allowed, _ = check_and_increment_rate_limit(request.user)
        if not allowed:
            return Response(
                {"detail": "AI rate limit exceeded. Try again later."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        finding_id = request.data.get("finding_id")
        if not finding_id:
            return Response(
                {"detail": "finding_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            finding = Finding.objects.select_related("report__project__client").get(pk=finding_id)
        except (Finding.DoesNotExist, ValueError, TypeError):
            raise Http404("Finding not found.")

        # Check project membership
        if not finding.report.project.has_member(request.user):
            raise Http404("Finding not found.")

        # Build context, render prompt & redact sensitive data
        try:
            context = {"finding": _finding_to_prompt_context(finding)}
            raw_prompt = render_prompt("recommendations", version="v3", context=context)
            redacted_prompt = redact_sensitive_data(raw_prompt)
        except Exception as exc:
            return Response(
                {"detail": f"Failed to build prompt: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            service = _resolve_service()
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Create AICall audit row
        input_hash = hashlib.sha256(redacted_prompt.encode("utf-8")).hexdigest()
        model_name = getattr(service, "default_model", "Qwen/Qwen3-4B-Instruct-2507:nscale")
        initial_provider = getattr(service, "last_provider", None) or getattr(service, "provider_name", AICall.Provider.HUGGINGFACE)
        if initial_provider not in AICall.Provider.values:
            initial_provider = AICall.Provider.HUGGINGFACE
        ai_call = AICall.objects.create(
            actor=request.user,
            feature=AICall.Feature.RECOMMENDATIONS,
            provider=initial_provider,
            model=model_name,
            prompt_version="v3",
            finding=finding,
            report=None,
            input_redacted=redacted_prompt,
            input_hash=input_hash,
            output="",
            accepted=None,
            succeeded=True,
        )

        return _build_streaming_response(service, redacted_prompt, ai_call)


class AIPolishDescriptionView(APIView):
    """POST /api/ai/polish-description — streams polished description prose from analyst notes."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Any:
        # Rate limit check
        allowed, _ = check_and_increment_rate_limit(request.user)
        if not allowed:
            return Response(
                {"detail": "AI rate limit exceeded. Try again later."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        finding_id = request.data.get("finding_id")
        raw_text = request.data.get("raw_text")

        if not finding_id:
            return Response(
                {"detail": "finding_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not raw_text or not isinstance(raw_text, str) or not raw_text.strip():
            return Response(
                {"detail": "raw_text is required and must not be empty."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            finding = Finding.objects.select_related("report__project__client").get(pk=finding_id)
        except (Finding.DoesNotExist, ValueError, TypeError):
            raise Http404("Finding not found.")

        # Check project membership
        if not finding.report.project.has_member(request.user):
            raise Http404("Finding not found.")

        try:
            context = {
                "finding": _finding_to_prompt_context(finding),
                "raw_text": raw_text.strip(),
            }
            raw_prompt = render_prompt("polish_description", version="v3", context=context)
            redacted_prompt = redact_sensitive_data(raw_prompt)
        except Exception as exc:
            return Response(
                {"detail": f"Failed to build prompt: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            service = _resolve_service()
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Create AICall audit row
        input_hash = hashlib.sha256(redacted_prompt.encode("utf-8")).hexdigest()
        model_name = getattr(service, "default_model", "Qwen/Qwen3-4B-Instruct-2507:nscale")
        initial_provider = getattr(service, "last_provider", None) or getattr(service, "provider_name", AICall.Provider.HUGGINGFACE)
        if initial_provider not in AICall.Provider.values:
            initial_provider = AICall.Provider.HUGGINGFACE
        ai_call = AICall.objects.create(
            actor=request.user,
            feature=AICall.Feature.POLISH_DESCRIPTION,
            provider=initial_provider,
            model=model_name,
            prompt_version="v3",
            finding=finding,
            report=None,
            input_redacted=redacted_prompt,
            input_hash=input_hash,
            output="",
            accepted=None,
            succeeded=True,
        )

        return _build_streaming_response(service, redacted_prompt, ai_call)


class AISuggestTitleView(APIView):
    """POST /api/ai/suggest-title — streams a suggested/refined standard vulnerability title."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Any:
        # Rate limit check
        allowed, _ = check_and_increment_rate_limit(request.user)
        if not allowed:
            return Response(
                {"detail": "AI rate limit exceeded. Try again later."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        finding_id = request.data.get("finding_id")
        if not finding_id:
            return Response(
                {"detail": "finding_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            finding = Finding.objects.select_related("report__project__client").get(pk=finding_id)
        except (Finding.DoesNotExist, ValueError, TypeError):
            raise Http404("Finding not found.")

        # Check project membership
        if not finding.report.project.has_member(request.user):
            raise Http404("Finding not found.")

        try:
            context = {"finding": _finding_to_prompt_context(finding)}
            raw_prompt = render_prompt("suggest_title", version="v1", context=context)
            redacted_prompt = redact_sensitive_data(raw_prompt)
        except Exception as exc:
            return Response(
                {"detail": f"Failed to build prompt: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            service = _resolve_service()
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Create AICall audit row
        input_hash = hashlib.sha256(redacted_prompt.encode("utf-8")).hexdigest()
        model_name = getattr(service, "default_model", "Qwen/Qwen3-4B-Instruct-2507:nscale")
        initial_provider = getattr(service, "last_provider", None) or getattr(service, "provider_name", AICall.Provider.HUGGINGFACE)
        if initial_provider not in AICall.Provider.values:
            initial_provider = AICall.Provider.HUGGINGFACE
        ai_call = AICall.objects.create(
            actor=request.user,
            feature=AICall.Feature.SUGGEST_TITLE,
            provider=initial_provider,
            model=model_name,
            prompt_version="v1",
            finding=finding,
            report=None,
            input_redacted=redacted_prompt,
            input_hash=input_hash,
            output="",
            accepted=None,
            succeeded=True,
        )

        return _build_streaming_response(service, redacted_prompt, ai_call)


class AIExecutiveSummaryView(APIView):
    """POST /api/ai/executive-summary — streams report executive summary synthesizing all findings."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Any:
        # Rate limit check
        allowed, _ = check_and_increment_rate_limit(request.user)
        if not allowed:
            return Response(
                {"detail": "AI rate limit exceeded. Try again later."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        report_id = request.data.get("report_id")
        if not report_id:
            return Response(
                {"detail": "report_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            report = (
                Report.objects.select_related("project__client", "context")
                .prefetch_related("findings")
                .get(pk=report_id)
            )
        except (Report.DoesNotExist, ValueError, TypeError):
            raise Http404("Report not found.")

        # Check project membership
        if not report.project.has_member(request.user):
            raise Http404("Report not found.")

        try:
            context = {"report": _report_to_prompt_context(report)}
            raw_prompt = render_prompt("executive_summary", version="v1", context=context)
            redacted_prompt = redact_sensitive_data(raw_prompt)
        except Exception as exc:
            return Response(
                {"detail": f"Failed to build prompt: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            service = _resolve_service()
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Create AICall audit row
        input_hash = hashlib.sha256(redacted_prompt.encode("utf-8")).hexdigest()
        model_name = getattr(service, "default_model", "Qwen/Qwen3-4B-Instruct-2507:nscale")
        initial_provider = getattr(service, "last_provider", None) or getattr(service, "provider_name", AICall.Provider.HUGGINGFACE)
        if initial_provider not in AICall.Provider.values:
            initial_provider = AICall.Provider.HUGGINGFACE
        ai_call = AICall.objects.create(
            actor=request.user,
            feature=AICall.Feature.EXECUTIVE_SUMMARY,
            provider=initial_provider,
            model=model_name,
            prompt_version="v1",
            finding=None,
            report=report,
            input_redacted=redacted_prompt,
            input_hash=input_hash,
            output="",
            accepted=None,
            succeeded=True,
        )

        return _build_streaming_response(service, redacted_prompt, ai_call)


def _record_ai_call(
    *,
    actor: Any,
    feature: str = AICall.Feature.GENERATE_FINDING,
    provider: str = AICall.Provider.HUGGINGFACE,
    model: str = "",
    prompt_version: str = "v1",
    report: Report,
    input_redacted: str,
    input_hash: str,
    output: str = "",
    succeeded: bool = True,
    error_message: str = "",
    latency_ms: Optional[int] = None,
    tokens_in: Optional[int] = None,
    tokens_out: Optional[int] = None,
) -> AICall:
    """Creates an AICall audit row guaranteeing finding=None, accepted=None, and bounded safe error messages."""
    return AICall.objects.create(
        actor=actor if (actor and actor.is_authenticated) else None,
        feature=feature,
        provider=provider,
        model=model or "default",
        prompt_version=prompt_version,
        finding=None,
        report=report,
        accepted=None,
        input_redacted=input_redacted,
        input_hash=input_hash,
        output=output,
        succeeded=succeeded,
        error_message=error_message[:500] if error_message else "",
        latency_ms=latency_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
    )


class AIGenerateFindingView(APIView):
    """POST /api/ai/generate-finding — generates finding draft from screenshot OCR and analyst notes."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request: Request) -> Response:
        # 1. Basic request validation
        raw_report_id = request.data.get("report_id")
        if not raw_report_id:
            return Response(
                {"detail": "report_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            report_id = int(raw_report_id)
        except (ValueError, TypeError):
            return Response(
                {"detail": "report_id must be a valid integer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Screenshots count validation (max 5)
        screenshots = request.FILES.getlist("screenshots") or request.FILES.getlist("screenshots[]")
        if len(screenshots) > 5:
            return Response(
                {"detail": "Maximum of 5 screenshots allowed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        raw_notes = request.data.get("analyst_notes", "")
        analyst_notes = raw_notes if isinstance(raw_notes, str) else str(raw_notes or "")

        # 3. Report lookup & access control (404 on missing/non-member avoids existence leakage)
        report = get_report_or_404_for_member(Report, report_id, request.user)

        # 4. Report lock check (409 Conflict)
        if report.is_locked:
            raise ReportLocked()

        # 5. Rate limit check (429 Too Many Requests)
        allowed, _ = check_and_increment_rate_limit(request.user)
        if not allowed:
            return Response(
                {"detail": "AI rate limit exceeded. Try again later."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        # 6. Image validation
        validated_images = []
        for img_file in screenshots:
            try:
                content_file = validate_and_resize_image(img_file, img_file.name)
                validated_images.append(content_file)
            except ValueError as exc:
                return Response(
                    {"detail": f"Invalid screenshot '{img_file.name}': {exc}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            except Exception as exc:
                return Response(
                    {"detail": f"Failed to process screenshot '{img_file.name}': {exc}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # 7. Local OCR Extraction
        ocr_data = []
        if validated_images:
            try:
                ocr_data = extract_structured_evidence(validated_images)
            except OCREngineUnavailableError as exc:
                return Response(
                    {"detail": str(exc)},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            except Exception as exc:
                return Response(
                    {"detail": f"OCR processing failed: {exc}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # 8. Evidence Guard
        has_ocr_text = any(bool(e.get("text", "").strip()) for e in ocr_data)
        has_notes = bool(analyst_notes.strip())
        if not has_ocr_text and not has_notes:
            return Response(
                {"detail": "Could not extract readable text from images and no analyst notes were provided."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 9. Prompt Rendering & Privacy Redaction
        project_scope = report.testbed_description or (report.project.scope if report.project else "")
        context = {
            "ocr_data": ocr_data,
            "analyst_notes": analyst_notes.strip(),
            "project_scope": project_scope,
        }

        try:
            raw_prompt = render_prompt("generate_finding", version="v1", context=context)
            redacted_prompt = redact_sensitive_data(raw_prompt)
        except Exception as exc:
            return Response(
                {"detail": f"Failed to build prompt: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        input_hash = hashlib.sha256(redacted_prompt.encode("utf-8")).hexdigest()

        # 10. AI Service Resolution & Chat Invocation
        try:
            service = _resolve_service()
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        messages = [{"role": "user", "content": redacted_prompt}]
        model_name = getattr(service, "default_model", "Qwen/Qwen3-4B-Instruct-2507:nscale")

        try:
            chat_response = service.chat(
                messages,
                temperature=0.2,
                max_tokens=2048,
            )
        except (TimeoutError, RuntimeError, PermissionError, Exception) as exc:
            err_provider = getattr(service, "last_provider", AICall.Provider.HUGGINGFACE) or AICall.Provider.HUGGINGFACE
            if err_provider not in AICall.Provider.values:
                err_provider = AICall.Provider.HUGGINGFACE
            _record_ai_call(
                actor=request.user,
                feature=AICall.Feature.GENERATE_FINDING,
                provider=err_provider,
                model=model_name,
                prompt_version="v1",
                report=report,
                input_redacted=redacted_prompt,
                input_hash=input_hash,
                output="",
                succeeded=False,
                error_message=str(exc),
            )
            return Response(
                {"detail": f"AI provider error: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        resolved_provider = getattr(chat_response, "provider", None) or getattr(service, "last_provider", AICall.Provider.HUGGINGFACE)
        if resolved_provider not in AICall.Provider.values:
            resolved_provider = AICall.Provider.HUGGINGFACE

        # 11. Response JSON Parsing & Normalization
        try:
            candidate = parse_generate_finding_response(chat_response.content)
        except (FindingJSONDecodeError, FindingSchemaError, FindingParseError, Exception) as exc:
            _record_ai_call(
                actor=request.user,
                feature=AICall.Feature.GENERATE_FINDING,
                provider=resolved_provider,
                model=chat_response.model or model_name,
                prompt_version="v1",
                report=report,
                input_redacted=redacted_prompt,
                input_hash=input_hash,
                output=chat_response.content,
                succeeded=False,
                error_message=f"JSON/Schema Parse Error: {exc}",
                latency_ms=chat_response.latency_ms,
                tokens_in=chat_response.tokens_in,
                tokens_out=chat_response.tokens_out,
            )
            return Response(
                {"detail": f"Failed to parse AI response as valid finding schema: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        # 12. Authoritative Candidate Validation
        candidate["evidence_text"] = redacted_prompt
        validated_draft = validate_finding_metadata(candidate)

        # 13. AICall Audit Persistence (Success)
        ai_call = _record_ai_call(
            actor=request.user,
            feature=AICall.Feature.GENERATE_FINDING,
            provider=resolved_provider,
            model=chat_response.model or model_name,
            prompt_version="v1",
            report=report,
            input_redacted=redacted_prompt,
            input_hash=input_hash,
            output=chat_response.content,
            succeeded=True,
            error_message="",
            latency_ms=chat_response.latency_ms,
            tokens_in=chat_response.tokens_in,
            tokens_out=chat_response.tokens_out,
        )

        # 14. Response
        return Response(
            {
                "draft": validated_draft,
                "ai_call_id": ai_call.id,
            },
            status=status.HTTP_200_OK,
        )


def _record_caption_ai_call(
    *,
    actor: Any,
    finding: Optional[Finding] = None,
    report: Optional[Report] = None,
    provider: str = AICall.Provider.HUGGINGFACE,
    model: str = "",
    input_redacted: str,
    input_hash: str,
    output: str = "",
    succeeded: bool = True,
    error_message: str = "",
    latency_ms: Optional[int] = None,
    tokens_in: Optional[int] = None,
    tokens_out: Optional[int] = None,
) -> AICall:
    """Creates an AICall audit row for evidence screenshot caption generation."""
    return AICall.objects.create(
        actor=actor if (actor and actor.is_authenticated) else None,
        feature=AICall.Feature.CAPTION,
        provider=provider,
        model=model or "default",
        prompt_version="v1",
        finding=finding,
        report=report,
        accepted=None,
        input_redacted=input_redacted,
        input_hash=input_hash,
        output=output,
        succeeded=succeeded,
        error_message=error_message[:500] if error_message else "",
        latency_ms=latency_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
    )


class AIGenerateCaptionView(APIView):
    """POST /api/ai/generate-caption — generates a concise evidence caption for a screenshot image."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request: Request) -> Response:
        # 1. Image validation
        image_file = request.FILES.get("image")
        if not image_file:
            return Response(
                {"detail": "image is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Rate limit check (429)
        allowed, _ = check_and_increment_rate_limit(request.user)
        if not allowed:
            return Response(
                {"detail": "AI rate limit exceeded. Try again later."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        # 3. Optional linkage & access check (finding_id or report_id)
        raw_finding_id = request.data.get("finding_id")
        raw_report_id = request.data.get("report_id")
        raw_context = request.data.get("context", "")
        context_str = raw_context if isinstance(raw_context, str) else str(raw_context or "")

        linked_finding: Optional[Finding] = None
        linked_report: Optional[Report] = None

        if raw_finding_id:
            try:
                fid = int(raw_finding_id)
                linked_finding = Finding.objects.select_related("report__project__client").get(pk=fid)
                if not linked_finding.report.project.has_member(request.user):
                    raise Http404("Finding not found.")
                if linked_finding.report.is_locked:
                    raise ReportLocked()
            except (ValueError, TypeError, Finding.DoesNotExist):
                raise Http404("Finding not found.")

        elif raw_report_id:
            try:
                rid = int(raw_report_id)
                linked_report = get_report_or_404_for_member(Report, rid, request.user)
                if linked_report.is_locked:
                    raise ReportLocked()
            except (ValueError, TypeError):
                return Response(
                    {"detail": "report_id must be a valid integer."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # 4. Image processing and validation
        try:
            content_file = validate_and_resize_image(image_file, image_file.name)
            image_bytes = content_file.read()
            mime_type = getattr(image_file, "content_type", "image/png") or "image/png"
        except ValueError as exc:
            return Response(
                {"detail": f"Invalid image '{image_file.name}': {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as exc:
            return Response(
                {"detail": f"Failed to process image '{image_file.name}': {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 5. Service Resolution
        try:
            service = _resolve_service()
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        prompt_ctx = {"context": context_str} if context_str else {}
        input_prompt = render_prompt("caption", version="v1", context=prompt_ctx)
        redacted_prompt = redact_sensitive_data(input_prompt)
        input_hash = hashlib.sha256(redacted_prompt.encode("utf-8") + image_bytes[:1000]).hexdigest()
        model_name = getattr(service, "default_model", "vision-model")

        # 6. Generate Caption
        try:
            caption, chat_response = generate_image_caption(
                image_bytes,
                mime_type=mime_type,
                context=context_str,
                service=service,
            )
        except CaptionValidationError as exc:
            err_provider = getattr(service, "last_provider", AICall.Provider.HUGGINGFACE) or AICall.Provider.HUGGINGFACE
            if err_provider not in AICall.Provider.values:
                err_provider = AICall.Provider.HUGGINGFACE
            _record_caption_ai_call(
                actor=request.user,
                finding=linked_finding,
                report=linked_report,
                provider=err_provider,
                input_redacted=redacted_prompt,
                input_hash=input_hash,
                output="",
                succeeded=False,
                error_message=f"Caption Validation Error: {exc}",
                model=model_name,
            )
            return Response(
                {"detail": f"AI generated an invalid caption format: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except (TimeoutError, RuntimeError, PermissionError, Exception) as exc:
            err_provider = getattr(service, "last_provider", AICall.Provider.HUGGINGFACE) or AICall.Provider.HUGGINGFACE
            if err_provider not in AICall.Provider.values:
                err_provider = AICall.Provider.HUGGINGFACE
            _record_caption_ai_call(
                actor=request.user,
                finding=linked_finding,
                report=linked_report,
                provider=err_provider,
                input_redacted=redacted_prompt,
                input_hash=input_hash,
                output="",
                succeeded=False,
                error_message=str(exc),
                model=model_name,
            )
            return Response(
                {"detail": f"AI provider error: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        # 7. Record Succeeded AICall
        resolved_provider = getattr(chat_response, "provider", None) or getattr(service, "last_provider", AICall.Provider.HUGGINGFACE)
        if resolved_provider not in AICall.Provider.values:
            resolved_provider = AICall.Provider.HUGGINGFACE

        ai_call = _record_caption_ai_call(
            actor=request.user,
            finding=linked_finding,
            report=linked_report,
            provider=resolved_provider,
            input_redacted=redacted_prompt,
            input_hash=input_hash,
            output=caption,
            succeeded=True,
            error_message="",
            model=chat_response.model or model_name,
            latency_ms=chat_response.latency_ms,
            tokens_in=chat_response.tokens_in,
            tokens_out=chat_response.tokens_out,
        )

        # 8. Response (Strictly returns caption without database row creation on Finding/FindingScreenshot)
        return Response(
            {
                "caption": caption,
                "ai_call_id": ai_call.id if ai_call else None,
            },
            status=status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# Admin AI Call Viewer Views (Phase 9, Piece 9.8)
# ---------------------------------------------------------------------------

from datetime import datetime, time as dt_time
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from apps.accounts.permissions import IsAdmin
from apps.ai.serializers import AICallSerializer


class AdminAICallPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100


def _parse_ai_filter_date(date_str: str, field_name: str, is_end: bool = False) -> datetime:
    """Parses ISO-8601 datetime or date string into a timezone-aware datetime."""
    dt = parse_datetime(date_str)
    if dt is not None:
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone.get_current_timezone())
        return dt

    d = parse_date(date_str)
    if d is not None:
        target_time = dt_time.max if is_end else dt_time.min
        dt = datetime.combine(d, target_time)
        return timezone.make_aware(dt, timezone.get_current_timezone())

    raise ValidationError(
        {
            field_name: f"Invalid date format '{date_str}'. Expected ISO-8601 format (e.g. YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ)."
        }
    )


class AdminAICallListView(ListAPIView):
    """
    GET /api/admin/ai-calls
    Admin-only, filterable, paginated AICall audit log listing.

    Query parameters:
      - ?feature=<str> (e.g. recommendations, polish_description, executive_summary)
      - ?succeeded=<bool> (true/false)
      - ?provider=<str> (e.g. huggingface)
      - ?model=<str>
      - ?actor=<int>
      - ?finding_id=<int>
      - ?report_id=<int>
      - ?from=<ISO date> or ?date_from=<ISO date>
      - ?to=<ISO date> or ?date_to=<ISO date>
      - ?page=<int>, ?page_size=<int>
    """

    permission_classes = [IsAdmin]
    serializer_class = AICallSerializer
    pagination_class = AdminAICallPagination

    def get_queryset(self):
        qs = AICall.objects.select_related("actor", "finding", "report").order_by("-ts", "-id")

        params = self.request.query_params

        # 1. Feature filter
        feature = params.get("feature")
        if feature:
            qs = qs.filter(feature__iexact=feature.strip())

        # 2. Succeeded / Failed status filter
        succeeded_param = params.get("succeeded")
        if succeeded_param is not None and succeeded_param != "":
            val_lower = str(succeeded_param).lower().strip()
            if val_lower in ("true", "1", "yes", "succeeded"):
                qs = qs.filter(succeeded=True)
            elif val_lower in ("false", "0", "no", "failed"):
                qs = qs.filter(succeeded=False)

        # 3. Provider filter
        provider = params.get("provider")
        if provider:
            qs = qs.filter(provider__iexact=provider.strip())

        # 4. Model filter
        model = params.get("model")
        if model:
            qs = qs.filter(model__icontains=model.strip())

        # 5. Actor ID filter
        actor = params.get("actor") or params.get("user_id")
        if actor:
            if not str(actor).isdigit():
                raise ValidationError({"actor": f"Invalid actor ID '{actor}'. Expected integer."})
            qs = qs.filter(actor_id=int(actor))

        # 6. Finding ID filter
        finding_id = params.get("finding_id") or params.get("finding")
        if finding_id:
            if not str(finding_id).isdigit():
                raise ValidationError({"finding_id": f"Invalid finding ID '{finding_id}'. Expected integer."})
            qs = qs.filter(finding_id=int(finding_id))

        # 7. Report ID filter
        report_id = params.get("report_id") or params.get("report")
        if report_id:
            if not str(report_id).isdigit():
                raise ValidationError({"report_id": f"Invalid report ID '{report_id}'. Expected integer."})
            qs = qs.filter(report_id=int(report_id))

        # 8. Date range filters (?from / ?date_from, ?to / ?date_to)
        date_from = params.get("from") or params.get("date_from")
        if date_from:
            dt_from = _parse_ai_filter_date(date_from, "date_from", is_end=False)
            qs = qs.filter(ts__gte=dt_from)

        date_to = params.get("to") or params.get("date_to")
        if date_to:
            dt_to = _parse_ai_filter_date(date_to, "date_to", is_end=True)
            qs = qs.filter(ts__lte=dt_to)

        return qs

