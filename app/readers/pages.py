"""One page per question, then put the answers together.

A small model reads one page well and loses rows on three. It also makes the length of an invoice unlimited, and shows
when one file holds several invoices.
"""

from ..models import Reading
from ..normalize import parse_number, squash, text_or_blank

FIRST = ["supplier_name", "registration_no", "addressee", "invoice_number", "issue_date", "due_date", "bank_details"]
LAST = ["subtotal", "total"]  # a page may print its own running total; the final one counts


def group_pages(readings: list[Reading]) -> list[tuple[Reading, list[int]]]:
    """The invoices in a file, each with the indexes of its pages."""
    groups: list[list[int]] = []
    for i, reading in enumerate(readings):
        if groups and not _starts_new(readings[i], [readings[j] for j in groups[-1]]):
            groups[-1].append(i)
        else:
            groups.append([i])
    return [(_join([readings[i] for i in pages]), pages) for pages in groups]


def _starts_new(page, before):
    """Another number after a finished invoice. A number misread on a continuation page must not cut one in two, so
    the pages before must already have a total and this one must bring its own."""
    number = squash(text_or_blank(page.invoice_number))
    known = {squash(text_or_blank(p.invoice_number)) for p in before} - {""}
    finished = any(parse_number(p.total) is not None for p in before)
    return bool(number and known and number not in known and finished and parse_number(page.total) is not None)


def _join(pages):
    joined = pages[0].model_copy(deep=True)
    seen = [pages[0]]
    for page in pages[1:]:
        if any(page.lines == p.lines and page.total == p.total for p in seen if p.lines):
            continue  # 控え: a copy of the same page
        seen.append(page)
        for key in FIRST:
            if not text_or_blank(getattr(joined, key)):
                setattr(joined, key, getattr(page, key))
        for key in LAST:
            if text_or_blank(getattr(page, key)):
                setattr(joined, key, getattr(page, key))
        joined.lines = [*joined.lines, *page.lines]
        taxes = [t for t in page.taxes if parse_number(t.tax) is not None]
        joined.taxes = taxes or joined.taxes
        joined.handwriting = [*joined.handwriting, *page.handwriting]
    return joined
