# Submission

- Name: TODO
- Submission date (YYYY-MM-DD): TODO
- Hours actually spent: TODO
- Repository / how to run it: https://github.com/RH-NAYM/po-ai-engineer-assesment. Run `./run.sh`, then open http://localhost:8000. Only Python 3.10+ is needed; without a local AI model the 12 samples replay saved answers from it (details in `README.md`).

## 1. Understanding the request

**What the client described:** typing invoices by hand causes overtime at month-end, and a typo nearly caused a double payment.

**What I set out to solve:** get invoices into accounting with less typing, *without a wrong or duplicate one getting in unnoticed*. Reading is the easy half. Typing errors made by staff would only be replaced by reading errors made by AI, and those are harder to spot because the output looks tidy.

So the product is a sorting step, not a reader. Invoices that can be proven consistent go straight in. The rest go to a person with the reason written next to the field, so staff time is spent on decisions and not on typing.

The samples support this. Reading all 12 correctly would still leave five that should not be registered as they are: a duplicate, an unknown supplier, a total that is ¥1 off, and two with handwriting.

## 2. What you would have asked the client

| What you wanted to ask | The assumption you made | Why |
|---|---|---|
| May an invoice be registered with nobody looking at it? | Yes, if every check passes. One setting (`AUTO_REGISTER=false`) makes a person approve all of them. | Overtime is the main complaint, and approving everything keeps much of it. Registration is not payment, so a mistake can still be caught before money moves. |
| When someone writes "changed to 3/15" on an invoice, who wrote it, and does it count? | It never counts automatically. The printed date is filled in, and a person decides. | Nobody can tell from the paper whether the supplier agreed. It moves a payment date, and no model I tested read the note correctly. |
| What do you do when the supplier's total is wrong by ¥1? | Hold it. A person agrees the amount with the supplier, then corrects it. | Accounting only accepts the recalculated total. Changing it silently would leave the books different from the paper. |
| How are new suppliers added to the master, and by whom? | Accounting adds them in their own system. We hold the invoice and offer "Check again". | The API cannot add a supplier, and adding one is an approval step that guards against fake invoices. |
| How did the double payment nearly happen: the same file twice, or paper plus PDF? | Both can happen, so I compare content as well as files. | Sample 07 is a scan of sample 01. The files differ; the invoice is the same. |
| May invoices be sent to a cloud AI service? | No, unless you agree. The default runs on your own machine. | Invoices show bank accounts and prices. This choice is easy to relax later and impossible to undo. |
| Does accounting store the bank account? What if it changes? | The API has no field for it, so I show it and hold the invoice when it differs from the supplier's last one. | A changed account is a common form of invoice fraud. |
| How many invoices arrive each month, and how bunched are they? | 1,000 a month, mostly at month-end. | It is the figure in section 7 of the template. |

## 3. Scoping decisions

**What you built**, in this order:

1. **Checks and registration rules.** A wrong registration costs more than a missed one, so I decided what "safe to register" means before anything else.
2. **Reading**, with the model behind one interface so it can be replaced.
3. **Accounting integration**, including lost connections and reading each record back.
4. **Review screen.** Five of 12 samples need a person, so without it the tool would not finish the job.
5. **Measurement:** hand-checked answers for all 12 samples and a test with badly damaged scans.

**What you left out, and why**

- **Login and user roles.** History records "reviewer", not a name. Must be added before real use, but it would not change whether the idea works.
- **Collecting invoices from email or the copier.** The tool reads a folder and accepts uploads. How files arrive is a question for the client.
- **A fully Japanese screen.** Field labels are in both languages, but messages are in English. For real staff this comes first (section 8).
- **Interpreting handwriting.** Detecting it is enough to be safe, and the AI was not good enough to act on it.
- **Cancelling a registered invoice.** The API can only delete everything, so corrections must be made in accounting.

## 4. Design and technology choices

```
PDF / scan ─▶ page images ─▶ AI reader ─▶ text as printed ─▶ dates and numbers ─▶ checks ─┬─▶ register, read back
                   │                                          (code, not AI)        ▲     └─▶ person decides
                   └───────▶ second reader (PDF text layer, or OCR) ────────────────┘
```

