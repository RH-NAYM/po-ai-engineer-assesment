"""Score a reader on the 12 samples against hand-checked answers (eval/truth.json).

  .venv/bin/python -m eval.evaluate ollama [model] [--record]
  .venv/bin/python -m eval.evaluate gemini [model]
  .venv/bin/python -m eval.evaluate recorded
"""

import hashlib
import json
import sys
from pathlib import Path

from app import config
from app.loader import load_pages
from app.normalize import squash, to_invoice
from app.readers import ReaderError, own_server
from app.readers.gemini import GeminiReader
from app.readers.ollama import OllamaReader
from app.readers.recorded import RecordedReader, path_for

HERE = Path(__file__).parent
HEADER = ["supplier_name", "registration_no", "invoice_number", "issue_date", "due_date", "subtotal", "total"]
LINE = ["description", "quantity", "unit", "unit_price", "tax_rate", "amount"]


def compare(truth, invoice):
    """Returns (number of fields, list of errors). Handwriting counts as one field: was it noticed at all?"""
    pairs = [(k, truth[k], getattr(invoice, k)) for k in HEADER]
    for i, want in enumerate(truth["lines"]):
        got = invoice.lines[i] if i < len(invoice.lines) else None
        pairs += [(f"line {i + 1} {k}", want[k], getattr(got, k, "row missing")) for k in LINE]
    pairs.append(("row count", len(truth["lines"]), len(invoice.lines)))
    for key in ("rate", "taxable", "tax"):
        pairs.append((f"tax {key}", sorted(t[key] for t in truth["taxes"]),
                      sorted((getattr(t, key) or 0) for t in invoice.taxes)))
    pairs.append(("handwriting", bool(truth["handwriting"]), bool(invoice.handwriting)))
    return len(pairs), [f"{k}: read {got!r}, printed {want!r}" for k, want, got in pairs if squash(got) != squash(want)]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    kind, model = args[0], (args[1] if len(args) > 1 else None)
    reader = RecordedReader() if kind == "recorded" else {"ollama": OllamaReader, "gemini": GeminiReader}[kind](model)
    truth = json.loads((HERE / "truth.json").read_text(encoding="utf-8"))
    fields = wrong = seconds = tokens_in = tokens_out = 0
    for path in sorted(config.INBOX_DIR.glob("invoice_*")):
        data = path.read_bytes()
        sha256 = hashlib.sha256(data).hexdigest()
        try:
            result = reader.read([p.image for p in load_pages(data)], sha256)
        except ReaderError as exc:
            print(f"{path.name}  FAILED  {exc}", flush=True)
            continue
        count, errors = compare(truth[path.stem[-2:]], to_invoice(result.reading))
        fields, wrong, seconds = fields + count, wrong + len(errors), seconds + result.seconds
        tokens_in, tokens_out = tokens_in + result.input_tokens, tokens_out + result.output_tokens
        print(f"{path.name}  {count - len(errors)}/{count}  {result.seconds:.1f} s  "
              f"notes={result.reading.handwriting}", *errors, sep="\n    ", flush=True)
        if "--record" in sys.argv:
            path_for(sha256).write_text(json.dumps({
                "file": path.name, "reader": result.reader, "seconds": round(result.seconds, 1),
                "input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
                "reading": result.reading.model_dump(),
            }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{reader.name}: {fields - wrong}/{fields} fields, {seconds:.0f} s, {tokens_in} in / {tokens_out} out tokens")


if __name__ == "__main__":
    with own_server.running():
        main()
