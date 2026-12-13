"""Printed text to dates and numbers. Returns None when unsure: a blank goes to a person, a guess does not.

Suppliers print the same thing in many ways, so nothing here knows a supplier or a layout. Where the paper leaves
something out (which rows are 8%, the subtotal), it is filled in only when the sums prove it.
"""

import math
import re
import unicodedata
from calendar import monthrange
from datetime import date, timedelta
from difflib import SequenceMatcher

from .models import Invoice, Line, Reading, Tax

# First year of each era, minus one
ERAS = {"令和": 2018, "平成": 1988, "R": 2018, "H": 1988}
BLANK = {"", "-", "ー", "―", "—", "null", "none", "n/a"}
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]{0,6}"
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
REDUCED_MARK = re.compile(r"[※*☆★◎]|軽減|[(（]軽[)）]")
_PAGE_TURN = re.compile(r"次(?:の)?(?:ページ|頁|葉)|[(（]?(?:続く|つづく|続き)[)）]?$|^\W*\d+\s*/\s*\d+\W*(?:ページ|頁)?$", re.I)  # 次頁へ続く, 1/3
FOREIGN = re.compile(r"[$€£]|\b(?:USD|EUR|GBP|CNY|RMB|KRW)\b|米ドル|ユーロ|人民元", re.I)


def nfkc(text):
    return unicodedata.normalize("NFKC", str(text or "")).strip()


def text_or_blank(text):
    value = nfkc(text)
    return "" if value.lower() in BLANK else value


def squash(text):
    """For comparing text: width, spaces, separators and case do not matter."""
    return re.sub(r"[\s,、・|]", "", nfkc(text)).upper()


# -- dates ------------------------------------------------------------------------------------------------

