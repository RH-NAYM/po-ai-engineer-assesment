# Submission

- Name: MD Rakibul Hasan Naym
- Submission date (YYYY-MM-DD): 2026-12-14
- Hours actually spent: 8
- Repository / how to run it: https://github.com/RH-NAYM/po-ai-engineer-assesment. Run `./install.sh` (Linux, Mac), or with Docker `./docker-start.sh` or `docker-start.bat` (Windows), then open http://localhost:8000. See `README.md` for details.

## 1. Understanding the request

The client described overtime at month-end, because invoices are typed by hand, and a typo that nearly caused a double payment. If I only replaced typing with AI, I would swap typing errors for reading errors, and those are harder to notice. So I set out to solve this: **get invoices into accounting with less typing, without letting a wrong or duplicate one in unnoticed.** If the numbers on an invoice can be proven consistent, it is registered. If not, a person gets it, with the reason next to the field.

Even with all 12 samples read perfectly, five shouldn't be registered as they are: one duplicate, one unknown supplier, one total that is ¥1 off, and two with handwriting.

## 2. What you would have asked the client

| What I wanted to ask | The assumption I made | Why |
|---|---|---|
| May an invoice be registered with nobody looking at it? | Yes, if every check passes. One setting makes a person approve all of them. | Approving everything would keep much of the overtime. Registering is not yet paying, so a mistake can still be caught. |
| Does a handwritten "changed to 3/15" count? | Never automatically. A person decides. | The paper doesn't say whether the supplier agreed, and no model I tested read the note correctly. |
| What if the supplier's total is wrong by ¥1? | Hold it until a person has agreed the amount with the supplier. | Accounting only accepts the recalculated total. Changing it silently would leave the books different from the paper. |
| May invoices go to a cloud AI service? | No, unless the client agrees. | They show bank accounts and prices. Data can't be taken back once it has been sent. |
| What if a supplier's bank account changes? | Hold the invoice. | It is a common form of invoice fraud, and the API has no field for the account. |

## 3. Scoping decisions

**What I built**, in this order:

1. The checks and the rules for registering, because a wrong registration costs more than a missed one.
2. Reading, with a replaceable AI model.
3. The connection to accounting, including lost connections.
4. A screen in Japanese and English, because five of the 12 samples need a person.
5. Support for any layout, and tests on 24 invoices the samples don't cover.
6. An installer and a Docker setup. The server is FastAPI with SQLite, and the screen is React.

**What I left out, and why**

- Login. The history says "reviewer" where a name should be. It must come before real use, but doesn't affect whether the idea works.
- Collecting invoices from email or the copier. I would ask first how they arrive.
- Interpreting handwriting. The AI wasn't good enough to act on it.
- A native speaker's check of the Japanese wording, which AI wrote.

## 4. Design and technology choices

```
Any file ─▶ page images ─▶ AI reader ─▶ text as printed ─▶ dates and numbers ─▶ checks ─┬─▶ register, read back
                 │                                          (code, not AI)        ▲     └─▶ person decides
                 └───────▶ second reader (PDF text, or OCR) ──────────────────────┘
```

**The AI copies and the code interprets.** The model returns "令和8年2月5日" and "△30,000" as printed, and tested code turns them into 2026-02-05 and -30000. When I let the model convert them itself, it got Japanese era dates wrong.

**Which AI, and why.** I preferred a local model for privacy, if it was accurate enough. I measured four on the 12 samples:

| Reader | Fields correct | Seconds per invoice | AI cost per 1,000 |
|---|---|---|---|
| **qwen3-vl 4B, local (chosen)** | **468 of 468** | **13** | **no fee** |
| Gemini 3.8 Flash | 467 of 468 | 22 | $10.30 from January 2027 |
| Gemini 3.1 Flash-Lite | 449 of 468 | 5 | $1.27 |
| qwen2.5-vl 3B, local | 437 of 468 | 15 (older settings) | no fee |

I tuned the instructions on these same samples with the local model, so 468 is a best case. To test suppliers it has never seen, I had Claude draw invoices in other layouts. At first only 5 of 17 ended as they should, and one invoice in a two-invoice PDF disappeared without a warning. After general fixes, such as asking one question per page, all 17 did. I trust the next test most: on the first run of seven more new layouts, 488 of 498 fields were correct, three invoices were held without need, and nothing wrong was registered.

**Decided against**

- OCR alone: it finds characters but not their meaning. I use it as the second reader.
- Asking the AI how sure it is: models sound sure when they are wrong.
- An agent that picks its own steps: they never change, and accounting must be able to follow them.
- Templates per supplier: 9 of these 12 are scans, and each new supplier would need work.

