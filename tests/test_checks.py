import pytest

import accounting_api
from app.checks import Context, run_checks
from app.accounting import api_tax, build_payload


def codes(invoice, **context):
    context.setdefault("registered", [])
    return {(f.code, f.level) for f in run_checks(invoice, Context(partners=accounting_api.PARTNERS, **context))}


def test_clean_invoice_has_no_findings(clean):
    assert codes(clean) == set()


@pytest.mark.parametrize("change, expected", [
    ({"total": 76427}, ("TOTAL", "block")),
    ({"subtotal": 70000}, ("SUBTOTAL", "block")),
    ({"due_date": "2026-01-01"}, ("DATE", "block")),
    ({"due_date": "2027-02-15"}, ("DATE", "review")),
    ({"issue_date": None}, ("MISSING", "block")),
    ({"partner_code": None}, ("PARTNER_NOT_FOUND", "block")),
    ({"registration_no": "T4040004000404"}, ("PARTNER_UNSURE", "review")),
    ({"supplier_name": "東京フード"}, ("PARTNER_UNSURE", "review")),
    ({"addressee": "株式会社べつの会社"}, ("ADDRESSEE", "review")),
    ({"handwriting": ["至急"]}, ("HANDWRITING", "review")),
])
def test_each_problem_is_found(clean, change, expected):
    assert expected in codes(clean.model_copy(update=change))


def test_line_problems(clean):
    clean.lines[0].quantity = 25
    assert ("LINE_MATH", "review") in codes(clean)
    clean.lines[0].quantity = None
    assert ("LINE_INCOMPLETE", "review") in codes(clean)
    clean.lines[0].tax_rate = None
    assert ("TAX_RATE", "block") in codes(clean)


def test_wrong_rate_on_a_line_is_found(clean):
    clean.lines[0].tax_rate = 10
    assert ("TAX", "block") in codes(clean)


def test_ink_the_model_did_not_mention(clean):
    assert ("HANDWRITING", "review") in codes(clean, has_ink=True)


def test_duplicates(clean):
    same = clean.model_copy(update={"invoice_number": "TF1"})  # hyphen lost in a rescan: the API would accept it
    assert ("DUPLICATE", "block") in codes(clean, earlier=[(1, same)])
    misread = clean.model_copy(update={"invoice_number": "TF-7"})
    assert ("POSSIBLE_DUPLICATE", "review") in codes(clean, earlier=[(1, misread)])
    record = {"partner_code": "P-1003", "invoice_number": "TF-1", "accounting_id": "ACC-0001"}
    assert ("DUPLICATE", "block") in codes(clean, registered=[record])
    other_supplier = {**record, "partner_code": "P-1001"}
    assert codes(clean, registered=[other_supplier]) == set()


def test_changed_bank_account(clean):
    before = clean.model_copy(update={"invoice_number": "X", "total": 1, "bank_details": "架空銀行 普通 7654321"})
    assert ("BANK_CHANGED", "review") in codes(clean, earlier=[(1, before)])


PAGE = """TF-1
発行日: 2026年1月15日
T3030003000303
24
2,800
67,200
3,500
70,700
76,426
お支払期日: 2026年2月15日"""


def test_second_reader_confirms_or_flags(clean):
    assert codes(clean, page_text=PAGE) == set()
    assert ("NOT_CONFIRMED", "review") in codes(clean, page_text=PAGE.replace("2月15日", "2月16日"))
    assert ("NOT_CONFIRMED", "review") in codes(clean, page_text=PAGE.replace("\n3,500", "\n13,500"))


def test_value_typed_by_a_person_is_not_checked_against_the_page(clean):
    corrected = clean.model_copy(update={"due_date": "2026-03-15"})
    assert codes(corrected, page_text=PAGE, original=clean) == set()


@pytest.mark.parametrize("rate", [8, 10])
def test_our_tax_always_equals_the_api(rate):
    api_rate = accounting_api.TAX_RATES[{8: "T08", 10: "T10"}[rate]]
    assert all(api_tax(n, rate) == accounting_api.math.floor(n * api_rate) for n in range(-5000, 50000))


def test_fractional_quantity_survives_in_the_description(clean):
    clean.lines[0].quantity, clean.lines[0].unit = 1.5, "時間"
    line = build_payload(clean)["lines"][0]
    assert line["quantity"] is None and "1.5時間" in line["description"]


@pytest.mark.parametrize("cell", ["\t", "\x1e"])  # digital PDF, scan
def test_an_amount_printed_beside_another_item_is_found(clean, cell):
    first, second = clean.lines[:2]
    page = "\n".join(cell.join([line.description, f"{line.amount:,}"]) for line in (first, second))
    mixed = clean.model_copy(update={"lines": [
        first.model_copy(update={"amount": second.amount}), second.model_copy(update={"amount": first.amount}), *clean.lines[2:]
    ]})
    assert ("ROW_MIXED", "review") not in codes(clean, page_text=page)
    assert ("ROW_MIXED", "review") in codes(mixed, page_text=page)
