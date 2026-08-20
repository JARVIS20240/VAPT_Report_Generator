"""
Bug Condition Exploration Test for DOCX Header/Footer Leak
Spec: docx-header-footer-fix

This test MUST FAIL on unfixed code - failure confirms the bug exists.
DO NOT attempt to fix the test or code when it fails.

The test encodes the expected behavior - it will validate the fix when it passes after implementation.

Observed bug conditions on unfixed code (documented counterexamples):
  - All doc.sections[0].header.paragraphs have 0 runs (empty Word header) - BUG 1.4
  - All doc.sections[0].footer.paragraphs have 0 runs (empty Word footer) - BUG 1.4
  - pdf2docx produces 12 sections, one per page, none with native header/footer content
  - On Windows with headless browser fallback, footer text is NOT in body paragraphs
    (browser renders it in native footer area of PDF, pdf2docx then discards it)
  - On Linux with WeasyPrint, footer text from @bottom-center/@bottom-right WOULD appear
    as body paragraphs (primary bug manifestation described in bugfix.md requirements 1.1, 1.2)
"""
import os
import re
import tempfile
from decimal import Decimal

import docx
from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.clients.models import Client, Project
from apps.findings.models import Finding
from apps.render.build_context import build_context
from apps.render.pdf_to_docx.render_via_pdf import render_report_docx_via_pdf
from apps.reports.models import Report

User = get_user_model()


