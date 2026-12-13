"""How often would a wrong value be registered with nobody looking?

Re-scans every sample badly (smaller, tilted, blurred, noisy, heavy JPEG), reads it with the live model, and runs
the checks. Each copy is judged alone, so duplicates play no part. What matters is the last column: errors in an
invoice that had NO findings.

  .venv/bin/python -m eval.stress [ollama|gemini]
"""

import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

import accounting_api
from app import config, partners
from app.checks import Context, run_checks
from app.loader import has_coloured_ink, load_pages, ocr
from app.normalize import to_invoice
from app.readers import ReaderError, choose_reader, own_server

from .evaluate import compare

LEVELS = {
    "poor": dict(scale=0.62, angle=2.5, blur=0.6, noise=8, quality=45),
    "bad": dict(scale=0.48, angle=-4, blur=0.8, noise=14, quality=30),
}


def degrade(image, scale, angle, blur, noise, quality):
    image = image.resize((int(image.width * scale), int(image.height * scale)), Image.LANCZOS)
    image = image.rotate(angle, expand=True, fillcolor=(235, 235, 235), resample=Image.BICUBIC)
    image = image.filter(ImageFilter.GaussianBlur(blur))
    grain = np.random.default_rng(1).normal(0, noise, (image.height, image.width, 1))  # grey noise, not coloured
    pixels = np.clip(np.asarray(image) + grain, 0, 255).astype("uint8")
    buffer = io.BytesIO()
    Image.fromarray(pixels).save(buffer, "JPEG", quality=quality)
    return Image.open(buffer).convert("RGB")


def main():
    reader = choose_reader(sys.argv[1] if len(sys.argv) > 1 else "ollama")
    truth = json.loads((Path(__file__).parent / "truth.json").read_text(encoding="utf-8"))
    for level, settings in LEVELS.items():
        total = wrong = held = silent = 0
        for path in sorted(config.INBOX_DIR.glob("invoice_*")):
            images = [degrade(p.image, **settings) for p in load_pages(path.read_bytes())]
            paper = truth[path.stem[-2:]]
            try:
                invoice = to_invoice(reader.read(images).reading)
            except ReaderError as exc:
                held += 1
                print(f"{level} {path.name}  HELD  {exc}", flush=True)
                continue
            master = accounting_api.PARTNERS
            found = partners.by_registration_no(invoice.registration_no, master) or partners.by_name(
                invoice.supplier_name, master)
            invoice.partner_code = found["partner_code"] if found else None
            findings = run_checks(invoice, Context(
                partners=master, registered=[], page_text="\n".join(ocr(i) for i in images),
                has_ink=any(has_coloured_ink(i) for i in images)))
            count, errors = compare(paper, invoice)
            total, wrong, held = total + count, wrong + len(errors), held + bool(findings)
            if not findings:
                silent += len(errors)
            print(f"{level} {path.name}  {count - len(errors)}/{count}  {'HELD' if findings else 'AUTO'}  "
                  f"{sorted({f.code for f in findings})}", flush=True)
            for error in errors[:6]:
                print(f"      {'' if findings else 'SILENT '}{error}", flush=True)
        print(f"== {level}: {total - wrong}/{total} fields right, {held}/12 held, {silent} wrong fields registered "
              "without a person\n", flush=True)


if __name__ == "__main__":
    with own_server.running():
        main()