_SEP = r"[年./\-]"
_DATES = [
    # 令和8年2月5日, R8.2.5, 令和8年2月末日
    (rf"(?<![A-Za-z])(令和|平成|R|H)\.?(\d{{1,2}}){_SEP}(\d{{1,2}})[月./\-](\d{{1,2}}|末)", lambda m: (ERAS[m[1]] + int(m[2]), m[3], m[4])),
    # 2026年2月5日, 2026/2/5, 2026-02-05, 2026年2月末日
    (rf"(?<!\d)(20\d\d){_SEP}(\d{{1,2}})[月./\-](\d{{1,2}}|末)", lambda m: (m[1], m[2], m[3])),
    (r"(?<!\d)(20\d\d)([01]\d)([0-3]\d)(?!\d)", lambda m: (m[1], m[2], m[3])),
    # March 5, 2026 and 5 March 2026 (spaces are already gone)
    (rf"{_MONTH}\.?(\d{{1,2}})(?:st|nd|rd|th)?,?(20\d\d)(?!\d)", lambda m: (m[3], MONTHS[m[1].lower()], m[2])),
    (rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?[\-/.]?{_MONTH}\.?[\-/.,]?(20\d\d)(?!\d)", lambda m: (m[3], MONTHS[m[2].lower()], m[1])),
    # 25/03/2026: only when one of the two cannot be a month
    (r"(?<!\d)(\d{1,2})[/.](\d{1,2})[/.](20\d\d)(?!\d)", lambda m: _day_or_month_first(m)),
]


def _day_or_month_first(m):
    a, b = int(m[1]), int(m[2])
    if a > 12:
        return m[3], b, a
    return (m[3], a, b) if b > 12 or a == b else (m[3], None, None)


def _make_date(year, month, day):
    try:
        year, month = int(year), int(month)
        return date(year, month, monthrange(year, month)[1] if day == "末" else int(day))
    except (TypeError, ValueError):
        return None


def dates_in(text):
    """Every full date in the text, as ISO strings."""
    s = re.sub(r"\s", "", nfkc(text)).replace("元年", "1年")
    found = []
    for pattern, parts in _DATES:
        found += [(m.start(), d) for m in re.finditer(pattern, s, re.I) if (d := _make_date(*parts(m)))]
    return [d.isoformat() for _, d in sorted(found)]


def parse_date(text):
    return next(iter(dates_in(text)), None)


def _add_months(day, months, wanted):
    index = day.year * 12 + day.month - 1 + months
    year, month = index // 12, index % 12 + 1
    last = monthrange(year, month)[1]
    return date(year, month, last if wanted == "末" else min(int(wanted), last))


def due_from_terms(text, issued):
    """'月末締め翌月末払い', '翌月10日', 'Net 30', '6月30日' (no year): a due date worked out from the issue date."""
    start = parse_date(issued)
    s = re.sub(r"\s", "", nfkc(text))
    if not start or not s:
        return None
    start = date.fromisoformat(start)
    closing = re.search(r"(\d{1,2})日[締〆]", s)
    late = 1 if closing and start.day > int(closing[1]) else 0  # issued after the closing day: next month's batch
    if m := re.search(r"(翌々月|翌月|当月|今月)(末|\d{1,2})", s):
        return _add_months(start, {"翌々月": 2, "翌月": 1}.get(m[1], 0) + late, m[2]).isoformat()
    if m := re.search(r"(?:net|within)(\d{1,3})|(\d{1,3})(?:日以内|days?)|[後り](\d{1,3})日", s, re.I):
        return (start + timedelta(days=int(next(g for g in m.groups() if g)))).isoformat()
    if m := re.search(r"(?<!\d)(\d{1,2})月(\d{1,2}|末)", s):
        for year in (start.year, start.year + 1):
            due = _make_date(year, m[1], m[2])
            if due and due >= start:
                return due.isoformat()
    return None


# -- numbers ----------------------------------------------------------------------------------------------

_NUMBER = re.compile(r"(?P<a>[△▲\-−–(]?)\s*[¥\\@]?\s*(?P<b>[△▲\-−–]?)\s*(?P<n>\d{1,3}(?:,\d{3})+|\d+)(?P<d>\.\d+)?(?P<c>\)?)")


def parse_number(text):
    """'¥1,250' 1250, '△ 30,000' -30000, '10 個' 10, '¥12,000-' 12000, '34,100円(税込)' 34100.
    None when blank, when two numbers are there, or when the currency is not yen."""
    s = re.sub(r",\s+(?=\d{3})", ",", nfkc(text))
    s = re.sub(r"\d+(?:\.\d+)?\s*%", " ", s)
    if s.strip().lower() in BLANK or FOREIGN.search(s):
        return None
    found = list(_NUMBER.finditer(s))
    if len(found) != 1:
        return None
    m = found[0]
    if re.search(r"[A-Za-z]$", s[: m.start()]):  # "M8" is a name, not a quantity
        return None
    if len(m["d"] or "") == 4:  # "397.000" is a misread "397,000", not 397
        return None
    value = float(m["n"].replace(",", "") + (m["d"] or ""))
    value = int(value) if value.is_integer() else value
    negative = m["a"] in tuple("△▲-−–") or m["b"] or (m["a"] == "(" and m["c"])
    return -value if negative else value


def parse_yen(text):
    value = parse_number(text)
    return value if isinstance(value, int) else None


def parse_rate(text):
    s = nfkc(text)
    match = re.search(r"(\d+)(?:\.0+)?\s*%", s) or re.fullmatch(r"\D*(\d{1,2})(?:\.0+)?\D*", s)
    return int(match[1]) if match else None


def tax_on(base, rate):
    return math.floor(base * rate / 100 + 1e-9)


# -- the whole invoice ------------------------------------------------------------------------------------


def _line(item):
    quantity, unit = text_or_blank(item.quantity), text_or_blank(item.unit)
    if not unit and (m := re.fullmatch(r"[△▲\-−–]?\s*[\d,.]+\s*([^\d\s.,]\S{0,7})", quantity)):  # "10 個" in one cell
        unit = m[1]
    line = Line(
        description=re.sub(r"\s*(?:[※*]|[(（]軽[)）])\s*$", "", text_or_blank(item.description)),
        quantity=parse_number(quantity),
        unit=unit,
        unit_price=parse_number(item.unit_price),
        tax_rate=parse_rate(item.tax_rate),
        amount=parse_yen(item.amount),
    )
    # No unit column: a model may slide the price into the unit. The multiplication shows where it belongs.
    if re.fullmatch(r"[¥\\@]?\s*[\d,]+(?:\.\d+)?円?", unit):
        slid = parse_number(unit)
        if None not in (line.quantity, slid, line.amount) and abs(line.quantity * slid - line.amount) < 1:
            line.unit, line.unit_price = "", slid
    # Models like to repeat a lump sum as its own unit price. With no quantity it says nothing, so drop it.
    if line.quantity is None and line.unit_price == line.amount:
        line.unit_price = None
    return line


def _taxes(reading):
    rows = []
    for row in reading.taxes:
        # In a tax row, brackets mean "of which", not minus
        tax = Tax(
            rate=parse_rate(row.rate),
            taxable=parse_yen(re.sub(r"[()]", "", nfkc(row.taxable))),
            tax=parse_yen(re.sub(r"[()]", "", nfkc(row.tax))),
        )
        if tax.taxable == tax.tax:  # no taxable amount printed, so the model wrote the tax twice
            tax.taxable = None
        if tax.tax or tax.taxable:  # templates print "8%: 0, 0" on every invoice
            rows.append(tax)
    unique = []
    for row in rows:
        if row not in unique:  # the same summary printed twice
            unique.append(row)
    return unique


def _sums(lines, rates):
    by_rate = {}
    for line, rate in zip(lines, rates):
        by_rate[rate] = by_rate.get(rate, 0) + line.amount
    return by_rate


def _set_rates(lines, taxes, marked):
    """Which rate does each line have? Printed on the line, shown by a mark such as ※, or the only one there is."""
    if len(taxes) == 1 and taxes[0].rate is not None:
        rates = [taxes[0].rate] * len(lines)
    else:
        rates = [line.tax_rate for line in lines]
        by_mark = [8 if mark else 10 for mark in marked]

        def agrees(candidate):
            sums = _sums(lines, candidate)
            return set(sums) == {t.rate for t in taxes} and all(
                t.taxable in (sums[t.rate], sums[t.rate] + (t.tax or 0)) if t.taxable is not None
                else tax_on(sums[t.rate], t.rate) == t.tax
                for t in taxes
            )

        if all(line.amount is not None for line in lines) and any(marked) and not agrees(rates) and agrees(by_mark):
            rates = by_mark
    for line, rate in zip(lines, rates):
        line.tax_rate = rate


def _without_tax(invoice):
    """Prices that include tax: accounting wants them without. Totals and tax stay exactly as printed."""
    for tax in invoice.taxes:
        group = [line for line in invoice.lines if line.tax_rate == tax.rate]
        gross = sum(line.amount for line in group)
        nets = [round(line.amount * 100 / (100 + tax.rate)) for line in group]
        largest = max(range(len(group)), key=lambda i: abs(nets[i]))
        nets[largest] += gross - tax.tax - sum(nets)  # rounding, never more than a few yen
        for line, net in zip(group, nets):
            line.amount = net
            if line.quantity and line.unit_price is not None:
                price = round(net / line.quantity, 4)
                line.unit_price = int(price) if float(price).is_integer() else price
        tax.taxable = gross - tax.tax
    invoice.subtotal = sum(line.amount for line in invoice.lines)
    invoice.tax_included = True


_SUM_ROW = re.compile(
    r"(?:税抜|税込|ご?請求|総|今回)*(?:小計|合計|計|金額|額)(?:金額)?|消費税等?|税|(?:sub)?total(?:due)?|(?:consumption)?tax", re.I
)


def _without_sum_rows(invoice):
    """A table that ends in 小計, 消費税, 合計 rows may be copied with them. They go when the rest then adds up."""
    lines = invoice.lines
    names = [re.sub(r"[\s(（].*|\d+%.*", "", line.description) for line in lines]
    keep = [line for line, name in zip(lines, names) if not _SUM_ROW.fullmatch(name)]
    if not keep or len(keep) == len(lines) or any(line.amount is None for line in keep):
        return
    added, tax = sum(line.amount for line in keep), sum(t.tax or 0 for t in invoice.taxes)
    if invoice.total in (added, added + tax) or invoice.subtotal == added:
        invoice.lines = keep


def _fill_gaps(invoice):
    """Fills in what the layout left out, only where the sums prove it."""
    lines, taxes = invoice.lines, invoice.taxes
    if not lines or any(line.amount is None for line in lines):
        return
    added = sum(line.amount for line in lines)
    for tax in taxes:
        if tax.rate is None and len(taxes) == 1 and tax.tax:
            bases = {b for b in (tax.taxable, added, added - tax.tax) if b}
            fits = {r for r in (10, 8) for b in bases if abs(b * r / 100 - tax.tax) < 1}
            if len(fits) == 1:
                tax.rate = fits.pop()
                for line in lines:
                    line.tax_rate = tax.rate
    if len(taxes) == 1 and taxes[0].rate and taxes[0].taxable:
        one = taxes[0]  # the printed tax was written down as the taxable amount
        if one.taxable == tax_on(added, one.rate) and added + one.taxable == invoice.total:
            one.tax, one.taxable = one.taxable, None
    if not taxes or any(t.tax is None or t.rate is None for t in taxes):
        return
    sums = _sums(lines, [line.tax_rate for line in lines])
    for tax in taxes:
        if tax.taxable is None and tax.rate in sums and tax.tax == tax_on(sums[tax.rate], tax.rate):
            tax.taxable = sums[tax.rate]
    tax_sum = sum(t.tax for t in taxes)
    if tax_sum and added == invoice.total and set(sums) == {t.rate for t in taxes}:
        _without_tax(invoice)
    elif added + tax_sum == invoice.total and invoice.subtotal in (None, tax_sum, invoice.total):
        invoice.subtotal = added  # not printed, or another figure was taken for it


def exact_names(invoice, page_text):
    """The text inside a digital PDF is exact, so a name misread by a character or two is taken from there. Only from
    the row with the same amount, only when one cell of it is nearly the same, and never when digits differ."""
    rows = [row.split("\t") for row in page_text.splitlines()]
    for line in invoice.lines:
        name = squash(line.description)
        if not name or name in squash(page_text):
            continue
        close = {
            cell.strip()
            for row in rows
            if any(parse_yen(c) == line.amount for c in row)
            for cell in row
            if SequenceMatcher(None, squash(cell), name).ratio() >= 0.75
            and re.sub(r"\D", "", nfkc(cell)) == re.sub(r"\D", "", name)
        }
        if len(close) == 1:
            line.description = nfkc(close.pop())


def to_invoice(reading: Reading) -> Invoice:
    lines, taxes = [_line(item) for item in reading.lines], _taxes(reading)
    marked = [bool(REDUCED_MARK.search(nfkc(i.description) + nfkc(i.tax_rate))) for i in reading.lines]
    _set_rates(lines, taxes, marked)

    registration = re.sub(r"[\s-]", "", text_or_blank(reading.registration_no)).upper()
    if m := re.search(r"T\d{13}", registration):
        registration = m[0]
    number = re.sub(r"\s", "", text_or_blank(reading.invoice_number))
    number = re.sub(r"^(?:ご?請求書?|伝票|管理|invoice)?(?:番号[:.]?|(?:no|number)[.:]+|#)(?=.*\d)", "", number, flags=re.I)

    issued, due, note = parse_date(reading.issue_date), parse_date(reading.due_date), ""
    if due is None and (due := due_from_terms(reading.due_date, issued)):
        note = text_or_blank(reading.due_date)
    invoice = Invoice(
        supplier_name=text_or_blank(reading.supplier_name),
        registration_no=registration,
        addressee=text_or_blank(reading.addressee),
        invoice_number=number,
        issue_date=issued,
        due_date=due,
        due_terms=note,
        lines=lines,
        subtotal=parse_yen(reading.subtotal),
        taxes=taxes,
        total=parse_yen(reading.total),
        bank_details=text_or_blank(reading.bank_details),
        handwriting=[nfkc(note) for note in reading.handwriting if text_or_blank(note) and not _PAGE_TURN.search(nfkc(note))],
    )
    _without_sum_rows(invoice)
    _fill_gaps(invoice)
    return invoice
