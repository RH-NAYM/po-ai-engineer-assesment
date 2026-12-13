# Submission

- Name: MD Rakibul Hasan Naym
- Submission date (YYYY-MM-DD): 2026-12-13
- Hours actually spent: 5 Hours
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
| Who starts the reading? | A person presses Run on an invoice, at most three at a time. `AUTO_RUN=true` makes new invoices start by themselves. | For a first trial staff should see what the AI does and when. One click is far less than typing, and the setting removes even that once they trust it. |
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
4. **Screen, in Japanese and English.** Five of 12 samples need a person, so without it the tool would not finish the job. Staff can add files themselves, and one switch changes every label, warning and history entry.
5. **Invoices in any layout.** Nothing in the code knows a supplier or a template, and one file may hold several invoices.
6. **Measurement:** hand-checked answers for all 12 samples, 24 invoices in other layouts, and badly damaged scans.

**What you left out, and why**

- **Login and user roles.** History records "reviewer", not a name. Must be added before real use, but it would not change whether the idea works.
- **Collecting invoices from email or the copier.** The tool reads a folder and accepts uploads. How files arrive is a question for the client.
- **Japanese checked by a native speaker.** The Japanese wording was written with AI. Accounting staff should read it through before using it.
- **Interpreting handwriting.** Detecting it is enough to be safe, and the AI was not good enough to act on it.
- **Cancelling a registered invoice.** The API can only delete everything, so corrections must be made in accounting.

## 4. Design and technology choices

```
Any file   ─▶ page images ─▶ AI reader ─▶ text as printed ─▶ dates and numbers ─▶ checks ─┬─▶ register, read back
                   │                                          (code, not AI)        ▲     └─▶ person decides
                   └───────▶ second reader (PDF text layer, or OCR) ────────────────┘
```

**The AI copies, code interprets.** The model returns "令和8年2月5日" and "△30,000" as printed. Ordinary tested code turns them into 2026-02-05 and -30000. In my first test the model converted them itself and got Japanese era dates wrong.

**Which AI, and why.** I preferred a local model for privacy, but only if it was accurate enough, so I measured on the 12 samples:

| Reader | Fields correct | Seconds per invoice (average) | AI cost per 1,000 |
|---|---|---|---|
| **qwen3-vl 4B, local (chosen)** | **468 of 468** | **13** | **no fee** |
| Gemini 3.8 Flash | 467 of 468 | 22 | $10.30 from January 2027 |
| Gemini 3.1 Flash-Lite | 449 of 468 | 5 | $1.27 |
| qwen2.5-vl 3B, local | 437 of 468 | 15* | no fee |

\* Measured before the settings described below, so this one would be faster too.

All four got the same instructions and the same clean-up code. I later rewrote the instructions for unknown layouts and measured only the chosen model again: still 468. One clean-up rule, dropping a unit price that only repeats a lump sum, fixed the local model's last 6 errors. I tuned the instructions and that rule on these same samples using the local model, so 468 is a best case, not a forecast, and the comparison leans its way. Flash-Lite's misses are all one habit: filling in "1" and repeating the amount on lump-sum rows.

The local model runs on a 6 GB laptop graphics card, keeps invoices in-house, and is level with the best cloud model here. **Cost is not the reason:** cloud is cheap too. Gemini stays available through one setting if the client allows it. I used its free tier only because these samples are invented; free-tier data may be used by Google.

**Making it fast enough to watch.** With three invoices running, each took 40 to 90 seconds. The time went into three places: the model server read one page at a time, it had to reload the model every three pages, and the model spent much of its answer repeating field names. The app now starts its own copy of the server that reads three pages together and keeps the model loaded, and asks for each table row as one short text. Three together now take 20 to 24 seconds, one alone 12. My first version of the short answer put amounts in the wrong column, and the second misread one character (梱), so I measured every version on all 468 fields before keeping one.

**Invoices it has never seen.** New suppliers must not need new code, so I drew 16 files in layouts the samples do not have and ran them first *without* changing anything. Only 5 of 17 invoices ended as they should. The worst case was a PDF holding two invoices: one was registered and the other vanished without a warning. The fixes are general rules, not templates:

- *Labels are described by meaning.* The model first names the table's headings, then copies the rows under them.
- *One question per page.* Long invoices no longer lose rows, and a file with several invoices is split into one entry each.
- *Gaps are filled only when the sums prove it:* a missing subtotal, 8% shown only by ※, prices that include tax. Anything else stays blank for a person.
- *More kinds of file:* Excel, TIFF fax, WebP, iPhone photos, and scans that went in sideways.

| Set | Fields correct | Ended as it should | Wrong values registered |
|---|---|---|---|
| 17 invoices the rules were improved on: before | 337 of 924 | 5 | 17 (the lost invoice) |
| The same 17: after | 923 of 924 | 17 | 0 |
| 7 more layouts, drawn afterwards, first run | 488 of 498 | 4; the other 3 were held without need | 0 |

The last row is the honest one. I then fixed two causes of those three holds, so it cannot be used as a blind test again. No system reads every invoice. What I aimed for is that **a reading failure costs someone a minute and never causes a wrong booking**: whatever cannot be read opens as a form beside the page, to be typed in.

**Decided against**

