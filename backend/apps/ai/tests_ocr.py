"""Unit tests for the Core OCR Extraction Layer (Phase 9.5, Piece 9.5.2)."""
from __future__ import annotations

import io
import logging
from unittest.mock import MagicMock, patch

import numpy as np
import pytesseract
from django.test import SimpleTestCase
from PIL import Image, ImageDraw, ImageFont

from apps.ai.ocr import (
    OCREngineUnavailableError,
    OCRExtractionError,
    OCRImageDecodeError,
    extract_structured_evidence,
    extract_text_from_screenshot,
    preprocess_image_for_ocr,
)
from apps.ai.tesseract_config import is_tesseract_available


def _get_test_font(size: int = 24) -> ImageFont.ImageFont:
    """Loads a clear TrueType font for synthetic test images with cross-platform fallback."""
    font_candidates = [
        "consola.ttf",
        "arial.ttf",
        "DejaVuSansMono.ttf",
        "DejaVuSans.ttf",
        "FreeMono.ttf",
        "cour.ttf",
    ]
    for candidate in font_candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def _create_synthetic_image(
    text: str = "GET /api/login HTTP/1.1",
    bg_color: str = "white",
    text_color: str = "black",
    size: tuple[int, int] = (640, 320),
    font_size: int = 24,
) -> Image.Image:
    """Generates an in-memory PIL image with high-contrast text for testing."""
    img = Image.new("RGB", size, color=bg_color)
    draw = ImageDraw.Draw(img)
    font = _get_test_font(font_size)
    draw.text((25, 25), text, fill=text_color, font=font)
    return img


def _image_to_bytes(img: Image.Image, fmt: str = "PNG") -> bytes:
    """Converts a PIL Image to raw bytes."""
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


