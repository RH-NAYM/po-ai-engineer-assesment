"""File to page images, plus a second, independent text of the same page."""

import io
import threading
from dataclasses import dataclass

import numpy as np
import pymupdf
from PIL import Image, ImageOps

from . import config

RENDER_DPI = 150
MAX_SIDE = 1800


class UnreadableFile(Exception):
    pass


@dataclass
class Page:
    image: Image.Image
    text: str
    text_source: str  # "pdf" (embedded text layer) or "ocr"
    has_ink: bool


_ocr = None
_ocr_lock = threading.Lock()


def ocr(image):
    global _ocr
    with _ocr_lock:
        if _ocr is None:
            from rapidocr import RapidOCR

            _ocr = RapidOCR(params={"Global.log_level": "warning"})
        result = _ocr(np.asarray(image)[:, :, ::-1])
    return "\n".join(result.txts or ())


def has_coloured_ink(image):
    """Coloured strokes on a page printed in black. Catches pen notes even when the model ignores them.
    It cannot see black pen, and a red company seal or coloured logo on a scan also triggers it."""
    pixels = np.asarray(image).astype(int)
    chroma = pixels.max(axis=2) - pixels.min(axis=2)
    # Measured on the samples: pen notes give 1,150-1,360 ppm of coloured pixels, clean scans give 0.
    return bool((chroma > 20).mean() > 100e-6)


def load_pages(data: bytes) -> list[Page]:
    if len(data) > config.MAX_FILE_MB * 1024 * 1024:
        raise UnreadableFile(f"File is larger than {config.MAX_FILE_MB} MB")
    try:
        return _pdf_pages(data) if data[:1024].lstrip().startswith(b"%PDF") else [_image_page(data)]
    except UnreadableFile:
        raise
    except Exception as exc:
        raise UnreadableFile(f"Not a readable PDF or image: {exc}") from exc


def _pdf_pages(data):
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise UnreadableFile("PDF is password protected")
        if not 0 < len(doc) <= config.MAX_PAGES:
            raise UnreadableFile(f"PDF has {len(doc)} pages; the limit is {config.MAX_PAGES}")
        pages = []
        for pdf_page in doc:
            pixmap = pdf_page.get_pixmap(dpi=RENDER_DPI)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            text = pdf_page.get_text()
            embedded = len(text.strip()) > 20
            # Coloured letterhead on a purely digital page is not pen. A scan with a text layer contains an image.
            could_have_pen = not embedded or bool(pdf_page.get_images()) or any(True for _ in pdf_page.annots())
            pages.append(_page(image, text if embedded else None, could_have_pen))
        return pages


def _image_page(data):
    return _page(ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB"), None)


def _page(image, text, could_have_pen=True):
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    return Page(
        image=image,
        text=ocr(image) if text is None else text,
        text_source="ocr" if text is None else "pdf",
        has_ink=could_have_pen and has_coloured_ink(image),
    )
