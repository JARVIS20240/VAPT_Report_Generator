"""Core OCR text extraction engine using Pillow, OpenCV, and Tesseract (Phase 9.5, Piece 9.5.2).

Extracts text locally from proof-of-concept screenshots (e.g. Burp Suite, terminal logs,
web application responses) with image preprocessing optimized for cybersecurity tooling.
"""
from __future__ import annotations

import io
import logging
from typing import Any, BinaryIO, Iterable, Union

import cv2
import numpy as np
import pytesseract
from PIL import Image, UnidentifiedImageError

from .tesseract_config import (
    OCREngineUnavailableError,
    TesseractNotFoundError,
    configure_pytesseract,
)

logger = logging.getLogger(__name__)

__all__ = [
    "OCREngineUnavailableError",
    "TesseractNotFoundError",
    "OCRImageDecodeError",
    "OCRExtractionError",
    "preprocess_image_for_ocr",
    "extract_text_from_screenshot",
    "extract_structured_evidence",
]

# Upscaling thresholds: Small tool clips are upscaled for legibility without bloating large images
MIN_OCR_WIDTH = 600
MIN_OCR_HEIGHT = 300
MAX_UPSCALE_FACTOR = 2.0


class OCRImageDecodeError(ValueError):
    """Raised when an uploaded file or buffer cannot be opened/decoded as a valid image."""
    pass


class OCRExtractionError(RuntimeError):
    """Raised when an unexpected error occurs during Tesseract OCR execution."""
    pass


def preprocess_image_for_ocr(pil_image: Image.Image) -> Image.Image:
    """Preprocess a screenshot for optimal OCR accuracy across cybersecurity tools.

    Pipeline:
    1. Normalize image color space (RGB flattening for transparency).
    2. Controlled upscaling if image is small/low-DPI.
    3. Grayscale conversion via OpenCV.
    4. Dark background detection & color inversion (e.g. terminals, Burp Dark Mode).
    5. Contrast-Limited Adaptive Histogram Equalization (CLAHE).

    Args:
        pil_image: Loaded PIL Image instance.

    Returns:
        Processed grayscale PIL Image ready for Tesseract OCR.
    """
    # 1. Flatten transparency if any, normalize to RGB
    if pil_image.mode in ("RGBA", "LA", "P"):
        rgba = pil_image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[-1])
        img_rgb = background
    else:
        img_rgb = pil_image.convert("RGB")

    np_img = np.array(img_rgb)

    # 2. Controlled upscaling for small/low-DPI clips (avoiding enlargement of large images)
    height, width = np_img.shape[:2]
    if width < MIN_OCR_WIDTH or height < MIN_OCR_HEIGHT:
        scale_x = MIN_OCR_WIDTH / max(1, width)
        scale_y = MIN_OCR_HEIGHT / max(1, height)
        scale = min(max(scale_x, scale_y), MAX_UPSCALE_FACTOR)
        new_w = int(width * scale)
        new_h = int(height * scale)
        np_img = cv2.resize(np_img, (new_w, new_h), interpolation=cv2.INTER_CUBIC)

    # 3. Grayscale conversion
    gray = cv2.cvtColor(np_img, cv2.COLOR_RGB2GRAY)

    # 4. Dark theme detection and inversion
    # If the mean pixel brightness is dark (< 127), invert to make text dark on light background
    mean_intensity = float(np.mean(gray))
    if mean_intensity < 127.0:
        gray = cv2.bitwise_not(gray)

    # 5. Contrast Enhancement using CLAHE
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)

    return Image.fromarray(enhanced)


