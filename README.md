# Invoice intake

Reads supplier invoices (PDF or scan, in Japanese), checks every reading with rules that do not depend on the AI,
registers the clean ones in the accounting system, and gives the rest to a person with the reason.

The reasoning behind it is in [SUBMISSION.md](SUBMISSION.md).

![Reviewing a handwritten change of due date](docs/1-handwritten-due-date.png)

## Start it

```bash
./run.sh
```

Then open <http://localhost:8000>. You need Python 3.10 or newer on Linux or macOS. The first start installs the Python
packages into `.venv`. The script starts the accounting API on port 8080 (or uses yours if it is already running),
then reads everything in `invoices/`.

| You have | What happens |
|---|---|
| [Ollama](https://ollama.com) with the model (`ollama pull qwen3-vl:4b-instruct`, 3.3 GB) | Invoices are read live on your machine |
| No Ollama | The 12 samples use saved, unedited answers from that same model. Checks, registration and review still run live. A new file cannot be read and goes to a person |
| A Gemini key | Set `READER=gemini` and `GEMINI_API_KEY` in `.env` (see `.env.example`) |

`./run.sh` starts clean every time, because the mock API forgets its invoices when it stops. `./run.sh --keep` keeps
the previous documents.

## What you should see

Seven invoices register by themselves and five wait for a person: 04 and 08 (handwriting), 07 (duplicate of 01),
09 (total is ¥1 off), 10 (supplier is not in the master).

## How it works

```
PDF / scan ─▶ page images ─▶ AI reader ────────▶ text as printed ─▶ dates and numbers ─▶ checks ─┬─▶ register, read back
                   │         (local or Gemini)                      (code, not AI)          ▲    │
                   └───────▶ second reader ─────────────────────────────────────────────────┘    └─▶ review screen
                             (PDF text layer, or OCR)                partner master, earlier invoices
```

| File | Job |
|---|---|
| `app/loader.py` | File to page images, second-reader text, coloured pen detection |
| `app/readers/` | The AI readers behind one interface, and the prompt |
| `app/normalize.py` | Printed text to dates and numbers: 令和8年, △30,000, ¥ |
| `app/partners.py` | Printed supplier to partner code |
| `app/checks.py` | Every rule that can stop an invoice |
| `app/accounting.py` | Accounting API client and its constraints |
| `app/pipeline.py` | The flow, and what a person may do |
| `app/store.py` | SQLite documents and history |
| `web/` | React review screen. `web/dist` is committed, so Node is not needed to run it |

## Test and measure

```bash
.venv/bin/python -m pytest -q                      # no AI needed
.venv/bin/python -m eval.evaluate ollama           # accuracy against hand-checked answers
.venv/bin/python -m eval.stress                    # badly re-scanned copies: what slips through?
```

To change the screen: `cd web && npm install && npm run build`.