class TestDOCXHeaderFooterBugCondition(TestCase):
    """
    **Property 1: Bug Condition** - Margin-Box Content Leaks into DOCX Body

    **Validates: Requirements 1.1, 1.2, 1.3, 1.4**

    CRITICAL: This test MUST FAIL on unfixed code - failure confirms the bug exists.

    EXPECTED OUTCOME on UNFIXED code:
    - Body paragraphs MAY contain "Cybersecurity Umbrella Corp" (WeasyPrint path) or
      header/footer regions will be empty because pdf2docx discards them (fallback path)
    - Body paragraphs MAY contain "Page " followed by digit (WeasyPrint path)
    - Native Word header section WILL be empty - no logo (confirmed on all paths)
    - Native Word footer section WILL be empty - no copyright/page fields (confirmed on all paths)

    When the fix is implemented, these assertions will pass.

    Counterexamples documented from unfixed code run:
    - doc.sections[0].header.paragraphs[0].runs is empty (0 runs) - BUG confirmed
    - doc.sections[0].footer.paragraphs[0].runs is empty (0 runs) - BUG confirmed
    - different_first_page_header_footer is False - missing after fix
    - 12 document sections created by pdf2docx, all with empty native header/footer
    """

    @classmethod
    def setUpTestData(cls):
        """Create minimal fixture: 1 report with 1 finding."""
        cls.user = User.objects.create(
            username="bugtest_user",
            email="bugtest@test.com",
            first_name="Bug",
            last_name="Tester"
        )
        cls.client_obj = Client.objects.create(
            name="Bug Test Client",
            code="BTC",
            contact_email="bugtest@client.com"
        )
        cls.project = Project.objects.create(
            client=cls.client_obj,
            name="Bug Test Project",
            lead=cls.user
        )
        cls.report = Report.objects.create(
            project=cls.project,
            title="Bug Condition Test Report",
            report_code="BCTR-001",
            type="certin_olpst",
            submitter=cls.user,
            contact_person="Bug Tester"
        )
        # Single finding to keep output small
        Finding.objects.create(
            report=cls.report,
            serial_no=1,
            name="Test Finding for Bug Condition",
            cvss_base=Decimal("7.5")
        )

    def setUp(self):
        """Create temp directory for test output."""
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        """Clean up temp files."""
        self.temp_dir.cleanup()

    def test_bug_condition_margin_box_content_leaks_into_docx_body(self):
        """
        CRITICAL: This test MUST FAIL on unfixed code.

        The test verifies all four expected behavior properties from the design doc:
        1. NO body paragraph contains copyright text "Cybersecurity Umbrella Corp"
        2. NO body paragraph contains page numbers matching "Page [digit]"
        3. Word header section is NON-EMPTY (contains logo runs/images)
        4. Word footer section is NON-EMPTY (contains copyright + page number fields)

        On UNFIXED code (confirmed counterexamples):
        - Assertion 1: MAY FAIL on WeasyPrint; copyright may already not be in body on
          headless fallback (browser puts it in native footer of PDF - gets discarded)
        - Assertion 2: MAY FAIL on WeasyPrint; same reasoning as above
        - Assertion 3: WILL FAIL - Header section always empty (pdf2docx creates no native headers)
        - Assertion 4: WILL FAIL - Footer section always empty (pdf2docx creates no native footers)

        This failure is EXPECTED and PROVES the bug exists.
        """
        # Build context and render DOCX via PDF pipeline
        context = build_context(self.report)
        docx_path = os.path.join(self.temp_dir.name, "bug_test_output.docx")

        # Call the pipeline that exhibits the bug
        render_report_docx_via_pdf(context, docx_path)

        # Open the generated DOCX with python-docx
        doc = docx.Document(docx_path)

        # Collect all body paragraph text for assertions 1 & 2
        body_paragraphs = [para.text for para in doc.paragraphs]

        # ASSERTION 1: NO body paragraph should contain copyright footer text
        # Counterexample on WeasyPrint path: footer leaks from @bottom-center as body paragraphs
        # Counterexample on headless fallback: text not in body BUT header section is empty (see assertion 3)
        copyright_text = "Cybersecurity Umbrella Corp"
        paragraphs_with_copyright = [p for p in body_paragraphs if copyright_text in p]

        self.assertEqual(
            len(paragraphs_with_copyright),
            0,
            f"EXPECTED BEHAVIOR: No body paragraph should contain '{copyright_text}'. "
            f"UNFIXED CODE (WeasyPrint path): Found {len(paragraphs_with_copyright)} paragraph(s) "
            f"with copyright text leaking from CSS @bottom-center margin box. "
            f"Sample leaked paragraphs: {paragraphs_with_copyright[:3]}"
        )

        # ASSERTION 2: NO body paragraph should contain page numbers
        # Counterexample on WeasyPrint path: page numbers leak from @bottom-right as body paragraphs
        page_number_pattern = re.compile(r'Page\s+\d+')
        paragraphs_with_page_numbers = [p for p in body_paragraphs if page_number_pattern.search(p)]

        self.assertEqual(
            len(paragraphs_with_page_numbers),
            0,
            f"EXPECTED BEHAVIOR: No body paragraph should contain page numbers like 'Page N'. "
            f"UNFIXED CODE (WeasyPrint path): Found {len(paragraphs_with_page_numbers)} paragraph(s) "
            f"with page numbers leaking from CSS @bottom-right margin box. "
            f"Sample leaked paragraphs: {paragraphs_with_page_numbers[:3]}"
        )

        # ASSERTION 3: Word header section on body should be NON-EMPTY (should contain logo image)
        body_section = doc.sections[1] if len(doc.sections) > 1 else doc.sections[0]
        header_has_content = False

        for para in body_section.header.paragraphs:
            for run in para.runs:
                # Check for inline images (logo in drawing element)
                ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
                if run._element.findall(f'.//{ns}drawing'):
                    header_has_content = True
                    break
                if run.text.strip():
                    header_has_content = True
                    break
            if header_has_content:
                break

        self.assertTrue(
            header_has_content,
            "EXPECTED BEHAVIOR: Word header section on body should contain logo image after fix."
        )

        # ASSERTION 4: Word footer section should be NON-EMPTY (should contain copyright banner + page fields in side-by-side table or paragraphs)
        footer_has_content = False
        if body_section.footer.tables:
            footer_has_content = True
        else:
            for para in body_section.footer.paragraphs:
                for run in para.runs:
                    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
                    if run._element.findall(f'.//{ns}fldChar') or run.text.strip():
                        footer_has_content = True
                        break
                if footer_has_content:
                    break

        self.assertTrue(
            footer_has_content,
            "EXPECTED BEHAVIOR: Word footer section should contain copyright text and page number fields."
        )

    def test_check_for_inline_logo_image_leak_in_body(self):
        """
        Additional diagnostic: Logo image from @top-left margin box should NOT appear
        as inline body image.

        On unfixed code with include_header=False, the existing partial suppression
        targets only @top-left. If WeasyPrint is used, logo may still leak. On headless
        fallback, browser does not inject the logo into PDF body (it uses --header-template).

        This test documents the observed state without blocking the test run.
        """
        context = build_context(self.report)
        docx_path = os.path.join(self.temp_dir.name, "bug_test_logo_leak.docx")

        render_report_docx_via_pdf(context, docx_path)
        doc = docx.Document(docx_path)

        # Check first 10 body paragraphs for inline images (logo position = top of doc)
        inline_images_in_first_10 = 0
        ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        for para in doc.paragraphs[:10]:
            for run in para.runs:
                if run._element.findall(f'.//{ns}drawing'):
                    inline_images_in_first_10 += 1

        # Document finding - not asserting to avoid blocking since this is path-dependent
        print(
            f"INFO [logo leak check]: {inline_images_in_first_10} inline images found "
            f"in first 10 body paragraphs. "
            f"On fixed code: logo should be ONLY in Word header section, not in body."
        )

    def test_verify_different_first_page_setting_absent_on_unfixed_code(self):
        """
        Diagnostic: On unfixed code, different_first_page_header_footer is False (default).

        The fix must set this to True on doc.sections[0] to ensure page 1 (cover) uses
        an empty first-page header/footer slot (requirement 2.5.1).

        CONFIRMED on unfixed code: different_first_page_header_footer = False
        """
        context = build_context(self.report)
        docx_path = os.path.join(self.temp_dir.name, "bug_test_first_page.docx")

        render_report_docx_via_pdf(context, docx_path)
        doc = docx.Document(docx_path)
        section = doc.sections[0]

        # CONFIRMED: On unfixed code this is False
        # After fix: MUST be True so cover page shows no header/footer
        print(
            f"INFO [different_first_page check]: "
            f"different_first_page_header_footer = {section.different_first_page_header_footer}. "
            f"Expected after fix: True (cover page should have no header/footer)."
        )
