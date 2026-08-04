from django.utils import timezone
from django.conf import settings

def _sort_findings(findings):
    SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    return sorted(
        findings,
        key=lambda f: (SEVERITY_ORDER.get(f["severity"], 99), -(f["cvss_base"] or 0))
    )

def _normalize_manpower(items):
    res = []
    for m in items or []:
        if isinstance(m, dict):
            res.append({"name": str(m.get("name", "")), "role": str(m.get("role", ""))})
        elif isinstance(m, str) and m.strip():
            res.append({"name": m.strip(), "role": ""})
    return res

def _normalize_standards(items):
    res = []
    for s in items or []:
        if isinstance(s, dict):
            res.append({"standard": str(s.get("standard", "")), "version": str(s.get("version", "")), "applicability": str(s.get("applicability", ""))})
        elif isinstance(s, str) and s.strip():
            res.append({"standard": s.strip(), "version": "", "applicability": ""})
    return res

def _normalize_tools(items):
    res = []
    for t in items or []:
        if isinstance(t, dict):
            res.append({"tool": str(t.get("tool", "")), "version": str(t.get("version", "")), "purpose": str(t.get("purpose", ""))})
        elif isinstance(t, str) and t.strip():
            res.append({"tool": t.strip(), "version": "", "purpose": ""})
    return res

def build_context(report) -> dict:
    """
    The ONLY function in this app allowed to query the database for rendering
    purposes. Returns a dict conforming exactly to context_schema.json.
    """
    if not report.title:
        raise ValueError("Report title cannot be blank")

    # Prefetch findings screenshots
    findings_qs = report.findings.prefetch_related("screenshots")

    # Fetch SharedReportContext safely via related_name="context"
    shared_context = getattr(report, "context", None)
    if shared_context is None:
        from apps.reports.models import SharedReportContext
        shared_context = SharedReportContext(report=report)

    # Lead tester information from SharedReportContext
    lead_tester_name = shared_context.lead_tester_name or ""
    lead_tester_title = shared_context.lead_tester_title or ""
    lead_tester_email = shared_context.lead_tester_email or ""

    # Client contact information from SharedReportContext with Client fallback
    client = report.project.client if report.project else None
    client_name = client.name if client else ""
    client_contact_name = shared_context.client_contact_name or ""
    client_contact_title = shared_context.client_contact_title or ""
    # Fall back to Client contact_email if SharedReportContext email is blank
    client_contact_email = shared_context.client_contact_email or (client.contact_email if client else "")

    # Dates
    submit_date = report.submitted_on if report.submitted_on else timezone.now()
    project = report.project if report.project else None
    test_start = report.test_start or (project.start_date if project else None)
    test_end = report.test_end or (project.end_date if project else None)
    assessment_start_date = test_start.strftime("%B %d, %Y") if test_start else ""
    assessment_end_date = test_end.strftime("%B %d, %Y") if test_end else ""

    # Prefer shared_context.testing_duration (analyst override); fall back to computed start/end duration
    testing_duration = shared_context.testing_duration or ""
    if not testing_duration and test_start and test_end:
        days = (test_end - test_start).days
        testing_duration = f"{days} day{'s' if days != 1 else ''}"

    # Build findings list
    raw_findings = []
    severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}

    for f in findings_qs:
        sev = getattr(f.severity, "lower", lambda: "info")()
        if sev not in severity_counts:
            sev = "info"
        
        cve_cwe_parts = []
        if f.cve_id:
            cve_cwe_parts.append(f.cve_id)
        if f.cwe_ids:
            cve_cwe_parts.extend(f.cwe_ids)
        cve_cwe = ", ".join(cve_cwe_parts)

        screenshots = []
        for s in f.screenshots.all():
            screenshots.append({
                "file_path": s.image.path if s.image else "",
                "file_url": s.image.url if s.image else "",
                "caption": s.caption or ""
            })

        raw_findings.append({
            "finding_id": f"PTT-{f.serial_no:03d}",
            "finding_name": f.name or "",
            "description": f.description or "",
            "affected_endpoint": f.vuln_path_port_url or "",
            "severity": sev,
            "cvss_score": str(f.cvss_base) if f.cvss_base is not None else "",
            "cve_cwe": cve_cwe,
            "remediation": f.recommendations or "",
            "references": f.references_text or "",
            "status": f.status.lower() if hasattr(f, 'status') else "open",
            "screenshots": screenshots,
            "vuln_parameter": f.vuln_parameter or "",
            "cvss_vector": f.cvss_vector or "",
            "cvss_base": float(f.cvss_base) if f.cvss_base is not None else None,
            "cvss_temporal": float(f.cvss_temporal) if f.cvss_temporal is not None else None,
            "cvss_environmental": float(f.cvss_environmental) if f.cvss_environmental is not None else None,
            "epss_score": float(f.epss_score) if f.epss_score is not None else None,
            "epss_percentile": float(f.epss_percentile) if f.epss_percentile is not None else None
        })

    sorted_findings = _sort_findings(raw_findings)
    for f in sorted_findings:
        severity_counts[f["severity"]] += 1

    pt_type = report.type or ""
    
    ctx = {
        "report": {
            "company_name": getattr(settings, "COMPANY_NAME", "CSU"),
            "report_title": report.title,
            "report_date_month": submit_date.strftime("%B"),
            "report_date_day": str(submit_date.day),
            "report_date_year": str(submit_date.year),
            "project_code": report.report_code or "",
            "report_version": "1.0", # default 1.0 if not modeled
            "client_name": client_name,
            "client_contact_name": client_contact_name,
            "client_contact_title": client_contact_title,
            "client_contact_email": client_contact_email,
            "lead_tester_name": lead_tester_name,
            "lead_tester_title": lead_tester_title,
            "lead_tester_email": lead_tester_email,
            "assessment_start_date": assessment_start_date,
            "assessment_end_date": assessment_end_date,
            "testing_duration": testing_duration,
            "executive_summary": shared_context.executive_summary or shared_context.key_observations or "",
            "manpower": _normalize_manpower(shared_context.manpower),
            "standards": _normalize_standards(shared_context.standards),
            "tools": _normalize_tools(shared_context.tools),
            "penetration_tests": [
                {
                    "type": pt_type,
                    "scope_details": shared_context.scope_description or "",
                    "scope_exclusions": shared_context.scope_exclusions or [],
                    "client_allowances": shared_context.client_allowances or [],
                    "testing_activities": shared_context.testing_activities or [],
                    "finding_categories": shared_context.finding_categories or [],
                    "severity_counts": severity_counts,
                    "findings": sorted_findings
                }
            ],
            "appendices": []
        }
    }

    return ctx