class OCRExtractionTests(SimpleTestCase):
    """Tests for OCR image preprocessing and text extraction."""

    def test_preprocess_light_image(self):
        """Preprocessing a light-background screenshot returns an enhanced grayscale PIL Image."""
        light_img = _create_synthetic_image("HTTP/1.1 200 OK", bg_color="white", text_color="black")
        processed = preprocess_image_for_ocr(light_img)

        self.assertIsInstance(processed, Image.Image)
        self.assertEqual(processed.mode, "L")
        np_arr = np.array(processed)
        # Verify valid 2D array of grayscale intensities
        self.assertEqual(len(np_arr.shape), 2)
        self.assertGreater(np_arr.size, 0)

    def test_preprocess_dark_image(self):
        """Preprocessing a dark-background screenshot detects dark theme and inverts it."""
        dark_img = _create_synthetic_image("root@server:~# whoami", bg_color="black", text_color="white")
        processed = preprocess_image_for_ocr(dark_img)

        self.assertIsInstance(processed, Image.Image)
        self.assertEqual(processed.mode, "L")
        np_arr = np.array(processed)
        # Since dark image was inverted, background should now be predominantly bright (> 127 mean)
        self.assertGreater(float(np.mean(np_arr)), 127.0)

    def test_preprocess_controlled_upscaling_on_small_image(self):
        """Small tool screenshots below minimum dimensions are upscaled to improve legibility."""
        small_img = _create_synthetic_image("id=1", size=(100, 50), font_size=16)
        processed = preprocess_image_for_ocr(small_img)

        self.assertGreater(processed.width, small_img.width)
        self.assertGreater(processed.height, small_img.height)

    @patch("apps.ai.ocr.configure_pytesseract", return_value="/usr/bin/tesseract")
    @patch("pytesseract.image_to_string", return_value="GET /api/login HTTP/1.1\nHost: target.local\n\n")
    def test_extract_text_success(self, mock_image_to_string, mock_config):
        """Valid screenshot extraction returns trimmed text from pytesseract."""
        img = _create_synthetic_image("GET /api/login HTTP/1.1")
        result = extract_text_from_screenshot(img)

        mock_config.assert_called_once()
        mock_image_to_string.assert_called_once()
        self.assertEqual(result, "GET /api/login HTTP/1.1\nHost: target.local")

    @patch("apps.ai.ocr.configure_pytesseract", return_value="/usr/bin/tesseract")
    @patch("pytesseract.image_to_string", return_value="   \n\n  Vulnerability Found  \n\n   ")
    def test_extract_text_strips_whitespace(self, mock_image_to_string, mock_config):
        """Extracted text is stripped of unnecessary leading and trailing whitespace."""
        img = _create_synthetic_image()
        result = extract_text_from_screenshot(img)
        self.assertEqual(result, "Vulnerability Found")

    @patch("apps.ai.ocr.configure_pytesseract", return_value="/usr/bin/tesseract")
    @patch("pytesseract.image_to_string", return_value="    \n   ")
    def test_extract_text_empty_result(self, mock_image_to_string, mock_config):
        """When OCR finds no text in the screenshot, returns an empty string ("")."""
        img = _create_synthetic_image()
        result = extract_text_from_screenshot(img)
        self.assertEqual(result, "")

    @patch(
        "apps.ai.ocr.configure_pytesseract",
        side_effect=OCREngineUnavailableError("OCR engine is unavailable. Install Tesseract OCR or configure TESSERACT_CMD."),
    )
    def test_extract_text_tesseract_unavailable_propagates_error(self, mock_config):
        """When Tesseract is unavailable, the resolver exception propagates clearly."""
        img = _create_synthetic_image()
        with self.assertRaises(OCREngineUnavailableError) as ctx:
            extract_text_from_screenshot(img)
        self.assertIn("OCR engine is unavailable", str(ctx.exception))

    @patch("apps.ai.ocr.configure_pytesseract", return_value="/usr/bin/tesseract")
    def test_extract_text_corrupt_image_raises_decode_error(self, mock_config):
        """Corrupted image bytes raise a clear OCRImageDecodeError."""
        corrupt_bytes = b"NOT_A_VALID_PNG_OR_JPEG_IMAGE_CONTENT"
        with self.assertRaises(OCRImageDecodeError) as ctx:
            extract_text_from_screenshot(corrupt_bytes)
        self.assertIn("Cannot decode image file", str(ctx.exception))

    @patch("apps.ai.ocr.configure_pytesseract", return_value="/usr/bin/tesseract")
    @patch("pytesseract.image_to_string", return_value="SQL Injection in login")
    def test_extract_text_accepts_bytes_and_file_like_inputs(self, mock_image_to_string, mock_config):
        """extract_text_from_screenshot handles bytes, BytesIO, and PIL Images transparently."""
        img = _create_synthetic_image("SQL Injection in login")
        raw_bytes = _image_to_bytes(img, "PNG")

        # Test with raw bytes
        res_bytes = extract_text_from_screenshot(raw_bytes)
        self.assertEqual(res_bytes, "SQL Injection in login")

        # Test with BytesIO buffer
        buf = io.BytesIO(raw_bytes)
        res_buf = extract_text_from_screenshot(buf)
        self.assertEqual(res_buf, "SQL Injection in login")

    @patch("apps.ai.ocr.configure_pytesseract", return_value="/usr/bin/tesseract")
    @patch("pytesseract.image_to_string", return_value="Captured Text")
    def test_extract_text_uses_english_and_psm3(self, mock_image_to_string, mock_config):
        """extract_text_from_screenshot passes lang='eng' and config='--psm 3' to pytesseract."""
        img = _create_synthetic_image()
        extract_text_from_screenshot(img)

        mock_image_to_string.assert_called_once()
        _, kwargs = mock_image_to_string.call_args
        self.assertEqual(kwargs.get("lang"), "eng")
        self.assertEqual(kwargs.get("config"), "--psm 3")

    @patch("apps.ai.ocr.configure_pytesseract", return_value="/usr/bin/tesseract")
    @patch("pytesseract.image_to_string", return_value="Confidential client token 12345")
    def test_no_raw_text_logging(self, mock_image_to_string, mock_config):
        """The OCR extraction layer must NOT log raw extracted text (sensitive data protection)."""
        img = _create_synthetic_image()
        with self.assertLogs("apps.ai.ocr", level="DEBUG") as log_capture:
            # We log a dummy message to ensure logger is active and captured
            logger = logging.getLogger("apps.ai.ocr")
            logger.debug("Starting OCR execution test")
            extract_text_from_screenshot(img)

        full_logs = " ".join(log_capture.output)
        self.assertNotIn("Confidential client token 12345", full_logs)

    @patch("apps.ai.ocr.configure_pytesseract", return_value="/usr/bin/tesseract")
    @patch("pytesseract.image_to_string", side_effect=RuntimeError("Process terminated abruptly"))
    def test_extract_text_unexpected_error_wrapped(self, mock_image_to_string, mock_config):
        """Unexpected pytesseract runtime exceptions are wrapped in OCRExtractionError."""
        img = _create_synthetic_image()
        with self.assertRaises(OCRExtractionError) as ctx:
            extract_text_from_screenshot(img)
        self.assertIn("OCR text extraction failed", str(ctx.exception))


