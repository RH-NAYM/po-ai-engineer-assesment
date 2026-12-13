# Invoice intake

Reads supplier invoices in any layout (PDF, scan, photo or Excel, in Japanese or English), checks every reading with rules that do not depend on the AI,
registers the clean ones in the accounting system, and gives the rest to a person with the reason.

The reasoning behind it is in [SUBMISSION.md](SUBMISSION.md).

![Five invoices need a decision, seven are registered](docs/1-home.png)

## Start it

**With Docker: any computer (Windows, Mac, Linux), nothing else to install**

| | Mac, Linux | Windows |
|---|---|---|
| Everything, with the AI | `./docker-start.sh` | `docker-start.bat` |
| Quick look, no AI download | `./docker-start.sh quick` | `docker-start.bat quick` |

Then open <http://localhost:8000> and **press the play button beside an invoice to process it.** The row counts the seconds
and then shows the result. Stop with `docker compose down`.

The script finds the fastest way this computer offers to run the AI:

| It finds | It uses | One page takes |
|---|---|---|
| An NVIDIA card that Docker can use | The card, inside Docker | about 12 seconds on a 6 GB laptop card |
| Ollama with the model on a Mac or Windows | That Ollama, so Apple and AMD chips work too | depends on the chip |
| Neither | The processor, inside Docker | minutes |

The first full start downloads about 7 GB (the AI server and the model); later starts take seconds. *Quick* needs only the app
itself: the 12 samples use saved, unedited answers of the same model, while checks, registration and review run live.
Give Docker at least 8 GB of memory for the AI (Docker Desktop: Settings, Resources).

What was tried: all 12 samples live in Docker on Linux with an NVIDIA card, and *quick*. The card was passed to the container by
hand, because that laptop lacks the NVIDIA Container Toolkit which `docker-compose.gpu.yml` relies on. The Windows script was run
through every path in PowerShell, but not on a real Windows computer. A Mac, and reading on the processor alone, were not tried.
If something fails there, *quick* is the safe choice.

