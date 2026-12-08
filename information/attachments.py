import io

from django.core.exceptions import ValidationError
from PIL import Image, ImageOps

MAX_ATTACHMENT_BYTES = 5 * 1024**2
MAX_ATTACHMENT_PIXELS = 16_000_000
MAX_EVENT_ATTACHMENTS = 20


def prepare_attachment(upload):
    if not 0 < upload.size <= MAX_ATTACHMENT_BYTES:
        raise ValidationError("Wybierz plik o rozmiarze do 5 MiB.")
    data = upload.read(MAX_ATTACHMENT_BYTES + 1)
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise ValidationError("Wybierz plik o rozmiarze do 5 MiB.")
    # PDFs are served solely as downloads, not active content on the event origin.
    if data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF"):
        return "PDF", data
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG")) as image:
            if image.width * image.height > MAX_ATTACHMENT_PIXELS:
                raise ValidationError("Obraz jest za duży. Maksymalnie 16 megapikseli.")
            image = ImageOps.exif_transpose(image)
            if "A" in image.getbands() or "transparency" in image.info:
                rgba = image.convert("RGBA")
                clean = Image.new("RGB", rgba.size, "white")
                clean.paste(rgba, mask=rgba.getchannel("A"))
            else:
                clean = image.convert("RGB")
            # Write a fresh image without the source metadata or appended data.
            clean.info.clear()
            output = io.BytesIO()
            clean.save(output, format="JPEG", quality=94, optimize=True)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValidationError("Dozwolone są wyłącznie czytelne pliki PDF, JPEG i PNG.") from error
    if output.tell() > MAX_ATTACHMENT_BYTES:
        raise ValidationError("Obraz po przetworzeniu przekracza 5 MiB.")
    return "IMAGE", output.getvalue()
