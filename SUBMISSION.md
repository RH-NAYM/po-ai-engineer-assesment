# Submission

- Name: MD Rakibul Hasan Naym
- Submission date (YYYY-MM-DD): 2026-12-14
- Hours actually spent: 8
- Repository / how to run it: https://github.com/RH-NAYM/po-ai-engineer-assesment. On Linux or a Mac, `./install.sh` installs what is missing and then starts the system. With Docker, use `./docker-start.sh` (Mac, Linux) or `docker-start.bat` (Windows). Either way, open http://localhost:8000. For a first look without downloading the AI, run `./docker-start.sh quick`. There are screenshots in `docs/` and more detail in `README.md`.

## 1. Understanding the request

The client described two things: overtime at month-end because invoices are typed by hand, and a typo that nearly caused a double payment.

The second one shaped my work more than the first. If I only replaced typing with AI, I would swap typing errors for reading errors, and those are harder to notice because the output looks tidy. So the problem I set out to solve was this: **get invoices into accounting with less typing, without letting a wrong or duplicate one in unnoticed.**

What I built sorts invoices. If the numbers on an invoice can be proven consistent, it is registered. If not, a person gets it, with the reason written next to the field.

The samples convinced me this was the right reading. Even with all 12 read perfectly, five still shouldn't be registered as they are: one is a duplicate, one comes from an unknown supplier, one has a total that is ¥1 off, and two have handwriting on them.

## 2. What you would have asked the client

| What you wanted to ask | The assumption you made | Why |
|---|---|---|
| May an invoice be registered with nobody looking at it? | Yes, if every check passes. With `AUTO_REGISTER=false` a person approves all of them. | Overtime is the main complaint, and approving everything would keep much of it. Registering is also not paying, so there is still time to catch a mistake. |
| Who starts the reading? | A person presses Run, for at most three invoices at a time. With `AUTO_RUN=true` new invoices start by themselves. | In a first trial I want staff to see what the AI does and when. One click is still far less work than typing. |
| When someone writes "changed to 3/15" on an invoice, who wrote it, and does it count? | It never counts automatically. The printed date is filled in and a person decides. | The paper doesn't say whether the supplier agreed. The note moves a payment date, and no model I tested could read it correctly. |
| What do you do when the supplier's total is wrong by ¥1? | Hold it. A person agrees the amount with the supplier and then corrects it. | Accounting only accepts the recalculated total. If I changed it silently, the books would no longer match the paper. |
| How did the double payment nearly happen: the same file twice, or paper plus PDF? | Both can happen, so I compare the content as well as the file. | Sample 07 is a scan of sample 01: a different file, but the same invoice. |
| May invoices be sent to a cloud AI service? | No, unless you agree. By default everything runs on your own machine. | Invoices show bank accounts and prices. You can allow the cloud later, but you can't take data back once it has been sent. |
| Does accounting store the bank account? What if it changes? | The API has no field for it. I show it, and hold the invoice if it differs from the supplier's last one. | A changed bank account is a common form of invoice fraud. |

## 3. Scoping decisions

**What you built**, in this order:

1. The checks and the rules for registering. A wrong registration costs more than a missed one, so I wanted to know what "safe to register" means before I wrote anything else.
2. Reading, with the AI model behind one interface so that it can be replaced.
3. The connection to accounting, including lost connections and reading each record back.
4. The screen, in Japanese and English. Five of the 12 samples need a person, so without a screen the job would stay unfinished. Staff can also add files there themselves.
5. Support for any layout. The code knows no supplier and no template, and one file may hold several invoices.
6. Measurement: hand-checked answers for the 12 samples, 24 invoices in other layouts, and badly damaged scans.
7. An installer and a Docker setup, so that you can start it without knowing how it is built.

**What you left out, and why**

- Login and user roles. The history says "reviewer" where a name should be. This has to come before real use, but it doesn't affect whether the idea works.
- Collecting invoices from email or the copier. The tool reads a folder and accepts uploads. How invoices arrive is something I would ask the client first.
- A check of the Japanese by a native speaker. The wording was written with AI, and someone in accounting should read it before staff use it.
- Reading handwriting. It is enough to notice it, and the AI was not good enough to act on it.
- Cancelling a registered invoice. The API can only delete everything at once, so corrections have to be made in accounting.

## 4. Design and technology choices

```
Any file   ─▶ page images ─▶ AI reader ─▶ text as printed ─▶ dates and numbers ─▶ checks ─┬─▶ register, read back
                   │                                          (code, not AI)        ▲     └─▶ person decides
                   └───────▶ second reader (PDF text layer, or OCR) ────────────────┘
```

