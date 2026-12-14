"""Uploaded pictures: checked by content, limited, re-encoded and stored on the media volume.

Nothing of the uploaded file is kept but its pixels, so metadata (camera, GPS position), comments and
anything hidden after the image are gone. See docs/decisions/0008-uploaded-images.md.
"""

import hashlib
import io
import os
import re
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
# Decoding needs about 4 bytes a pixel; this keeps one upload well inside the container's 256 MB.
MAX_PIXELS = 20_000_000
JPEG_QUALITY = 85
URL_PREFIX = "/media/"
_NAME = re.compile(r"(photo|share)-[0-9a-f]{64}\.jpg")
_processing = threading.BoundedSemaphore(1)  # one picture in memory at a time


@dataclass(frozen=True)
class Spec:
    slot: str  # the content slot that holds its address
    prefix: str
    label: str
    size: tuple[int, int]  # what is stored: cropped to this shape, centred
    minimum: tuple[int, int]


IMAGES = {
    "photo": Spec("photo", "photo", "Profile photo", (800, 800), (300, 300)),
    "share": Spec("seo_image", "share", "Link preview image", (1200, 630), (600, 315)),
}


class ImageRejected(ValueError):
    """The message is shown to the owner."""


def _srgb(image: Image.Image, profile: bytes | None) -> Image.Image:
    """RGB in the colour space browsers assume, because the profile itself is not kept."""
    if profile and image.mode in ("RGB", "CMYK"):
        try:
            return ImageCms.profileToProfile(
                image,
                ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                ImageCms.createProfile("sRGB"),
                outputMode="RGB",
            )
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass  # a broken profile: keep the pixel values as they are
    return image.convert("RGB")


def _decode(data: bytes, spec: Spec) -> Image.Image:
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as source:
        width, height = source.size
        if width * height > MAX_PIXELS:
            raise ImageRejected(f"The picture has more than {MAX_PIXELS // 1_000_000} million pixels.")
        if getattr(source, "is_animated", False):
            raise ImageRejected("Animated pictures are not accepted.")
        rotated = source.getexif().get(0x0112) in (5, 6, 7, 8)
        upright = (height, width) if rotated else (width, height)
        if upright[0] < spec.minimum[0] or upright[1] < spec.minimum[1]:
            raise ImageRejected(f"Use a picture of at least {spec.minimum[0]} × {spec.minimum[1]} pixels.")
        if source.format == "JPEG":  # decodes large photographs at a fraction of the memory
            source.draft(None, (max(spec.size), max(spec.size)))
        source.load()
        info = dict(source.info)
        image = source if source.mode in ("RGB", "RGBA", "L", "LA", "CMYK") else source.convert("RGBA")
        factor = min(image.size) // max(spec.size)
        image = image.reduce(factor) if factor > 1 else image.copy()
    image.info = info
    return ImageOps.exif_transpose(image)


def process(data: bytes, spec: Spec) -> bytes:
    """A new JPEG made from the upload's pixels alone, or ImageRejected."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise ImageRejected(f"The file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    with _processing:
        try:
            image = _decode(data, spec)
            profile = image.info.get("icc_profile")
            if image.mode in ("RGBA", "LA") or "transparency" in image.info:
                # JPEG has no transparency: put it on white, the page's background.
                image = image.convert("RGBA")
                image = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image)
            image = ImageOps.fit(_srgb(image, profile), spec.size, Image.Resampling.LANCZOS)
            image.info = {}  # or a comment or profile would be written back
            out = io.BytesIO()
            image.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True)
        except ImageRejected:
            raise
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
            raise ImageRejected("That is not a readable JPEG, PNG or WebP picture.") from None
    return out.getvalue()


def store(media_dir: Path, spec: Spec, data: bytes) -> str:
    """Write under a name made from the content, so a new picture always has a new address."""
    name = f"{spec.prefix}-{hashlib.sha256(data).hexdigest()}.jpg"
    media_dir.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=media_dir, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, media_dir / name)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return URL_PREFIX + name


def path_of(media_dir: Path, url: str) -> Path | None:
    """The file behind a stored address, or None if the address is not one of ours."""
    name = url.removeprefix(URL_PREFIX)
    return media_dir / name if url.startswith(URL_PREFIX) and _NAME.fullmatch(name) else None


def is_missing(media_dir: Path, url: str) -> bool:
    path = path_of(media_dir, url)
    return url.startswith(URL_PREFIX) and (path is None or not path.is_file())


def delete(media_dir: Path, url: str) -> None:
    path = path_of(media_dir, url)
    if path is not None:
        path.unlink(missing_ok=True)