def _load_image(image_input: Union[BinaryIO, bytes, Image.Image, Any]) -> Image.Image:
    """Safely loads and verifies an image input into a PIL Image instance."""
    if isinstance(image_input, Image.Image):
        # Already a PIL image
        return image_input

    if isinstance(image_input, bytes):
        stream = io.BytesIO(image_input)
    elif hasattr(image_input, "read"):
        # File-like object or UploadedFile
        if hasattr(image_input, "seek") and callable(image_input.seek):
            try:
                image_input.seek(0)
            except Exception:
                pass
        stream = image_input
    else:
        raise OCRImageDecodeError(f"Unsupported image input type: {type(image_input).__name__}")

    try:
        img = Image.open(stream)
        img.load()  # Force decode image data to verify integrity
        return img
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning("Image decoding failed for OCR input: %s", exc)
        raise OCRImageDecodeError(f"Cannot decode image file: {exc}") from exc


def extract_text_from_screenshot(
    image_input: Union[BinaryIO, bytes, Image.Image, Any],
    lang: str = "eng",
    config: str = "--psm 3",
) -> str:
    """Extracts visible text from a screenshot using local Tesseract OCR.

    Args:
        image_input: PIL Image, bytes, file-like object, or UploadedFile.
        lang: Tesseract language model (default "eng").
        config: Tesseract page segmentation mode (default "--psm 3" for automatic page layout).

    Returns:
        Extracted text string with leading and trailing whitespace stripped.
        Returns empty string ("") if no text is detected.

    Raises:
        OCREngineUnavailableError: If Tesseract executable is not configured or not in system PATH.
        OCRImageDecodeError: If the image input is corrupted or cannot be decoded.
        OCRExtractionError: If Tesseract fails during execution.
    """
    # 1. Decode & load image safely
    pil_image = _load_image(image_input)

    # 2. Ensure Tesseract executable is configured
    configure_pytesseract()

    # 3. Preprocess image for OCR
    try:
        processed_image = preprocess_image_for_ocr(pil_image)
    except Exception as exc:
        logger.warning("Image preprocessing failed for OCR: %s", exc)
        raise OCRImageDecodeError(f"Image preprocessing failed: {exc}") from exc

    # 4. Execute OCR extraction
    try:
        raw_text = pytesseract.image_to_string(
            processed_image,
            lang=lang,
            config=config,
        )
        return raw_text.strip()
    except (OCREngineUnavailableError, TesseractNotFoundError):
        raise
    except pytesseract.TesseractNotFoundError as exc:
        raise OCREngineUnavailableError(
            "OCR engine is unavailable. Install Tesseract OCR or configure TESSERACT_CMD."
        ) from exc
    except Exception as exc:
        logger.error("OCR execution error occurred: %s", exc)
        raise OCRExtractionError(f"OCR text extraction failed: {exc}") from exc


def extract_structured_evidence(
    images: Iterable[Union[BinaryIO, bytes, Image.Image, Any]],
    lang: str = "eng",
    config: str = "--psm 3",
) -> list[dict[str, Any]]:
    """Extracts OCR text from an ordered collection of screenshots into structured evidence objects.

    Iterates through the provided images, executes OCR via extract_text_from_screenshot(),
    and constructs a deterministic list of evidence dictionaries preserving input order.

    Args:
        images: Ordered iterable of image buffers, files, bytes, or PIL Image objects.
        lang: Tesseract language model (default "eng").
        config: Tesseract page segmentation mode (default "--psm 3").

    Returns:
        A list of dictionaries, each containing:
            - "evidence_id" (int): 1-based index matching input position.
            - "image_index" (int): 1-based index matching input position.
            - "text" (str): Extracted text from the screenshot (empty string if no text).
        Returns [] if images is empty.

    Raises:
        OCREngineUnavailableError: If Tesseract OCR is not installed or configured.
        OCRImageDecodeError: If any image cannot be decoded.
        OCRExtractionError: If Tesseract fails during OCR extraction.
    """
    evidence: list[dict[str, Any]] = []
    for idx, img in enumerate(images, start=1):
        text = extract_text_from_screenshot(img, lang=lang, config=config)
        evidence.append({
            "evidence_id": idx,
            "image_index": idx,
            "text": text,
        })
    return evidence

