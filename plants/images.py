"""Checks and optimisation for uploaded pictures."""

from io import BytesIO
from uuid import uuid4

from django import forms
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_UPLOAD_BYTES = 4 * 1024 * 1024  # Vercel rejects requests above 4.5 MB.
MAX_PIXELS = 40_000_000
MAX_SIDE = 1400


def optimise(upload) -> ContentFile:
    """
    Re-encode an uploaded picture as a WebP of at most MAX_SIDE pixels a side.

    Writing a new file also removes metadata such as GPS position, and anything
    hidden in the original. The random name avoids trusting the sender's one.
    """
    upload.seek(0)
    with Image.open(upload) as source:
        picture = ImageOps.exif_transpose(source)
        picture = picture.convert("RGBA" if picture.has_transparency_data else "RGB")
    picture.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    output = BytesIO()
    picture.save(output, "WEBP", quality=82, method=6)
    return ContentFile(output.getvalue(), name=f"{uuid4().hex}.webp")


class PictureField(forms.ImageField):
    """An image field that accepts only safe pictures and returns an optimised copy."""

    default_error_messages = {
        "too_large": _("The image must be 4 MB or smaller."),
        "too_many_pixels": _("The image dimensions are too large."),
        "format": _("Use a JPG, PNG or WebP image."),
        "disabled": _("Image uploads are not available on this server."),
    }
    widget = forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"})

    def to_python(self, data):
        if data and data.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError(self.error_messages["too_large"], code="too_large")

        upload = super().to_python(data)
        if upload is None:
            return None
        if not settings.UPLOADS_ENABLED:
            raise forms.ValidationError(self.error_messages["disabled"], code="disabled")
        if upload.image.format not in ALLOWED_FORMATS:
            raise forms.ValidationError(self.error_messages["format"], code="format")
        if upload.image.width * upload.image.height > MAX_PIXELS:
            raise forms.ValidationError(
                self.error_messages["too_many_pixels"], code="too_many_pixels"
            )
        try:
            return optimise(upload)
        except (OSError, ValueError, SyntaxError) as error:
            # The header was fine but the picture data is damaged.
            raise forms.ValidationError(
                self.error_messages["invalid_image"], code="invalid_image"
            ) from error