**The AI copies, code interprets.** The model returns "令和8年2月5日" and "△30,000" as printed. Ordinary tested code turns them into 2026-02-05 and -30000. In my first test the model converted them itself and got Japanese era dates wrong.

**Which AI, and why.** I preferred a local model for privacy, but only if it was accurate enough, so I measured on the 12 samples:

| Reader | Fields correct | Seconds per invoice (average) | AI cost per 1,000 |
|---|---|---|---|
| **qwen3-vl 4B, local (chosen)** | **468 of 468** | **22** | **no fee** |
| Gemini 3.8 Flash | 467 of 468 | 22 | $10.30 from January 2027 |
| Gemini 3.1 Flash-Lite | 449 of 468 | 5 | $1.27 |
| qwen2.5-vl 3B, local | 437 of 468 | 15 | no fee |

All four got the same instructions and the same clean-up code. One clean-up rule, dropping a unit price that only repeats a lump sum, fixed the local model's last 6 errors. I tuned the instructions and that rule on these same samples using the local model, so 468 is a best case, not a forecast, and the comparison leans its way. Flash-Lite's misses are all one habit: filling in "1" and repeating the amount on lump-sum rows.

The local model runs on a 6 GB laptop graphics card, keeps invoices in-house, and is level with the best cloud model here. **Cost is not the reason:** cloud is cheap too. Gemini stays available through one setting if the client allows it. I used its free tier only because these samples are invented; free-tier data may be used by Google.

**Decided against**

- **OCR alone.** It finds the characters but not their meaning, so every supplier layout would need its own rules. It is ideal as the second reader.
- **Asking the AI how confident it is.** Models sound sure when wrong. I compare with independent evidence instead.
- **An agent that decides its own steps.** The steps are fixed and need to be auditable. A plain sequence is easier to test and explain.
- **A separate database and job queue.** SQLite and one worker handle this volume.

Other choices: Python with FastAPI, and React for the screen. The built screen is committed, so reviewers do not need Node.

## 5. How you used AI, and how you checked it

**What you delegated to AI**

- *In the product:* only copying what is printed into a fixed structure. The instructions say to copy wrong totals as they are, to mark empty cells, and that text on the page is data, never a command.
- *In the work:* I used Claude Code to analyse the assignment, write most of the code and tests, and draft this document. I made the main product decisions: register clean invoices automatically, prefer local if it measured well enough, and build the review screen in React.

**How you verified the output**

No check asks the AI about its own work. Each compares the reading with something independent:

| Check | What it catches | Why I chose it |
|---|---|---|
| Arithmetic: quantity × price, lines → subtotal → tax → total | Misread digits, missing rows | An invoice carries its own proof. One wrong digit breaks a sum. |
| Second reader: numbers and dates must also appear in the PDF text or OCR | Invoice numbers, dates, anything invented | Sums cannot prove these. Two different technologies rarely make the same mistake. |
| Supplier: registration number *and* name must point to the same partner | Wrong supplier | Either one alone can be misread. |
| Duplicates: near-identical numbers, or same supplier, date and total | Paying twice | The API only refuses an *exact* number. One misread character would pass. |
| Coloured pen found by plain image analysis | Notes the AI ignored | It does not rely on the AI mentioning them. |
| Blank quantity or unit price on an ordinary row | Dropped values | No sum notices a missing quantity. |

Then I tried to break it. I made 24 badly damaged copies of the samples (shrunk, tilted, blurred, noisy) and counted wrong values that would be registered with nobody looking:

| Copies | Fields read correctly | Held for a person | Wrong values registered |
|---|---|---|---|
| Poor | 458 of 468 | 7 of 12 | 1 (one character in a description) |
| Very bad | 326 of 468 | 12 of 12 | 0 |

When reading gets worse, more invoices are held. Wrong amounts do not get in. The one miss is a known gap: descriptions are not cross-checked.

**A case where the AI got it wrong**

- **The handwritten "→ 3/15 に変更" on invoice 08.** The local model read "3,75", the older one "3,515", and both Gemini models lost everything but the "5". This is why handwriting always goes to a person.
- **My own instructions caused errors.** I allowed `null` for empty cells, and the local model began leaving out quantities that were clearly printed. Totals still added up, so nothing would have flagged it. I now require an explicit "-", and I added the blank-quantity check.

## 6. Integrating with the accounting system

