"""The Run button: one invoice at a time on request, three at most, and no second booking."""

import threading

import pytest

from app import config
from app.pipeline import NotAllowed, Pipeline
from app.readers.recorded import RecordedReader


@pytest.fixture(autouse=True)
def on_request(monkeypatch):
    monkeypatch.setattr(config, "AUTO_RUN", False)


def add(pipeline, *numbers):
    for n in numbers:
        path = next(config.INBOX_DIR.glob(f"invoice_{n}.*"))
        pipeline.receive(path.name, path.read_bytes())


def run(pipeline, doc_id):
    pipeline.run(doc_id, "reviewer")
    while pipeline.process_next():
        pass
    return pipeline.store.get(doc_id)


def test_nothing_runs_until_asked_and_the_time_is_kept(pipeline):
    add(pipeline, "01", "03")
    assert not pipeline.process_next()
    doc = run(pipeline, 2)
    assert doc["status"] == "registered" and doc["took"] is not None
    assert pipeline.store.get(1)["status"] == "waiting"


def test_a_fourth_invoice_is_refused_and_stays_ready(pipeline):
    add(pipeline, "01", "03", "05", "06")
    results = []

    def press(doc_id):
        try:
            pipeline.run(doc_id, "reviewer")
            results.append("started")
        except NotAllowed as exc:
            results.append(exc.english)

    presses = [threading.Thread(target=press, args=(i,)) for i in (1, 2, 3, 4)]
    for p in presses:
        p.start()
    for p in presses:
        p.join()
    assert results.count("started") == 3 and sum("not started" in r for r in results) == 1
    assert [d["status"] for d in pipeline.store.all()].count("waiting") == 1
    while pipeline.process_next():
        pass
    left = next(d["id"] for d in pipeline.store.all() if d["status"] == "waiting")
    assert run(pipeline, left)["status"] == "registered"


def test_running_twice_at_once_is_refused(pipeline):
    add(pipeline, "01")
    pipeline.run(1, "reviewer")
    with pytest.raises(NotAllowed):
        pipeline.run(1, "reviewer")


def test_registered_invoice_is_compared_and_never_booked_again(pipeline, accounting):
    add(pipeline, "01")
    first = run(pipeline, 1)
    again = run(pipeline, 1)
    assert (again["status"], again["accounting_id"], again["invoice"]) == ("registered", first["accounting_id"], first["invoice"])
    assert again["rerun"] == {"same": True, "failed": False} and len(accounting.invoices()) == 1
    pipeline.store.update(1, original=first["original"].model_copy(update={"total": 1}))
    assert run(pipeline, 1)["rerun"]["same"] is False
    assert pipeline.store.get(1)["invoice"] == first["invoice"]


def test_failed_rerun_leaves_the_registration_alone(pipeline):
    add(pipeline, "01")
    run(pipeline, 1)
    (pipeline.files / pipeline.store.get(1)["sha256"]).write_bytes(b"damaged")
    doc = run(pipeline, 1)
    assert doc["status"] == "registered" and doc["rerun"]["failed"]


def test_rejected_invoice_goes_back_to_a_person_not_to_accounting(pipeline, accounting):
    add(pipeline, "04")
    run(pipeline, 1)
    pipeline.reject(1, "test", "reviewer")
    pipeline.store.update(1, has_ink=0)
    doc = run(pipeline, 1)
    assert doc["status"] == "review" and accounting.invoices() == []


def test_clean_invoice_rejected_by_a_person_is_not_registered_by_running_it_again(tmp_path, accounting, monkeypatch):
    monkeypatch.setattr(config, "AUTO_REGISTER", False)
    pipeline = Pipeline(data_dir=tmp_path, accounting=accounting, reader=RecordedReader())
    add(pipeline, "01")
    run(pipeline, 1)
    pipeline.reject(1, "not ordered", "reviewer")
    monkeypatch.setattr(config, "AUTO_REGISTER", True)
    assert run(pipeline, 1)["status"] == "review" and accounting.invoices() == []


def test_same_file_added_again_is_the_same_entry_and_can_be_run(pipeline):
    add(pipeline, "01")
    run(pipeline, 1)
    doc, is_new = pipeline.receive("copy.pdf", (config.INBOX_DIR / "invoice_01.pdf").read_bytes(), "reviewer")
    assert (doc["id"], is_new, doc["status"]) == (1, False, "registered")
    assert run(pipeline, 1)["rerun"]["same"]


def test_a_run_cut_off_by_a_restart_continues(pipeline, tmp_path, accounting):
    add(pipeline, "01", "03")
    run(pipeline, 1)
    pipeline.run(1, "reviewer")
    pipeline.run(2, "reviewer")
    pipeline.store.claim_next()
    restarted = Pipeline(data_dir=tmp_path, accounting=accounting, reader=RecordedReader())
    while restarted.process_next():
        pass
    assert [d["status"] for d in restarted.store.all()] == ["registered", "registered"]
    assert len(accounting.invoices()) == 2


def test_a_quick_invoice_does_not_wait_for_a_slow_one_and_the_second_copy_is_held(pipeline, accounting):
    add(pipeline, "01", "07")  # a PDF and a scan of the same invoice
    pipeline.run(1, "reviewer")
    pipeline.run(2, "reviewer")
    slow = pipeline.store.claim_next()  # still reading
    assert pipeline.process_next()
    assert pipeline.store.get(2)["status"] == "registered"
    pipeline._read(slow)
    pipeline._decide()
    assert [f.code for f in pipeline.store.get(1)["findings"]] == ["DUPLICATE"] and len(accounting.invoices()) == 1


def test_file_can_be_seen_before_it_is_run(pipeline):
    add(pipeline, "02", "04")
    pipeline.receive("broken.pdf", b"not a pdf")
    for doc_id in (1, 2, 3):
        pipeline.preview(doc_id)
    docs = pipeline.store.all()
    assert [(d["status"], d["pages"], d["invoice"]) for d in docs] == [("waiting", 2, None), ("waiting", 1, None), ("waiting", 0, None)]
    assert all((pipeline.images / f"1-{n}.jpg").exists() for n in (1, 2))
    assert run(pipeline, 1)["status"] == "registered"  # a preview does not count as a reading


@pytest.mark.parametrize("field, value, same", [("addressee", "株式会社サンプル商事", True), ("total", 1, False)])
def test_only_a_real_difference_warns_when_run_again(pipeline, field, value, same):
    add(pipeline, "03")
    doc = run(pipeline, 1)
    assert doc["status"] == "registered"
    pipeline.store.update(1, original=doc["original"].model_copy(update={field: value}))
    doc = run(pipeline, 1)
    assert doc["status"] == "registered" and doc["rerun"]["same"] is same
    assert field in pipeline.store.events(1)[-1]["detail"]
