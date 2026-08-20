"""
PDF-to-DOCX Conversion Package.
Converts rendered PDF reports into editable DOCX files.
"""
from .convert_pdf_to_docx import convert_pdf_to_docx
from .docx_postprocess import inject_word_headers_footers
from .render_via_pdf import render_report_docx_via_pdf

__all__ = ["convert_pdf_to_docx", "render_report_docx_via_pdf", "inject_word_headers_footers"]
