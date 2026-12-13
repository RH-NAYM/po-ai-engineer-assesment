import functools
import json
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

import accounting_api
import app.pipeline
from app import config
from app.accounting import AccountingClient
from app.models import Invoice, Reading
from app.pipeline import Pipeline
from app.readers.recorded import RecordedReader

config.AUTO_RUN = True  # most tests are about what happens after Run; test_run.py covers the button
ROOT = Path(__file__).resolve().parent.parent
app.pipeline.load_pages = functools.lru_cache(app.pipeline.load_pages)  # run OCR once per sample, not per test


@pytest.fixture
def accounting():
    """The real mock API, unmodified, on a free port."""
    accounting_api._records = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), accounting_api.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield AccountingClient(url=f"http://127.0.0.1:{server.server_port}")
    server.shutdown()


@pytest.fixture
def pipeline(tmp_path, accounting):
    return Pipeline(data_dir=tmp_path, accounting=accounting, reader=RecordedReader())


@pytest.fixture
def truth():
    return json.loads((ROOT / "eval" / "truth.json").read_text(encoding="utf-8"))


@pytest.fixture
def clean():
    """A correct two-rate invoice from a known supplier."""
    return Invoice(
        supplier_name="東京フーズ株式会社", registration_no="T3030003000303", partner_code="P-1003",
        addressee="株式会社サンプル商事 経理部", invoice_number="TF-1", issue_date="2026-01-15", due_date="2026-02-15",
        lines=[
            {"description": "コーヒー豆", "quantity": 24, "unit": "袋", "unit_price": 2800, "tax_rate": 8, "amount": 67200},
            {"description": "配送料", "unit": "式", "tax_rate": 10, "amount": 3500},
        ],
        subtotal=70700, taxes=[{"rate": 10, "taxable": 3500, "tax": 350}, {"rate": 8, "taxable": 67200, "tax": 5376}],
        total=76426, bank_details="架空銀行 普通 1234567",
    )


@pytest.fixture
def reading():
    return Reading(
        supplier_name="有限会社佐藤商店", registration_no="T2020002000202", addressee="株式会社サンプル商事",
        invoice_number="S-1", issue_date="令和8年2月5日", due_date="令和8年3月31日",
        lines=[{"description": "値引き", "quantity": "-", "unit": "式", "unit_price": "-", "tax_rate": "-", "amount": "△ 30,000"}],
        subtotal="△30,000", taxes=[{"rate": "10%", "taxable": "△30,000", "tax": "△3,000"}], total="△33,000",
    )