**Without Docker, on Linux or a Mac:** Python 3.10 or newer, and for the AI [Ollama](https://ollama.com) with
`ollama pull qwen3-vl:4b-instruct`.

```bash
./run.sh
```

It installs the Python packages into `.venv` the first time, and starts the accounting API on port 8080 (or uses yours if
it is already running).

## How to use it

Open an invoice to see the file, before or after running it. Zoom with the buttons, Ctrl + mouse wheel or a double click, and
drag to move the page. **Run again** on the same page reads the invoice once more and shows the time, the date and the model used.

**Three at a time.** A fourth is refused with a message and stays ready to run; the server enforces this, not only the screen.
Set `AUTO_RUN=true` in `.env` to have every new invoice start by itself instead, still three at a time.

| AI | Setting in `.env` (see `.env.example`) |
|---|---|
| Local model (normal) | nothing to set |
| Ollama on another machine | `OLLAMA_URL`, or `DOCKER_OLLAMA_URL` with Docker |
| Google Gemini | `READER=gemini` and `GEMINI_API_KEY`. Invoices then leave your computer |
| None | The samples use the saved answers. A new file cannot be read and goes to a person |

**Speed.** Without Docker, the app runs its own copy of Ollama while it is open, with settings that read three pages together
(`app/readers/own_server.py`). Your normal Ollama is not changed. On a laptop with a 6 GB graphics card one invoice takes
about 12 seconds and three together 20 to 24. The model stays in graphics memory for 30 minutes after the last invoice;
closing the app frees it. `OLLAMA_OWN_SERVER=false` switches this off.

Results are kept in `data/`, so the next start reads only new files. The mock API forgets its invoices when it stops;
the registered ones are sent to it again. To start over: `./run.sh --fresh`, or with Docker `docker compose down -v` (this
also deletes the downloaded model).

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

The AI only copies what is printed. Everything that decides something is ordinary, tested code.

```mermaid
flowchart TD
    IN(["📄 Invoice files<br/>invoices/ folder, or dropped on the page"]) --> RCV["① Receive, app/pipeline.py<br/>fingerprint of the file (SHA-256)"]
    RCV -->|"same file added before"| SAME["Keeps its one entry"]
    RCV -->|"new"| WAIT["Waiting<br/>the file can be viewed, zoomed, moved"]
    WAIT -->|"a person presses Run<br/>(or AUTO_RUN=true)"| CAP{"3 already<br/>running?"}
    CAP -->|"yes"| WARN["Not started, with a message"]
    CAP -->|"no"| LOAD["② Open the file by its content, app/loader.py<br/>PDF, scan, photo, fax, Excel<br/>→ upright page images"]

    LOAD --> AI
    LOAD --> TL
    LOAD -.->|"locked, broken,<br/>over 30 pages"| FORM

    subgraph READ ["③ First reader: AI, app/readers/"]
        AI["🤖 qwen3-vl 4B through Ollama<br/>(or Gemini, or saved answers)<br/>one question per page, 3 pages together"]
        AI --> STR["Text exactly as printed<br/>令和8年2月5日, △30,000"]
        STR --> GRP["Join the pages of one invoice,<br/>split a file that holds several"]
    end

    subgraph SECOND ["④ Second reader: no AI model asked"]
        TL{"Text inside<br/>the PDF?"}
        TL -->|"yes"| PT["The exact text"]
        TL -->|"no"| OCR["OCR (RapidOCR),<br/>rows rebuilt by position"]
        PT & OCR --> INK["Coloured pen found<br/>by image analysis"]
    end

    AI -.->|"no usable answer, twice"| FORM["Empty form beside the page"]
    GRP --> NORM["⑤ Code makes dates and numbers, app/normalize.py<br/>2026-02-05, -30000<br/>fills a gap only when the sums prove it"]
    NORM --> PART["⑥ Find the supplier, app/partners.py<br/>registration number, then name,<br/>in the supplier list of the accounting API"]

    PART --> CHECKS
    INK --> CHECKS
    subgraph CHECKS ["⑦ Checks: plain code, app/checks.py"]
        C1["Sums<br/>quantity × price,<br/>lines → subtotal<br/>→ tax → total"]
        C2["Second reader<br/>same numbers, dates<br/>and rows"]
        C3["Supplier<br/>number and name<br/>agree"]
        C4["Duplicate<br/>also with one<br/>misread character"]
        C5["Handwriting,<br/>changed bank account,<br/>missing values"]
    end

    CHECKS --> OK{"Anything<br/>found?"}
    OK -->|"no"| REG["⑧ Register, then read the record back<br/>app/accounting.py → accounting API"]
    OK -->|"yes"| HOLD["On hold<br/>the reason stands beside the field"]
    REG -->|"stored correctly"| DONE(["✅ Registered<br/>running it again only compares,<br/>it is never booked twice"])
    REG -.->|"refused, or no connection"| HOLD
    FORM --> PERSON
    HOLD --> PERSON{"🧑 A person looks<br/>at the page"}
    PERSON -->|"corrects: step ⑦ runs again<br/>confirms: step ⑧"| DONE
    PERSON -->|"rejects, with a reason"| REJ(["❌ Rejected"])
```

Every step, correction and decision is written to the history in SQLite (`app/store.py`).

What runs where, with Docker:

```mermaid
flowchart LR
    B(["Browser<br/>localhost:8000"]) --> APP
    subgraph D ["docker compose"]
        APP["app<br/>FastAPI + React screen<br/>second reader, checks"] -->|"page images"| OLL["ollama<br/>AI model, graphics card or processor"]
        APP -->|"X-API-Key"| ACC["accounting<br/>the mock API, port 8080"]
        MOD["model<br/>downloads the model once, then ends"] --> OLL
        APP --- V1[("volume data")]
        OLL --- V2[("volume models")]
    end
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
| `Dockerfile`, `docker-compose*.yml`, `docker-start.*` | The same system in Docker |
| `web/` | React screen in Japanese and English (`src/i18n.tsx`). `web/dist` is committed, so Node is not needed to run it |

## Test and measure

```bash
.venv/bin/python -m pytest -q                      # no AI needed
.venv/bin/python -m eval.evaluate ollama           # accuracy against hand-checked answers
.venv/bin/python -m eval.formats ollama            # 17 invoices in other layouts; --unseen for 7 more
.venv/bin/python -m eval.stress                    # badly re-scanned copies: what slips through?
```

With Docker only: `scripts/docker-smoke-test.sh` builds everything, runs the 12 samples and compares the outcomes;
`scripts/lint-docker.sh` checks the Docker files. GitHub runs both, and the tests, on every push (`.github/workflows/ci.yml`),
on Intel/AMD and on ARM.

To change the screen: `cd web && npm install && npm run build`.