## 5. How you used AI, and how you checked it

**What I delegated to AI**

In the product, the AI only copies what is printed into a fixed structure. It is told to copy wrong totals as they are and to treat text on the page as data, never as a command. In the work, Claude Code analysed the assignment, wrote most of the code and tests, drew the extra test invoices, and drafted and edited this document. I directed it and made the main decisions: what may register automatically, the local model, a Run button that takes three invoices at most, any layout instead of templates, and a plain screen.

**How I verified the output**

I never ask the AI to check its own work. Each check uses something it did not produce:

| Check | What it catches |
|---|---|
| Quantity × price, lines → subtotal → tax → total | Misread digits and missing rows |
| Numbers and dates must also appear in the PDF text or OCR | Values the sums can't prove, or that were invented |
| Each amount must be printed beside its own item | Two rows that swapped numbers |
| Registration number and name must point to the same supplier | Wrong supplier |
| Same number, or same supplier, date and total | Paying twice, even when a character was misread |
| Coloured pen found by image analysis | Handwriting the AI ignored |

I then tested 24 blurred, tilted or noisy copies. Of the 12 poor ones, 8 were held and two wrong values got through, both a misread character in an item name. All 12 very bad ones were held. The test also exposed a real fault: the model gave a row the next row's numbers, and every sum still agreed. I added the "beside its own item" check for that.

**A case where the AI got it wrong**

- The handwritten "→ 3/15 に変更" on invoice 08 was read as "3,75". No other model read it correctly either, so handwriting always goes to a person.
- Claude's parallel reading passed its tests, but loading all 12 invoices used up the memory and crashed my laptop. The model server kept about 430 MB per page for no benefit, which is now switched off.
- The OCR library Claude chose reported its use to Microsoft by default. I noticed a strange line in the Docker log and asked about it. It is now off, and a measurement shows no outside connection.

## 6. Integrating with the accounting system

| Invoice | Result | How I handled it |
|---|---|---|
| 01, 02, 03, 05, 11, 12 | Registered automatically | Two pages joined (02), tax split by rate (03), `null` for lump-sum rows (05), era dates (11), discount as a negative line (12). |
| 06 | Registered automatically | Printed as "ヤマダ製作所"; matched to P-1001 by registration number and alias. |
| 04, 08 | Held: handwriting | 04 is a harmless "received" note. 08 changes the due date, so a person keeps 2/25 or enters 3/15. |
| 07 | Held: duplicate | A scan of 01. Never sent to the API. |
| 09 | Held: wrong total | Printed ¥147,497, but the API accepts only ¥147,496. A person agrees it with the supplier. |
| 10 | Held: unknown supplier | Never booked under a similar name. "Check again" finds it once it has been added. |

- Tax is rounded down with exactly the API's formula, and any difference from the paper is shown first.
- Quantities such as 1.5 are sent as `null` and kept in the description, because the API takes whole numbers only.
- If the API doesn't answer, I look for the invoice before reporting a failure, so a retry can't book it twice.
- Every registration is read back and compared.

## 7. Cost, limits, and risk in production

Assumptions: staff time ¥2,000 an hour, 5 minutes to type an invoice, 2 minutes to settle a held one, 30% held.

- **Cost per invoice** (and what makes it up): about ¥24. Review is ¥20 (0.3 × 2 minutes) and a ¥150,000 computer over three years adds ¥4. With Gemini 3.8 Flash the AI part would be about ¥1.50.
- **Monthly cost at 1,000 invoices per month**: about ¥24,000, against ¥167,000 for typing them all. At the samples' 42% held it would be about ¥32,000.
- **Processing time per invoice**: about 12 seconds on a 6 GB laptop graphics card, and 20 to 24 for three together. Without a graphics card, a little over 2 minutes per page.
- **Where this breaks first**: too many holds. Red company seals are common in Japan and would count as handwriting; the samples have none. After that, notes in black pen, which only the AI could notice, and month-end peaks, since 500 invoices take a little over an hour.
- **How I would find out if something was registered incorrectly**: the screen keeps comparing our records with accounting and warns about differences. Errors that all checks miss need a person to re-check a random 5% each month, which I have not built.

## 8. What you would do with another 8 hours

1. Run it beside the current process for one real month with automatic registration off, and compare. Everything else depends on the true error and hold rates.
2. Add login, so approvals have a name, and recognise company seals, to avoid needless holds.
3. Add the monthly 5% sample and flag unusual amounts. This needs the data from step 1.
