"""Bildvalidierung und automatische Optimierung (Größe, Format WebP, EXIF-Daten entfernen)."""
import io
import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "MPO"}
Image.MAX_IMAGE_PIXELS = 60_000_000  # Schutz vor "Decompression Bombs"


def validate_image_upload(file):
    """Prüft, ob es sich tatsächlich um ein Bild handelt (nicht nur die Dateiendung)."""
    if file is None:
        return
    max_bytes = settings.MAX_IMAGE_UPLOAD_MB * 1024 * 1024
    if getattr(file, "size", 0) and file.size > max_bytes:
        raise ValidationError(f"Die Datei ist zu groß (maximal {settings.MAX_IMAGE_UPLOAD_MB} MB).")
    try:
        pos = file.tell() if hasattr(file, "tell") else 0
        file.seek(0)
        with Image.open(file) as img:
            fmt = img.format
            img.verify()
        file.seek(pos)
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ValidationError("Die Datei ist kein gültiges Bild (erlaubt: JPG, PNG, WebP).")
    if fmt not in ALLOWED_FORMATS:
        raise ValidationError("Nicht unterstütztes Bildformat (erlaubt: JPG, PNG, WebP).")


def optimize_image_bytes(file, max_px=2000, quality=82, keep_alpha=False) -> bytes:
    file.seek(0)
    with Image.open(file) as img:
        img = ImageOps.exif_transpose(img)  # richtige Ausrichtung, danach EXIF verwerfen
        has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
        img = img.convert("RGBA" if (keep_alpha and has_alpha) else "RGB")
        img.thumbnail((max_px, max_px), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="WEBP", quality=quality, method=5)
    return out.getvalue()


def process_image_field(fieldfile, max_px=2000, quality=82, keep_alpha=False) -> bool:
    """Optimiert ein neu hochgeladenes (noch nicht gespeichertes) Bild in-place.

    Gibt True zurück, wenn ein Bild verarbeitet wurde.
    """
    if not fieldfile or getattr(fieldfile, "_committed", True):
        return False
    data = optimize_image_bytes(fieldfile.file, max_px=max_px, quality=quality, keep_alpha=keep_alpha)
    base = os.path.splitext(os.path.basename(fieldfile.name))[0][:40] or "bild"
    fieldfile.save(f"{base}-{uuid.uuid4().hex[:8]}.webp", ContentFile(data), save=False)
    return True


def make_variant(fieldfile, max_px, quality=78) -> ContentFile:
    with fieldfile.open("rb") as fh:
        data = optimize_image_bytes(fh, max_px=max_px, quality=quality)
    return ContentFile(data)