**The AI copies and the code interprets.** The model returns "令和8年2月5日" and "△30,000" exactly as printed. Ordinary code, with tests, turns them into 2026-02-05 and -30000. In my first test I let the model convert them itself, and it got Japanese era dates wrong.

**Which AI, and why.** For privacy I preferred a local model, but only if it was accurate enough. So I measured four models on the 12 samples:

| Reader | Fields correct | Seconds per invoice (average) | AI cost per 1,000 |
|---|---|---|---|
| **qwen3-vl 4B, local (chosen)** | **468 of 468** | **13** | **no fee** |
| Gemini 3.8 Flash | 467 of 468 | 22 | $10.30 from January 2027 |
| Gemini 3.1 Flash-Lite | 449 of 468 | 5 | $1.27 |
| qwen2.5-vl 3B, local | 437 of 468 | 15* | no fee |

\* Measured before the speed changes described below, so this one would be faster today.

All four got the same instructions and clean-up code. I tuned the instructions on these same samples with the local model, so 468 is a best case and the comparison leans its way. Flash-Lite lost most of its points to one habit, which was filling in "1" and repeating the amount on lump-sum rows.

I chose the local model because it matches the best cloud model here and keeps invoices in the building. It runs on a 6 GB laptop graphics card. Cost played no part, since the cloud is cheap too. If the client allows it, one setting switches to Gemini. I used Gemini's free tier only because these samples are invented; Google may use data from the free tier.

**Speed.** At first, three invoices together took 40 to 90 seconds each. The model server read one page at a time and kept reloading the model, and the model spent much of its answer repeating field names. Now it reads three pages together and answers each table row as one short text. Three invoices together take 20 to 24 seconds, and one alone takes 12. Two shorter answer formats looked good but put amounts in the wrong place or misread a character (梱), so I checked every version against all 468 fields before keeping one.

**Invoices it has never seen.** A new supplier should not need new code. To test that, I had Claude draw 16 files in layouts the samples don't have, and ran them *before* changing anything. Only 5 of the 17 invoices ended as they should. The worst was a PDF with two invoices in it: one was registered and the other disappeared without a warning. I fixed this with general rules:

- Labels are described by their meaning, and the model names the table's headings before it copies the rows.
- The model gets one question per page. Long invoices no longer lose rows, and a file with several invoices is split.
- A gap is filled only when the sums prove the value. Otherwise it stays blank for a person.

| Set | Fields correct | Ended as it should | Wrong values registered |
|---|---|---|---|
| 17 invoices the rules were improved on: before | 337 of 924 | 5 | 17 (the lost invoice) |
| The same 17: after | 923 of 924 | 17 | 0 |
| 7 more layouts, drawn afterwards, first run | 488 of 498 | 4; the other 3 were held without need | 0 |

The last row is the one to trust, because those seven were new to the system. I have since fixed two causes of the three needless holds, so it no longer counts as a blind test.

No system reads every invoice. What I wanted was that a failed reading costs someone a minute and never ends as a wrong booking. Whatever can't be read opens as a form next to the page.

**Decided against**

- OCR alone. It finds the characters but not what they mean, so every supplier layout would need its own rules. It works very well as the second reader, though.
- Asking the AI how sure it is. Models sound sure when they are wrong.
- An agent that decides its own steps. The steps here are always the same, and accounting has to be able to follow them afterwards.
- A separate database and job queue. SQLite and three workers inside one program can handle this volume.
- Templates per supplier. They would read known digital PDFs almost instantly, but 9 of these 12 are scans, and every new supplier would need work. I would add them later for speed and keep the AI for everything else.

The server is Python with FastAPI and the screen is React. In Docker, the app, the accounting API and the model server run in separate containers. The start script picks an NVIDIA card, an Ollama already installed on a Mac or Windows computer, or the processor. The app has no root rights and can only be opened from the same computer, because there is no login yet. I tested it on Linux, with an NVIDIA card and with the processor alone, which needs a little over 2 minutes per page. I have not tried a real Windows computer or a Mac.

## 5. How you used AI, and how you checked it

**What you delegated to AI**

In the product, the AI only copies what is printed into a fixed structure. Its instructions say to copy wrong totals as they are, to mark empty cells, and to treat text on the page as data and never as a command.

In the work, I used Claude Code. It analysed the assignment, wrote most of the code and tests, drew the extra test invoices, and drafted and edited this document. I directed it and made the main decisions: register clean invoices automatically and hold doubtful ones, use a local model if it measured well enough, let a person start each run with at most three at once, support any layout, and keep the screen plain.

**How you verified the output**

I never ask the AI to check its own work. Each check compares the reading with something the AI did not produce:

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

Then I tried to break it. I made 24 badly damaged copies of the samples (shrunk, tilted, blurred, noisy) and counted the wrong values that would have been registered with nobody looking:

