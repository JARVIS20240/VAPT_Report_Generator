from django.apps import AppConfig


class AuditConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.audit"
    label = "audit"

    def ready(self) -> None:
        # Import side-effects: connect signal handlers and register audited models.
        from . import signals  # noqa: F401  (registers receivers)
        from django.apps import apps

        from .registry import register

        # Phase 1
        User = apps.get_model("accounts", "User")
        register(User, fields=[
            "email", "first_name", "last_name", "role",
            "is_active", "is_staff", "is_superuser",
        ])

        # Phase 2 — clients + reports
        Client = apps.get_model("clients", "Client")
        register(Client, fields=[
            "name", "code", "contact_email", "logo",
        ])

        Project = apps.get_model("clients", "Project")
        register(Project, fields=[
            "client", "name", "scope", "start_date", "end_date", "lead",
        ])

        Report = apps.get_model("reports", "Report")
        register(Report, fields=[
            "project", "title", "report_code", "type", "status",
            "submitter", "submitted_on", "test_start", "test_end",
            "testbed_description", "contact_person", "template",
        ])

        SharedReportContext = apps.get_model("reports", "SharedReportContext")
        register(SharedReportContext, fields=[
            "report", "vulnerable_location", "key_observations",
            "manpower", "standards", "tools",
        ])

        # Phase 3 — findings + screenshots
        Finding = apps.get_model("findings", "Finding")
        register(Finding, fields=[
            "report", "serial_no", "name", "severity_override",
            "vuln_path_port_url", "vuln_parameter",
            "description", "recommendations", "references_text",
            "additional_observations",
            "cve_id", "cwe_ids",
            "cvss_vector", "cvss_base", "cvss_temporal", "cvss_environmental",
            "epss_score", "epss_percentile",
        ])
        FindingScreenshot = apps.get_model("findings", "FindingScreenshot")
        register(FindingScreenshot, fields=[
            "finding", "image", "caption", "order",
        ])
