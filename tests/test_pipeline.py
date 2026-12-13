"""The 12 samples end to end against the unmodified accounting API, using the recorded AI readings."""

import httpx
import pytest

from app import config
from app.accounting import AccountingClient, AccountingError, Unreachable, build_payload
from app.pipeline import NotAllowed, Pipeline
from app.readers import ReaderError


def process(pipeline):
    pipeline.receive_folder(config.INBOX_DIR)
    while pipeline.process_next():
        pass
    return {d["filename"][8:10]: d for d in pipeline.store.all()}


def codes(doc):
    return {f.code for f in doc["findings"]}


def test_samples_end_to_end(pipeline, accounting, truth):
    docs = process(pipeline)
    registered = {k for k, d in docs.items() if d["status"] == "registered"}
    assert registered == {"01", "02", "03", "05", "06", "11", "12"}
    assert {k: codes(d) for k, d in docs.items() if k not in registered} == {
        "04": {"HANDWRITING"},
        "07": {"DUPLICATE"},
        "08": {"HANDWRITING"},
        "09": {"TOTAL"},
        "10": {"PARTNER_NOT_FOUND"},
    }
    # Nothing registered differs from the paper
    by_number = {r["invoice_number"]: r for r in accounting.invoices()}
    assert len(by_number) == 7
    for key in registered:
        record, paper = by_number[truth[key]["invoice_number"]], truth[key]
        assert record["total_amount"] == paper["total"]
        assert (record["issue_date"], record["due_date"]) == (paper["issue_date"], paper["due_date"])
        assert record["line_count"] == len(paper["lines"])
    assert pipeline.missing_in_accounting() == []


def test_handwritten_due_date_is_decided_by_a_person(pipeline, accounting):
    doc = process(pipeline)["08"]
    changed = doc["invoice"].model_copy(update={"due_date": "2026-03-15"})
    pipeline.correct(doc["id"], changed, "reviewer")
    doc = pipeline.store.get(doc["id"])
    with pytest.raises(NotAllowed):
        pipeline.approve(doc["id"], [], "reviewer")
    pipeline.approve(doc["id"], [f.message for f in doc["findings"]], "reviewer")
    record = next(r for r in accounting.invoices() if r["invoice_number"] == "TF-2026-0125")
    assert record["due_date"] == "2026-03-15"
    assert any("due_date: 2026-02-25 -> 2026-03-15" in e["detail"] for e in pipeline.store.events(doc["id"]))


def test_blocked_invoice_cannot_be_approved_until_corrected(pipeline):
    doc = process(pipeline)["09"]
    with pytest.raises(NotAllowed):
        pipeline.approve(doc["id"], [f.message for f in doc["findings"]], "reviewer")
    pipeline.correct(doc["id"], doc["invoice"].model_copy(update={"total": 147496}), "reviewer")
    pipeline.approve(doc["id"], [], "reviewer")
    assert pipeline.store.get(doc["id"])["status"] == "registered"


def test_registered_invoice_is_locked(pipeline):
    doc = process(pipeline)["01"]
    with pytest.raises(NotAllowed):
        pipeline.correct(doc["id"], doc["invoice"], "reviewer")


def test_same_file_twice_is_one_document(pipeline):
    data = (config.INBOX_DIR / "invoice_01.pdf").read_bytes()
    first, _ = pipeline.receive("a.pdf", data)
    second, is_new = pipeline.receive("b.pdf", data)
    assert first["id"] == second["id"] and not is_new


@pytest.mark.parametrize("data", [b"", b"hello", b"%PDF-1.4 broken"])
def test_bad_file_goes_to_a_person(pipeline, data):
    doc, _ = pipeline.receive("bad.pdf", data)
    pipeline.process_next()
    doc = pipeline.store.get(doc["id"])
    assert doc["status"] == "review" and codes(doc) == {"READ_FAILED"}


def test_ai_failure_goes_to_a_person(pipeline):
    class Broken:
        name = "broken"

        def read(self, images, sha256=None):
            raise ReaderError("no answer")

    pipeline.reader = Broken()
    doc, _ = pipeline.receive("x.pdf", (config.INBOX_DIR / "invoice_01.pdf").read_bytes())
    pipeline.process_next()
    assert codes(pipeline.store.get(doc["id"])) == {"READ_FAILED"}


