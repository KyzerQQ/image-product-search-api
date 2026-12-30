"""Validate, clean and shrink uploaded photos before they reach any model."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 40_000_000  # refuse decompression bombs before decoding them

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class ImageError(ValueError):
    pass


@dataclass(frozen=True)
class PreparedImage:
    jpeg: bytes
    width: int
    height: int
    sha256: str

    def open(self) -> Image.Image:
        return Image.open(io.BytesIO(self.jpeg))


def prepare(raw: bytes, max_side: int = 1024, crop: tuple[float, float, float, float] | None = None) -> PreparedImage:
    """Return a re-encoded JPEG: orientation fixed, metadata (EXIF, GPS) dropped, longest side <= max_side.

    `crop` is an optional (left, top, right, bottom) box in 0..1 fractions,
    used when the client lets the user point at one garment.
    """
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = probe.format
            if fmt not in ALLOWED_FORMATS:
                raise ImageError(f"Unsupported image format '{fmt}'. Use JPEG, PNG or WEBP.")
            if probe.width * probe.height > MAX_PIXELS:
                raise ImageError("Image has too many pixels")
            img = ImageOps.exif_transpose(probe).convert("RGB")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ImageError("File is not a readable image") from exc

    if crop is not None:
        left, top, right, bottom = crop
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ImageError("crop must be fractions with left < right and top < bottom")
        box = (int(left * img.width), int(top * img.height), int(right * img.width), int(bottom * img.height))
        if box[2] - box[0] < 16 or box[3] - box[1] < 16:
            raise ImageError("crop area is too small")
        img = img.crop(box)

    img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88, optimize=True)  # a fresh JPEG carries no EXIF/GPS
    data = buf.getvalue()
    return PreparedImage(data, img.width, img.height, hashlib.sha256(data).hexdigest())


# ---- colour naming ------------------------------------------------------
PALETTE = {
    "black": (25, 25, 25), "white": (240, 240, 240), "gray": (128, 128, 128), "navy": (30, 40, 90),
    "blue": (40, 90, 200), "light blue": (140, 180, 230), "red": (200, 30, 40), "burgundy": (110, 20, 40),
    "pink": (235, 140, 170), "purple": (120, 60, 150), "green": (40, 140, 60), "olive": (110, 110, 50),
    "beige": (215, 195, 160), "brown": (110, 70, 40), "yellow": (235, 210, 50), "orange": (240, 130, 30),
}


def nearest_color_name(rgb: tuple[int, int, int]) -> str:
    return min(PALETTE, key=lambda name: sum((a - b) ** 2 for a, b in zip(rgb, PALETTE[name])))


def dominant_color(img: Image.Image) -> str:
    """Name the most common colour in the central 60% of the image, where the garment usually is."""
    w, h = img.size
    center = img.crop((int(w * 0.2), int(h * 0.2), int(w * 0.8), int(h * 0.8))).convert("RGB")
    center.thumbnail((96, 96))
    quantized = center.quantize(colors=5)
    palette = quantized.getpalette()
    counts = sorted(quantized.getcolors(), reverse=True)
    index = counts[0][1]
    rgb = tuple(palette[index * 3: index * 3 + 3])
    return nearest_color_name(rgb)  # type: ignore[arg-type]
