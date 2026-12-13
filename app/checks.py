"""Every rule that decides whether an invoice may be registered without a person.

The readers never judge their own work: all checks here are plain code, and compare the reading with
something independent of it (arithmetic, a second reader, the partner master, earlier invoices).
An invoice with no findings is registered automatically. Anything else waits for a person.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import config, partners
from .accounting import TAX_CODES, api_tax
from .models import Finding, Invoice
from .normalize import nfkc, parse_date, squash

MAX_PAYMENT_DAYS = 180
LUMP_SUM_UNITS = {"式", "一式"}  # rows that normally carry no quantity or unit price

REQUIRED = {
    "supplier_name": "Supplier",
    "invoice_number": "Invoice number",
    "issue_date": "Issue date",
    "due_date": "Due date",
    "subtotal": "Subtotal",
    "total": "Total",
}


@dataclass
class Context:
    """Everything outside the invoice that the checks compare it with."""

    partners: list
    registered: list  # records already in the accounting system
    earlier: list = field(default_factory=list)  # [(document id, Invoice)] seen before this one
    page_text: str = ""  # second reader: PDF text layer, or OCR for scans
    has_ink: bool = False
    original: Invoice = None  # the AI reading, before a person edited it


def yen(value):
    return f"¥{value:,}"


def run_checks(invoice: Invoice, ctx: Context) -> list[Finding]:
    findings = []

    def block(code, where, message):
        findings.append(Finding(code=code, level="block", field=where, message=message))

    def review(code, where, message):
        findings.append(Finding(code=code, level="review", field=where, message=message))

    _required(invoice, block)
    _dates(invoice, block, review)
    _partner(invoice, ctx, block, review)
    _amounts(invoice, block, review)
    _duplicates(invoice, ctx, block, review)
    _handwriting(invoice, ctx, review)
    _second_reader(invoice, ctx, review)
    _bank_account(invoice, ctx, review)
    if invoice.addressee and squash(config.OUR_COMPANY) not in squash(invoice.addressee):
        review("ADDRESSEE", "addressee", f"Addressed to {invoice.addressee}, not to {config.OUR_COMPANY}.")
    return findings


def _required(invoice, block):
    for name, label in REQUIRED.items():
        if getattr(invoice, name) in (None, ""):
            block("MISSING", name, f"{label} could not be read. Please enter it.")
    if not invoice.lines:
        block("MISSING", "lines", "No invoice lines were read.")
    if not invoice.taxes:
        block("MISSING", "taxes", "No consumption tax row was read.")
    for i, line in enumerate(invoice.lines):
        if line.amount is None:
            block("MISSING", f"lines.{i}.amount", f"Line {i + 1}: amount could not be read.")
        if not line.description:
            block("MISSING", f"lines.{i}.description", f"Line {i + 1}: description is empty.")
        if line.tax_rate not in TAX_CODES:
            rate = "unknown" if line.tax_rate is None else f"{line.tax_rate}%"
            block("TAX_RATE", f"lines.{i}.tax_rate", f"Line {i + 1}: tax rate is {rate}; accounting accepts 10% or 8%.")


def _dates(invoice, block, review):
    days = {}
    for name in ("issue_date", "due_date"):
        value = getattr(invoice, name)
        if value:
            days[name] = parse_date(value)
            if days[name] != value:
                block("DATE", name, f"{value} is not a valid date (YYYY-MM-DD).")
                return
    if len(days) < 2:
        return
    issued, due = (date.fromisoformat(days[n]) for n in ("issue_date", "due_date"))
    if due < issued:
        block("DATE", "due_date", "The due date is before the issue date.")
    elif due - issued > timedelta(days=MAX_PAYMENT_DAYS):
        review("DATE", "due_date", f"The due date is {(due - issued).days} days after the issue date.")
    if issued > date.today():
        review("DATE", "issue_date", "The issue date is in the future.")


def _partner(invoice, ctx, block, review):
    """Reads partner_code as already matched; explains a miss or a contradiction."""
    chosen = next((p for p in ctx.partners if p["partner_code"] == invoice.partner_code), None)
    if chosen is None:
        block(
            "PARTNER_NOT_FOUND",
            "partner_code",
            f"{invoice.supplier_name or 'This supplier'} is not in the accounting partner master. Ask accounting to "
            "add the supplier, then check again. Do not book it under another supplier.",
        )
        return
    named = partners.by_name(invoice.supplier_name, ctx.partners)
    numbered = partners.by_registration_no(invoice.registration_no, ctx.partners)
    if named is not chosen or numbered is not chosen:
        review(
            "PARTNER_UNSURE",
            "partner_code",
            f"Matched to {chosen['name']}, but the printed name ({invoice.supplier_name or 'blank'}) and registration "
            f"number ({invoice.registration_no or 'blank'}) do not both confirm it.",
        )


def _amounts(invoice, block, review):
    for i, line in enumerate(invoice.lines):
        if None not in (line.quantity, line.unit_price, line.amount):
            # Under 1 yen apart is rounding of a fractional quantity or price
            if abs(line.quantity * line.unit_price - line.amount) >= 1:
                review(
                    "LINE_MATH",
                    f"lines.{i}.amount",
                    f"Line {i + 1}: {line.quantity:,} x {line.unit_price:,} is not {yen(line.amount)}.",
                )
        elif line.amount is not None and (line.quantity is not None or line.unit not in LUMP_SUM_UNITS):
            # Sums still agree when a quantity is dropped, so nothing else would notice
            review(
                "LINE_INCOMPLETE",
                f"lines.{i}.quantity",
                f"Line {i + 1}: quantity or unit price is missing. Check whether it is blank on the paper.",
            )
    if not invoice.lines or any(x.amount is None or x.tax_rate not in TAX_CODES for x in invoice.lines):
        return  # reported as missing; sums would only add noise

    subtotal = sum(x.amount for x in invoice.lines)
    if invoice.subtotal is not None and invoice.subtotal != subtotal:
        block("SUBTOTAL", "subtotal", f"Lines add up to {yen(subtotal)}, but the subtotal is {yen(invoice.subtotal)}. "
              "A line may be missing or misread.")

    by_rate = {}
    for line in invoice.lines:
        by_rate[line.tax_rate] = by_rate.get(line.tax_rate, 0) + line.amount
    printed = {t.rate: t for t in invoice.taxes}
    if len(printed) != len(invoice.taxes) or set(printed) != set(by_rate):
        block("TAX", "taxes", "The tax rows do not match the tax rates used on the lines.")
        return
    for rate, base in sorted(by_rate.items()):
        row, expected = printed[rate], api_tax(base, rate)
        if row.taxable is not None and row.taxable != base:
            review("TAX", "taxes", f"{rate}% lines add up to {yen(base)}, but the tax row says {yen(row.taxable)}.")
        if row.tax != expected:
            shown = "unreadable" if row.tax is None else yen(row.tax)
            block("TAX", "taxes", f"{rate}% tax on {yen(base)} is {yen(expected)} rounded down, the only value "
                  f"accounting accepts. The invoice says {shown}.")
    if any(t.tax is None for t in invoice.taxes):
        return
    total = subtotal + sum(t.tax for t in invoice.taxes)
    if invoice.total is not None and invoice.total != total:
        block("TOTAL", "total", f"Subtotal plus tax is {yen(total)}, but the invoice says {yen(invoice.total)} "
              f"(difference {yen(abs(invoice.total - total))}). Accounting only accepts {yen(total)}. Agree the amount "
              "with the supplier before changing it.")


def _duplicates(invoice, ctx, block, review):
    """The accounting system only refuses the exact same number. One misread character would get past it."""
    if not (invoice.partner_code and invoice.invoice_number):
        return

    def same_number(number):
        return squash(number).replace("-", "") == squash(invoice.invoice_number).replace("-", "")

    for doc_id, other in ctx.earlier:
        if other.partner_code != invoice.partner_code:
            continue
        if same_number(other.invoice_number):
            block("DUPLICATE", "invoice_number", f"Same supplier and invoice number as document #{doc_id}. "
                  "Registering it again would risk paying twice.")
            return
        if other.total == invoice.total and other.issue_date == invoice.issue_date:
            review("POSSIBLE_DUPLICATE", "invoice_number", f"Same supplier, issue date and total as document "
                   f"#{doc_id} ({other.invoice_number}), but a different invoice number.")
    for record in ctx.registered:
        if record["partner_code"] == invoice.partner_code and same_number(record["invoice_number"]):
            block("DUPLICATE", "invoice_number", f"Already in the accounting system as {record['accounting_id']}.")
            return


def _handwriting(invoice, ctx, review):
    if invoice.handwriting:
        review("HANDWRITING", "handwriting", f"Handwritten: {' / '.join(invoice.handwriting)}. Decide whether it "
               "changes the invoice, such as a new due date.")
    elif ctx.has_ink:
        review("HANDWRITING", "handwriting", "There is coloured pen or a stamp on the page that the AI did not read. "
               "Please look at the image.")


def _second_reader(invoice, ctx, review):
    """Numbers and dates must also appear in the text of the second reader.
    A value a person typed is theirs and is not checked against the page again."""
    if not ctx.page_text:
        return
    text = squash(ctx.page_text)
    # Whole numbers only: "250" must not be confirmed by "1,250"
    page_numbers = set(re.findall(r"\d+(?:\.\d+)?", re.sub(r",\s?", "", nfkc(ctx.page_text))))
    page_dates = set(filter(None, (parse_date(row) for row in ctx.page_text.splitlines())))
    before = ctx.original or invoice
    values = [
        ("invoice_number", "Invoice number", invoice.invoice_number, before.invoice_number),
        ("registration_no", "Registration number", invoice.registration_no, before.registration_no),
        ("subtotal", "Subtotal", invoice.subtotal, before.subtotal),
        ("total", "Total", invoice.total, before.total),
    ]
    if len(before.lines) == len(invoice.lines):
        for i, (line, old) in enumerate(zip(invoice.lines, before.lines)):
            for key in ("quantity", "unit_price", "amount"):
                label = f"Line {i + 1} {key.replace('_', ' ')}"
                values.append((f"lines.{i}.{key}", label, getattr(line, key), getattr(old, key)))
    for where, label, value, old in values:
        if value in (None, "") or value != old:
            continue
        found = squash(value) in text if isinstance(value, str) else str(abs(value)) in page_numbers
        if not found:
            review("NOT_CONFIRMED", where, f"{label} {value} was not found by the second reader. Compare it with the image.")
    for where, label in (("issue_date", "Issue date"), ("due_date", "Due date")):
        value = getattr(invoice, where)
        if value and value == getattr(before, where) and value not in page_dates:
            review("NOT_CONFIRMED", where, f"{label} {value} was not found by the second reader. Compare it with the image.")


def _bank_account(invoice, ctx, review):
    """A changed account on a known supplier is the classic invoice fraud. Accounting does not store it, so we do."""
    digits = _digits(invoice.bank_details)
    known = [(i, _digits(o.bank_details)) for i, o in ctx.earlier if o.partner_code == invoice.partner_code]
    known = [(i, d) for i, d in known if d]
    if digits and known and invoice.partner_code and digits != known[-1][1]:
        review("BANK_CHANGED", "bank_details", f"The bank account differs from this supplier's earlier document "
               f"#{known[-1][0]}. Confirm by phone, using a number you already have.")


def _digits(text):
    return "".join(c for c in squash(text) if c.isdigit())
