"""Tesseract OCR executable resolution and configuration helper (Phase 9.5, Piece 9.5.1).

Handles safe resolution of the Tesseract binary across Windows, Linux, and container
environments without requiring the executable at Django startup time.
"""
from __future__ import annotations

import logging
import os
import shutil
from typing import Optional

from django.conf import settings

logger = logging.getLogger(__name__)


class OCREngineUnavailableError(RuntimeError):
    """Raised when the Tesseract OCR executable is not configured, not found, or not executable."""
    pass


# Backward-compatible alias
TesseractNotFoundError = OCREngineUnavailableError


def get_tesseract_cmd() -> str:
    """Resolves and returns the verified absolute path to the Tesseract OCR executable.

    Resolution order:
    1. Explicit Django setting `settings.TESSERACT_CMD` (populated from environment).
    2. System `PATH` discovery via `shutil.which("tesseract")`.

    Returns:
        Verified string path to the Tesseract executable.

    Raises:
        OCREngineUnavailableError: If configured path does not exist, or if Tesseract is not
                                  discoverable in the system PATH.
    """
    configured_cmd: Optional[str] = getattr(settings, "TESSERACT_CMD", "")
    if configured_cmd:
        configured_path = str(configured_cmd).strip()
        if configured_path:
            if os.path.isfile(configured_path):
                return os.path.abspath(configured_path)
            raise OCREngineUnavailableError(
                f"Configured TESSERACT_CMD executable does not exist: '{configured_path}'. "
                "Please verify the executable path in your environment settings."
            )

    # Fallback to system PATH discovery
    discovered_path = shutil.which("tesseract")
    if discovered_path:
        return os.path.abspath(discovered_path)

    raise OCREngineUnavailableError(
        "OCR engine is unavailable. Install Tesseract OCR or configure TESSERACT_CMD."
    )


def is_tesseract_available() -> bool:
    """Checks whether Tesseract OCR is currently discoverable and executable without raising.

    Returns:
        True if Tesseract executable is found and verified, False otherwise.
    """
    try:
        get_tesseract_cmd()
        return True
    except OCREngineUnavailableError:
        return False


def configure_pytesseract() -> str:
    """Configures pytesseract with the resolved Tesseract executable path.

    Returns:
        The verified executable path assigned to pytesseract.

    Raises:
        OCREngineUnavailableError: If Tesseract executable is unavailable.
    """
    cmd = get_tesseract_cmd()
    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = cmd
    except ImportError:
        logger.warning("pytesseract package is not installed.")
    return cmd