class RealOCRExecutionSmokeTests(SimpleTestCase):
    """Optional smoke test that runs only if a real Tesseract installation is present on host."""

    def test_real_tesseract_smoke_if_available(self):
        """If real Tesseract is installed, execute a full end-to-end OCR extraction on light screenshot."""
        if not is_tesseract_available():
            self.skipTest("Tesseract OCR is not installed on this host environment (smoke test skipped).")

        # Create a clean high-contrast test image with known text
        expected_line = "POST /api/v1/auth/login HTTP/1.1"
        test_img = _create_synthetic_image(expected_line, size=(800, 200), font_size=26)
        extracted = extract_text_from_screenshot(test_img)

        self.assertIsInstance(extracted, str)
        self.assertIn("POST", extracted)
        self.assertIn("HTTP/1.1", extracted)

    def test_real_tesseract_smoke_dark_mode(self):
        """If real Tesseract is installed, verify dark-background terminal / screenshot OCR."""
        if not is_tesseract_available():
            self.skipTest("Tesseract OCR is not installed on this host environment (smoke test skipped).")

        expected_line = "GET /jenkins/script HTTP/1.1"
        test_img = _create_synthetic_image(
            expected_line,
            bg_color="black",
            text_color="white",
            size=(800, 200),
            font_size=26,
        )
        extracted = extract_text_from_screenshot(test_img)

        self.assertIsInstance(extracted, str)
        self.assertIn("jenkins", extracted.lower())
        self.assertIn("HTTP/1.1", extracted)


