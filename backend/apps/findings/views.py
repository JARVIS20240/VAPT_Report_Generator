"""Finding + screenshot endpoints (nested under /api/reports/{rid})."""
from __future__ import annotations

from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.reports.models import Report

from .models import Finding, FindingScreenshot
from .permissions import ReportLocked, get_report_or_404_for_member
from .serializers import FindingScreenshotSerializer, FindingSerializer
from .services import validate_and_resize_image

from decimal import Decimal
from django.utils import timezone
from apps.enrichment.services_nvd import get_cve_enrichment
from apps.enrichment.services_epss import get_epss_enrichment


def _next_serial(report: Report) -> int:
    return (report.findings.aggregate(m=Max("serial_no"))["m"] or 0) + 1


def _next_order(finding: Finding) -> int:
    return (finding.screenshots.aggregate(m=Max("order"))["m"] or 0) + 1


def _renumber_findings(report: Report) -> None:
    for i, f in enumerate(report.findings.order_by("serial_no", "id"), start=1):
        if f.serial_no != i:
            Finding.objects.filter(pk=f.pk).update(serial_no=i)


def _renumber_screenshots(finding: Finding) -> None:
    for i, s in enumerate(finding.screenshots.order_by("order", "id"), start=1):
        if s.order != i:
            FindingScreenshot.objects.filter(pk=s.pk).update(order=i)


def enrich_finding_from_cve(finding: Finding) -> None:
    cve_id = finding.cve_id.strip() if finding.cve_id else ""
    if not cve_id:
        return
    try:
        nvd_data = get_cve_enrichment(cve_id)
        finding.nvd_fetched_at = timezone.now()
        if not finding.description:
            finding.description = nvd_data.get("description", "")
        if not finding.cvss_vector:
            finding.cvss_vector = nvd_data.get("cvss_vector", "")
        if not finding.cvss_base and nvd_data.get("cvss_base") is not None:
            finding.cvss_base = Decimal(str(nvd_data["cvss_base"]))
        if not finding.cwe_ids and nvd_data.get("cwes"):
            finding.cwe_ids = nvd_data["cwes"]
        try:
            epss_data = get_epss_enrichment(cve_id)
            finding.epss_score = Decimal(str(epss_data["score"]))
            finding.epss_percentile = Decimal(str(epss_data["percentile"]))
            finding.epss_fetched_at = timezone.now()
        except Exception:
            finding.epss_score = None
            finding.epss_percentile = None
            finding.epss_fetched_at = None

        finding.save(update_fields=[
            "description",
            "cvss_vector",
            "cvss_base",
            "cwe_ids",
            "epss_score",
            "epss_percentile",
            "epss_fetched_at",
            "nvd_fetched_at",
            "updated_at",
        ])
    except Exception:
        pass


