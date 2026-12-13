# Invoice intake

Reads supplier invoices in any layout (PDF, scan, photo or Excel, in Japanese or English), checks every reading with rules that do not depend on the AI,
registers the clean ones in the accounting system, and gives the rest to a person with the reason.

The reasoning behind it is in [SUBMISSION.md](SUBMISSION.md).

![Five invoices need a decision, seven are registered](docs/1-home.png)

## Start it

```bash
./run.sh
```

Then open <http://localhost:8000>. You need Python 3.10 or newer on Linux or macOS. The first start installs the Python
packages into `.venv`. The script starts the accounting API on port 8080 (or uses yours if it is already running),
then lists everything in `invoices/`. **Press the play button beside an invoice to process it.** The row counts the seconds
and then shows the result.

Open an invoice to see the file, before or after running it. Zoom with the buttons, Ctrl + mouse wheel or a double click, and
drag to move the page. **Run again** on the same page reads the invoice once more and shows the time, the date and the model used.
A registered invoice is only compared with the new reading, never registered twice.

**Three at a time.** A fourth is refused with a message and stays ready to run; the server enforces this, not only the screen.
Set `AUTO_RUN=true` in `.env` to have every new invoice start by itself instead, still three at a time.

| You have | What happens |
|---|---|
| [Ollama](https://ollama.com) with the model (`ollama pull qwen3-vl:4b-instruct`, 3.3 GB) | Invoices are read live on your machine |
| Ollama on another machine | Set `OLLAMA_URL` in `.env`. Works, but reads one page at a time unless that server is set up for more |
| No Ollama | The 12 samples use saved, unedited answers from that same model. Checks, registration and review still run live. A new file cannot be read and goes to a person |
| A Gemini key | Set `READER=gemini` and `GEMINI_API_KEY` in `.env` (see `.env.example`) |

**Speed.** While the app is open it runs its own copy of Ollama, with settings that read three pages together
(`app/readers/own_server.py`). Your normal Ollama is not changed. On a laptop with a 6 GB graphics card one invoice takes
about 12 seconds and three together 20 to 24. The model stays in graphics memory for 30 minutes after the last invoice;
closing the app frees it. `OLLAMA_OWN_SERVER=false` switches this off.

Results are kept in `data/`, so the next start reads only new files. The mock API forgets its invoices when it stops;
the registered ones are sent to it again. `./run.sh --fresh` deletes everything and starts over.

**Add your own invoices** by dropping files on the first page. `samples/new_invoice.pdf` is one the system has not seen:
it should register by itself. 
**Running or adding an invoice again** is always safe. A file that was added before keeps its one entry, and the screen says
when it was added. Running a *registered* invoice again only compares the new reading with the first; nothing is booked twice.
One that a person had to decide on, or rejected, goes back to a person, never straight to accounting.

**Any layout, no templates.** A new supplier needs no setup here; it only has to be in the accounting system. PDF, JPG, PNG,
TIFF, WebP, HEIC and Excel (.xlsx) work, also sideways scans, long invoices, and files holding several invoices.
`samples/formats/` and `samples/formats_unseen/` have 23 files to try. When something cannot be read or proven, a person
gets the page beside a form with the reason, so an invoice is never lost.

**Language:** the switch at the top right changes everything between 日本語 and English.

## What you should see

After running all 12, seven are registered and five wait for a person: 04 and 08 (handwriting), 07 (duplicate of 01),
09 (total is ¥1 off), 10 (supplier is not in the master).

## How it works

```
Any file   ─▶ page images ─▶ AI reader ────────▶ text as printed ─▶ dates and numbers ─▶ checks ─┬─▶ register, read back
                   │         (local or Gemini)                      (code, not AI)          ▲    │
                   └───────▶ second reader ─────────────────────────────────────────────────┘    └─▶ review screen
                             (PDF text layer, or OCR)                partner master, earlier invoices
```

| File | Job |
|---|---|
| `app/loader.py` | Any file to upright page images, second-reader text, coloured pen detection |
| `app/readers/` | The AI readers behind one interface, the prompt, the model server (`own_server.py`), and joining or splitting pages (`pages.py`) |
| `app/normalize.py` | Printed text to dates and numbers: 令和8年, △30,000, 翌月末払い. Fills gaps the sums prove |
| `app/partners.py` | Printed supplier to partner code |
| `app/checks.py` | Every rule that can stop an invoice |
| `app/accounting.py` | Accounting API client and its constraints |
| `app/pipeline.py` | The flow, and what a person may do |
| `app/store.py` | SQLite documents and history |
| `web/` | React screen in Japanese and English (`src/i18n.tsx`). `web/dist` is committed, so Node is not needed to run it |

## Test and measure

```bash
.venv/bin/python -m pytest -q                      # no AI needed
.venv/bin/python -m eval.evaluate ollama           # accuracy against hand-checked answers
.venv/bin/python -m eval.formats ollama            # 17 invoices in other layouts; --unseen for 7 more
.venv/bin/python -m eval.stress                    # badly re-scanned copies: what slips through?
```

To change the screen: `cd web && npm install && npm run build`.