class StructuredEvidenceRepresentationTests(SimpleTestCase):
    """Unit and service-level tests for Phase 9.5.3 / 9.5.4 structured OCR evidence representation."""

    @patch("apps.ai.ocr.extract_text_from_screenshot", return_value="GET /login")
    def test_single_screenshot(self, mock_extract):
        """TEST 1: Single screenshot produces exactly 1 evidence dictionary with 1-based indices."""
        mock_img = MagicMock(name="image1")
        result = extract_structured_evidence([mock_img])

        self.assertEqual(
            result,
            [
                {
                    "evidence_id": 1,
                    "image_index": 1,
                    "text": "GET /login",
                }
            ],
        )
        mock_extract.assert_called_once_with(mock_img, lang="eng", config="--psm 3")

    @patch(
        "apps.ai.ocr.extract_text_from_screenshot",
        side_effect=["GET /api/login HTTP/1.1", "POST /api/auth HTTP/1.1", "HTTP/1.1 200 OK"],
    )
    def test_multiple_screenshots_preserve_order(self, mock_extract):
        """TEST 2: Multiple screenshots preserve input order and assign consecutive 1-based IDs."""
        img1 = MagicMock(name="image1")
        img2 = MagicMock(name="image2")
        img3 = MagicMock(name="image3")

        result = extract_structured_evidence([img1, img2, img3])

        expected = [
            {"evidence_id": 1, "image_index": 1, "text": "GET /api/login HTTP/1.1"},
            {"evidence_id": 2, "image_index": 2, "text": "POST /api/auth HTTP/1.1"},
            {"evidence_id": 3, "image_index": 3, "text": "HTTP/1.1 200 OK"},
        ]
        self.assertEqual(result, expected)
        self.assertEqual(mock_extract.call_count, 3)
        mock_extract.assert_has_calls(
            [
                ((img1,), {"lang": "eng", "config": "--psm 3"}),
                ((img2,), {"lang": "eng", "config": "--psm 3"}),
                ((img3,), {"lang": "eng", "config": "--psm 3"}),
            ]
        )

    @patch(
        "apps.ai.ocr.extract_text_from_screenshot",
        side_effect=["ONE", "TWO", "THREE", "FOUR", "FIVE"],
    )
    def test_five_screenshots(self, mock_extract):
        """TEST 3: Five screenshots produce five distinct evidence items matching positions."""
        images = [MagicMock(name=f"img_{i}") for i in range(1, 6)]
        result = extract_structured_evidence(images)

        self.assertEqual(len(result), 5)
        for i, item in enumerate(result, start=1):
            self.assertEqual(item["evidence_id"], i)
            self.assertEqual(item["image_index"], i)
        self.assertEqual(result[0]["text"], "ONE")
        self.assertEqual(result[1]["text"], "TWO")
        self.assertEqual(result[2]["text"], "THREE")
        self.assertEqual(result[3]["text"], "FOUR")
        self.assertEqual(result[4]["text"], "FIVE")

    @patch(
        "apps.ai.ocr.extract_text_from_screenshot",
        side_effect=["GET /login", "", "HTTP/1.1 200 OK"],
    )
    def test_empty_ocr_result_is_preserved(self, mock_extract):
        """TEST 4: Empty OCR result is preserved in-place without altering indices or dropping items."""
        images = [MagicMock(name=f"img_{i}") for i in range(1, 4)]
        result = extract_structured_evidence(images)

        self.assertEqual(
            result,
            [
                {"evidence_id": 1, "image_index": 1, "text": "GET /login"},
                {"evidence_id": 2, "image_index": 2, "text": ""},
                {"evidence_id": 3, "image_index": 3, "text": "HTTP/1.1 200 OK"},
            ],
        )

    @patch(
        "apps.ai.ocr.extract_text_from_screenshot",
        side_effect=OCREngineUnavailableError("OCR engine is unavailable. Install Tesseract OCR or configure TESSERACT_CMD."),
    )
    def test_ocr_engine_error_propagation(self, mock_extract):
        """TEST 5: OCREngineUnavailableError exception propagates without being swallowed."""
        images = [MagicMock(name="img1")]
        with self.assertRaises(OCREngineUnavailableError) as ctx:
            extract_structured_evidence(images)
        self.assertIn("OCR engine is unavailable", str(ctx.exception))

    @patch(
        "apps.ai.ocr.extract_text_from_screenshot",
        side_effect=OCRImageDecodeError("Cannot decode image file: corrupted header"),
    )
    def test_image_decode_error_propagation(self, mock_extract):
        """TEST 6: OCRImageDecodeError exception propagates without being swallowed."""
        images = [MagicMock(name="img1")]
        with self.assertRaises(OCRImageDecodeError) as ctx:
            extract_structured_evidence(images)
        self.assertIn("Cannot decode image file", str(ctx.exception))

    def test_corrupted_image_bytes_raises_decode_error_directly(self):
        """Corrupted image bytes passed to extract_structured_evidence raise OCRImageDecodeError directly."""
        corrupted_bytes = b"CORRUPTED_RAW_IMAGE_DATA_HEADER_INVALID"
        with self.assertRaises(OCRImageDecodeError) as ctx:
            extract_structured_evidence([corrupted_bytes])
        self.assertIn("Cannot decode image file", str(ctx.exception))

    @patch("apps.ai.ocr.extract_text_from_screenshot")
    def test_empty_input(self, mock_extract):
        """TEST 7: Empty input iterable returns [] immediately without invoking OCR extraction."""
        result = extract_structured_evidence([])
        self.assertEqual(result, [])
        mock_extract.assert_not_called()

    @patch(
        "apps.ai.ocr.extract_text_from_screenshot",
        side_effect=["A", "B", "C"],
    )
    def test_deterministic_mapping(self, mock_extract):
        """TEST 8: Positional mapping is strictly deterministic and 1-based."""
        image_a = MagicMock(name="image_a")
        image_b = MagicMock(name="image_b")
        image_c = MagicMock(name="image_c")

        result = extract_structured_evidence([image_a, image_b, image_c])

        self.assertEqual(
            result,
            [
                {"evidence_id": 1, "image_index": 1, "text": "A"},
                {"evidence_id": 2, "image_index": 2, "text": "B"},
                {"evidence_id": 3, "image_index": 3, "text": "C"},
            ],
        )

    @patch(
        "apps.ai.ocr.extract_text_from_screenshot",
        side_effect=["Confidential token 123", "Internal endpoint 456"],
    )
    def test_no_raw_ocr_logging(self, mock_extract):
        """Structured evidence extraction must NOT log raw OCR text to application logs."""
        images = [MagicMock(name="img1"), MagicMock(name="img2")]
        with self.assertLogs("apps.ai.ocr", level="DEBUG") as log_capture:
            logger = logging.getLogger("apps.ai.ocr")
            logger.debug("Structured evidence test start")
            extract_structured_evidence(images)

        full_logs = " ".join(log_capture.output)
        self.assertNotIn("Confidential token 123", full_logs)
        self.assertNotIn("Internal endpoint 456", full_logs)

    @patch(
        "apps.ai.ocr.extract_text_from_screenshot",
        side_effect=["GET /api/v1/auth HTTP/1.1", "Secret Password 98765"],
    )
    def test_privacy_and_isolation_no_side_effects(self, mock_extract):
        """STEP 8: Verify OCR evidence generation is strictly in-memory without persistence side-effects."""
        images = [MagicMock(name="img1"), MagicMock(name="img2")]
        with self.assertLogs("apps.ai.ocr", level="DEBUG") as log_capture:
            logger = logging.getLogger("apps.ai.ocr")
            logger.debug("Starting privacy isolation test")
            result = extract_structured_evidence(images)

        self.assertEqual(len(result), 2)
        full_logs = " ".join(log_capture.output)
        self.assertNotIn("Secret Password 98765", full_logs)


