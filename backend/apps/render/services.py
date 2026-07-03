from __future__ import annotations

from apps.reports.models import Report

def build_context(report: Report) -> dict:
    """Builds a flat dictionary suitable for both Jinja2 and Django template rendering."""
    # Base report fields
    context = {
        "project_title": report.project.name,
        "report_code": report.report_code,
        "title": report.title,
        "start_date": report.test_start.isoformat() if report.test_start else None,
        "end_date": report.test_end.isoformat() if report.test_end else None,
        "submitted_on": report.submitted_on.isoformat() if report.submitted_on else None,
        "testbed_description": report.testbed_description,
        "contact_person": report.contact_person,
        "client_name": report.project.client.name,
    }

    # SharedReportContext fields
    if hasattr(report, "context"):
        rc = report.context
        context.update({
            "vulnerable_location": rc.vulnerable_location,
            "key_observations": rc.key_observations,
            "manpower": rc.manpower,
            "standards": rc.standards,
            "tools": rc.tools,
        })
    else:
        context.update({
            "vulnerable_location": "",
            "key_observations": "",
            "manpower": [],
            "standards": [],
            "tools": [],
        })

    # Findings
    findings_qs = report.findings.all().prefetch_related("screenshots")
    
    findings_list = []
    severity_counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0, "Info": 0}
    findings_by_severity = {"Critical": [], "High": [], "Medium": [], "Low": [], "Info": []}

    for f in findings_qs:
        sev = f.severity.capitalize()
        # Ensure it maps to our buckets if the underlying data has something else
        if sev not in severity_counts:
            sev = "Info"
        
        screenshots_data = []
        for s in f.screenshots.all():
            screenshots_data.append({
                "file_path": s.image.path if s.image else None,
                "file_url": s.image.url if s.image else None,
                "caption": s.caption,
            })

        finding_dict = {
            "serial_no": f.serial_no,
            "name": f.name,
            "severity": sev,
            "vuln_path_port_url": f.vuln_path_port_url,
            "vuln_parameter": f.vuln_parameter,
            "description": f.description,
            "recommendations": f.recommendations,
            "references_text": f.references_text,
            "additional_observations": f.additional_observations,
            "cve_id": f.cve_id,
            "cwe_ids": f.cwe_ids,
            "cvss_vector": f.cvss_vector,
            "cvss_base": float(f.cvss_base) if f.cvss_base is not None else None,
            "cvss_temporal": float(f.cvss_temporal) if f.cvss_temporal is not None else None,
            "cvss_environmental": float(f.cvss_environmental) if f.cvss_environmental is not None else None,
            "epss_score": float(f.epss_score) if f.epss_score is not None else None,
            "epss_percentile": float(f.epss_percentile) if f.epss_percentile is not None else None,
            "screenshots": screenshots_data,
        }
        
        findings_list.append(finding_dict)
        findings_by_severity[sev].append(finding_dict)
        severity_counts[sev] += 1

    # summary_index ordered by severity
    summary_index = []
    for sev in ["Critical", "High", "Medium", "Low", "Info"]:
        summary_index.extend(findings_by_severity[sev])

    context["findings"] = findings_list
    context["findings_by_severity"] = findings_by_severity
    context["summary_index"] = summary_index
    context["severity_counts"] = severity_counts
    context["total_findings"] = len(findings_list)

    return context

import os
import logging
import zipfile
import docxtpl

logger = logging.getLogger(__name__)

def render_docx(report: Report, template_path: str, output_path: str) -> None:
    if not template_path or not os.path.exists(template_path) or os.path.getsize(template_path) == 0:
        raise ValueError("Template file missing or empty")
    
    try:
        doc = docxtpl.DocxTemplate(template_path)
    except (zipfile.BadZipFile, KeyError):
        raise ValueError("Template .docx is corrupted or missing word/document.xml")

    context = build_context(report)

    for sev, findings in context.get("findings_by_severity", {}).items():
        for finding in findings:
            valid_screenshots = []
            for s in finding.get("screenshots", []):
                fp = s.get("file_path")
                if fp and os.path.exists(fp):
                    try:
                        # docxtpl.shared.Inches doesn't exist, docx.shared.Inches exists
                        from docx.shared import Inches
                        inline_image = docxtpl.InlineImage(doc, fp, width=Inches(6))
                        s["file_path"] = inline_image
                        valid_screenshots.append(s)
                    except Exception as e:
                        logger.warning(f"Failed to process image {fp}: {e}")
                else:
                    logger.warning(f"Screenshot file missing at {fp}, skipping.")
            finding["screenshots"] = valid_screenshots

    doc.render(context)
    doc.save(output_path)
