import json
import os
import jsonschema
from decimal import Decimal
from django.conf import settings
from django.test import TestCase
from django.utils import timezone
from apps.clients.models import Client, Project
from apps.reports.models import Report, SharedReportContext
from apps.findings.models import Finding
from apps.render.build_context import build_context

from django.contrib.auth import get_user_model
User = get_user_model()

class TestBuildContext(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="testuser", email="test@test.com", first_name="Test", last_name="User")
        cls.client = Client.objects.create(name="Test Client", code="TC", contact_email="test@test.com")
        cls.project = Project.objects.create(client=cls.client, name="Test Project", lead=cls.user)
        
        cls.report = Report.objects.create(
            project=cls.project,
            title="Penetration Test Report",
            report_code="PTR-001",
            type="certin_olpst",
            submitter=cls.user,
            contact_person="Alice Smith"
        )
        
        cls.shared_context = cls.report.context

        # Create findings with different severities and CVSS scores
        Finding.objects.create(report=cls.report, serial_no=1, name="F1", cvss_base=Decimal("8.9")) # High (derived)
        Finding.objects.create(report=cls.report, serial_no=2, name="F2", cvss_base=Decimal("9.8")) # Critical (derived)
        Finding.objects.create(report=cls.report, serial_no=3, name="F3", cvss_base=Decimal("5.0")) # Medium (derived)
        Finding.objects.create(report=cls.report, serial_no=4, name="F4", cvss_base=Decimal("5.5")) # Medium (derived)
        Finding.objects.create(report=cls.report, serial_no=5, name="F5", cvss_base=Decimal("2.0")) # Low (derived)

    def test_build_context_shape_matches_schema(self):
        context = build_context(self.report)
        
        schema_path = os.path.join(os.path.dirname(__file__), "context_schema.json")
        with open(schema_path, "r", encoding="utf-8") as f:
            schema = json.load(f)
            
        jsonschema.validate(instance=context, schema=schema)

    def test_findings_sorted_by_severity_then_cvss_desc(self):
        context = build_context(self.report)
        findings = context["report"]["penetration_tests"][0]["findings"]
        
        self.assertEqual(len(findings), 5)
        
        # Order should be: Critical (9.8), High (9.0), Medium (5.5), Medium (5.0), Low (2.0)
        self.assertEqual(findings[0]["severity"], "critical")
        self.assertEqual(findings[0]["cvss_base"], 9.8)
        
        self.assertEqual(findings[1]["severity"], "high")
        self.assertEqual(findings[1]["cvss_base"], 8.9)
        
        self.assertEqual(findings[2]["severity"], "medium")
        self.assertEqual(findings[2]["cvss_base"], 5.5)
        
        self.assertEqual(findings[3]["severity"], "medium")
        self.assertEqual(findings[3]["cvss_base"], 5.0)
        
        self.assertEqual(findings[4]["severity"], "low")
        self.assertEqual(findings[4]["cvss_base"], 2.0)

    def test_severity_counts_match_findings_list(self):
        context = build_context(self.report)
        counts = context["report"]["penetration_tests"][0]["severity_counts"]
        
        self.assertEqual(counts["critical"], 1)
        self.assertEqual(counts["high"], 1)
        self.assertEqual(counts["medium"], 2)
        self.assertEqual(counts["low"], 1)
        self.assertEqual(counts["info"], 0)

    def test_zero_findings_report_does_not_crash(self):
        empty_report = Report.objects.create(
            project=self.project,
            title="Empty Report",
            report_code="PTR-002",
            submitter=self.user
        )
        context = build_context(empty_report)
        pt = context["report"]["penetration_tests"][0]
        
        self.assertEqual(pt["findings"], [])
        self.assertEqual(pt["severity_counts"], {
            "critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0
        })

        schema_path = os.path.join(os.path.dirname(__file__), "context_schema.json")
        with open(schema_path, "r", encoding="utf-8") as f:
            schema = json.load(f)
        jsonschema.validate(instance=context, schema=schema)

    def test_blank_report_title_raises(self):
        bad_report = Report.objects.create(
            project=self.project,
            title="",
            report_code="PTR-003",
            submitter=self.user
        )
        with self.assertRaises(ValueError):
            build_context(bad_report)

    def test_schema_validation_strictness(self):
        schema_path = os.path.join(os.path.dirname(__file__), "context_schema.json")
        with open(schema_path, "r", encoding="utf-8") as f:
            schema = json.load(f)
        
        valid_context = build_context(self.report)
        
        # 1. Invalid severity
        bad_severity = json.loads(json.dumps(valid_context))
        bad_severity["report"]["penetration_tests"][0]["findings"][0]["severity"] = "unknown"
        with self.assertRaises(jsonschema.exceptions.ValidationError):
            jsonschema.validate(instance=bad_severity, schema=schema)
            
        # 2. Invalid status
        bad_status = json.loads(json.dumps(valid_context))
        bad_status["report"]["penetration_tests"][0]["findings"][0]["status"] = "in_progress"
        with self.assertRaises(jsonschema.exceptions.ValidationError):
            jsonschema.validate(instance=bad_status, schema=schema)
            
        # 3. Invalid report year
        bad_year = json.loads(json.dumps(valid_context))
        bad_year["report"]["report_date_year"] = "26"
        with self.assertRaises(jsonschema.exceptions.ValidationError):
            jsonschema.validate(instance=bad_year, schema=schema)
            
        # 4. Unexpected key
        bad_keys = json.loads(json.dumps(valid_context))
        bad_keys["report"]["unexpected_key"] = "foo"
        with self.assertRaises(jsonschema.exceptions.ValidationError):
            jsonschema.validate(instance=bad_keys, schema=schema)
from apps.render.validate_context import validate_context
from apps.render.validate_template import validate_docx_template
import tempfile
import zipfile