class RealOCRIntegrationTests(SimpleTestCase):
    """Real Tesseract end-to-end integration tests using synthetic realistic screenshots."""

    def test_real_tesseract_structured_evidence_batch(self):
        """STEP 5 & 6: End-to-end real Tesseract integration with mixed light and dark screenshots."""
        if not is_tesseract_available():
            self.skipTest("Tesseract OCR is not installed on this host environment (test skipped).")

        # Light screenshot: HTTP request
        light_img = _create_synthetic_image(
            "POST /api/v1/auth/login HTTP/1.1",
            bg_color="white",
            text_color="black",
            size=(800, 200),
            font_size=26,
        )
        # Dark screenshot: HTTP response
        dark_img = _create_synthetic_image(
            "HTTP/1.1 401 Unauthorized",
            bg_color="black",
            text_color="white",
            size=(800, 200),
            font_size=26,
        )

        evidence = extract_structured_evidence([light_img, dark_img])

        self.assertEqual(len(evidence), 2)
        # Light screenshot verification
        self.assertEqual(evidence[0]["evidence_id"], 1)
        self.assertEqual(evidence[0]["image_index"], 1)
        self.assertIn("POST", evidence[0]["text"])
        self.assertIn("HTTP/1.1", evidence[0]["text"])

        # Dark screenshot verification
        self.assertEqual(evidence[1]["evidence_id"], 2)
        self.assertEqual(evidence[1]["image_index"], 2)
        self.assertIn("HTTP/1.1", evidence[1]["text"])
        self.assertIn("401", evidence[1]["text"])
        self.assertIn("Unauthorized", evidence[1]["text"])


