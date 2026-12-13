"""Printed text to dates and numbers. Returns None when unsure: a blank goes to a person, a guess does not."""

import re
import unicodedata
from datetime import date

from .models import Invoice, Line, Reading, Tax

# First year of each era, minus one
ERAS = {"令和": 2018, "平成": 1988, "R": 2018, "H": 1988}
BLANK = {"", "-", "ー", "―", "null", "none", "n/a"}


def nfkc(text):
    return unicodedata.normalize("NFKC", str(text or "")).strip()


def text_or_blank(text):
    value = nfkc(text)
    return "" if value.lower() in BLANK else value


def squash(text):
    """For comparing text: width, spaces, separators and case do not matter."""
    return re.sub(r"[\s,、・|]", "", nfkc(text)).upper()


def parse_date(text):
    s = re.sub(r"\s", "", nfkc(text)).replace("元年", "1年")
    era = re.search(r"(令和|平成|R|H)\.?(\d{1,2})[年./-](\d{1,2})[月./-](\d{1,2})", s)
    western = re.search(r"(\d{4})[年./-](\d{1,2})[月./-](\d{1,2})", s)
    if era:
        year, month, day = ERAS[era[1]] + int(era[2]), int(era[3]), int(era[4])
    elif western:
        year, month, day = (int(g) for g in western.groups())
    else:
        return None
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def parse_number(text):
    """'¥1,250' 1250, '△ 30,000' -30000, '1.5' 1.5. None when blank or not a plain number."""
    s = re.sub(r"[\s,¥\\円]", "", nfkc(text))
    if s.lower() in BLANK:
        return None
    match = re.fullmatch(r"(\(?)([△▲\-−–]?)(\d+(?:\.\d+)?)(\)?)", s)
    if not match or re.search(r"\.\d{3}$", match[3]):  # "397.000" is a misread "397,000", not 397
        return None
    value = float(match[3])
    value = int(value) if value.is_integer() else value
    return -value if match[2] or (match[1] and match[4]) else value


def parse_yen(text):
    value = parse_number(text)
    return value if isinstance(value, int) else None


def parse_rate(text):
    match = re.search(r"(\d+)(?:\.0+)?", nfkc(text))
    return int(match[1]) if match else None


def to_invoice(reading: Reading) -> Invoice:
    taxes = [Tax(rate=parse_rate(t.rate), taxable=parse_yen(t.taxable), tax=parse_yen(t.tax)) for t in reading.taxes]
    # An invoice with one tax rate does not repeat it on the lines. With two rates the line must say which;
    # if it does not, the rate stays empty and the checks stop the invoice.
    only_rate = taxes[0].rate if len(taxes) == 1 else None
    lines = [
        Line(
            description=text_or_blank(item.description),
            quantity=parse_number(item.quantity),
            unit=text_or_blank(item.unit),
            unit_price=parse_number(item.unit_price),
            tax_rate=only_rate if only_rate is not None else parse_rate(item.tax_rate),
            amount=parse_yen(item.amount),
        )
        for item in reading.lines
    ]
    for line in lines:
        # Models like to repeat a lump sum as its own unit price. With no quantity it says nothing, so drop it.
        if line.quantity is None and line.unit_price == line.amount:
            line.unit_price = None
    return Invoice(
        supplier_name=text_or_blank(reading.supplier_name),
        registration_no=re.sub(r"[\s-]", "", text_or_blank(reading.registration_no)).upper(),
        addressee=text_or_blank(reading.addressee),
        invoice_number=re.sub(r"\s", "", text_or_blank(reading.invoice_number)),
        issue_date=parse_date(reading.issue_date),
        due_date=parse_date(reading.due_date),
        lines=lines,
        subtotal=parse_yen(reading.subtotal),
        taxes=taxes,
        total=parse_yen(reading.total),
        bank_details=text_or_blank(reading.bank_details),
        handwriting=[nfkc(note) for note in reading.handwriting if text_or_blank(note)],
    )
