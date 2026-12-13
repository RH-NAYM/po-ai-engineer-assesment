"""receive -> load pages -> AI reading -> checks -> register, or wait for a person."""

import hashlib
import logging
import threading

from . import config, partners
from .accounting import AccountingClient, AccountingError, Unreachable, build_payload
from .checks import Context, run_checks
from .loader import UnreadableFile, load_pages
from .models import Finding, Invoice
from .normalize import to_invoice
from .readers import ReaderError, choose_reader
from .store import Store

log = logging.getLogger("invoice-intake")


class NotAllowed(Exception):
    pass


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
        self._wake = threading.Event()

    # -- intake -------------------------------------------------------------------------------------------

    def receive(self, filename, data, actor="system"):
        """Returns (document, is_new)."""
        sha256 = hashlib.sha256(data).hexdigest()
        (self.files / sha256).write_bytes(data)
        doc_id = self.store.add(filename, sha256)
        if doc_id is None:
            existing = self.store.by_hash(sha256)
            if existing["filename"] != filename:
                self.store.log(existing["id"], actor, "Same file received again", filename)
            return existing, False
        self.store.log(doc_id, actor, "Received", filename)
        self._wake.set()
        return self.store.get(doc_id), True

    def receive_folder(self, folder):
        for path in sorted(folder.glob("*")):
            if path.suffix.lower() in {".pdf", ".jpg", ".jpeg", ".png"}:
                self.receive(path.name, path.read_bytes())

    def run_forever(self):
        while True:
            if not self.process_next():
                self._wake.wait(timeout=5)
                self._wake.clear()

    def process_next(self):
        doc = self.store.next_queued()
        if doc is None:
            return False
        try:
            self._read(doc)
        except Exception as exc:  # one bad file must never stop the queue
            log.exception("document %s failed", doc["id"])
            self._read_failed(doc, f"Unexpected error: {type(exc).__name__}")
        return True

    def _read(self, doc):
        doc_id = doc["id"]
        self.store.update(doc_id, status="reading")
        try:
            pages = load_pages((self.files / doc["sha256"]).read_bytes())
            for number, page in enumerate(pages, 1):
                page.image.save(self.images / f"{doc_id}-{number}.jpg", "JPEG", quality=88)
            self.store.update(
                doc_id,
                pages=len(pages),
                page_text="\n".join(p.text for p in pages),
                has_ink=int(any(p.has_ink for p in pages)),
            )
            result = self._ask_reader([p.image for p in pages], doc["sha256"])
        except (UnreadableFile, ReaderError) as exc:
            self._read_failed(doc, str(exc))
            return
        invoice = to_invoice(result.reading)
        try:
            self._match_partner(invoice)
        except AccountingError:
            pass  # check() reports that accounting is down
        self.store.update(
            doc_id,
            reader=result.reader,
            seconds=result.seconds,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            original=invoice,
            invoice=invoice,
        )
        self.store.log(doc_id, "AI", "Read the invoice", f"{result.reader}, {result.seconds:.0f} s")
        with self._register_lock:
            findings = self.check(doc_id)
            if not findings and config.AUTO_REGISTER:
                self._register(doc_id, actor="system", route="auto")

    def _ask_reader(self, images, sha256):
        try:
            return self.reader.read(images, sha256)
        except ReaderError:
            return self.reader.read(images, sha256)

    def _read_failed(self, doc, reason):
        """The person still gets the image and an empty form, so the invoice is not lost."""
        finding = Finding(code="READ_FAILED", level="block", field="file", message=f"{reason}. Type it in, or reject it.")
        self.store.update(doc["id"], status="review", original=None, invoice=Invoice(), findings=[finding])
        self.store.log(doc["id"], "system", "Could not be read", reason)

    def _match_partner(self, invoice):
        master = self.accounting.partners()
        found = partners.by_registration_no(invoice.registration_no, master) or partners.by_name(
            invoice.supplier_name, master
        )
        invoice.partner_code = found["partner_code"] if found else None

    # -- checks and registration --------------------------------------------------------------------------

    def check(self, doc_id):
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
        self.store.update(doc_id, status="review", findings=findings)
        return findings

    def _register(self, doc_id, actor, route):
        doc = self.store.get(doc_id)
        try:
            record = self.accounting.register(build_payload(doc["invoice"]))
        except AccountingError as exc:
            self.store.update(doc_id, status="review", findings=[*doc["findings"], _api_finding(exc)])
            self.store.log(doc_id, "accounting", f"Refused: {exc.code}", exc.message)
            return False
        self.store.update(doc_id, status="registered", route=route, accounting_id=record["accounting_id"])
        self.store.log(doc_id, actor, "Registered", f"{record['accounting_id']}, read back and compared")
        return True

    # -- what a person can do -----------------------------------------------------------------------------

    def _in_review(self, doc_id):
        doc = self.store.get(doc_id)
        if doc is None:
            raise KeyError(doc_id)
        if doc["status"] != "review":
            raise NotAllowed(f"This invoice is {doc['status']} and can no longer be changed.")
        return doc

    def correct(self, doc_id, invoice: Invoice, actor):
        with self._register_lock:
            before = self._in_review(doc_id)["invoice"]
            changes = _changes(before, invoice)
            if changes:
                self.store.update(doc_id, invoice=invoice)
                self.store.log(doc_id, actor, "Corrected", "; ".join(changes))
            self.check(doc_id)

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
            self.store.log(doc_id, actor, "Checked again")

    def approve(self, doc_id, confirmed, actor):
        """`confirmed` holds the messages the person ticked. All current findings must be among them, so
        nobody approves something that changed after they looked."""
        with self._register_lock:
            self._in_review(doc_id)
            findings = self.check(doc_id)
            if any(f.level == "block" for f in findings):
                raise NotAllowed("There are still problems that must be fixed first.")
            if any(f.message not in confirmed for f in findings):
                raise NotAllowed("Please confirm every point before approving.")
            if findings:
                self.store.log(doc_id, actor, "Confirmed", " | ".join(f.message for f in findings))
            if not self._register(doc_id, actor, route="person"):
                raise NotAllowed(self.store.get(doc_id)["findings"][-1].message)

    def reject(self, doc_id, reason, actor):
        with self._register_lock:
            self._in_review(doc_id)
            self.store.update(doc_id, status="rejected")
            self.store.log(doc_id, actor, "Rejected", reason)

    def missing_in_accounting(self):
        """Documents we marked registered that accounting does not have, or holds with another total."""
        records = {r["accounting_id"]: r for r in self.accounting.invoices()}
        missing = []
        for doc in self.store.all():
            if doc["status"] == "registered":
                record, invoice = records.get(doc["accounting_id"]), doc["invoice"]
                if (
                    record is None
                    or record["invoice_number"] != invoice.invoice_number
                    or record["total_amount"] != invoice.total
                ):
                    missing.append(doc["id"])
        return missing


def _api_finding(exc):
    level = "block"
    if isinstance(exc, Unreachable):
        return Finding(code="UNREACHABLE", level=level, field="accounting", message=exc.message)
    return Finding(code=exc.code, level=level, field="accounting", message=f"Accounting refused it: {exc.message}")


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
