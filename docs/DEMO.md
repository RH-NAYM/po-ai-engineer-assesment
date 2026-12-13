# Demo script (under 3 minutes)

Before recording: run `./run.sh` and wait until nothing is listed under "Being read" (about 4 to 5 minutes live).

| Time | Show | Say |
|---|---|---|
| 0:00 | The full screen | "The client wants less typing and no double payments. So this sorts invoices: clean ones register themselves, doubtful ones come to a person with the reason. Of 12 samples, 7 went through and 5 are waiting." |
| 0:25 | Open a finished invoice: ¥1,560,988 | "Two pages, 26 rows, read by a model on this laptop. The sums match, a second reader confirmed every number, and it was read back from accounting." |
| 0:45 | ¥118,936 (handwriting) | "Someone wrote: changed to 3/15. The AI misread it. Every model I tried did. So the AI never decides this." Change the due date to 2026-03-15, press *Check changes*, tick the point, press *Register in accounting*. |
| 1:25 | Open *History* | "The change, who confirmed it, and the accounting number are all recorded." |
| 1:35 | ¥334,400 (duplicate) | "This is the double payment the CEO worried about: a scan of an invoice we already had as a PDF. It was never sent." Press *Reject*. |
| 1:55 | ¥147,497 (total) | "The supplier's total is one yen off. Accounting would refuse it, so a person agrees the amount first." |
| 2:15 | ¥214,280 (unknown supplier) | "Not in the supplier master. We don't guess. Once it is added, Check again picks it up." |
| 2:30 | Section 5 of `SUBMISSION.md` | "I also damaged 24 copies of the samples. No wrong amount got through. When reading gets worse, more invoices are held." |

## Screenshots

| File | Shows |
|---|---|
| `1-handwritten-due-date.png` | A held invoice: the page beside the fields, the reason on top |
| `2-after-registration.png` | The same invoice after a person changed the date, with its history |
| `3-total-off-by-one-yen.png` | A supplier's total that does not add up |
| `4-unknown-supplier.png` | A supplier missing from the master |
| `5-duplicate.png` | A scan of an invoice already registered |
| `6-automatic.png` | An invoice registered without a person |
