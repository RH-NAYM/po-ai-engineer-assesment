import logging


def run(pipeline, name, data):
    doc, _ = pipeline.receive(name, data)
    pipeline.run(doc["id"], "reviewer") if doc["status"] == "waiting" else None
    while pipeline.process_next():
        pass
    return doc["id"]


def sample(name):
    from app import config

    return (config.INBOX_DIR / name).read_bytes()


def test_log_shows_the_steps_and_a_summary(pipeline, caplog):
    caplog.set_level(logging.INFO, logger="invoice-intake")
    run(pipeline, "invoice_01.pdf", sample("invoice_01.pdf"))
    for text in ("1 page opened", "read by", "REGISTERED automatically", "株式会社山田製作所 (P-1001)", "¥334,400", "So far: 1 registered"):
        assert text in caplog.text


def test_log_gives_the_reason_for_a_hold(pipeline, caplog):
    caplog.set_level(logging.INFO, logger="invoice-intake")
    doc_id = run(pipeline, "invoice_08.jpg", sample("invoice_08.jpg"))
    assert "ON HOLD" in caplog.text and "Handwritten" in caplog.text
    pipeline.reject(doc_id, "wrong\nfake line", "reviewer")
    assert "rejected by reviewer: wrong fake line" in caplog.text


def test_bank_account_stays_out_of_the_log(pipeline, caplog):
    caplog.set_level(logging.INFO, logger="invoice-intake")
    doc_id = run(pipeline, "invoice_08.jpg", sample("invoice_08.jpg"))
    before = pipeline.store.get(doc_id)["invoice"]
    pipeline.correct(doc_id, before.model_copy(update={"bank_details": "みずほ銀行 普通 7654321"}), "reviewer")
    assert "corrected by reviewer: bank_details" in caplog.text
    assert "7654321" not in caplog.text and before.bank_details not in caplog.text
