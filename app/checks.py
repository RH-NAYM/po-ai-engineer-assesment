"""Every rule that decides whether an invoice may be registered without a person.

The readers never judge their own work: all checks here are plain code, and compare the reading with
something independent of it (arithmetic, a second reader, the partner master, earlier invoices).
An invoice with no findings is registered automatically. Anything else waits for a person.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from difflib import SequenceMatcher

from . import config, partners
from .accounting import TAX_CODES, api_tax
from .models import Finding, Invoice
from .normalize import FOREIGN, dates_in, nfkc, parse_date, parse_number, squash

MAX_PAYMENT_DAYS = 180
LUMP_SUM_UNITS = {"式", "一式"}  # rows that normally carry no quantity or unit price

REQUIRED = {
    "supplier_name": ("Supplier", "請求元"),
    "invoice_number": ("Invoice number", "請求書番号"),
    "issue_date": ("Issue date", "発行日"),
    "due_date": ("Due date", "お支払期日"),
    "subtotal": ("Subtotal", "小計"),
    "total": ("Total", "合計"),
}
CELLS = {"quantity": ("quantity", "数量"), "unit_price": ("unit price", "単価"), "amount": ("amount", "金額")}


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
    """Every message is written in English and Japanese, side by side, so they cannot drift apart."""
    findings = []

    def block(code, where, english, japanese):
        findings.append(Finding(code=code, level="block", field=where, message=english, message_ja=japanese))

    def review(code, where, english, japanese):
        findings.append(Finding(code=code, level="review", field=where, message=english, message_ja=japanese))

    _required(invoice, block)
    _dates(invoice, block, review)
    _partner(invoice, ctx, block, review)
    _amounts(invoice, ctx, block, review)
    _duplicates(invoice, ctx, block, review)
    _handwriting(invoice, ctx, review)
    _second_reader(invoice, ctx, review)
    _mixed_rows(invoice, ctx, review)
    _bank_account(invoice, ctx, review)
    _converted(invoice, ctx, block, review)
    if invoice.addressee and squash(config.OUR_COMPANY) not in squash(invoice.addressee):
        review(
            "ADDRESSEE",
            "addressee",
            f"Addressed to {invoice.addressee}, not to {config.OUR_COMPANY}.",
            f"宛先が「{invoice.addressee}」です。{config.OUR_COMPANY}宛ではありません。",
        )
    return findings


def _required(invoice, block):
    for name, (en, ja) in REQUIRED.items():
        if getattr(invoice, name) in (None, ""):
            block("MISSING", name, f"{en} could not be read. Please enter it.", f"{ja}を読み取れませんでした。入力してください。")
    if not invoice.lines:
        block("MISSING", "lines", "No invoice lines were read.", "明細を読み取れませんでした。")
    if not invoice.taxes:
        block("MISSING", "taxes", "No consumption tax row was read.", "消費税の行を読み取れませんでした。")
    for i, line in enumerate(invoice.lines):
        n = i + 1
        if line.amount is None:
            block("MISSING", f"lines.{i}.amount", f"Line {n}: amount could not be read.", f"明細{n}行目：金額を読み取れませんでした。")
        if not line.description:
            block("MISSING", f"lines.{i}.description", f"Line {n}: description is empty.", f"明細{n}行目：品名が空です。")
        if line.tax_rate not in TAX_CODES:
            known = line.tax_rate is not None
            block(
                "TAX_RATE",
                f"lines.{i}.tax_rate",
                f"Line {n}: tax rate is {f'{line.tax_rate}%' if known else 'unknown'}; accounting accepts 10% or 8%.",
                f"明細{n}行目：税率が{f'{line.tax_rate}%' if known else '不明'}です。会計システムは10%と8%のみ受け付けます。",
            )


def _dates(invoice, block, review):
    days = {}
    for name in ("issue_date", "due_date"):
        value = getattr(invoice, name)
        if value:
            days[name] = parse_date(value)
            if days[name] != value:
                block("DATE", name, f"{value} is not a valid date.", f"{value}は正しい日付ではありません。")
                return
    if len(days) < 2:
        return
    issued, due = (date.fromisoformat(days[n]) for n in ("issue_date", "due_date"))
    gap = (due - issued).days
    if gap < 0:
        block("DATE", "due_date", "The due date is before the issue date.", "お支払期日が発行日より前になっています。")
    elif due - issued > timedelta(days=MAX_PAYMENT_DAYS):
        review("DATE", "due_date", f"The due date is {gap} days after the issue date.", f"お支払期日が発行日の{gap}日後です。")
    if issued > date.today():
        review("DATE", "issue_date", "The issue date is in the future.", "発行日が未来の日付です。")


def _partner(invoice, ctx, block, review):
    """Reads partner_code as already matched; explains a miss or a contradiction."""
    chosen = next((p for p in ctx.partners if p["partner_code"] == invoice.partner_code), None)
    if chosen is None:
        block(
            "PARTNER_NOT_FOUND",
            "partner_code",
            f"{invoice.supplier_name or 'This supplier'} is not in the accounting supplier list. Ask accounting to "
            "add it, then check again. Do not book it under another supplier.",
            f"「{invoice.supplier_name or 'この請求元'}」は会計システムの取引先マスタにありません。経理担当者に登録を依頼し、"
            "その後「再チェック」を押してください。別の取引先では登録しないでください。",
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
            f"{chosen['name']}と判定しましたが、記載の名称（{invoice.supplier_name or '空欄'}）と登録番号"
            f"（{invoice.registration_no or '空欄'}）の両方では確認できません。",
        )


def _amounts(invoice, ctx, block, review):
    for i, line in enumerate(invoice.lines):
        n = i + 1
        if None not in (line.quantity, line.unit_price, line.amount):
            # Under 1 yen apart is rounding of a fractional quantity or price
            if abs(line.quantity * line.unit_price - line.amount) >= 1:
                product = f"{line.quantity:,} x {line.unit_price:,}"
                review(
                    "LINE_MATH",
                    f"lines.{i}.amount",
                    f"Line {n}: {product} is not {yen(line.amount)}.",
                    f"明細{n}行目：{product} が {yen(line.amount)} と一致しません。",
                )
        elif line.amount is not None and not _blank_on_paper(line, ctx):
            # Sums still agree when a quantity is dropped, so nothing else would notice
            review(
                "LINE_INCOMPLETE",
                f"lines.{i}.quantity",
                f"Line {n}: quantity or unit price is missing. Check whether it is blank on the paper.",
                f"明細{n}行目：数量または単価がありません。請求書でも空欄か確認してください。",
            )
    if not invoice.lines or any(x.amount is None or x.tax_rate not in TAX_CODES for x in invoice.lines):
        return  # reported as missing; sums would only add noise

    subtotal = sum(x.amount for x in invoice.lines)
    if invoice.subtotal is not None and invoice.subtotal != subtotal:
        block(
            "SUBTOTAL",
            "subtotal",
            f"Lines add up to {yen(subtotal)}, but the subtotal is {yen(invoice.subtotal)}. A line may be missing or misread.",
            f"明細の合計は{yen(subtotal)}ですが、小計は{yen(invoice.subtotal)}です。明細の抜けか読み違いの可能性があります。",
        )

    by_rate = {}
    for line in invoice.lines:
        by_rate[line.tax_rate] = by_rate.get(line.tax_rate, 0) + line.amount
    printed = {t.rate: t for t in invoice.taxes}
    if len(printed) != len(invoice.taxes) or set(printed) != set(by_rate):
        block(
            "TAX",
            "taxes",
            "The tax rows do not match the tax rates used on the lines.",
            "消費税の行と、明細の税率が対応していません。",
        )
        return
    for rate, base in sorted(by_rate.items()):
        row, expected = printed[rate], api_tax(base, rate)
        if row.taxable is not None and row.taxable != base:
            review(
                "TAX",
                "taxes",
                f"{rate}% lines add up to {yen(base)}, but the tax row says {yen(row.taxable)}.",
                f"{rate}%の明細の合計は{yen(base)}ですが、消費税の対象額は{yen(row.taxable)}です。",
            )
        if row.tax != expected:
            block(
                "TAX",
                "taxes",
                f"{rate}% tax on {yen(base)} is {yen(expected)} rounded down, the only value accounting accepts. "
                f"The invoice says {'nothing readable' if row.tax is None else yen(row.tax)}.",
                f"{yen(base)}に対する{rate}%の消費税は{yen(expected)}（切り捨て）で、会計システムはこの金額のみ受け付けます。"
                f"請求書の記載は{'読み取れません' if row.tax is None else yen(row.tax) + 'です'}。",
            )
    if any(t.tax is None for t in invoice.taxes):
        return
    total = subtotal + sum(t.tax for t in invoice.taxes)
    if invoice.total is not None and invoice.total != total:
        gap = yen(abs(invoice.total - total))
        block(
            "TOTAL",
            "total",
            f"Subtotal plus tax is {yen(total)}, but the invoice says {yen(invoice.total)} (difference {gap}). "
            f"Accounting only accepts {yen(total)}. Agree the amount with the supplier before changing it.",
            f"小計と消費税の合計は{yen(total)}ですが、請求書の合計は{yen(invoice.total)}です（差額{gap}）。"
            f"会計システムは{yen(total)}のみ受け付けます。取引先に金額を確認してから修正してください。",
        )


def _blank_on_paper(line, ctx):
    """No quantity or price: is that how it was printed? Yes for a lump sum, or when the text inside a digital PDF
    shows the row with no number but its amount. A scan gives no such proof."""
    if line.quantity is None and line.unit in LUMP_SUM_UNITS:
        return True
    if line.quantity is not None or line.unit_price is not None:
        return False
    name = squash(line.description)
    for row in (ctx.page_text or "").splitlines():
        cells = row.split("\t")
        others = [c for c in cells if squash(c) not in name and name not in squash(c) and not dates_in(c)]
        if name and any(name in squash(c) for c in cells):
            numbers = [parse_number(c) for c in others if re.search(r"\d", re.sub(r"\d+(?:\.\d+)?\s*[%％]", "", c))]
            if numbers == [line.amount]:
                return True
    return False


def _converted(invoice, ctx, block, review):
    """Values that are not on the paper in this form, and papers that are not in yen."""
    if invoice.due_terms and invoice.due_date:
        review(
            "DUE_FROM_TERMS",
            "due_date",
            f"The invoice gives no full due date, only “{invoice.due_terms}”. {invoice.due_date} was worked out from it.",
            f"お支払期日は「{invoice.due_terms}」とだけ記載されています。{invoice.due_date}はそこから計算した日付です。",
        )
    if invoice.tax_included:
        review(
            "TAX_INCLUDED",
            "lines",
            "The invoice shows prices with tax. The lines were converted to amounts before tax; total and tax are as printed.",
            "請求書の単価と金額は税込みです。明細は税抜金額に換算しました。合計と消費税は記載のとおりです。",
        )
    foreign = FOREIGN.search(nfkc(ctx.page_text))
    if foreign and not re.search(r"[¥\\円]|JPY", nfkc(ctx.page_text)):
        block(
            "CURRENCY",
            "total",
            f"The amounts are not in yen ({foreign[0]}). Accounting accepts yen only. Ask accounting which rate to book.",
            f"金額が円建てではありません（{foreign[0]}）。会計システムは円のみ受け付けます。換算方法を経理担当者に確認してください。",
        )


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
            block(
                "DUPLICATE",
                "invoice_number",
                f"Same supplier and invoice number as document #{doc_id}. Registering it again would risk paying twice.",
                f"書類 #{doc_id} と取引先・請求書番号が同じです。もう一度登録すると二重払いになるおそれがあります。",
            )
            return
        if other.total == invoice.total and other.issue_date == invoice.issue_date:
            review(
                "POSSIBLE_DUPLICATE",
                "invoice_number",
                f"Same supplier, issue date and total as document #{doc_id} ({other.invoice_number}), "
                "but a different invoice number.",
                f"書類 #{doc_id}（{other.invoice_number}）と取引先・発行日・合計が同じですが、請求書番号が異なります。",
            )
    for record in ctx.registered:
        if record["partner_code"] == invoice.partner_code and same_number(record["invoice_number"]):
            found = record["accounting_id"]
            block(
                "DUPLICATE",
                "invoice_number",
                f"Already in the accounting system as {found}.",
                f"会計システムに {found} として登録済みです。",
            )
            return


def _handwriting(invoice, ctx, review):
    if invoice.handwriting:
        notes = " / ".join(invoice.handwriting)
        review(
            "HANDWRITING",
            "handwriting",
            f"Handwritten: {notes}. Decide whether it changes the invoice, such as a new due date.",
            f"手書き：{notes}。お支払期日の変更など、請求内容に影響するか確認してください。",
        )
    elif ctx.has_ink:
        review(
            "HANDWRITING",
            "handwriting",
            "There is something in colour on the page that the AI did not read: pen, a stamp or coloured print. "
            "Please look at the image.",
            "AIが読み取れなかった色付きの部分（ペンの書き込み・印影・カラー印刷）があります。画像を確認してください。",
        )


def _second_reader(invoice, ctx, review):
    """Numbers and dates must also appear in the text of the second reader.
    A value a person typed is theirs and is not checked against the page again."""
    if not ctx.page_text:
        return
    text = squash(ctx.page_text)
    # Whole numbers only: "250" must not be confirmed by "1,250"
    page_numbers = set(re.findall(r"\d+(?:\.\d+)?", re.sub(r",\s?", "", nfkc(ctx.page_text))))
    page_dates = {d for row in ctx.page_text.splitlines() for cell in row.split("\t") for d in dates_in(cell)}
    before = ctx.original or invoice

    def unconfirmed(where, english, japanese, value):
        review(
            "NOT_CONFIRMED",
            where,
            f"{english} {value} was not found by the second reader. Compare it with the image.",
            f"{japanese}「{value}」を2つ目の読み取りで確認できませんでした。画像と見比べてください。",
        )

    values = [
        ("invoice_number", *REQUIRED["invoice_number"], invoice.invoice_number, before.invoice_number),
        ("registration_no", "Registration number", "登録番号", invoice.registration_no, before.registration_no),
        ("total", *REQUIRED["total"], invoice.total, before.total),
    ]
    # When the (confirmed) lines add up to it and it leads to the (confirmed) total, the subtotal needs no witness.
    # Some layouts do not print one at all.
    added = sum(x.amount or 0 for x in invoice.lines)
    if invoice.subtotal != added or invoice.total != added + sum(t.tax or 0 for t in invoice.taxes):
        values.append(("subtotal", *REQUIRED["subtotal"], invoice.subtotal, before.subtotal))
    if len(before.lines) == len(invoice.lines) and not invoice.tax_included:
        for i, (line, old) in enumerate(zip(invoice.lines, before.lines)):
            for key, (en, ja) in CELLS.items():
                values.append(
                    (f"lines.{i}.{key}", f"Line {i + 1} {en}", f"明細{i + 1}行目の{ja}", getattr(line, key), getattr(old, key))
                )
    if "\t" in ctx.page_text and len(before.lines) == len(invoice.lines):  # exact text, from inside a digital PDF
        for i, (line, old) in enumerate(zip(invoice.lines, before.lines)):
            values.append((f"lines.{i}.description", f"Line {i + 1} description", f"明細{i + 1}行目の品名", line.description, old.description))
    for where, en, ja, value, old in values:
        if value in (None, "") or value != old:
            continue
        found = squash(value) in text if isinstance(value, str) else str(abs(value)) in page_numbers
        if not found:
            unconfirmed(where, en, ja, value)
    for where in ("issue_date", "due_date"):
        value = getattr(invoice, where)
        worked_out = where == "due_date" and invoice.due_terms
        if value and value == getattr(before, where) and value not in page_dates and not worked_out:
            unconfirmed(where, *REQUIRED[where], value)


def _mixed_rows(invoice, ctx, review):
    """The AI can give one row the numbers of another. The sums still agree, so only the printed row shows it: the row
    with this amount names another line's product."""
    if invoice.tax_included:  # the amounts were worked out, so they are not on the page
        return
    before = ctx.original or invoice
    rows = [re.split(r"[\t\x1e]", row) for row in ctx.page_text.split("\n")]
    rows = [[squash(cell) for cell in row] for row in rows if len(row) > 1]
    names = [squash(line.description) for line in invoice.lines]

    def alike(name, row):
        return max(SequenceMatcher(None, name, cell).ratio() for cell in row)

    for i, line in enumerate(invoice.lines):
        if not names[i] or line.amount is None or line not in before.lines:
            continue
        amount = str(abs(line.amount))
        printed = [row for row in rows if any(re.sub(r"\D", "", cell) == amount for cell in row)]
        own = max((alike(names[i], row) for row in printed), default=1)
        if own > 0.7:
            continue
        others = [name for name in names if name and name != names[i]]
        if any(alike(name, row) > max(0.6, own + 0.3) for name in others for row in printed):
            review(
                "ROW_MIXED",
                f"lines.{i}.amount",
                f"Line {i + 1}: on the page, {line.amount:,} stands beside another item than {line.description}. "
                "Compare the rows with the image.",
                f"明細{i + 1}行目：画像では {line.amount:,} は「{line.description}」ではなく別の品名の行にあります。"
                "画像と見比べてください。",
            )


def _bank_account(invoice, ctx, review):
    """A changed account on a known supplier is the classic invoice fraud. Accounting does not store it, so we do."""
    digits = _digits(invoice.bank_details)
    known = [(i, _digits(o.bank_details)) for i, o in ctx.earlier if o.partner_code == invoice.partner_code]
    known = [(i, d) for i, d in known if d]
    if digits and known and invoice.partner_code and digits != known[-1][1]:
        review(
            "BANK_CHANGED",
            "bank_details",
            f"The bank account differs from this supplier's earlier document #{known[-1][0]}. "
            "Confirm by phone, using a number you already have.",
            f"振込先が、この取引先の以前の書類 #{known[-1][0]} と異なります。すでに控えている電話番号に連絡して確認してください。",
        )


def _digits(text):
    return "".join(c for c in squash(text) if c.isdigit())
