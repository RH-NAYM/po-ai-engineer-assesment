# Demo script (under 3 minutes)

Before recording: run `./run.sh --fresh`, press the play button on every invoice except 11 and 12, three at a time, and
wait until the headline says "5 invoices need your decision" (about 2 minutes with the local model). Have `samples/new_invoice.pdf` and `samples/formats/12_two_invoices.pdf` ready to drag.

| Time | Show | Say |
|---|---|---|
| 0:00 | The first page | "The client wants less typing and no double payments. This tool sorts the invoices. Clean ones are registered automatically, and doubtful ones go to a person with the reason. Of the 12 samples, 7 go through and 5 need a person." |
| 0:20 | Drag both files onto the page. Press play on both, then on 12 and 11. The last one shows the warning | "Anyone can add an invoice, in any layout. One of these files holds two invoices. Press play and a model on this laptop reads it, so nothing leaves the building. Three run at a time; a fourth has to wait." |
| 0:35 | Open ¥118,936 (handwriting) | "Someone wrote: changed to 3/15. The AI misread it, and so did every other model I tried, so a person decides this." Change the due date to 2026-03-15, press *Check changes*, tick the point, press *Register in accounting*. |
| 1:10 | Open *History* | "The change, who confirmed it, and the accounting number are all recorded." |
| 1:20 | *All invoices*: the new files | "Meanwhile they passed every check and registered themselves. The file with two invoices became two entries." |
| 1:30 | Switch to 日本語, open ¥334,400 (duplicate) | "Staff work in Japanese. This is the double payment the CEO worried about: a scan of an invoice we already had as a PDF. It was never sent." Press 却下. |
| 1:55 | Switch to English, open ¥147,497 (total) | "The supplier's total is one yen off. Accounting would refuse it, so a person agrees the amount first." |
| 2:10 | ¥214,280 (unknown supplier) | "This supplier isn't in the list, and the system doesn't guess. Once someone adds it, Check again finds it." |
| 2:25 | Section 5 of `SUBMISSION.md` | "I also damaged 24 copies of the samples. No wrong amount, date or supplier got through. When reading gets worse, more invoices are held." |

## Screenshots

| File | Shows |
|---|---|
| `1-home.png` | What needs a decision, and everything received |
| `2-home-japanese.png` | The same page in Japanese |
| `3-handwritten-due-date.png` | A held invoice: the page beside the fields, the reason on top |
| `4-after-registration.png` | The same invoice after a person changed the date, with its history |
| `5-total-off-by-one-yen.png` | A supplier's total that does not add up |
| `6-unknown-supplier.png` | A supplier missing from the master |
| `7-duplicate-japanese.png` | A scan of an invoice already registered, in Japanese |
| `8-upload.png` | Four files added by hand: a new invoice, a rescan, a broken file, and one added before |
| `9-run-limit.png` | Three invoices running, and the warning when a fourth is started |
| `10-preview-zoom.png` | An invoice nobody has run yet: the file can be read, zoomed and moved |