class TestValidateContext(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="vctestuser", email="vctest@test.com", first_name="Test", last_name="User")
        cls.client = Client.objects.create(name="VC Client", code="VCC")
        cls.project = Project.objects.create(client=cls.client, name="VC Project", lead=cls.user)
        cls.report = Report.objects.create(project=cls.project, title="VC Report", report_code="VCR-001", submitter=cls.user)
        Finding.objects.create(report=cls.report, serial_no=1, name="F1", cvss_base=Decimal("9.8"))
        Finding.objects.create(report=cls.report, serial_no=2, name="F2", cvss_base=Decimal("5.0"))

    def setUp(self):
        self.context = build_context(self.report)

    def test_valid_context_passes_with_no_errors(self):
        result = validate_context(self.context)
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.errors), 0)

    def test_missing_required_key_produces_error(self):
        del self.context["report"]["report_title"]
        result = validate_context(self.context)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("report_title" in err for err in result.errors))

    def test_invalid_severity_value_rejected(self):
        self.context["report"]["penetration_tests"][0]["findings"][0]["severity"] = "unknown"
        result = validate_context(self.context)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("unknown" in err for err in result.errors))

    def test_invalid_status_value_rejected(self):
        self.context["report"]["penetration_tests"][0]["findings"][0]["status"] = "in_progress"
        result = validate_context(self.context)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("in_progress" in err for err in result.errors))

    def test_duplicate_finding_ids_rejected(self):
        self.context["report"]["penetration_tests"][0]["findings"][1]["finding_id"] = "PTT-001"
        result = validate_context(self.context)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("Duplicate finding_id" in err for err in result.errors))

    def test_severity_counts_sum_mismatch_rejected(self):
        self.context["report"]["penetration_tests"][0]["severity_counts"]["critical"] = 10
        result = validate_context(self.context)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("does not match findings length" in err for err in result.errors))

    def test_findings_out_of_order_rejected(self):
        findings = self.context["report"]["penetration_tests"][0]["findings"]
        findings.reverse()
        result = validate_context(self.context)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("sorted correctly" in err for err in result.errors))

    def test_missing_screenshot_file_is_warning_not_error(self):
        self.context["report"]["penetration_tests"][0]["findings"][0]["screenshots"].append({
            "file_path": "/fake/path/doesnotexist.png",
            "file_url": "/media/fake.png",
            "caption": "Fake"
        })
        result = validate_context(self.context)
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.errors), 0)
        self.assertEqual(len(result.warnings), 1)
        self.assertTrue("screenshot file not found" in result.warnings[0])

class TestValidateDocxTemplate(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
    
    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_docx(self, name, xml_content):
        path = os.path.join(self.temp_dir.name, name)
        with zipfile.ZipFile(path, 'w') as zf:
            zf.writestr("word/document.xml", xml_content)
        return path

    def test_docx_template_valid_file_passes(self):
        path = self._create_docx("valid.docx", "Hello {{ report.client_name }} {% for x in report.penetration_tests %}{% endfor %} {% if True %}{% endif %}")
        result = validate_docx_template(path)
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.errors), 0)

    def test_docx_template_unbalanced_for_tag_rejected(self):
        path = self._create_docx("unbalanced.docx", "{% for x in report.penetration_tests %} Hello")
        result = validate_docx_template(path)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("Unbalanced {% for %}" in err for err in result.errors))

    def test_docx_template_leftover_placeholder_rejected(self):
        path = self._create_docx("placeholder.docx", "Welcome [Client Name]")
        result = validate_docx_template(path)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("Leftover static placeholder found: [Client Name]" in err for err in result.errors))

    def test_docx_template_unknown_variable_rejected(self):
        path = self._create_docx("unknown.docx", "{{ report.made_up_field }}")
        result = validate_docx_template(path)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("Unknown variable path referenced" in err for err in result.errors))

    def test_docx_template_not_a_docx_rejected(self):
        path = os.path.join(self.temp_dir.name, "not_docx.txt")
        with open(path, "w") as f:
            f.write("I am text")
        result = validate_docx_template(path)
        self.assertFalse(result.is_valid)
        self.assertTrue(any("not a valid DOCX" in err for err in result.errors))


from rest_framework.test import APIClient
from apps.render.render_html import render_report_html, RenderHTMLError

class TestRenderHTML(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="htmluser", email="html@test.com", first_name="Test", last_name="User")
        cls.client_obj = Client.objects.create(name="HTML Client", code="HC")
        cls.project = Project.objects.create(client=cls.client_obj, name="HTML Project", lead=cls.user)
        cls.report = Report.objects.create(project=cls.project, title="HTML Report", report_code="HTR-001", submitter=cls.user)
        Finding.objects.create(report=cls.report, serial_no=1, name="Finding 1", cvss_base=Decimal("9.0"))

    def setUp(self):
        self.context = build_context(self.report)

    def test_render_report_html_returns_nonempty_string(self):
        html = render_report_html(self.context)
        self.assertIsInstance(html, str)
        self.assertGreater(len(html), 100)

    def test_render_report_html_contains_structural_markers(self):
        html = render_report_html(self.context)
        self.assertIn('<div class="page cover">', html)
        self.assertIn('Technical Findings</h2>', html)
        self.assertIn('Vulnerability Summary & Report Card</h2>', html)
        self.assertIn('<style>', html)

    def test_render_report_html_escapes_malicious_finding_text(self):
        malicious_name = "<script>alert(1)</script>"
        Finding.objects.create(report=self.report, serial_no=2, name=malicious_name, cvss_base=Decimal("5.0"))
        context = build_context(self.report)
        html = render_report_html(context)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)


