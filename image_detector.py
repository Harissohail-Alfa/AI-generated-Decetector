"""Small, local image provenance checker.

This is intentionally conservative: image pixels alone cannot prove who made an
image.  It reports a likelihood based primarily on embedded provenance metadata
and labels results without metadata as inconclusive rather than as "original".
"""

from io import BytesIO

import numpy as np
from PIL import ExifTags, Image, UnidentifiedImageError


MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
GENERATIVE_MARKERS = (
    "midjourney", "dall-e", "dalle", "stable diffusion", "stability ai",
    "comfyui", "automatic1111", "invokeai", "firefly", "generative fill",
    "adobe photoshop", "leonardo", "ideogram", "flux", "runway",
)
CAMERA_TAGS = {"Make", "Model", "LensModel", "DateTimeOriginal", "BodySerialNumber"}


def _metadata_text(image):
    """Collect ordinary image info plus EXIF, including JPEG camera fields."""
    values = [
        f"{key} {value}" for key, value in image.info.items()
        if isinstance(value, (str, int, float))
    ]
    camera_fields = []
    try:
        for tag_id, value in image.getexif().items():
            tag = ExifTags.TAGS.get(tag_id, str(tag_id))
            if isinstance(value, bytes):
                value = value.decode("utf-8", errors="ignore")
            if isinstance(value, (str, int, float)):
                values.append(f"{tag} {value}")
                if tag in CAMERA_TAGS and str(value).strip():
                    camera_fields.append(tag)
    except (AttributeError, OSError):
        # Some valid formats do not expose EXIF. They remain analyzable.
        pass
    return " ".join(values).lower(), camera_fields


def analyze_image_for_ai(image_bytes):
    """Return an evidence-based AI-image likelihood for a valid image upload."""
    if not image_bytes:
        raise ValueError("Please choose an image file.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Image must be 10 MB or smaller.")

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image.load()
            if image.format not in ALLOWED_IMAGE_FORMATS:
                raise ValueError("Use a PNG, JPG, JPEG, or WEBP image.")

            width, height = image.size
            if width * height > 40_000_000:
                raise ValueError("Image dimensions are too large to analyze.")

            metadata, camera_fields = _metadata_text(image)
            found_markers = [marker for marker in GENERATIVE_MARKERS if marker in metadata]

            # This lightweight signal is deliberately only a small part of the
            # estimate. It helps identify heavily smooth/compressed images, but
            # cannot distinguish a camera image from a generated image by itself.
            preview = image.convert("RGB")
            preview.thumbnail((256, 256))
            pixels = np.asarray(preview, dtype=np.float32)
            channel_variation = float(np.std(pixels))

    except (UnidentifiedImageError, OSError) as error:
        raise ValueError("The uploaded file is not a valid image.") from error

    if found_markers:
        ai_percentage = min(99, 82 + min(len(found_markers) - 1, 2) * 5)
        confidence = 92
        verdict = "Likely AI-generated"
        evidence = "Embedded metadata references: " + ", ".join(found_markers) + "."
    elif {"Make", "Model"}.issubset(set(camera_fields)):
        ai_percentage = 15
        confidence = 78
        verdict = "Likely camera-origin image"
        evidence = "Embedded EXIF camera make and model were found. This supports a camera origin, but metadata can be edited or removed."
    else:
        # No metadata is common after social-media uploads and screenshots. Do
        # not mistake an absence of evidence for proof that an image is original.
        ai_percentage = 50 if 12 <= channel_variation <= 85 else 46
        confidence = 35
        verdict = "Inconclusive"
        evidence = "No AI-generation or camera-origin metadata was found. Metadata can be removed, so this does not prove the image is original."

    return {
        "ai_percentage": ai_percentage,
        "original_percentage": 100 - ai_percentage,
        "confidence": confidence,
        "verdict": verdict,
        "evidence": evidence,
        "width": width,
        "height": height,
    }
