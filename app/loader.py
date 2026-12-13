"""File to page images, plus a second, independent text of the same page."""

import html
import io
import os
import threading
import zipfile
from dataclasses import dataclass
from datetime import date, datetime

import numpy as np
import pymupdf
from PIL import Image, ImageFilter, ImageOps, ImageSequence

from . import config

try:
    import pillow_heif

    pillow_heif.register_heif_opener()  # iPhone photos
except ImportError:
    pass

RENDER_DPI = 150
MAX_SIDE = 1800
SUFFIXES = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".heic", ".heif", ".bmp", ".gif", ".xlsx", ".xlsm"}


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


def _run_ocr(image, find_lines=True):
    """`find_lines=False` reads an image that is one upright line, without looking for lines or turning it."""
    global _ocr
    with _ocr_lock:
        if _ocr is None:
            # The library behind the OCR reports its use to Microsoft unless this is set before it loads
            os.environ["ORT_DISABLE_TELEMETRY"] = "1"
            from rapidocr import RapidOCR

            _ocr = RapidOCR(params={"Global.log_level": "warning"})
        return _ocr(np.asarray(image)[:, :, ::-1], use_det=find_lines, use_cls=find_lines, use_rec=True)  # it remembers options, so give all


def ocr(image):
    return _scan_rows(_run_ocr(image))


def _scan_rows(result):
    """What OCR found, one printed row per line. Cells are separated by \\x1e, not by a tab: tabs mark the exact text of a
    digital PDF. The slope of the writing is taken out first, or a tilted scan would mix neighbouring rows."""
    if not result.txts:
        return ""
    boxes = np.asarray(result.boxes, dtype=float)
    along = boxes[:, 1] - boxes[:, 0]
    long = along[:, 0] >= np.median(along[:, 0])
    slope = np.median(along[long, 1] / np.maximum(along[long, 0], 1))
    middle = boxes.mean(axis=1)
    heights = middle[:, 1] - slope * middle[:, 0]
    line_height = np.median(boxes[:, 3, 1] - boxes[:, 0, 1])
    rows = []
    for i in np.argsort(heights):
        if not rows or heights[i] - rows[-1][0] > line_height / 2:
            rows.append((heights[i], []))
        rows[-1][1].append((middle[i, 0], result.txts[i]))
    return "\n".join("\x1e".join(text for _, text in sorted(cells)) for _, cells in rows)


def _upright(image, result):
    """Turns a scan that went in sideways or upside down. The direction in which the longest lines read best wins."""
    lines = sorted(zip(result.txts or (), result.boxes if result.boxes is not None else ()), key=lambda x: -len(x[0]))[:3]
    if not lines:
        return image
    spans = [(box.min(axis=0), box.max(axis=0)) for _, box in lines]
    sideways = sum((high - low)[1] > (high - low)[0] for low, high in spans) > len(spans) / 2

    def score(angle):
        crops = (image.crop((*low, *high)).rotate(angle, expand=True) for low, high in spans)
        return sum(sum(_run_ocr(c, find_lines=False).scores or ()) for c in crops)

    options = (90, 270) if sideways else (0, 180)
    best = max(options, key=score)
    return image.rotate(best, expand=True) if best else image


def has_coloured_ink(image):
    """Coloured strokes on a page printed in black. Catches pen notes even when the model ignores them.
    It cannot see black pen, and a red company seal or coloured logo on a scan also triggers it."""
    pixels = np.asarray(image).astype(int)
    chroma = pixels.max(axis=2) - pixels.min(axis=2)
    if (chroma > 20).mean() > 0.2:  # a photo under warm light: the paper itself is coloured
        pixels, paper = _whitened(image)
        chroma = (pixels.max(axis=2) - pixels.min(axis=2))[paper]
        return bool((chroma > 60).mean() > 100e-6)
    # Measured on the samples: pen notes give 1,150-1,360 ppm of coloured pixels, clean scans give 0.
    return bool((chroma > 20).mean() > 100e-6)