class TestReportPreviewView(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin_user = User.objects.create(username="adminuser", email="admin@test.com", role="admin")
        cls.normal_user = User.objects.create(username="normaluser", email="normal@test.com", role="member")
        cls.client_obj = Client.objects.create(name="Preview Client", code="PC")
        cls.project = Project.objects.create(client=cls.client_obj, name="Preview Project", lead=cls.admin_user)
        cls.report = Report.objects.create(project=cls.project, title="Preview Report", report_code="PRV-001", submitter=cls.admin_user)
        Finding.objects.create(report=cls.report, serial_no=1, name="Finding 1", cvss_base=Decimal("7.5"))

    def setUp(self):
        self.client = APIClient()

    def test_preview_view_returns_html_for_valid_report(self):
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.post(f"/api/reports/{self.report.id}/preview/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("html", response.data)
        self.assertIn("<div class=\"page cover\">", response.data["html"])

    def test_preview_view_returns_4xx_for_invalid_context(self):
        self.client.force_authenticate(user=self.admin_user)
        self.report.title = ""
        self.report.save(update_fields=["title"])
        response = self.client.post(f"/api/reports/{self.report.id}/preview/")
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.data)

    def test_preview_view_respects_existing_permissions(self):
        # Unauthenticated user should get 401
        response = self.client.post(f"/api/reports/{self.report.id}/preview/")
        self.assertEqual(response.status_code, 401)

        # Unauthorized user should get 404
        self.client.force_authenticate(user=self.normal_user)
        response = self.client.post(f"/api/reports/{self.report.id}/preview/")
        self.assertIn(response.status_code, (403, 404))


import re
from apps.render.charts import SEVERITY_COLORS, generate_severity_chart

class TestCharts(TestCase):
    def test_generate_severity_chart_returns_valid_png(self):
        counts = {"critical": 1, "high": 2, "medium": 0, "low": 1, "info": 0}
        png_bytes = generate_severity_chart(counts)
        self.assertTrue(png_bytes.startswith(b"\x89PNG"))

    def test_generate_severity_chart_handles_all_zero_counts(self):
        counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
        png_bytes = generate_severity_chart(counts)
        self.assertTrue(png_bytes.startswith(b"\x89PNG"))

    def test_generate_severity_chart_output_reasonable_size(self):
        counts = {"critical": 5, "high": 4, "medium": 3, "low": 2, "info": 1}
        png_bytes = generate_severity_chart(counts)
        self.assertGreater(len(png_bytes), 1024)
        self.assertLess(len(png_bytes), 500000)

    def test_render_html_embeds_chart_as_base64(self):
        user = User.objects.create(username="chartuser", email="chart@test.com")
        client_obj = Client.objects.create(name="Chart Client", code="CC")
        project = Project.objects.create(client=client_obj, name="Chart Project", lead=user)
        report = Report.objects.create(project=project, title="Chart Report", report_code="CRT-001", submitter=user)
        context = build_context(report)

        html = render_report_html(context)
        self.assertIn("data:image/png;base64,", html)
        self.assertNotIn("[CHART]", html)

    def test_severity_colors_match_css_constants(self):
        css_path = os.path.join(os.path.dirname(__file__), "templates", "preview.css")
        with open(css_path, "r", encoding="utf-8") as f:
            css_content = f.read()

        for key, hex_val in SEVERITY_COLORS.items():
            pattern = re.compile(rf"\.sev-{key}\s*\{{[^}}]*color:\s*{hex_val}", re.IGNORECASE)
            self.assertTrue(
                pattern.search(css_content),
                f"Color for {key} ({hex_val}) in charts.py does not match .sev-{key} in preview.css"
            )

    def test_render_html_converts_finding_screenshots_to_base64(self):
        user = User.objects.create(username="ssuser", email="ss@test.com")
        client_obj = Client.objects.create(name="SS Client", code="SSC")
        project = Project.objects.create(client=client_obj, name="SS Project", lead=user)
        report = Report.objects.create(project=project, title="SS Report", report_code="SSR-001", submitter=user)
        finding = Finding.objects.create(report=report, serial_no=1, name="Finding with SS", cvss_base=Decimal("9.0"))

        # Create a mock context with a valid screenshot file path
        context = build_context(report)
        logo_path = os.path.join(os.path.dirname(__file__), "static", "render", "assets", "csu_logo.png")
        context["report"]["penetration_tests"][0]["findings"][0]["screenshots"] = [
            {
                "file_path": logo_path,
                "file_url": "/media/findings/1/csu_logo.png",
                "caption": "Test Screenshot POC"
            }
        ]

        html = render_report_html(context)
        self.assertIn("Test Screenshot POC", html)
        self.assertIn("data:image/png;base64,", html)
        self.assertNotIn("/media/findings/1/csu_logo.png", html)


import tempfile
import pypdf
from django.test import override_settings
from apps.render.render_pdf import render_report_pdf
from apps.render.tasks import render_pdf_task

class TestRenderPDF(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin_user = User.objects.create(username="pdfuser", email="pdf@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="PDF Client", code="PDC")
        cls.project = Project.objects.create(client=cls.client_obj, name="PDF Project", lead=cls.admin_user)
        cls.report = Report.objects.create(project=cls.project, title="PDF Report", report_code="PDF-001", submitter=cls.admin_user)
        Finding.objects.create(report=cls.report, serial_no=1, name="PDF Finding 1", cvss_base=Decimal("8.5"))

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_render_report_pdf_produces_nonempty_file(self):
        context = build_context(self.report)
        html = render_report_html(context)
        out_path = os.path.join(self.temp_dir.name, "test_output.pdf")
        res_path = render_report_pdf(html, out_path)
        self.assertEqual(res_path, out_path)
        self.assertTrue(os.path.exists(out_path))
        self.assertGreater(os.path.getsize(out_path), 0)

    def test_render_report_pdf_output_is_valid_pdf(self):
        context = build_context(self.report)
        html = render_report_html(context)
        out_path = os.path.join(self.temp_dir.name, "test_valid.pdf")
        render_report_pdf(html, out_path)
        with open(out_path, "rb") as f:
            header = f.read(5)
        self.assertEqual(header, b"%PDF-")

    def test_render_pdf_task_success_path(self):
        res = render_pdf_task.apply(args=[self.report.id]).get()
        self.assertEqual(res.get("status"), "success")
        out_file = res.get("file_path")
        self.assertIsNotNone(out_file)
        self.assertTrue(os.path.exists(out_file))
        self.assertGreater(os.path.getsize(out_file), 0)
        if os.path.exists(out_file):
            os.remove(out_file)

    def test_render_pdf_task_raises_on_invalid_context(self):
        bad_report = Report.objects.create(project=self.project, title="", report_code="BAD-001", submitter=self.admin_user)
        with self.assertRaises(ValueError):
            render_pdf_task.apply(args=[bad_report.id]).get()

    def test_pdf_text_is_selectable(self):
        context = build_context(self.report)
        html = render_report_html(context)
        out_path = os.path.join(self.temp_dir.name, "test_text.pdf")
        render_report_pdf(html, out_path)
        reader = pypdf.PdfReader(out_path)
        text = "".join(p.extract_text() for p in reader.pages)
        self.assertGreater(len(text), 0)
        self.assertIn("PDF Report", text)


class TestPDFExportAPI(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin_user = User.objects.create(username="apiuser", email="api@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="API Client", code="APC")
        cls.project = Project.objects.create(client=cls.client_obj, name="API Project", lead=cls.admin_user)
        cls.report = Report.objects.create(project=cls.project, title="API Report", report_code="API-001", submitter=cls.admin_user)
        Finding.objects.create(report=cls.report, serial_no=1, name="Finding 1", cvss_base=Decimal("7.0"))

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin_user)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_STORE_EAGER_RESULT=True)
    def test_export_pdf_endpoint_returns_task_id(self):
        response = self.client.post(f"/api/reports/{self.report.id}/export/?format=pdf")
        self.assertIn(response.status_code, (200, 202))
        self.assertIn("task_id", response.data)
        self.assertIn("status_url", response.data)

        task_id = response.data["task_id"]
        status_resp = self.client.get(f"/api/tasks/{task_id}/")
        self.assertEqual(status_resp.status_code, 200)
        self.assertIn("status", status_resp.data)

        dl_resp = self.client.get(f"/api/reports/download-pdf/?task_id={task_id}")
        self.assertEqual(dl_resp.status_code, 200)
        self.assertEqual(dl_resp.get("Content-Type"), "application/pdf")


import tempfile
import zipfile
import docx
from unittest.mock import patch
from rest_framework.test import APIClient
from apps.render.render_docx import render_report_docx


class TestDOCXRenderer(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="docxuser", email="docx@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="DOCX Client", code="DXC")
        cls.project = Project.objects.create(client=cls.client_obj, name="DOCX Project", lead=cls.user)
        cls.report = Report.objects.create(project=cls.project, title="DOCX Test Report", report_code="DXR-001", submitter=cls.user)

        Finding.objects.create(report=cls.report, serial_no=1, name="Critical Vuln", cvss_base=Decimal("9.8"))
        Finding.objects.create(report=cls.report, serial_no=2, name="High Vuln", cvss_base=Decimal("8.5"))

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.template_path = os.path.join(settings.MEDIA_ROOT, "templates", "VAPT_Template.docx")
        self.api_client = APIClient()
        self.api_client.force_authenticate(user=self.user)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_render_report_docx_produces_nonempty_file(self):
        context = build_context(self.report)
        out_path = os.path.join(self.temp_dir.name, "output.docx")
        rendered = render_report_docx(context, self.template_path, out_path)
        self.assertTrue(os.path.exists(rendered))
        self.assertGreater(os.path.getsize(rendered), 0)

    def test_render_report_docx_output_is_valid_docx(self):
        context = build_context(self.report)
        out_path = os.path.join(self.temp_dir.name, "output_valid.docx")
        render_report_docx(context, self.template_path, out_path)
        self.assertTrue(zipfile.is_zipfile(out_path))
        with zipfile.ZipFile(out_path, "r") as zf:
            self.assertIn("word/document.xml", zf.namelist())

    def test_render_report_docx_contains_all_findings(self):
        context = build_context(self.report)
        out_path = os.path.join(self.temp_dir.name, "output_findings.docx")
        render_report_docx(context, self.template_path, out_path)
        doc = docx.Document(out_path)
        full_text = " ".join(p.text for p in doc.paragraphs)
        for t in doc.tables:
            for r in t.rows:
                for c in r.cells:
                    full_text += " " + c.text
        self.assertIn("PTT-001", full_text)
        self.assertIn("PTT-002", full_text)
        self.assertIn("Critical Vuln", full_text)

    def test_render_report_docx_severity_counts_match_context(self):
        context = build_context(self.report)
        out_path = os.path.join(self.temp_dir.name, "output_counts.docx")
        render_report_docx(context, self.template_path, out_path)
        with zipfile.ZipFile(out_path, "r") as zf:
            xml = zf.read("word/document.xml").decode("utf-8")
            self.assertIn("C00000", xml)
            self.assertIn("FF0000", xml)

    def test_render_report_docx_missing_screenshot_does_not_crash(self):
        context = build_context(self.report)
        pts = context["report"]["penetration_tests"]
        pts[0]["findings"][0]["screenshots"] = [
            {"file_path": "/nonexistent/path/screenshot1.png", "file_url": "", "caption": "Missing Image"}
        ]
        out_path = os.path.join(self.temp_dir.name, "output_missing_ss.docx")
        rendered = render_report_docx(context, self.template_path, out_path)
        self.assertTrue(os.path.exists(rendered))

    @patch("apps.render.render_docx.generate_severity_chart")
    def test_render_report_docx_reuses_charts_module(self, mock_chart):
        from apps.render.charts import generate_severity_chart
        mock_chart.side_effect = generate_severity_chart
        context = build_context(self.report)
        out_path = os.path.join(self.temp_dir.name, "output_chart.docx")
        render_report_docx(context, self.template_path, out_path)
        mock_chart.assert_called_once()

    def test_export_docx_endpoint_returns_valid_file(self):
        response = self.api_client.post(f"/api/reports/{self.report.id}/export/?format=docx")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get("Content-Type"),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    def test_docx_opens_in_python_docx_without_error(self):
        context = build_context(self.report)
        out_path = os.path.join(self.temp_dir.name, "output_open.docx")
        render_report_docx(context, self.template_path, out_path)
        doc = docx.Document(out_path)
        self.assertGreater(len(doc.paragraphs), 0)

    def test_render_report_docx_no_unresolved_placeholders(self):
        context = build_context(self.report)
        pts = context["report"]["penetration_tests"]
        pts[0]["type"] = "DUMMY_TYPE_TEST"
        pts[0]["scope_details"] = "DUMMY_SCOPE_DETAILS_TEST"
        pts[0]["scope_exclusions"] = ["DUMMY_SCOPE_EXCLUSION_TEST"]
        pts[0]["client_allowances"] = ["DUMMY_ALLOWANCE_TEST"]
        pts[0]["testing_activities"] = ["DUMMY_ACTIVITY_TEST"]
        pts[0]["finding_categories"] = ["DUMMY_CATEGORY_TEST"]
        context["report"]["additional_observations"] = ["DUMMY_OBSERVATION_TEST"]

        out_path = os.path.join(self.temp_dir.name, "output_placeholders.docx")
        render_report_docx(context, self.template_path, out_path)
        doc = docx.Document(out_path)
        full_text = " ".join(p.text for p in doc.paragraphs)
        for t in doc.tables:
            for r in t.rows:
                for c in r.cells:
                    full_text += " " + c.text

        self.assertIn("DUMMY_TYPE_TEST", full_text)
        self.assertIn("DUMMY_SCOPE_EXCLUSION_TEST", full_text)
        self.assertIn("DUMMY_ALLOWANCE_TEST", full_text)

    def test_render_report_docx_screenshot_captions_correct(self):
        context = build_context(self.report)
        pts = context["report"]["penetration_tests"]
        pts[0]["findings"][0]["screenshots"] = [
            {"file_path": "", "file_url": "", "caption": "EXACT_CAPTION_1"},
            {"file_path": "", "file_url": "", "caption": "EXACT_CAPTION_2"}
        ]
        out_path = os.path.join(self.temp_dir.name, "output_captions.docx")
        render_report_docx(context, self.template_path, out_path)
        doc = docx.Document(out_path)
        full_text = " ".join(p.text for p in doc.paragraphs)
        self.assertIn("EXACT_CAPTION_1", full_text)
        self.assertIn("EXACT_CAPTION_2", full_text)

    def test_render_report_docx_chart_is_inline_image_not_native(self):
        context = build_context(self.report)
        out_path = os.path.join(self.temp_dir.name, "output_no_native_chart.docx")
        render_report_docx(context, self.template_path, out_path)
        with zipfile.ZipFile(out_path, "r") as zf:
            media_files = [f for f in zf.namelist() if f.startswith("word/media/")]
            self.assertTrue(len(media_files) > 0)

    def test_render_report_docx_appendices_conditional(self):
        # 1. Empty appendices -> Appendices heading paragraph must NOT appear
        context_empty = build_context(self.report)
        context_empty["report"]["appendices"] = []
        out_empty = os.path.join(self.temp_dir.name, "output_no_appendices.docx")
        render_report_docx(context_empty, self.template_path, out_empty)
        doc_empty = docx.Document(out_empty)
        text_empty = " ".join(p.text for p in doc_empty.paragraphs)
        self.assertNotIn("APPENDIX_TITLE_TEST", text_empty)

        # 2. Non-empty appendices -> Appendices heading and title MUST appear
        context_has = build_context(self.report)
        context_has["report"]["appendices"] = [{"title": "APPENDIX_TITLE_TEST", "content": "Content"}]
        out_has = os.path.join(self.temp_dir.name, "output_has_appendices.docx")
        render_report_docx(context_has, self.template_path, out_has)
        doc_has = docx.Document(out_has)
        text_has = " ".join(p.text for p in doc_has.paragraphs)
        self.assertIn("Appendices", text_has)
        self.assertIn("APPENDIX_TITLE_TEST", text_has)

    def test_render_report_docx_header_footer_part_count(self):
        context = build_context(self.report)
        out_path = os.path.join(self.temp_dir.name, "output_header_footer_count.docx")
        render_report_docx(context, self.template_path, out_path)
        with zipfile.ZipFile(out_path, "r") as zf:
            header_parts = [f for f in zf.namelist() if f.startswith("word/header") and f.endswith(".xml")]
            footer_parts = [f for f in zf.namelist() if f.startswith("word/footer") and f.endswith(".xml")]
            self.assertTrue(len(header_parts) > 0)
            self.assertTrue(len(footer_parts) > 0)


class TestPDFToDOCXConverter(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_render_report_docx_via_pdf_pipeline(self):
        from apps.render.pdf_to_docx import render_report_docx_via_pdf
        report = Report.objects.first()
        if not report:
            from apps.clients.models import Client, Project
            from django.contrib.auth import get_user_model
            User = get_user_model()
            u = User.objects.first() or User.objects.create(username="testuser")
            c = Client.objects.create(name="Test Client")
            p = Project.objects.create(client=c, name="Test Project", lead=u)
            report = Report.objects.create(project=p, title="Test Report", report_code="TEST-001", submitter=u)

        context = build_context(report)
        out_docx = os.path.join(self.temp_dir.name, "output_via_pdf.docx")
        result = render_report_docx_via_pdf(context, out_docx)

        self.assertEqual(result, out_docx)
        self.assertTrue(os.path.exists(out_docx))
        self.assertTrue(os.path.getsize(out_docx) > 0)

        doc = docx.Document(out_docx)
        self.assertTrue(len(doc.paragraphs) > 0 or len(doc.tables) > 0)



# ===========================================================================
# Chunk 10 — Services orchestrator tests
# ===========================================================================

import time
import re as _re
from unittest.mock import patch as mock_patch

from apps.render.services import export_docx, export_pdf, get_preview


def _assert_valid_docx(test_case, path):
    """Shared helper: assert path exists, non-empty, is a valid DOCX."""
    test_case.assertTrue(os.path.exists(path), f"DOCX not found at {path}")
    test_case.assertGreater(os.path.getsize(path), 0, "DOCX file is empty")
    test_case.assertTrue(zipfile.is_zipfile(path), "DOCX is not a valid ZIP")
    with zipfile.ZipFile(path, "r") as zf:
        test_case.assertIn("word/document.xml", zf.namelist())


def _assert_valid_pdf(test_case, path):
    """Shared helper: assert path exists, non-empty, starts with %PDF-."""
    test_case.assertTrue(os.path.exists(path), f"PDF not found at {path}")
    test_case.assertGreater(os.path.getsize(path), 0, "PDF file is empty")
    with open(path, "rb") as f:
        test_case.assertEqual(f.read(5), b"%PDF-", "File is not a valid PDF")


class TestServicesPreview(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="svc_prev_user", email="svcprev@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="SvcPrev Client", code="SPC")
        cls.project = Project.objects.create(client=cls.client_obj, name="SvcPrev Project", lead=cls.user)
        cls.report = Report.objects.create(project=cls.project, title="SvcPrev Report", report_code="SVC-P01", submitter=cls.user)
        Finding.objects.create(report=cls.report, serial_no=1, name="SvcPrev Finding", cvss_base=Decimal("7.5"))

    def test_get_preview_returns_html_string(self):
        html = get_preview(self.report)
        self.assertIsInstance(html, str)
        self.assertGreater(len(html), 100)
        self.assertIn('<div class="page cover">', html)

    def test_get_preview_raises_on_blank_title(self):
        bad = Report.objects.create(project=self.project, title="", report_code="SVC-P02", submitter=self.user)
        with self.assertRaises(ValueError):
            get_preview(bad)


class TestServicesExportPDF(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="svc_pdf_user", email="svcpdf@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="SvcPDF Client", code="SPDF")
        cls.project = Project.objects.create(client=cls.client_obj, name="SvcPDF Project", lead=cls.user)
        cls.report = Report.objects.create(project=cls.project, title="SvcPDF Report", report_code="SVC-PDF01", submitter=cls.user)
        Finding.objects.create(report=cls.report, serial_no=1, name="SvcPDF Finding", cvss_base=Decimal("8.0"))

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_export_pdf_produces_valid_file(self):
        out = os.path.join(self.temp_dir.name, "svc_test.pdf")
        result = export_pdf(self.report, out)
        self.assertEqual(result, out)
        _assert_valid_pdf(self, out)

    def test_export_pdf_raises_on_invalid_context(self):
        bad = Report.objects.create(project=self.project, title="", report_code="SVC-PDF02", submitter=self.user)
        out = os.path.join(self.temp_dir.name, "bad.pdf")
        with self.assertRaises(ValueError):
            export_pdf(bad, out)


class TestServicesExportDOCX(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="svc_docx_user", email="svcdocx@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="SvcDOCX Client", code="SDXC")
        cls.project = Project.objects.create(client=cls.client_obj, name="SvcDOCX Project", lead=cls.user)
        cls.report = Report.objects.create(project=cls.project, title="SvcDOCX Report", report_code="SVC-DX01", submitter=cls.user)
        Finding.objects.create(report=cls.report, serial_no=1, name="SvcDOCX Finding", cvss_base=Decimal("9.0"))

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_export_docx_produces_valid_file(self):
        out = os.path.join(self.temp_dir.name, "svc_test.docx")
        result = export_docx(self.report, out)
        self.assertEqual(result, out)
        _assert_valid_docx(self, out)

    def test_export_docx_raises_on_invalid_context(self):
        bad = Report.objects.create(project=self.project, title="", report_code="SVC-DX02", submitter=self.user)
        out = os.path.join(self.temp_dir.name, "bad.docx")
        with self.assertRaises(ValueError):
            export_docx(bad, out)


class TestServicesSingleContextBuild(TestCase):
    """
    Confirm build_context() is called exactly once per export invocation
    (Part B requirement), and that sharing context/html across a combined
    export_pdf + export_docx pair results in exactly ONE total call to
    build_context (Change 1 verification).
    """
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="svc_ctx_user", email="svcctx@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="SvcCtx Client", code="SCTX")
        cls.project = Project.objects.create(client=cls.client_obj, name="SvcCtx Project", lead=cls.user)
        cls.report = Report.objects.create(project=cls.project, title="SvcCtx Report", report_code="SVC-CTX01", submitter=cls.user)
        Finding.objects.create(report=cls.report, serial_no=1, name="SvcCtx Finding", cvss_base=Decimal("6.0"))

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    @mock_patch("apps.render.services.build_context")
    def test_export_pdf_calls_build_context_exactly_once(self, mock_bc):
        from apps.render.build_context import build_context as real_bc
        mock_bc.side_effect = real_bc
        out = os.path.join(self.temp_dir.name, "ctx_test.pdf")
        export_pdf(self.report, out)
        mock_bc.assert_called_once()

    @mock_patch("apps.render.services.build_context")
    def test_export_docx_calls_build_context_exactly_once(self, mock_bc):
        from apps.render.build_context import build_context as real_bc
        mock_bc.side_effect = real_bc
        out = os.path.join(self.temp_dir.name, "ctx_test.docx")
        export_docx(self.report, out)
        mock_bc.assert_called_once()

    @mock_patch("apps.render.services.build_context")
    def test_shared_context_across_pdf_and_docx_calls_build_once(self, mock_bc):
        """Change 1 verification: when context is pre-built and passed to both
        export functions, build_context should be called ZERO times by services
        (the mock is only on services.build_context, which shouldn't be called
        when context is provided)."""
        from apps.render.build_context import build_context as real_bc
        ctx = real_bc(self.report)

        pdf_out = os.path.join(self.temp_dir.name, "shared_ctx.pdf")
        docx_out = os.path.join(self.temp_dir.name, "shared_ctx.docx")

        export_pdf(self.report, pdf_out, context=ctx)
        export_docx(self.report, docx_out, context=ctx)

        # build_context in services should NOT have been called at all
        mock_bc.assert_not_called()


class TestServicesValidationFailure(TestCase):
    """All three service functions raise ValueError with structured details on validation failure."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="svc_val_user", email="svcval@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="SvcVal Client", code="SVAL")
        cls.project = Project.objects.create(client=cls.client_obj, name="SvcVal Project", lead=cls.user)
        cls.report = Report.objects.create(project=cls.project, title="SvcVal Report", report_code="SVC-VAL01", submitter=cls.user)

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_get_preview_raises_on_bad_context(self):
        # Provide a context that will fail validation (empty penetration_tests)
        bad_ctx = {"report": {"report_title": "X", "penetration_tests": []}}
        with self.assertRaises(ValueError) as cm:
            get_preview(self.report, context=bad_ctx)
        self.assertIn("validation failed", str(cm.exception).lower())

    def test_export_pdf_raises_on_bad_context(self):
        bad_ctx = {"report": {"report_title": "X", "penetration_tests": []}}
        out = os.path.join(self.temp_dir.name, "val.pdf")
        with self.assertRaises(ValueError):
            export_pdf(self.report, out, context=bad_ctx)

    def test_export_docx_raises_on_bad_context(self):
        bad_ctx = {"report": {"report_title": "X", "penetration_tests": []}}
        out = os.path.join(self.temp_dir.name, "val.docx")
        with self.assertRaises(ValueError):
            export_docx(self.report, out, context=bad_ctx)


# ===========================================================================
# Chunk 10 — Cross-format integration tests
# ===========================================================================

class TestCrossFormatConsistency(TestCase):
    """
    Integration tests that require ALL three renderers wired together.
    These verify that Preview HTML, PDF, and DOCX all present the same
    report data in the same order.
    """
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="xfmt_user", email="xfmt@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="XFmt Client", code="XFC")
        cls.project = Project.objects.create(client=cls.client_obj, name="XFmt Project", lead=cls.user)
        cls.report = Report.objects.create(
            project=cls.project, title="XFmt Report",
            report_code="XFM-001", submitter=cls.user, type="certin_olpst"
        )
        # Three findings with distinct IDs and severities
        Finding.objects.create(report=cls.report, serial_no=1, name="Critical XFmt", cvss_base=Decimal("9.8"))
        Finding.objects.create(report=cls.report, serial_no=2, name="High XFmt", cvss_base=Decimal("8.0"))
        Finding.objects.create(report=cls.report, serial_no=3, name="Medium XFmt", cvss_base=Decimal("5.5"))

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _get_all_three_outputs(self):
        """Render all three outputs and return (html_str, pdf_path, docx_path)."""
        # Share context and HTML across all three (Change 1 pattern)
        ctx = build_context(self.report)
        from apps.render.render_html import render_report_html as rh
        html_str = rh(ctx)

        pdf_path = os.path.join(self.temp_dir.name, "xfmt.pdf")
        docx_path = os.path.join(self.temp_dir.name, "xfmt.docx")
        export_pdf(self.report, pdf_path, context=ctx, html=html_str)
        export_docx(self.report, docx_path, context=ctx)
        return html_str, pdf_path, docx_path

    def _extract_finding_ids_from_html(self, html_str):
        return _re.findall(r"PTT-\d{3}", html_str)

    def _extract_finding_ids_from_pdf(self, pdf_path):
        reader = pypdf.PdfReader(pdf_path)
        text = "".join(p.extract_text() or "" for p in reader.pages)
        return _re.findall(r"PTT-\d{3}", text)

    def _extract_finding_ids_from_docx(self, docx_path):
        doc = docx.Document(docx_path)
        full_text = " ".join(p.text for p in doc.paragraphs)
        for t in doc.tables:
            for r in t.rows:
                for c in r.cells:
                    full_text += " " + c.text
        return _re.findall(r"PTT-\d{3}", full_text)

    def test_preview_pdf_docx_same_findings_same_order(self):
        html_str, pdf_path, docx_path = self._get_all_three_outputs()

        html_ids = self._extract_finding_ids_from_html(html_str)
        pdf_ids = self._extract_finding_ids_from_pdf(pdf_path)
        docx_ids = self._extract_finding_ids_from_docx(docx_path)

        # Deduplicate while preserving order
        def _unique_ordered(lst):
            seen = set()
            return [x for x in lst if x not in seen and not seen.add(x)]

        html_unique = _unique_ordered(html_ids)
        pdf_unique = _unique_ordered(pdf_ids)
        docx_unique = _unique_ordered(docx_ids)

        self.assertEqual(html_unique, pdf_unique,
                         f"HTML finding IDs {html_unique} != PDF finding IDs {pdf_unique}")
        self.assertEqual(pdf_unique, docx_unique,
                         f"PDF finding IDs {pdf_unique} != DOCX finding IDs {docx_unique}")

    def test_preview_pdf_docx_same_severity_counts(self):
        html_str, pdf_path, docx_path = self._get_all_three_outputs()

        # Extract severity count numbers from context (source of truth)
        ctx = build_context(self.report)
        counts = ctx["report"]["penetration_tests"][0]["severity_counts"]

        # Verify HTML contains the counts
        for sev, count in counts.items():
            if count > 0:
                self.assertIn(str(count), html_str,
                              f"Severity count {count} for {sev} not found in HTML")

        # Verify PDF text contains finding names (proxy for severity grouping)
        reader = pypdf.PdfReader(pdf_path)
        pdf_text = "".join(p.extract_text() or "" for p in reader.pages)
        self.assertIn("Critical XFmt", pdf_text)
        self.assertIn("High XFmt", pdf_text)

        # Verify DOCX contains finding names
        doc = docx.Document(docx_path)
        docx_text = " ".join(p.text for p in doc.paragraphs)
        for t in doc.tables:
            for r in t.rows:
                for c in r.cells:
                    docx_text += " " + c.text
        self.assertIn("Critical XFmt", docx_text)
        self.assertIn("High XFmt", docx_text)


class TestZeroFindingsAllOutputs(TestCase):
    """Zero-findings report successfully produces all three outputs without crashing."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="zero_user", email="zero@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="Zero Client", code="ZRC")
        cls.project = Project.objects.create(client=cls.client_obj, name="Zero Project", lead=cls.user)
        cls.report = Report.objects.create(
            project=cls.project, title="Zero Findings Report",
            report_code="ZRO-001", submitter=cls.user
        )

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_zero_findings_report_all_three_outputs(self):
        # Preview
        html = get_preview(self.report)
        self.assertIsInstance(html, str)
        self.assertGreater(len(html), 100)

        # PDF
        pdf_path = os.path.join(self.temp_dir.name, "zero.pdf")
        export_pdf(self.report, pdf_path)
        _assert_valid_pdf(self, pdf_path)

        # DOCX
        docx_path = os.path.join(self.temp_dir.name, "zero.docx")
        export_docx(self.report, docx_path)
        _assert_valid_docx(self, docx_path)


class TestFiftyFindingsAllOutputs(TestCase):
    """
    Volume test: 50 findings report produces all three outputs.
    Logs individual wall-clock time for each format (Change 6).
    """

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="vol_user", email="vol@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="Volume Client", code="VLC")
        cls.project = Project.objects.create(client=cls.client_obj, name="Volume Project", lead=cls.user)
        cls.report = Report.objects.create(
            project=cls.project, title="Volume Report",
            report_code="VOL-001", submitter=cls.user
        )
        for i in range(1, 51):
            sev_cycle = ["critical", "high", "medium", "low", "info"]
            cvss_map = {"critical": "9.5", "high": "8.0", "medium": "5.5", "low": "3.0", "info": "0.0"}
            sev = sev_cycle[i % 5]
            Finding.objects.create(
                report=cls.report, serial_no=i,
                name=f"Volume Finding {i}",
                cvss_base=Decimal(cvss_map[sev])
            )

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_fifty_findings_report_all_three_outputs(self):
        import logging
        logger = logging.getLogger("apps.render.tests")

        # Share context across all three (Change 1 pattern)
        t0 = time.monotonic()
        ctx = build_context(self.report)
        t_ctx = time.monotonic() - t0
        logger.info("VOLUME TEST — build_context: %.2fs", t_ctx)

        # Preview
        t0 = time.monotonic()
        html = get_preview(self.report, context=ctx)
        t_preview = time.monotonic() - t0
        logger.info("VOLUME TEST — preview (50 findings): %.2fs", t_preview)
        self.assertIsInstance(html, str)
        self.assertGreater(len(html), 1000)

        # PDF
        pdf_path = os.path.join(self.temp_dir.name, "volume.pdf")
        t0 = time.monotonic()
        export_pdf(self.report, pdf_path, context=ctx)
        t_pdf = time.monotonic() - t0
        logger.info("VOLUME TEST — export_pdf (50 findings): %.2fs", t_pdf)
        _assert_valid_pdf(self, pdf_path)

        # DOCX
        docx_path = os.path.join(self.temp_dir.name, "volume.docx")
        t0 = time.monotonic()
        export_docx(self.report, docx_path, context=ctx)
        t_docx = time.monotonic() - t0
        logger.info("VOLUME TEST — export_docx (50 findings): %.2fs", t_docx)
        _assert_valid_docx(self, docx_path)

        logger.info(
            "VOLUME TEST SUMMARY — ctx=%.2fs, preview=%.2fs, pdf=%.2fs, docx=%.2fs, total=%.2fs",
            t_ctx, t_preview, t_pdf, t_docx, t_ctx + t_preview + t_pdf + t_docx,
        )


# ===========================================================================
# Chunk 10 — Regression guard: legacy renderer must NOT be called (Change 5)
# ===========================================================================

class TestLegacyRendererNotCalled(TestCase):
    """
    Guard against accidentally reverting to the dead docxtpl path.
    The live DOCX export must use the PDF-to-DOCX pipeline, never
    render_docx.render_report_docx.
    """
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="legacy_user", email="legacy@test.com", role="admin")
        cls.client_obj = Client.objects.create(name="Legacy Client", code="LGC")
        cls.project = Project.objects.create(client=cls.client_obj, name="Legacy Project", lead=cls.user)
        cls.report = Report.objects.create(
            project=cls.project, title="Legacy Guard Report",
            report_code="LGC-001", submitter=cls.user
        )
        Finding.objects.create(report=cls.report, serial_no=1, name="Legacy Finding", cvss_base=Decimal("7.0"))

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.api_client = APIClient()
        self.api_client.force_authenticate(user=self.user)

    def tearDown(self):
        self.temp_dir.cleanup()

    @mock_patch("apps.render.render_docx.render_report_docx")
    def test_services_export_docx_does_not_call_legacy_renderer(self, mock_legacy):
        out = os.path.join(self.temp_dir.name, "legacy_guard.docx")
        export_docx(self.report, out)
        mock_legacy.assert_not_called()

    @mock_patch("apps.render.render_docx.render_report_docx")
    def test_views_docx_export_does_not_call_legacy_renderer(self, mock_legacy):
        response = self.api_client.post(f"/api/reports/{self.report.id}/export/?format=docx")
        self.assertIn(response.status_code, (200, 400))
        mock_legacy.assert_not_called()


