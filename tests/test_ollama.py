import json
import threading
import time

from app import config
from app.readers import own_server
from app.readers.ollama import ModelMemory, parse_answer


def test_model_is_released_between_batches_and_never_while_reading():
    memory, active, unloads, unsafe = ModelMemory(), [], [], []

    def unload():
        unloads.append(1)
        if active:
            unsafe.append(1)

    def read():
        for _ in range(4):
            with memory.use(unload):
                active.append(1)
                time.sleep(0.002)
                active.pop()

    workers = [threading.Thread(target=read) for _ in range(3)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=5)
    assert len(unloads) == 3 and not unsafe  # 12 reads in batches of 3


def test_rows_come_back_in_their_own_cells():
    reading = parse_answer(json.dumps({
        "supplier_name": "A", "invoice_number": "1", "issue_date": "-", "due_date": "-", "subtotal": "1", "total": "1",
        "columns": "品名 | 数量 | 金額",
        "lines": ["description:工具: 中古|quantity:-|unit:式|unit_price:-|tax_rate:10%|amount:△30,000"],
        "taxes": ["rate:10%|taxable:1|tax:0"],
        "handwriting": [],
    }))
    line = reading.lines[0]
    assert (line.description, line.quantity, line.unit, line.amount) == ("工具: 中古", "-", "式", "△30,000")
    assert reading.columns == ["品名", "数量", "金額"] and reading.taxes[0].taxable == "1"


def test_without_ollama_the_normal_address_is_used(monkeypatch):
    monkeypatch.setattr(own_server.shutil, "which", lambda _: None)
    with own_server.running():
        assert config.OLLAMA_URL == "http://localhost:11434" and not config.OLLAMA_TUNED
