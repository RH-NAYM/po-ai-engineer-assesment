"""receive -> load pages -> AI reading -> checks -> register, or wait for a person."""

import hashlib
import logging
import re
import threading
from datetime import datetime, timezone

from . import config, logbook, partners
from .accounting import AccountingClient, AccountingError, Unreachable, build_payload
from .checks import Context, run_checks
from .loader import SUFFIXES, UnreadableFile, load_pages
from .models import Finding, Invoice
from .normalize import exact_names, squash, to_invoice
from .readers import ReaderError, choose_reader
from .store import Store, now

log = logging.getLogger("invoice-intake")


class NotAllowed(Exception):
    def __init__(self, english, japanese):
        super().__init__(english)
        self.english, self.japanese = english, japanese


STATUS_JA = {"registered": "登録済み", "rejected": "却下済み"}


class Pipeline:
    def __init__(self, data_dir=None, accounting=None, reader=None):
        self.data_dir = data_dir or config.DATA_DIR
        self.files, self.images = self.data_dir / "files", self.data_dir / "pages"
        for folder in (self.files, self.images):
            folder.mkdir(parents=True, exist_ok=True)
        self.store = Store(self.data_dir / "intake.db")
        self.accounting = accounting or AccountingClient()
        self.reader = reader or choose_reader()
        # Checking for duplicates and registering must not interleave between two invoices
        self._register_lock = threading.RLock()
        self._preview_lock = threading.Lock()
        self._wake = threading.Event()
        self._decide()  # readings finished just before the last stop

    def _log(self, doc_id, actor, action, detail=""):
        self.store.log(doc_id, actor, action, detail)
        logbook.step(self.store.get(doc_id), actor, action, detail)

    def _summarise(self, doc_id):
        logbook.summary(self.store.get(doc_id))
        logbook.totals(self.store.all())

    # -- intake -------------------------------------------------------------------------------------------

    def receive(self, filename, data, actor="system"):
        """Returns (document, is_new)."""
        sha256 = hashlib.sha256(data).hexdigest()
        (self.files / sha256).write_bytes(data)
        doc_id = self.store.add(filename, sha256, status="queued" if config.AUTO_RUN else "waiting")
        if doc_id is None:
            existing = self.store.by_hash(sha256)
            if existing["filename"] != filename:
                self._log(existing["id"], actor, "same_file", filename)
            return existing, False
        self._log(doc_id, actor, "received", filename)
        self._wake.set()
        return self.store.get(doc_id), True

    def receive_folder(self, folder):
        for path in sorted(folder.glob("*")):
            if path.suffix.lower() in SUFFIXES:
                self.receive(path.name, path.read_bytes())

    def run(self, doc_id, actor):
        """Process one invoice now, for the first time or again."""
        with self._register_lock:
            doc = self.store.get(doc_id)
            if doc is None:
                raise KeyError(doc_id)
            if doc["status"] in ("queued", "reading", "read"):
                raise NotAllowed("This invoice is already running.", "この請求書はすでに処理中です。")
            # A registered invoice is only compared, never booked twice. One a person had to decide on, or rejected,
            # goes back to a person even if it looks clean this time.
            again = ""
            if doc["status"] == "registered":
                again = "registered"
            elif doc["status"] == "rejected" or {f.code for f in doc["findings"]} - {"READ_FAILED", "UNREACHABLE"}:
                again = "person"
            if not self.store.request_run(doc_id, again, config.MAX_RUNNING):
                n = config.MAX_RUNNING
                raise NotAllowed(
                    f"{n} invoices are already running, which is the most at one time. "
                    "This one was not started. Run it when one of them has finished.",
                    f"同時に処理できるのは{n}件までです。この請求書は開始していません。"
                    "処理中の請求書が終わってから、もう一度実行してください。",
                )
            self._log(doc_id, actor, "run" if doc["status"] == "waiting" else "run_again")
        self._wake.set()

    def start_workers(self):
        for _ in range(config.MAX_RUNNING):
            threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        while True:
            if not self.process_next():
                self._wake.wait(timeout=5)
                self._wake.clear()

    def process_next(self):
        doc = self.store.claim_next()
        if doc is None:
            return False
        try:
            self._read(doc)
        except Exception as exc:  # one bad file must never stop the queue
            log.exception("document %s failed", doc["id"])
            self._read_failed(doc, f"Unexpected error: {type(exc).__name__}")
        self._decide()
        return True

    def _decide(self):
        """Reading runs in parallel, deciding one at a time. When invoices start by themselves, each also waits until all
        earlier ones are read. Otherwise a quick scan could be registered before the slower original, and the original
        be called the duplicate. When a person presses Run they want that result, so there it does not wait; whichever
        copy comes second is held either way."""
        with self._register_lock:
            for doc in self.store.all():
                if doc["status"] in ("queued", "reading") and config.AUTO_RUN:
                    return
                if doc["status"] == "read":
                    self._finish(doc["id"])
                    alone = config.AUTO_REGISTER and doc["again"] != "person"
                    if not self.check(doc["id"], clean_status="read" if alone else "review") and alone:
                        self._register(doc["id"], actor="system", route="auto")
                    self._summarise(doc["id"])

    def _finish(self, doc_id):
        started = datetime.fromisoformat(self.store.get(doc_id)["started"] or now())
        self.store.update(doc_id, took=round((datetime.now(timezone.utc) - started).total_seconds(), 1))

    def _read(self, doc):
        file_hash = doc["sha256"].split("#")[0]
        # Running one of several invoices in a file again must leave the others alone
        one_of_several = doc["invoice"] is not None and self.store.by_hash(f"{file_hash}#2") is not None
        try:
            pages = load_pages((self.files / file_hash).read_bytes())
            if not one_of_several:
                self._keep_pages(doc["id"], pages)
            # A blank back page has nothing to read, and a model asked about nothing may invent something
            written = [p for p in pages if p.text.strip()] or pages
            count = "1 page" if len(written) == 1 else f"{len(written)} pages"
            logbook.say(doc, f"{count} opened, waiting for the reader")
            result = self._ask_reader([p.image for p in written], file_hash)
        except (UnreadableFile, ReaderError) as exc:
            self._read_failed(doc, str(exc))
            return
        parts = result.parts or [(result.reading, list(range(len(written))))]
        if one_of_several:
            number = int((doc["sha256"].split("#") + ["1"])[1])
            same = [r for r, _ in parts if squash(r.invoice_number) == squash(doc["invoice"].invoice_number)]
            self._keep_reading(doc["id"], same[0] if same else parts[min(number, len(parts)) - 1][0], result)
            return
        ids = [doc["id"], *(self._extra_document(doc, n, len(parts)) for n in range(2, len(parts) + 1))]
        # The first invoice last: should we stop halfway, the file is read again and nothing is lost
        for number in range(len(parts), 0, -1):
            doc_id, (reading, indexes) = ids[number - 1], parts[number - 1]
            if len(parts) > 1:
                self._keep_pages(doc_id, [written[i] for i in indexes])
                self._log(doc_id, "system", "split", f"{doc['filename']}: {number} / {len(parts)}")
            self._keep_reading(doc_id, reading, result)

    def _extra_document(self, doc, number, count):
        key = f"{doc['sha256']}#{number}"
        doc_id = self.store.add(f"{doc['filename']} ({number}/{count})", key, status="reading")
        return doc_id or self.store.by_hash(key)["id"]

    def preview(self, doc_id):
        """The pages of an invoice nobody has run yet, made when someone first looks at it."""
        with self._preview_lock:
            doc = self.store.get(doc_id)
            if doc is None or doc["status"] != "waiting" or doc["pages"]:
                return
            try:
                pages = load_pages((self.files / doc["sha256"]).read_bytes(), preview=True)
            except UnreadableFile:
                return  # running it says why
            self._save_images(doc_id, pages)
            self.store.update(doc_id, pages=len(pages))

    def _save_images(self, doc_id, pages):
        for number, page in enumerate(pages, 1):
            page.image.save(self.images / f"{doc_id}-{number}.jpg", "JPEG", quality=88)
        thumbnail = pages[0].image.copy()
        thumbnail.thumbnail((200, 280))
        thumbnail.save(self.images / f"{doc_id}-thumb.jpg", "JPEG", quality=80)

    def _keep_pages(self, doc_id, pages):
        self._save_images(doc_id, pages)
        self.store.update(
            doc_id,
            pages=len(pages),
            page_text="\n".join(p.text for p in pages),
            has_ink=int(any(p.has_ink for p in pages)),
        )

    def _keep_reading(self, doc_id, reading, result):
        invoice = to_invoice(reading)
        page_text = self.store.get(doc_id)["page_text"]
        if "\t" in page_text:  # text inside a digital PDF is print, whatever the model makes of it
            invoice.handwriting = [note for note in invoice.handwriting if squash(note) not in squash(page_text)]
            exact_names(invoice, page_text)
        if not invoice.registration_no:  # only suppliers print one, so a single number on the pages is theirs
            cells = re.split(r"[\t\n]", page_text)
            printed = {n for cell in cells for n in re.findall(r"T\d{13}(?!\d)", squash(cell))}
            invoice.registration_no = printed.pop() if len(printed) == 1 else ""
        try:
            self._not_ourselves(invoice, page_text)
            self._match_partner(invoice)
        except AccountingError:
            pass  # check() reports that accounting is down
        self._log(doc_id, "AI", "read", f"{result.reader}, {result.seconds:.0f} s")
        doc = self.store.get(doc_id)
        if doc["again"] == "registered":
            self._compare(doc, invoice)
            return
        if not doc["started"]:  # a further invoice from the same file started with the first
            parent = self.store.by_hash(doc["sha256"].split("#")[0])
            self.store.update(doc_id, started=parent["started"])
        self.store.update(
            doc_id,
            status="read",
            reader=result.reader,
            seconds=result.seconds,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            original=invoice,
            invoice=invoice,
        )

    def _compare(self, doc, invoice):
        """A registered invoice read again: say whether the AI still reads the same, and change nothing."""
        first = doc["original"]
        changes = _changes(first, invoice.model_copy(update={"partner_code": first.partner_code})) if first else []
        # The addressee with or without the department and 御中 is the same company: noted in the history, no warning
        ours = squash(config.OUR_COMPANY) in squash(invoice.addressee)
        same = all(change.startswith("addressee:") and ours for change in changes)
        self._finish(doc["id"])
        self.store.update(doc["id"], status="registered", rerun={"same": same, "failed": False})
        self._log(doc["id"], "system", "same_again" if same else "differs", "; ".join(changes))

    def _ask_reader(self, images, sha256):
        try:
            return self.reader.read(images, sha256)
        except ReaderError:
            return self.reader.read(images, sha256)

    def _read_failed(self, doc, reason):
        """The person still gets the image and an empty form, so the invoice is not lost."""
        finding = Finding(
            code="READ_FAILED",
            level="block",
            field="file",
            message=f"This file could not be read ({reason}). Type in the details, or reject it.",
            message_ja=f"このファイルを読み取れませんでした（{reason}）。内容を入力するか、却下してください。",
        )
        self._finish(doc["id"])
        if doc["again"] == "registered":
            self.store.update(doc["id"], status="registered", rerun={"same": False, "failed": True})
            self._log(doc["id"], "system", "read_failed", reason)
            return
        self.store.update(doc["id"], status="review", original=None, invoice=Invoice(), findings=[finding])
        self._log(doc["id"], "system", "read_failed", reason)
        self._summarise(doc["id"])

    def _not_ourselves(self, invoice, page_text):
        """Some layouts make the model take us, the customer, for the supplier. We never bill ourselves."""
        us = squash(config.OUR_COMPANY)
        if us not in squash(invoice.supplier_name):
            return
        if us in squash(invoice.addressee) or not invoice.addressee:
            invoice.supplier_name, invoice.addressee = "", invoice.addressee or invoice.supplier_name
        else:  # the two were swapped
            invoice.supplier_name, invoice.addressee = invoice.addressee, invoice.supplier_name
            return
        # The owner of the registration number, if the second reader also sees that name on the page
        owner = partners.by_registration_no(invoice.registration_no, self.accounting.partners())
        if owner and squash(owner["name"]) in squash(page_text):
            invoice.supplier_name = owner["name"]

    def _match_partner(self, invoice):
        master = self.accounting.partners()
        found = partners.by_registration_no(invoice.registration_no, master) or partners.by_name(
            invoice.supplier_name, master
        )
        invoice.partner_code = found["partner_code"] if found else None

    # -- checks and registration --------------------------------------------------------------------------

    def check(self, doc_id, clean_status="review"):
        doc = self.store.get(doc_id)
        try:
            context = Context(
                partners=self.accounting.partners(),
                registered=self.accounting.invoices(),
                earlier=[
                    (d["id"], d["invoice"])
                    for d in self.store.all()
                    if d["invoice"] and d["status"] != "rejected"
                    and (d["id"] < doc_id or d["status"] == "registered") and d["id"] != doc_id
                ],
                page_text=doc["page_text"],
                has_ink=bool(doc["has_ink"]),
                original=doc["original"],
            )
            findings = run_checks(doc["invoice"], context)
        except AccountingError as exc:
            findings = [_api_finding(exc)]
        self.store.update(doc_id, status="review" if findings else clean_status, findings=findings)
        return findings

    def _register(self, doc_id, actor, route):
        doc = self.store.get(doc_id)
        try:
            record = self.accounting.register(build_payload(doc["invoice"]))
        except AccountingError as exc:
            self.store.update(doc_id, status="review", findings=[*doc["findings"], _api_finding(exc)])
            self._log(doc_id, "accounting", "refused", (exc.message, exc.message_ja))
            return False
        self.store.update(doc_id, status="registered", route=route, accounting_id=record["accounting_id"])
        self._log(doc_id, actor, "registered", record["accounting_id"])
        return True

    # -- what a person can do -----------------------------------------------------------------------------

    def _in_review(self, doc_id):
        doc = self.store.get(doc_id)
        if doc is None:
            raise KeyError(doc_id)
        if doc["status"] != "review":
            raise NotAllowed(
                f"This invoice is already {doc['status']} and can no longer be changed.",
                f"この請求書は{STATUS_JA.get(doc['status'], '処理中')}のため、変更できません。",
            )
        return doc

    def correct(self, doc_id, invoice: Invoice, actor):
        with self._register_lock:
            before = self._in_review(doc_id)["invoice"]
            changes = _changes(before, invoice)
            if changes:
                self.store.update(doc_id, invoice=invoice)
                self._log(doc_id, actor, "corrected", "; ".join(changes))
            self.check(doc_id)
            self._summarise(doc_id)

    def recheck(self, doc_id, actor):
        """For when something outside the invoice changed, such as a supplier added to the master."""
        with self._register_lock:
            invoice = self._in_review(doc_id)["invoice"]
            if invoice.partner_code is None:
                try:
                    self._match_partner(invoice)
                    self.store.update(doc_id, invoice=invoice)
                except AccountingError:
                    pass
            self.check(doc_id)
            self._log(doc_id, actor, "rechecked")
            self._summarise(doc_id)

    def approve(self, doc_id, confirmed, actor):
        """`confirmed` holds the messages the person ticked. All current findings must be among them, so
        nobody approves something that changed after they looked."""
        with self._register_lock:
            self._in_review(doc_id)
            findings = self.check(doc_id)
            if any(f.level == "block" for f in findings):
                raise NotAllowed(
                    "There are still problems that must be fixed first.", "先に解決が必要な問題が残っています。"
                )
            if any(f.message not in confirmed for f in findings):
                raise NotAllowed(
                    "Please confirm every point before registering.", "登録する前に、すべての項目を確認してください。"
                )
            if findings:
                pair = (" / ".join(f.message for f in findings), " / ".join(f.message_ja for f in findings))
                self._log(doc_id, actor, "confirmed", pair)
            if not self._register(doc_id, actor, route="person"):
                refusal = self.store.get(doc_id)["findings"][-1]
                raise NotAllowed(refusal.message, refusal.message_ja)
            self._summarise(doc_id)

    def reject(self, doc_id, reason, actor):
        with self._register_lock:
            self._in_review(doc_id)
            self.store.update(doc_id, status="rejected")
            self._log(doc_id, actor, "rejected", reason)
            self._summarise(doc_id)

    def missing_in_accounting(self):
        """Documents we marked registered that accounting does not have, or holds with another total."""
        totals = {(r["partner_code"], r["invoice_number"]): r["total_amount"] for r in self.accounting.invoices()}
        return [
            doc["id"]
            for doc in self.store.all()
            if doc["status"] == "registered"
            and totals.get((doc["invoice"].partner_code, doc["invoice"].invoice_number)) != doc["invoice"].total
        ]

    def send_again(self, actor):
        """Put back what accounting lost. Never automatic against a real system: someone may have removed it on
        purpose. An invoice that is there with another total is refused by the API as a duplicate and stays listed."""
        with self._register_lock:
            for doc_id in self.missing_in_accounting():
                try:
                    record = self.accounting.register(build_payload(self.store.get(doc_id)["invoice"]))
                except AccountingError as exc:
                    self._log(doc_id, "accounting", "refused", (exc.message, exc.message_ja))
                    continue
                self.store.update(doc_id, accounting_id=record["accounting_id"])
                self._log(doc_id, actor, "sent_again", record["accounting_id"])


def _api_finding(exc):
    if isinstance(exc, Unreachable):
        return Finding(
            code=exc.code, level="block", field="accounting", message=exc.message, message_ja=exc.message_ja
        )
    return Finding(
        code=exc.code,
        level="block",
        field="accounting",
        message=f"Accounting refused it: {exc.message}",
        message_ja=f"会計システムに拒否されました：{exc.message_ja}",
    )


def _changes(before, after):
    old, new = before.model_dump(), after.model_dump()
    changes = []
    for key in old:
        if old[key] == new[key]:
            continue
        if isinstance(old[key], list) and len(old[key]) == len(new[key]) and key != "handwriting":
            for i, (a, b) in enumerate(zip(old[key], new[key])):
                changes += [f"{key} {i + 1} {k}: {a[k]} -> {b[k]}" for k in a if a[k] != b[k]]
        elif isinstance(old[key], list) and key != "handwriting":
            changes.append(f"{key}: {len(old[key])} rows -> {len(new[key])} rows")
        else:
            changes.append(f"{key}: {old[key]} -> {new[key]}")
    return changes