def _whitened(image):
    """The page as if lit by white light, and which pixels are paper rather than the desk around it."""
    small = image.resize((max(1, image.width // 8), max(1, image.height // 8)), Image.Resampling.BOX)
    light = small.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(6))
    brightness = np.asarray(light.convert("L")).astype(int)
    paper = Image.fromarray(((brightness > np.percentile(brightness, 95) * 0.7) * 255).astype("uint8"))
    paper = paper.filter(ImageFilter.MinFilter(15)).resize(image.size)
    background = np.asarray(light.resize(image.size)).astype(float)
    return np.clip(np.asarray(image) / np.maximum(background, 1) * 255, 0, 255), np.asarray(paper) > 128


def load_pages(data: bytes, preview=False) -> list[Page]:
    """`preview` gives only the images, at once, without the second reader."""
    if len(data) > config.MAX_FILE_MB * 1024 * 1024:
        raise UnreadableFile(f"File is larger than {config.MAX_FILE_MB} MB")
    try:  # by content: names and endings are often wrong
        if b"%PDF" in data[:1024]:
            return _pdf_pages(data, preview)
        if data.startswith(b"PK"):
            return _pdf_pages(_excel_as_pdf(data), preview)
        return _image_pages(data, preview)
    except UnreadableFile:
        raise
    except Exception as exc:
        raise UnreadableFile(f"Not a readable PDF, image or Excel file: {exc}") from exc


def _check_count(count):
    if not 0 < count <= config.MAX_PAGES:
        raise UnreadableFile(f"The file has {count} pages; the limit is {config.MAX_PAGES}")


def _pdf_pages(data, preview=False):
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise UnreadableFile("PDF is password protected")
        _check_count(len(doc))
        pages = []
        for pdf_page in doc:
            text, direction = _page_rows(pdf_page)
            if direction:  # the text itself runs sideways
                pdf_page.set_rotation((pdf_page.rotation + direction) % 360)
            pixmap = pdf_page.get_pixmap(dpi=RENDER_DPI)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            embedded = len(text.strip()) > 20
            # Coloured letterhead on a purely digital page is not pen. A scan with a text layer contains an image.
            could_have_pen = not embedded or bool(pdf_page.get_images()) or any(True for _ in pdf_page.annots())
            pages.append(_page(image, text if embedded else None, could_have_pen, preview))
        return pages


def _page_rows(pdf_page):
    """The embedded text, one printed row per line and cells separated by tabs, and how far the page must be turned."""
    cells, directions = [], {}
    to_view = pdf_page.rotation_matrix
    for block in pdf_page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(span["text"] for span in line["spans"]).strip()
            if text:
                box = pymupdf.Rect(line["bbox"]) * to_view
                point = pymupdf.Point(line["dir"]) * pymupdf.Matrix(to_view.a, to_view.b, to_view.c, to_view.d, 0, 0)
                angle = round(np.degrees(np.arctan2(point.y, point.x)) / 90) * 90 % 360
                directions[angle] = directions.get(angle, 0) + len(text)
                cells.append((box, text))
    direction = (360 - max(directions, key=directions.get)) % 360 if directions else 0
    if direction:
        return "\n".join(text for _, text in cells), direction
    rows = []
    for box, text in sorted(cells, key=lambda c: (c[0].y0 + c[0].y1, c[0].x0)):
        middle = (box.y0 + box.y1) / 2
        if rows and rows[-1][0] < middle < rows[-1][1]:
            rows[-1][2].append((box.x0, text))
        else:
            rows.append((box.y0 + box.height * 0.1, box.y1 - box.height * 0.1, [(box.x0, text)]))
    return "\n".join("\t".join(text for _, text in sorted(row)) for _, _, row in rows), 0


def _image_pages(data, preview=False):
    with Image.open(io.BytesIO(data)) as file:
        _check_count(getattr(file, "n_frames", 1))
        frames = ImageSequence.Iterator(file)
        return [_page(ImageOps.exif_transpose(frame).convert("RGB"), None, preview=preview) for frame in frames]


def _page(image, text, could_have_pen=True, preview=False):
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    if preview:
        return Page(image=image, text="", text_source="", has_ink=False)
    source = "pdf"
    if text is None:
        result, source = _run_ocr(image), "ocr"
        turned = _upright(image, result)
        if turned is not image:
            image, result = turned, _run_ocr(turned)
        text = _scan_rows(result)
    return Page(image=image, text=text, text_source=source, has_ink=could_have_pen and has_coloured_ink(image))


# -- Excel ------------------------------------------------------------------------------------------------


def _excel_as_pdf(data):
    """An Excel invoice is drawn as a page, so it is read, checked and shown to a person like every other file."""
    from openpyxl import load_workbook

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if "xl/workbook.xml" not in archive.namelist():
            raise UnreadableFile("This kind of file is not supported. Save it as PDF and try again")
        if sum(f.file_size for f in archive.infolist()) > 100 * 1024 * 1024:
            raise UnreadableFile("The Excel file is too large")
    book = load_workbook(io.BytesIO(data), data_only=True)
    buffer = io.BytesIO()
    writer, drawn = pymupdf.DocumentWriter(buffer), False
    for sheet in book.worksheets:
        table = [[_cell(c) for c in row] for row in sheet.iter_rows(max_row=1000, max_col=40)]
        table = [row for row in table if any(row)]
        used = [i for i in range(len(table[0]))] if table else []
        used = [i for i in used if any(row[i] for row in table)]
        if sheet.sheet_state != "visible" or not used:
            continue
        rows = "".join("<tr>" + "".join(f"<td>{html.escape(row[i])}</td>" for i in used) + "</tr>" for row in table)
        story = pymupdf.Story(
            f"<table>{rows}</table>",
            user_css="td{border:0.5px solid #bbb;padding:3px 5px;font-size:%spx} table{width:100%%}" % (9 if len(used) < 10 else 6),
        )
        paper = pymupdf.paper_rect("a4" if len(used) < 8 else "a4-l")
        more = 1
        while more:
            device = writer.begin_page(paper)
            more, _ = story.place(paper + (36, 36, -36, -36))
            story.draw(device)
            writer.end_page()
        drawn = True
    if not drawn:
        raise UnreadableFile("The Excel file is empty")
    writer.close()
    return buffer.getvalue()


def _cell(cell):
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return f"{value:%Y-%m-%d}"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "%" in (cell.number_format or ""):
            return f"{value * 100:g}%"
        return f"{round(value, 4):,}" if not float(value).is_integer() else f"{int(value):,}"
    return str(value).strip()
