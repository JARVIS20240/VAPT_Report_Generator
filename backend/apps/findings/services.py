"""Phase 3 services — severity derivation + screenshot validation/resize."""
from __future__ import annotations

import io
from pathlib import Path

from django.core.files.base import ContentFile
from PIL import Image, UnidentifiedImageError

from .models import derive_severity  # re-exported

__all__ = ["derive_severity", "validate_and_resize_image"]

MAX_WIDTH = 1920
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
ACCEPTED_FORMATS = {"PNG", "JPEG"}


def validate_and_resize_image(uploaded_file, original_name: str) -> ContentFile:
    """
    Validate that `uploaded_file` is a real PNG/JPEG (not a renamed binary)
    and resize it to ≤ MAX_WIDTH preserving aspect ratio. Re-encoding strips
    EXIF / GPS metadata as a side-effect.

    Returns a Django ContentFile ready to assign to an ImageField.
    Raises ValueError on size / format / decode failures.
    """
    if uploaded_file.size is not None and uploaded_file.size > MAX_FILE_BYTES:
        raise ValueError("Image exceeds the 5 MB upload limit.")

    # First pass: verify integrity.
    try:
        probe = Image.open(uploaded_file)
        probe.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("File is not a valid PNG or JPEG image.") from exc

    # `verify` consumes the stream; reopen for actual processing.
    uploaded_file.seek(0)
    img = Image.open(uploaded_file)
    fmt = img.format
    if fmt not in ACCEPTED_FORMATS:
        raise ValueError(f"Only PNG or JPEG accepted (got {fmt or 'unknown'}).")

    # JPEG has no alpha — flatten transparency on white before save.
    if fmt == "JPEG" and img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    elif img.mode == "P":
        img = img.convert("RGBA")

    if img.width > MAX_WIDTH:
        ratio = MAX_WIDTH / img.width
        new_size = (MAX_WIDTH, max(1, int(img.height * ratio)))
        img = img.resize(new_size, Image.LANCZOS)

    buf = io.BytesIO()
    save_kwargs: dict = {}
    if fmt == "JPEG":
        save_kwargs.update(quality=88, optimize=True, progressive=True)
    else:  # PNG
        save_kwargs.update(optimize=True)
    img.save(buf, format=fmt, **save_kwargs)

    ext = "jpg" if fmt == "JPEG" else "png"
    stem = Path(original_name).stem[:80] or "screenshot"
    final_name = f"{stem}.{ext}"
    return ContentFile(buf.getvalue(), name=final_name)
