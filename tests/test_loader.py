import io

import pymupdf

from app import config
from app.loader import load_pages

NEW = (config.ROOT / "samples" / "new_invoice.pdf").read_bytes()


def test_pen_is_found_on_the_two_samples_that_have_it():
    marked = {p.stem[-2:] for p in config.INBOX_DIR.glob("*.jpg") if load_pages(p.read_bytes())[0].has_ink}
    assert marked == {"04", "08"}


def test_coloured_letterhead_on_a_digital_pdf_is_not_pen():
    assert not load_pages(NEW)[0].has_ink


def test_pen_on_a_scan_that_carries_a_text_layer_is_still_found():
    scan = (config.INBOX_DIR / "invoice_08.jpg").read_bytes()
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_image(page.rect, stream=scan)
    page.insert_text((50, 50), "searchable text layer added by the copier")
    result = load_pages(pdf.tobytes())[0]
    assert result.text_source == "pdf" and result.has_ink


def test_phone_photo_is_turned_upright():
    from PIL import Image

    photo = Image.new("RGB", (400, 200), "white")
    exif = photo.getexif()
    exif[0x0112] = 6  # "rotate 90 degrees to view"
    data = io.BytesIO()
    photo.save(data, "JPEG", exif=exif)
    assert load_pages(data.getvalue())[0].image.size == (200, 400)
