"""Invoices in other layouts than the 12 samples: do they survive, and is anything wrong registered?

samples/formats/ holds 16 files (17 invoices): other labels, English, reduced rate shown by ※, terms in words, 66 rows over
three pages, hours, tax-included prices, a phone photo, a sideways scan, a fax, Excel, two invoices in one file, US
dollars. The rules were improved on these. samples/formats_unseen/ holds 7 more, drawn afterwards and used only to
measure. Either set goes through the whole pipeline into a separate copy of the accounting API.

  .venv/bin/python -m eval.formats [ollama|gemini] [part of a file name] [--unseen]
"""

import json
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import accounting_api
from app import config
from app.accounting import AccountingClient
from app.pipeline import Pipeline
from app.readers import choose_reader, own_server

from .evaluate import compare


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    name = "formats_unseen" if "--unseen" in sys.argv else "formats"
    reader = choose_reader(args[0] if args else "ollama")
    wanted = args[1] if len(args) > 1 else ""
    truth = json.loads((Path(__file__).parent / f"{name}.json").read_text(encoding="utf-8"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), accounting_api.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    config.AUTO_RUN = True
    accounting = AccountingClient(url=f"http://127.0.0.1:{server.server_port}")
    fields = wrong = wrong_registered = right_outcome = invoices = 0
    with tempfile.TemporaryDirectory() as folder:
        pipeline = Pipeline(data_dir=Path(folder), accounting=accounting, reader=reader)
        for path in sorted((config.ROOT / "samples" / name).iterdir()):
            if wanted not in path.name:
                continue
            before = {d["id"] for d in pipeline.store.all()}
            pipeline.receive(path.name, path.read_bytes())
            while pipeline.process_next():
                pass
            docs = [d for d in pipeline.store.all() if d["id"] not in before]
            for i, want in enumerate(truth[path.stem]):
                invoices += 1
                doc = next((d for d in docs if d["invoice"].invoice_number == want["invoice_number"]),
                           docs[min(i, len(docs) - 1)])
                count, errors = compare(want, doc["invoice"])
                codes = [f.code for f in doc["findings"]]
                fields, wrong = fields + count, wrong + len(errors)
                right_outcome += doc["status"] == want["outcome"]
                if doc["status"] == "registered":
                    wrong_registered += len(errors)
                note = "" if doc["status"] == want["outcome"] else f"  (expected {want['outcome']})"
                print(f"{path.name}  {count - len(errors)}/{count}  {doc['seconds']:.0f} s  {doc['status']} {codes}{note}",
                      *errors[:12], sep="\n    ", flush=True)
    server.shutdown()
    print(f"\n{reader.name}: {fields - wrong}/{fields} fields, {right_outcome}/{invoices} invoices ended as they should, "
          f"{wrong_registered} wrong values registered")


if __name__ == "__main__":
    with own_server.running():
        main()