class ReportFindingsView(APIView):
    """GET /api/reports/{rid}/findings   POST /api/reports/{rid}/findings"""

    # 1. TURN AUTHENTICATION BACK ON
    permission_classes = (IsAuthenticated,)  

    def get(self, request, report_id: int):
        report = get_report_or_404_for_member(Report, report_id, request.user)
        qs = report.findings.all().prefetch_related("screenshots")
        return Response(FindingSerializer(qs, many=True, context={"request": request}).data)

    def post(self, request, report_id: int):
        # 2. KEEP THIS HERE: Validate data before hitting the database (Fail Fast)
        ser = FindingSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        
        # 3. Database lookup happens after validation
        report = get_report_or_404_for_member(Report, report_id, request.user)
        if report.is_locked:
            raise ReportLocked()
            
        with transaction.atomic():
            finding = ser.save(report=report, serial_no=_next_serial(report))
        enrich_finding_from_cve(finding)
        return Response(
            FindingSerializer(finding, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class FindingDetailView(APIView):
    """GET / PATCH / DELETE /api/reports/{rid}/findings/{fid}"""

    permission_classes = (IsAuthenticated,)

    def _get(self, report_id: int, fid: int, user) -> tuple[Report, Finding]:
        report = get_report_or_404_for_member(Report, report_id, user)
        finding = get_object_or_404(Finding, pk=fid, report=report)
        return report, finding

    def get(self, request, report_id: int, fid: int):
        _, finding = self._get(report_id, fid, request.user)
        return Response(FindingSerializer(finding, context={"request": request}).data)

    def patch(self, request, report_id: int, fid: int):
        report, finding = self._get(report_id, fid, request.user)
        if report.is_locked:
            raise ReportLocked()
        ser = FindingSerializer(
            finding, data=request.data, partial=True, context={"request": request}
        )
        ser.is_valid(raise_exception=True)
        finding = ser.save()
        enrich_finding_from_cve(finding)
        return Response(FindingSerializer(finding, context={"request": request}).data)

    def delete(self, request, report_id: int, fid: int):
        report, finding = self._get(report_id, fid, request.user)
        if report.is_locked:
            raise ReportLocked()
        with transaction.atomic():
            finding.delete()
            _renumber_findings(report)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReportFindingsReorderView(APIView):
    """POST /api/reports/{rid}/findings/reorder   body: {"order": [id, id, ...]}"""

    permission_classes = (IsAuthenticated,)

    def post(self, request, report_id: int):
        report = get_report_or_404_for_member(Report, report_id, request.user)
        if report.is_locked:
            raise ReportLocked()
        order = request.data.get("order")
        if not isinstance(order, list) or not all(isinstance(x, int) for x in order):
            raise ValidationError({"order": "must be a list of finding ids."})
        owned = set(report.findings.values_list("id", flat=True))
        if set(order) != owned:
            raise ValidationError({"order": "must reference exactly the report's findings."})
        with transaction.atomic():
            for idx, fid in enumerate(order, start=1):
                Finding.objects.filter(pk=fid, report=report).update(serial_no=idx)
        qs = report.findings.all().prefetch_related("screenshots")
        return Response(FindingSerializer(qs, many=True, context={"request": request}).data)


class FindingScreenshotsView(APIView):
    """POST /api/reports/{rid}/findings/{fid}/screenshots  (multipart)"""

    permission_classes = (IsAuthenticated,)
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, report_id: int, fid: int):
        report = get_report_or_404_for_member(Report, report_id, request.user)
        if report.is_locked:
            raise ReportLocked()
        finding = get_object_or_404(Finding, pk=fid, report=report)

        upload = request.FILES.get("image")
        if upload is None:
            raise ValidationError({"image": "this field is required."})
        try:
            content = validate_and_resize_image(upload, upload.name)
        except ValueError as exc:
            raise ValidationError({"image": str(exc)})

        ss = FindingScreenshot(
            finding=finding,
            caption=request.data.get("caption", ""),
            order=_next_order(finding),
        )
        ss.image.save(content.name, content, save=True)
        return Response(
            FindingScreenshotSerializer(ss, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class ScreenshotDetailView(APIView):
    """PATCH / DELETE /api/reports/{rid}/findings/{fid}/screenshots/{ssid}"""

    permission_classes = (IsAuthenticated,)
    parser_classes = (JSONParser, FormParser, MultiPartParser)

    def _get(
        self, report_id: int, fid: int, ssid: int, user
    ) -> tuple[Report, Finding, FindingScreenshot]:
        report = get_report_or_404_for_member(Report, report_id, user)
        finding = get_object_or_404(Finding, pk=fid, report=report)
        ss = get_object_or_404(FindingScreenshot, pk=ssid, finding=finding)
        return report, finding, ss

    def patch(self, request, report_id: int, fid: int, ssid: int):
        report, _, ss = self._get(report_id, fid, ssid, request.user)
        if report.is_locked:
            raise ReportLocked()
        if "caption" in request.data:
            ss.caption = request.data.get("caption") or ""
            ss.save(update_fields=["caption", "updated_at"])
        return Response(FindingScreenshotSerializer(ss, context={"request": request}).data)

    def delete(self, request, report_id: int, fid: int, ssid: int):
        report, finding, ss = self._get(report_id, fid, ssid, request.user)
        if report.is_locked:
            raise ReportLocked()
        with transaction.atomic():
            ss.image.delete(save=False)
            ss.delete()
            _renumber_screenshots(finding)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FindingScreenshotsReorderView(APIView):
    """POST /api/reports/{rid}/findings/{fid}/screenshots/reorder"""

    permission_classes = (IsAuthenticated,)

    def post(self, request, report_id: int, fid: int):
        report = get_report_or_404_for_member(Report, report_id, request.user)
        if report.is_locked:
            raise ReportLocked()
        finding = get_object_or_404(Finding, pk=fid, report=report)
        order = request.data.get("order")
        if not isinstance(order, list) or not all(isinstance(x, int) for x in order):
            raise ValidationError({"order": "must be a list of screenshot ids."})
        owned = set(finding.screenshots.values_list("id", flat=True))
        if set(order) != owned:
            raise ValidationError(
                {"order": "must reference exactly the finding's screenshots."}
            )
        with transaction.atomic():
            for idx, sid in enumerate(order, start=1):
                FindingScreenshot.objects.filter(pk=sid, finding=finding).update(order=idx)
        return Response(
            FindingScreenshotSerializer(
                finding.screenshots.all(), many=True, context={"request": request}
            ).data
        )
