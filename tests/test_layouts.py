"""Rules that let invoices in unknown layouts through, without guessing."""

import io
import json

import pytest
from PIL import Image

from app import config
from app.checks import Context, run_checks
from app.loader import UnreadableFile, load_pages
from app.models import Reading
from app.normalize import due_from_terms, exact_names, parse_date, parse_number, to_invoice
from app.pipeline import Pipeline
from app.readers import ReadResult
from app.readers.pages import group_pages

FORMATS = config.ROOT / "samples" / "formats"


def page(number="A-1", total="1,100", lines=(("部品", "2", "個", "500", "-", "1,000"),), taxes=(("10%", "1,000", "100"),), **more):
    keys = ("description", "quantity", "unit", "unit_price", "tax_rate", "amount")
    values = dict(
        supplier_name="有限会社佐藤商店", registration_no="T2020002000202", addressee="株式会社サンプル商事",
        invoice_number=number, issue_date="2026/4/1", due_date="2026/5/31", subtotal="-", total=total, bank_details="-",
        lines=[dict(zip(keys, row)) for row in lines], taxes=[dict(zip(("rate", "taxable", "tax"), t)) for t in taxes],
    )
    return Reading(**values | more)


@pytest.mark.parametrize("text, expected", [
    ("March 5, 2026", "2026-03-05"), ("Date of issue 5 Mar 2026", "2026-03-05"), ("20260405", "2026-04-05"),
    ("2026年6月末日", "2026-06-30"), ("25/03/2026", "2026-03-25"), ("03/04/2026", None),  # March or April? A person decides
])
def test_more_dates(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize("terms, expected", [
    ("月末締め翌月末日払い", "2026-05-31"), ("翌々月10日", "2026-06-10"), ("20日締め翌月末払い", "2026-06-30"),
    ("Net 30", "2026-05-30"), ("6月30日までに", "2026-06-30"), ("別途相談", None),
])
def test_payment_terms(terms, expected):
    assert due_from_terms(terms, "2026-04-30") == expected


@pytest.mark.parametrize("text, expected", [
    ("12 個", 12), ("▲2", -2), ("¥12,000-", 12000), ("10%対象 5,000円", 5000), ("12.5 h", 12.5), ("@18", 18),
    ("$1,200", None), ("1 234", None), ("M8", None),
])
def test_more_numbers(text, expected):
    assert parse_number(text) == expected


def test_quantity_with_its_unit_and_a_missing_subtotal():
    invoice = to_invoice(page(lines=[("部品", "2 個", "-", "500", "-", "1,000")]))
    assert (invoice.lines[0].quantity, invoice.lines[0].unit, invoice.subtotal) == (2, "個", 1000)


def test_reduced_rate_shown_only_by_a_mark():
    taxes = [("10%", "1,000", "100"), ("8%", "500", "40")]
    lines = [("皿", "-", "-", "-", "-", "1,000"), ("お茶 ※", "-", "-", "-", "-", "500")]
    invoice = to_invoice(page(total="1,640", lines=lines, taxes=taxes))
    assert [x.tax_rate for x in invoice.lines] == [10, 8] and invoice.lines[1].description == "お茶"
    # When the sums disagree with the marks the rates stay open for a person
    wrong = to_invoice(page(total="1,640", lines=lines[::-1][:1] * 2, taxes=taxes))
    assert {x.tax_rate for x in wrong.lines} == {None}


def test_prices_with_tax_are_converted_and_shown_to_a_person():
    invoice = to_invoice(page(total="1,100", lines=[("紙", "2", "冊", "550", "-", "1,100")], taxes=[("10%", "-", "(100)")]))
    assert (invoice.lines[0].amount, invoice.lines[0].unit_price, invoice.subtotal, invoice.total) == (1000, 500, 1000, 1100)
    assert "TAX_INCLUDED" in {f.code for f in run_checks(invoice, Context(partners=[], registered=[]))}


def test_sum_rows_copied_into_the_table_are_dropped_only_when_the_rest_adds_up():
    rows = [("部品", "2", "個", "500", "-", "1,000"), ("消費税（10%）", "-", "-", "-", "-", "100"), ("合計", "-", "-", "-", "-", "1,100")]
    assert len(to_invoice(page(lines=rows)).lines) == 1
    assert len(to_invoice(page(total="9,999", lines=rows)).lines) == 3


def test_pages_of_one_invoice_are_joined():
    first = page(total="-", taxes=[])
    misread = page(number="A-7", total="2,200", taxes=[("10%", "2,000", "200")])
    [(joined, pages)] = group_pages([first, misread])
    assert (len(joined.lines), joined.total, joined.invoice_number, pages) == (2, "2,200", "A-1", [0, 1])


def test_copy_of_the_same_page_is_not_added_twice():
    [(joined, _)] = group_pages([page(), page()])
    assert len(joined.lines) == 1


def test_two_invoices_in_one_file_become_two_documents(tmp_path, accounting):
    class TwoInvoices:
        name = "test"

        def read(self, images, sha256=None):
            parts = group_pages([page(number=f"YM-2026-052{n}") for n in range(len(images))])
            return ReadResult(parts[0][0], self.name, 1, parts=parts)

    pipeline = Pipeline(data_dir=tmp_path, accounting=accounting, reader=TwoInvoices())
    pipeline.receive("two.pdf", (FORMATS / "12_two_invoices.pdf").read_bytes())
    while pipeline.process_next():
        pass
    docs = pipeline.store.all()
    assert [(d["filename"], d["pages"], d["invoice"].invoice_number) for d in docs] == [
        ("two.pdf", 1, "YM-2026-0520"), ("two.pdf (2/2)", 1, "YM-2026-0521")]
    assert "2 / 2" in pipeline.store.events(docs[1]["id"])[0]["detail"]


def test_foreign_currency_is_never_booked_as_yen():
    text = "\n".join(p.text for p in load_pages((FORMATS / "13_us_dollars.pdf").read_bytes()))
    findings = run_checks(to_invoice(page()), Context(partners=[], registered=[], page_text=text))
    assert ("CURRENCY", "block") in {(f.code, f.level) for f in findings}


def test_blank_quantity_is_accepted_only_when_the_digital_text_proves_it():
    invoice = to_invoice(page(lines=[("値引", "-", "-", "-", "-", "1,000")]))

    def codes(text):
        return {f.code for f in run_checks(invoice, Context(partners=[], registered=[], page_text=text))}

    assert "LINE_INCOMPLETE" not in codes("値引\t1,000")
    assert "LINE_INCOMPLETE" in codes("値引\t2\t1,000")  # there is a quantity, and the model left it out
    assert "LINE_INCOMPLETE" in codes("値引\n1,000")  # a scan: no proof


def test_every_supported_file_type_becomes_pages():
    assert len(load_pages((FORMATS / "14_fax_tiff.tiff").read_bytes())) == 2
    excel = load_pages((FORMATS / "15_excel.xlsx").read_bytes())[0]
    assert "モーター 0.75kW\t3\t台\t28,400\t85,200" in excel.text
    for kind in ("WEBP", "HEIF"):
        data = io.BytesIO()
        Image.new("RGB", (300, 200), "white").save(data, kind)
        assert load_pages(data.getvalue())[0].image.size == (300, 200)
    with pytest.raises(UnreadableFile):
        load_pages(b"PK\x03\x04 a broken or different archive")


@pytest.mark.parametrize("angle", [90, 180, 270])
def test_scan_in_any_direction_is_turned_upright(angle):
    upright = load_pages((FORMATS / "11_sideways_scan.png").read_bytes())[0]
    data = io.BytesIO()
    upright.image.rotate(angle, expand=True).save(data, "PNG")
    turned = load_pages(data.getvalue())[0]
    assert turned.image.size == upright.image.size
    assert turned.text.splitlines()[0] == upright.text.splitlines()[0]


def test_answers_for_the_new_layouts_add_up():
    for invoices in json.loads((config.ROOT / "eval" / "formats.json").read_text(encoding="utf-8")).values():
        for invoice in invoices:
            assert invoice["subtotal"] == sum(x["amount"] for x in invoice["lines"])
            assert invoice["total"] == invoice["subtotal"] + sum(t["tax"] for t in invoice["taxes"])


def test_our_own_company_is_never_the_supplier(tmp_path, accounting):
    class TakesTheCustomer:
        name = "test"

        def read(self, images, sha256=None):
            return ReadResult(page(supplier_name="株式会社サンプル商事 御中"), self.name, 1)

    pipeline = Pipeline(data_dir=tmp_path, accounting=accounting, reader=TakesTheCustomer())
    pipeline.receive("a.pdf", (FORMATS / "05_tax_included.pdf").read_bytes())
    pipeline.process_next()
    invoice = pipeline.store.get(1)["invoice"]
    assert (invoice.supplier_name, invoice.partner_code) == ("有限会社佐藤商店", "P-1002")


def test_a_file_nobody_can_read_can_still_be_typed_in_and_registered(pipeline, clean):
    pipeline.receive("broken.pdf", b"this is not a pdf")
    pipeline.process_next()
    assert [f.code for f in pipeline.store.get(1)["findings"]] == ["READ_FAILED"]
    pipeline.correct(1, clean, "reviewer")
    doc = pipeline.store.get(1)
    pipeline.approve(1, [f.message for f in doc["findings"]], "reviewer")
    assert pipeline.store.get(1)["status"] == "registered"


def test_a_misread_name_is_taken_from_the_exact_text_but_never_another_product():
    invoice = to_invoice(page(lines=[("ワッシュ L923", "2", "個", "500", "-", "1,000")]))
    exact_names(invoice, "1\tワッシャ L924\t2\t個\t500\t1,000")
    assert invoice.lines[0].description == "ワッシュ L923"  # another number, so another product: a person decides
    exact_names(invoice, "1\tワッシャ L923\t2\t個\t500\t1,000")
    assert invoice.lines[0].description == "ワッシャ L923"


def test_running_one_of_two_invoices_again_leaves_the_other_alone(tmp_path, accounting):
    class TwoInvoices:
        name = "test"

        def read(self, images, sha256=None):
            parts = group_pages([page(number=f"YM-2026-052{n}") for n in range(len(images))])
            return ReadResult(parts[0][0], self.name, 1, parts=parts)

    pipeline = Pipeline(data_dir=tmp_path, accounting=accounting, reader=TwoInvoices())
    pipeline.receive("two.pdf", (FORMATS / "12_two_invoices.pdf").read_bytes())
    pipeline.process_next()
    other = pipeline.store.get(1)
    pipeline.run(2, "reviewer")
    pipeline.process_next()
    assert pipeline.store.get(2)["invoice"].invoice_number == "YM-2026-0521"
    assert pipeline.store.get(1)["updated"] == other["updated"] and len(pipeline.store.all()) == 2
