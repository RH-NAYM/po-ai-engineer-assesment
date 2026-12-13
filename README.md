# Invoice intake

Reads supplier invoices, checks them, and registers the ones that add up in the accounting system. The rest go to a person,
with the reason written next to the field. It takes PDFs, scans, photos and Excel files in any layout, in Japanese or English.

[SUBMISSION.md](SUBMISSION.md) explains why it is built this way.

![Five invoices need a decision, seven are registered](docs/1-home.png)

## How to run it

There are three ways. All of them end at <http://localhost:8000>.

| | Linux, Mac, WSL 2 | Windows |
|---|---|---|
| [Installer](#1-the-installer): sets up this computer, then starts | `./install.sh` | use Docker |
| [Docker](#2-docker): nothing is installed besides Docker | `./docker-start.sh` | `docker-start.bat` |
| Quick look in Docker, without downloading the AI | `./docker-start.sh quick` | `docker-start.bat quick` |

```bash
git clone https://github.com/RH-NAYM/po-ai-engineer-assesment.git
cd po-ai-engineer-assesment
./install.sh
```

Then **press the play button beside an invoice.** The row counts the seconds and shows the result.

### 1. The installer

`install.sh` looks at your computer (system, memory, disk, graphics card), installs what is missing or too old, sets up the
project and offers to start it.

```text
  What do you want to do?
    1) Full: the app and the local AI (downloads about 5 GB if nothing is there yet) (default)
    2) Minimal: the app without AI, the 12 samples use saved answers
    3) Docker: install Docker only, then start with ./docker-start.sh
    4) Custom: pick the parts by number
    5) Check: show what is installed, change nothing
    6) Exit
```

- It runs on Ubuntu and Debian (also in WSL 2 on Windows), Arch, and macOS.
- It installs Python 3.10 or newer, [Ollama](https://ollama.com), the AI model (3.3 GB) and the Python packages, which go into
  `.venv`. Docker is installed only if you pick it.
- It skips what is already there and asks before it updates an old tool or replaces your `.env`.
- It doesn't install graphics drivers. If yours is missing, it says so.
- Run it as your normal user. It asks for administrator rights only when a step needs them, and writes everything to
  `install.log`.
- Without questions: `./install.sh --full --yes`, `--minimal --yes` or `--docker --yes`. `./install.sh --check` only reports.

After that, start the system with:

```bash
./run.sh
```

It starts the app and the accounting API on port 8080, or uses an API you already have running there. Stop it with Ctrl+C.

### 2. Docker

You need Docker Desktop, or Docker with Compose 2.24 or newer. The start script looks for the fastest way to run the AI:

| It finds | It uses | One page takes |
|---|---|---|
| An NVIDIA card with a working driver | The card, inside Docker | about 12 seconds on a 6 GB laptop card |
| Ollama with the model, on a Mac or Windows | That Ollama, so Apple and AMD chips work too | depends on the chip |
| Neither | The processor, inside Docker | a little over 2 minutes on a laptop |

On Linux, Docker can use an NVIDIA card only with the NVIDIA Container Toolkit. If that is missing, the script offers to
install it (Ubuntu, Debian and Arch). It asks for your password and restarts Docker once. If you say no, or it doesn't work,
the processor is used. `./docker-start.sh cpu` skips the card altogether. At the end the script prints what the AI runs on.

The first full start downloads about 7 GB. After that it starts in seconds, but the first invoices take up to a minute longer
while the model loads. Give Docker at least 8 GB of memory for the AI
(in Docker Desktop: Settings, Resources).

*Quick* skips the AI. The 12 samples use answers that the same model gave earlier, saved without changes. The checks, the
registration and the review screen run for real.

Stop it with `docker compose down`. Your results are kept.

### Watching it work

With Docker, `docker compose logs -f app` follows the log. `./run.sh` prints the same in its own window. It shows whether the AI
runs on the graphics card or the processor, every step, and a summary for each invoice:

```text
#9 invoice_09.pdf started by reviewer
#9 invoice_09.pdf 1 page opened, waiting for the reader
#9 invoice_09.pdf read by local: qwen3-vl:4b-instruct, 16 s
---- #9 invoice_09.pdf ----
     Result:     ON HOLD, a person decides
     Supplier:   大阪機械工業株式会社 (P-1004)
     Invoice:    OSK-26-0128, due 2026-02-20
     Total:      ¥147,497 (2 lines)
     Reason:     Subtotal plus tax is ¥147,496, but the invoice says ¥147,497 (difference ¥1). ...
     Time:       20.3 s, 1 page
     ----
So far: 1 on hold, 9 not run yet, 2 running
```

Bank accounts are left out of the log.

### What I tested

| Setup | Tested |
|---|---|
| Installer | *Minimal* on a bare Ubuntu 24.04. Python on a bare Arch. *Full* on a laptop that already had Ollama and the model, so installing those two, and Docker, is untested. Not on a Mac |
| Docker on Linux, processor only | Yes, with the real model |
| Docker on Linux, NVIDIA card | Yes, all 12 samples on an RTX 4050 laptop card, after the automatic setup on Ubuntu. The setup on Arch is untested |
| Docker on Windows | Only the script, in PowerShell with a stand-in for Docker. Not on a real Windows computer |
| Docker on a Mac | No |

If the full version gives you trouble, use *quick*.

## Using it

Open an invoice to see the page, before or after running it. Zoom with the buttons, Ctrl + mouse wheel or a double click, and
drag to move. **Run again** reads the invoice once more and shows the time, the date and the model used.

Three invoices can run at a time. If you start a fourth, you get a message and it stays ready to run. To have new invoices
start by themselves, set `AUTO_RUN=true` in `.env`.

**Adding invoices.** Drop files anywhere on the first page. PDF, JPG, PNG, TIFF, WebP, HEIC and Excel (.xlsx) work, and so do
sideways scans, long invoices and files with several invoices in them. `samples/new_invoice.pdf` is one the system has not
seen; it should register by itself. There are 23 more in `samples/formats/` and `samples/formats_unseen/`.

**New suppliers** need no setup here. They only have to exist in the accounting system.

**If something can't be read**, the page opens next to an empty form with the reason, so no invoice gets lost.

**Privacy.** With the local model, invoices are read on this computer. The OCR library (ONNX Runtime) reports its use to Microsoft by
default; the app turns that off.

**Running or adding an invoice twice** is safe. The same file keeps its one entry. Running a registered invoice again only
compares the two readings and never books it twice. An invoice that a person had to decide on, or rejected, goes back to a
person.

**Language.** The switch at the top right changes everything between 日本語 and English.

### Settings

None are needed to start. `.env.example` lists them all; `install.sh` copies it to `.env`.

| To use | Set in `.env` |
|---|---|
| The local model | nothing |
| Ollama on another machine | `OLLAMA_URL`, or `DOCKER_OLLAMA_URL` with Docker |
| Google Gemini | `READER=gemini` and `GEMINI_API_KEY`. Your invoices then leave your computer |
| No AI | `READER=recorded`. The samples use saved answers, and new files go to a person |

With `./run.sh`, the app starts its own copy of Ollama with settings that read three pages together
(`app/readers/own_server.py`). Your normal Ollama is left as it is. One invoice takes about 12 seconds on a 6 GB laptop card,
and three together take 20 to 24. The model stays in graphics memory for 30 minutes after the last invoice, or until you close
the app. `OLLAMA_OWN_SERVER=false` turns this off.

Results are kept in `data/`. The mock accounting API forgets its invoices when it stops, so the app sends the registered ones
again at the next start.

**Starting from zero.** `./reset.sh` deletes the database, the history, all runs and the files you added, both for `./run.sh`
and for Docker. It asks first (`--yes` skips the question) and keeps the 12 samples, your `.env` and the AI model. Stop the app
before you run it. On Windows use `docker compose down -v`, which also deletes the model, so the next start downloads it again.

## What you should see

After running all 12, seven are registered and five wait for a person: 04 and 08 (handwriting), 07 (duplicate of 01),
09 (total is ¥1 off), 10 (supplier is not in the master).

## How it works

The AI only copies what is printed. Ordinary code with tests makes every decision.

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
| `app/store.py`, `app/logbook.py` | SQLite documents and history; the log with a summary per invoice |
| `install.sh`, `run.sh`, `reset.sh` | Set up this computer, start the system, delete all results |
| `Dockerfile`, `docker-compose*.yml`, `docker-start.*` | The same system in Docker |
| `web/` | React screen in Japanese and English (`src/i18n.tsx`). `web/dist` is committed, so Node is not needed to run it |

## Test and measure

```bash
.venv/bin/python -m pytest -q                      # no AI needed
.venv/bin/python -m eval.evaluate ollama           # accuracy against hand-checked answers
.venv/bin/python -m eval.formats ollama            # 17 invoices in other layouts; --unseen for 7 more
.venv/bin/python -m eval.stress                    # badly re-scanned copies: what slips through?
```

`scripts/docker-smoke-test.sh` needs only Docker. It builds everything, runs the 12 samples and compares the outcomes.
`scripts/lint-docker.sh` checks the Docker files and the shell scripts. GitHub is set up to run the tests and both scripts on
every push, on Intel/AMD and on ARM (`.github/workflows/ci.yml`).

To change the screen: `cd web && npm install && npm run build`.