def test_accounting_down_keeps_the_invoice(pipeline, accounting):
    pipeline.accounting = AccountingClient(url="http://127.0.0.1:1")
    doc, _ = pipeline.receive("x.pdf", (config.INBOX_DIR / "invoice_01.pdf").read_bytes())
    pipeline.process_next()
    assert codes(pipeline.store.get(doc["id"])) == {"UNREACHABLE"}
    pipeline.accounting = accounting
    pipeline.recheck(doc["id"], "reviewer")
    pipeline.approve(doc["id"], [], "reviewer")
    assert len(accounting.invoices()) == 1


def test_lost_answer_does_not_register_twice(accounting, clean):
    """The API stores the invoice, but the connection drops before the answer arrives."""
    real = httpx.HTTPTransport()

    def flaky(request):
        response = real.handle_request(request)
        response.read()
        if request.method == "POST":
            raise httpx.ReadTimeout("answer lost")
        return response

    client = AccountingClient(url=str(accounting._http.base_url), transport=httpx.MockTransport(flaky))
    assert client.register(build_payload(clean))["accounting_id"] == "ACC-0001"
    assert len(accounting.invoices()) == 1


def test_lost_request_is_reported(clean):
    with pytest.raises(Unreachable):
        AccountingClient(url="http://127.0.0.1:1").register(build_payload(clean))


def test_api_refusal_is_shown_not_swallowed(accounting, clean):
    accounting.register(build_payload(clean))
    with pytest.raises(AccountingError, match="already registered"):
        accounting.register(build_payload(clean))


def test_accounting_restart_is_noticed(pipeline, accounting):
    process(pipeline)
    accounting._call("DELETE", "/invoices")
    assert len(pipeline.missing_in_accounting()) == 7


def test_original_wins_even_when_its_scan_is_read_first(pipeline):
    """Workers finish in any order; decisions still follow the order of arrival."""
    original, _ = pipeline.receive("01.pdf", (config.INBOX_DIR / "invoice_01.pdf").read_bytes())
    scan, _ = pipeline.receive("07.jpg", (config.INBOX_DIR / "invoice_07.jpg").read_bytes())
    first, second = pipeline.store.claim_next(), pipeline.store.claim_next()
    assert (first["id"], second["id"], pipeline.store.claim_next()) == (original["id"], scan["id"], None)
    pipeline._read(second)
    pipeline._decide()
    assert pipeline.store.get(scan["id"])["status"] == "read"
    pipeline._read(first)
    pipeline._decide()
    assert pipeline.store.get(original["id"])["status"] == "registered"
    assert codes(pipeline.store.get(scan["id"])) == {"DUPLICATE"}


def test_restart_keeps_documents_and_refills_an_emptied_accounting_system(pipeline, accounting):
    process(pipeline)
    accounting._call("DELETE", "/invoices")
    restarted = Pipeline(data_dir=pipeline.data_dir, accounting=accounting, reader=pipeline.reader)
    restarted.send_again("system")
    restarted.receive_folder(config.INBOX_DIR)
    assert not restarted.process_next()  # nothing is read a second time
    assert len(accounting.invoices()) == 7 and restarted.missing_in_accounting() == []


def test_every_finding_is_in_both_languages(pipeline):
    for doc in process(pipeline).values():
        for finding in doc["findings"]:
            assert finding.message_ja and finding.message_ja != finding.message


def test_start_waits_for_accounting_and_opens_without_it(monkeypatch):
    from app import main

    waits, answers = [], [Unreachable(), Unreachable(), None]

    class Late:
        def send_again(self, actor):
            answer = answers.pop(0)
            if answer:
                raise answer

    monkeypatch.setattr(main.time, "sleep", waits.append)
    main.send_again_at_start(Late())
    assert answers == [] and len(waits) == 2
    answers[:] = [Unreachable()] * 5
    main.send_again_at_start(Late(), wait_s=5)  # must not raise