| Copies | Fields read correctly | Held for a person | Wrong values registered |
|---|---|---|---|
| Poor | 427 of 468 | 8 of 12 | 2 (item names) |
| Very bad | 242 of 468 | 12 of 12 | 0 |

As the scans get worse, more invoices are held. The two wrong values that got through were misread characters in item names (業務用 read as 薬務用). Every amount, date and supplier was right. I don't cross-check item names on scans, because the second reader misreads the same characters.

This test also found a real fault. On one poor scan the model gave a row the quantity and amount of the row below it. The total was still right, so every sum agreed and the invoice would have been registered. The second reader now also checks that each amount is printed beside its own item.

**A case where the AI got it wrong**

- The handwritten "→ 3/15 に変更" on invoice 08. The local model read "3,75", the older one "3,515", and both Gemini models lost everything except the "5". That is why handwriting always goes to a person.
- Loading all 12 invoices at once crashed my laptop. Claude had written the parallel reading and its tests passed, but the full run used up all the memory. The model server keeps about 430 MB per page in case it is needed again, and here it never is. I switched that off.
- My own instructions caused errors too. I had allowed `null` for empty cells, and the local model began to leave out quantities that were clearly printed. The totals still added up, so nothing would have flagged it. Now the model has to write "-" for an empty cell, and a blank quantity is a check of its own.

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

- Tax is recalculated and rounded down with exactly the API's formula. If the paper says something else, the difference is shown before anything is sent.
- The API takes whole numbers only. A quantity such as 1.5 hours is sent as `null` and kept in the description, so nothing is rounded.
- If the API doesn't answer, the invoice may or may not have been stored. I look for it before reporting a failure, so a retry can't create a second one.
- Every registration is read back and compared with what was sent.
- Running a registered invoice again never books it again. The new reading is only compared with the first.
- The mock forgets everything when it stops. We keep our own records, so after a restart the registered invoices are sent again. If records go missing at any other time, the screen warns and a person decides.

## 7. Cost, limits, and risk in production

Assumptions: $1 = ¥150, staff time ¥2,000 an hour, 5 minutes to type an invoice by hand, 2 minutes to settle a held one.

- **Cost per invoice** (and what makes it up): about ¥24, nearly all of it staff time. If 30% are held, that is 0.3 × 2 minutes = ¥20. A ¥150,000 computer with a graphics card over three years adds about ¥4. Electricity is well under ¥1. With Gemini 3.8 Flash instead of the computer, the AI part is about ¥1.50 (1,584 tokens in, 1,058 out, at January 2027 prices).
- **Monthly cost at 1,000 invoices per month**: about ¥24,000 (10 hours of review plus the computer), compared with about ¥167,000 for typing them all (83 hours). In the samples 42% were held, but they seem to be chosen to include hard cases. At 42% the total would be about ¥32,000. I would measure the real rate first in a trial.
- **Processing time per invoice**: about 12 seconds for one page, 33 for two pages with 26 rows, 57 for three pages with 66 rows. Three one-page invoices together take 20 to 24 seconds, so about 7.5 each, and 1,000 take a little over 2 hours on one laptop. A page with more than about 40 rows needs a second, slower try.
- **Where this breaks first**:
  1. *Too many holds.* Red company seals are common on real Japanese invoices, and the pen check would treat them as handwriting. These samples have none, so I have not solved it. It has to be solved before going live.
  2. *Black pen.* The colour check can't see it, so only the AI could notice such a note.
  3. *Month-end peaks.* Three invoices run at once, but one graphics card still sets the pace. 500 in one day take a little over an hour on a 6 GB laptop card, and far longer without a graphics card. A second machine, or Gemini if allowed, shortens that.
  4. *Layouts stranger than mine.* The 24 extra test invoices were drawn for this project, so real ones will hold surprises. I expect them to be held and not booked wrongly, but many holds would cost the time this is meant to save.
  5. *Very long files.* More than 30 pages are refused and go to a person.
- **How you would find out if something was registered incorrectly**:
  1. Each record is read back straight after registration.
  2. The screen keeps comparing our records with accounting and warns if one is missing or has a different total.
  3. A person should re-check a random 5% of automatic registrations each month. It is the only way to find errors that every check missed. I have not built this.
  4. Every reading, correction and approval is kept in the history.

## 8. What you would do with another 8 hours

1. **Run it beside the current process for one real month**, with automatic registration switched off, and compare the results with what staff typed. That gives the true error rate and hold rate. My samples can't give me either, and every other decision depends on them.
2. **Login, and recognising company seals.** "Who approved this" means nothing without a login, and too many invoices would be held if seals count as handwriting.
3. **Monthly sampling and supplier history:** pick the 5% to re-check, and flag amounts that are unusual for a supplier. This comes last because it needs the data from step 1.