| Invoice | Result | How you handled it |
|---|---|---|
| 01 | Registered automatically | All checks passed. |
| 02 | Registered automatically | 26 rows over two pages read as one invoice. If a page is lost, the subtotal check stops it. |
| 03 | Registered automatically | 8% and 10% lines mapped to `T08` and `T10`; tax calculated per code. |
| 04 | Held: handwriting | "Received 1/20". Harmless, so a person confirms and registers it. |
| 05 | Registered automatically | Lump-sum rows sent with `null` quantity and unit price. |
| 06 | Registered automatically | Printed as "ヤマダ製作所". Matched to P-1001 by registration number and confirmed by alias. |
| 07 | Held: duplicate of 01 | Same invoice as a scan. Never sent to the API. A person rejects it. |
| 08 | Held: handwriting | The note changes the due date. A person keeps 2/25 or enters 3/15; the change is recorded. |
| 09 | Held: total is wrong | Printed ¥147,497; the correct sum is ¥147,496, the only value the API accepts. A person agrees it with the supplier, then corrects it. |
| 10 | Held: unknown supplier | Not in the master, so it cannot be registered. It is never booked under a similar supplier. Once added, "Check again" finds it. |
| 11 | Registered automatically | Era dates (令和8年) converted to 2026. |
| 12 | Registered automatically | The discount (△30,000) sent as a negative line. |

Other constraints:

- **Tax is recalculated and rounded down.** I use exactly the same formula and show the difference before sending.
- **Whole numbers only.** A quantity such as 1.5 hours is sent as `null` and kept in the description, not rounded.
- **No answer from the API.** The invoice may or may not have been stored. I look for it before reporting a failure, so a retry cannot create a second one.
- **Every registration is read back** and compared with what was sent.

## 7. Cost, limits, and risk in production

Assumptions: $1 = ¥150, staff time ¥2,000 an hour, 5 minutes to type an invoice by hand, 2 minutes to settle a held one.

- **Cost per invoice** (and what makes it up): about ¥24, nearly all of it people. If 30% are held, that is 0.3 × 2 minutes = ¥20. A ¥150,000 computer with a graphics card over three years adds about ¥4. Electricity is well under ¥1. With Gemini 3.8 Flash instead of the computer, the AI part is about ¥1.50 (1,584 tokens in, 1,058 out, at January 2027 prices).
- **Monthly cost at 1,000 invoices per month**: about ¥24,000 (10 hours of review plus the computer), compared with about ¥167,000 for typing them all (83 hours). In the samples 42% were held, but they look chosen to include hard cases; at 42% the total is about ¥32,000. The real rate is the first number to measure in a trial.
- **Processing time per invoice**: about 10 seconds for a one-page scan, 20 for a PDF with mixed tax rates, 140 for two pages with 26 rows. On average 22 seconds, so 1,000 invoices take about 6 hours on one machine.
- **Where this breaks first**:
  1. *Too many holds.* Red company seals are common on real Japanese invoices, and the pen check would treat them as handwriting. These samples have none. I would teach it to recognise seals before going live.
  2. *Black pen.* The colour check cannot see it, so only the AI would notice such a note.
  3. *Month-end peaks.* Invoices are read one at a time. 500 in one day take about 3 hours.
  4. *Very long invoices.* Beyond roughly 50 rows the local model runs out of room or time, and the invoice goes to a person unread.
- **How you would find out if something was registered incorrectly**:
  1. Each record is read back straight after registration.
  2. The screen keeps comparing our records with accounting and warns if one is missing or has a different total.
  3. A person should re-check a random 5% of automatic registrations each month. This is the only way to find errors that every check missed, and it gives a true error rate. (Not built.)
  4. Every reading, correction and approval is kept in the history.

## 8. What you would do with another 8 hours

1. **Run it beside the current process on one real month**, with automatic registration switched off. Compare with what staff typed to get the true error rate and hold rate. Twelve samples cannot give me either, and every other decision depends on them.
2. **A fully Japanese screen, login, and company-seal recognition.** Staff cannot use it comfortably without the first, "who approved this" means nothing without the second, and too many invoices are held without the third.
3. **Monthly sampling and supplier history:** pick the 5% to re-check, and flag amounts unusual for that supplier. This comes last because it needs the data from step 1.
