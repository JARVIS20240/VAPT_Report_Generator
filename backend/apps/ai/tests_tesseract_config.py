"""Unit tests for Tesseract OCR configuration, discovery, and availability checks (Piece 9.5.1)."""
from __future__ import annotations

import os
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.ai.tesseract_config import (
    OCREngineUnavailableError,
    TesseractNotFoundError,
    configure_pytesseract,
    get_tesseract_cmd,
    is_tesseract_available,
)


class TesseractConfigTests(SimpleTestCase):
    """Tests for Tesseract binary resolution and environment validation."""

    @override_settings(TESSERACT_CMD=r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    @patch("os.path.isfile", return_value=True)
    def test_explicit_tesseract_cmd_exists(self, mock_isfile):
        """When TESSERACT_CMD is explicitly configured and exists on disk, it is resolved."""
        resolved = get_tesseract_cmd()
        mock_isfile.assert_called_with(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        self.assertTrue(resolved.endswith("tesseract.exe"))

    @override_settings(TESSERACT_CMD=r"C:\NonExistent\tesseract.exe")
    @patch("os.path.isfile", return_value=False)
    def test_explicit_tesseract_cmd_missing_raises_error(self, mock_isfile):
        """When TESSERACT_CMD is configured but file does not exist, raises actionable error."""
        with self.assertRaises(OCREngineUnavailableError) as ctx:
            get_tesseract_cmd()
        self.assertIn("Configured TESSERACT_CMD executable does not exist", str(ctx.exception))
        self.assertIn(r"C:\NonExistent\tesseract.exe", str(ctx.exception))

    @override_settings(TESSERACT_CMD="")
    @patch("shutil.which", return_value="/usr/bin/tesseract")
    def test_fallback_to_path_discovery_when_cmd_empty(self, mock_which):
        """When TESSERACT_CMD is empty, resolves through system PATH."""
        resolved = get_tesseract_cmd()
        mock_which.assert_called_with("tesseract")
        self.assertTrue(resolved.endswith("tesseract"))

    @override_settings(TESSERACT_CMD=None)
    @patch("shutil.which", return_value="/usr/local/bin/tesseract")
    def test_fallback_to_path_discovery_when_cmd_none(self, mock_which):
        """When TESSERACT_CMD is None, resolves through system PATH."""
        resolved = get_tesseract_cmd()
        mock_which.assert_called_with("tesseract")
        self.assertTrue(resolved.endswith("tesseract"))

    @override_settings(TESSERACT_CMD="")
    @patch("shutil.which", return_value=None)
    def test_neither_configured_nor_in_path_raises_clear_error(self, mock_which):
        """When Tesseract is neither configured nor discoverable in PATH, raises clear failure."""
        with self.assertRaises(OCREngineUnavailableError) as ctx:
            get_tesseract_cmd()
        self.assertIn(
            "OCR engine is unavailable. Install Tesseract OCR or configure TESSERACT_CMD.",
            str(ctx.exception),
        )

    @override_settings(TESSERACT_CMD="")
    @patch("shutil.which", return_value=None)
    def test_is_tesseract_available_returns_false_when_unavailable(self, mock_which):
        """is_tesseract_available() returns False when Tesseract cannot be found."""
        self.assertFalse(is_tesseract_available())

    @override_settings(TESSERACT_CMD=r"/usr/bin/tesseract")
    @patch("os.path.isfile", return_value=True)
    def test_is_tesseract_available_returns_true_when_available(self, mock_isfile):
        """is_tesseract_available() returns True when Tesseract is available."""
        self.assertTrue(is_tesseract_available())

    @override_settings(TESSERACT_CMD=r"/usr/bin/tesseract")
    @patch("os.path.isfile", return_value=True)
    def test_configure_pytesseract_sets_cmd(self, mock_isfile):
        """configure_pytesseract() assigns resolved path to pytesseract.pytesseract.tesseract_cmd."""
        import pytesseract

        resolved = configure_pytesseract()
        self.assertEqual(pytesseract.pytesseract.tesseract_cmd, resolved)

    @override_settings(TESSERACT_CMD="")
    def test_settings_load_without_tesseract_installed(self):
        """Django settings load cleanly without Tesseract present (safe startup)."""
        from django.conf import settings

        self.assertTrue(hasattr(settings, "TESSERACT_CMD"))
        # Verify settings access does not raise any exception
        self.assertIsNotNone(settings.TESSERACT_CMD)

    def test_security_user_input_cannot_override_tesseract_cmd(self):
        """Resolver strictly uses Django settings and does not accept user/request input overrides."""
        # get_tesseract_cmd takes no parameters, ensuring caller cannot inject arbitrary paths
        import inspect

        sig = inspect.signature(get_tesseract_cmd)
        self.assertEqual(len(sig.parameters), 0)

    def test_exception_alias_compatibility(self):
        """TesseractNotFoundError is an alias of OCREngineUnavailableError."""
        self.assertEqual(TesseractNotFoundError, OCREngineUnavailableError)
        self.assertTrue(issubclass(TesseractNotFoundError, RuntimeError))
