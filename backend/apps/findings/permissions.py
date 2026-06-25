"""Helpers for findings/screenshots permission checks.

Membership is enforced through `Project.has_member`. Edits require the parent
Report to not be in `final` status — phase doc §10: "Cannot edit a finding
when its parent Report is `status='final'`."
"""
from __future__ import annotations

from django.http import Http404
from rest_framework.exceptions import APIException


class ReportLocked(APIException):
    """Raised when a writer tries to mutate findings on a final report."""

    status_code = 409
    default_detail = "Report is final and locked. Reopen it to edit findings."
    default_code = "report_locked"


def get_report_or_404_for_member(report_model, report_id, user):
    """Fetch a Report and 404 if `user` isn't a member — avoids leaking existence."""
    try:
        report = report_model.objects.select_related("project", "project__client").get(pk=report_id)
    except report_model.DoesNotExist as exc:
        raise Http404 from exc
    if not report.project.has_member(user):
        raise Http404
    return report