- **OCR alone.** It finds the characters but not their meaning, so every supplier layout would need its own rules. It is ideal as the second reader.
- **Asking the AI how confident it is.** Models sound sure when wrong. I compare with independent evidence instead.
- **An agent that decides its own steps.** The steps are fixed and need to be auditable. A plain sequence is easier to test and explain.
- **A separate database and job queue.** SQLite and three workers inside one program handle this volume. Counting what is running and starting one more is a single step in the database, so two people pressing Run together cannot get past three. Whichever copy of an invoice comes second is held.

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
| Rows: an amount must be printed on the same row as its item | Two rows that swapped numbers | The sums still agree. Found by damaging scans on purpose. |
| Blank quantity or unit price on an ordinary row | Dropped values | No sum notices a missing quantity. |
| Values worked out rather than printed: a due date from "end of next month", prices with tax, another currency | A correct calculation from a wrong understanding | The sums agree either way, so a person looks. |

Then I tried to break it. I made 24 badly damaged copies of the samples (shrunk, tilted, blurred, noisy) and counted wrong values that would be registered with nobody looking:

| Copies | Fields read correctly | Held for a person | Wrong values registered |
|---|---|---|---|
| Poor | 427 of 468 | 8 of 12 | 2 (item names) |
| Very bad | 242 of 468 | 12 of 12 | 0 |

When reading gets worse, more invoices are held. The two values that got in are misread characters in item names (業務用 as 薬務用); every amount, date and supplier was right. On scans, item names are not cross-checked, because the second reader misreads such characters too; in digital PDFs they are compared with the embedded text. Reading unknown layouts and the shorter, faster answer have a price here: my first, narrower instructions read more of these damaged copies (458 and 326).

This test also stopped a mistake of mine. After the speed change it showed a poor scan on which the model had given one row the quantity and amount of the next. The total was still right, so every sum agreed and it would have been registered. The second reader now also checks that each amount is printed beside its own item.

**A case where the AI got it wrong**

- **The handwritten "→ 3/15 に変更" on invoice 08.** The local model read "3,75", the older one "3,515", and both Gemini models lost everything but the "5". This is why handwriting always goes to a person.
- **Loading all 12 at once crashed my laptop.** The AI wrote the parallel reading, and its tests passed. The full run then used up all memory: the model server keeps about 430 MB per page in case it is needed again, and it never is. The app now runs its own copy of the server with that switched off. If it has to use the normal one, it releases the model every three pages.
- **My own instructions caused errors.** I allowed `null` for empty cells, and the local model began leaving out quantities that were clearly printed. Totals still added up, so nothing would have flagged it. I now require an explicit "-", and I added the blank-quantity check.

## 6. Integrating with the accounting system

| Invoice | Result | How you handled it |
|---|---|---|
| 01 | Registered automatically | All checks passed. |
| 02 | Registered automatically | 26 rows over two pages joined into one invoice. If a page is lost, the subtotal check stops it. |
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
- **Running a registered invoice again never books it again.** The new reading is only compared with the first one.
- **The mock forgets everything when it stops.** Our own records are kept, so after a restart the registered invoices are sent again. If records go missing at any other time, the screen warns and a person decides.

## 7. Cost, limits, and risk in production

Assumptions: $1 = ¥150, staff time ¥2,000 an hour, 5 minutes to type an invoice by hand, 2 minutes to settle a held one.

- **Cost per invoice** (and what makes it up): about ¥24, nearly all of it people. If 30% are held, that is 0.3 × 2 minutes = ¥20. A ¥150,000 computer with a graphics card over three years adds about ¥4. Electricity is well under ¥1. With Gemini 3.8 Flash instead of the computer, the AI part is about ¥1.50 (1,584 tokens in, 1,058 out, at January 2027 prices).
- **Monthly cost at 1,000 invoices per month**: about ¥24,000 (10 hours of review plus the computer), compared with about ¥167,000 for typing them all (83 hours). In the samples 42% were held, but they look chosen to include hard cases; at 42% the total is about ¥32,000. The real rate is the first number to measure in a trial.
- **Processing time per invoice**: about 12 seconds for one page, 33 for two pages with 26 rows, 57 for three pages with 66 rows. Three one-page invoices together take 20 to 24 seconds, so about 7.5 each, and 1,000 take a little over 2 hours on one laptop. A page with more than about 40 rows needs a second, slower try (one with 60 rows took 3.5 minutes). The first invoice after half an hour without any waits about 6 seconds longer while the model loads.
- **Where this breaks first**:
  1. *Too many holds.* Red company seals are common on real Japanese invoices, and the pen check would treat them as handwriting. These samples have none. I would teach it to recognise seals before going live.
  2. *Black pen.* The colour check cannot see it, so only the AI would notice such a note.
  3. *Month-end peaks.* Three invoices are handled at once, but one graphics card still sets the pace. 500 in one day take a little over an hour. A second machine, or Gemini if allowed, shortens that.
  4. *Layouts stranger than mine.* I drew the 24 test invoices myself, so real ones will hold surprises. The expected result is a hold, not a wrong booking, but many holds would cost the time this is meant to save.
  5. *Very long files.* More than 30 pages are refused and go to a person.
- **How you would find out if something was registered incorrectly**:
  1. Each record is read back straight after registration.
  2. The screen keeps comparing our records with accounting and warns if one is missing or has a different total.
  3. A person should re-check a random 5% of automatic registrations each month. This is the only way to find errors that every check missed, and it gives a true error rate. (Not built.)
  4. Every reading, correction and approval is kept in the history.

## 8. What you would do with another 8 hours

1. **Run it beside the current process on one real month**, with automatic registration switched off. Compare with what staff typed to get the true error rate and hold rate. Samples and invoices I drew myself cannot give me either, and every other decision depends on them.
2. **Login and company-seal recognition.** "Who approved this" means nothing without the first, and too many invoices are held without the second.
3. **Monthly sampling and supplier history:** pick the 5% to re-check, and flag amounts unusual for that supplier. This comes last because it needs the data from step 1.
