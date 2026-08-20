"""
PDF to DOCX Converter.
Wraps ``pdf2docx.Converter`` with input validation, directory creation,
and output verification so callers get a clean single-function API.
"""
from __future__ import annotations

import logging
import os

from pdf2docx import Converter

logger = logging.getLogger(__name__)


def convert_pdf_to_docx(pdf_path: str, docx_output_path: str) -> str:
    """
    Convert a PDF file to an editable DOCX using pdf2docx.

    Args:
        pdf_path: Absolute path to the source PDF file.
        docx_output_path: Absolute path for the output DOCX file.

    Returns:
        *docx_output_path* on success.

    Raises:
        FileNotFoundError: *pdf_path* does not exist.
        RuntimeError: Output file missing or empty after conversion.
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"Source PDF not found: '{pdf_path}'")

    output_dir = os.path.dirname(docx_output_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    logger.info("PDF → DOCX conversion starting: %s → %s", pdf_path, docx_output_path)

    converter = Converter(pdf_path)
    try:
        converter.convert(docx_output_path, start=0, end=None)
    finally:
        converter.close()

    if not os.path.exists(docx_output_path) or os.path.getsize(docx_output_path) == 0:
        raise RuntimeError(
            f"pdf2docx produced no output at '{docx_output_path}'"
        )

    size = os.path.getsize(docx_output_path)
    logger.info("PDF → DOCX conversion complete: %s (%s bytes)", docx_output_path, size)
    return docx_output_path
