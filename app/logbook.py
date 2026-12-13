"""What a person sees in the log: one line per step, and a summary when an invoice has a result."""

import logging

log = logging.getLogger("invoice-intake")

STEPS = {
    "received": "received",
    "same_file": "the same file came again, nothing to do",
    "run": "started by {actor}",
    "run_again": "started again by {actor}",
    "read": "read by {detail}",
    "split": "the file holds several invoices: {detail}",
    "read_failed": "could not be read: {detail}",
    "same_again": "read again with the same result, the registration stays as it is",
    "differs": "read differently this time, the registration stays as it is",
    "corrected": "corrected by {actor}: {detail}",
    "rechecked": "checked again",
    "confirmed": "the points above were confirmed by {actor}",
    "registered": "registered as {detail}",
    "refused": "accounting refused it: {detail}",
    "rejected": "rejected by {actor}: {detail}",
    "sent_again": "sent to accounting again: {detail}",
}


def step(doc, actor, action, detail=""):
    detail = detail[0] if isinstance(detail, tuple) else detail
    if action == "corrected":  # only which fields: a bank account does not belong in a log
        detail = ", ".join(dict.fromkeys(change.split(":")[0] for change in detail.split("; ")))
    say(doc, STEPS.get(action, action).format(actor=actor, detail=detail))


def say(doc, text):
    log.info("%s", _line(f"#{doc['id']} {doc['filename']}  {text}"))


def summary(doc):
    """Supplier, number, due date, total, time and, when it is held, every reason."""
    results = {"review": "ON HOLD, a person decides", "rejected": "REJECTED"}
    result = results.get(doc["status"]) or f"REGISTERED {'automatically' if doc['route'] == 'auto' else 'by a person'}"
    invoice = doc["invoice"]
    rows = [("Result", result)]
    if invoice and (invoice.supplier_name or invoice.invoice_number or invoice.total is not None):
        rows += [
            ("Supplier", f"{invoice.supplier_name or 'not read'} ({invoice.partner_code or 'not in the supplier list'})"),
            ("Invoice", f"{invoice.invoice_number or 'no number'}, due {invoice.due_date or 'not read'}"),
            ("Total", "not read" if invoice.total is None else f"¥{invoice.total:,} ({len(invoice.lines)} lines)"),
        ]
    if doc["status"] == "registered":
        rows.append(("Accounting", doc["accounting_id"]))
    if doc["status"] == "review":
        rows += [("Reason", finding.message) for finding in doc["findings"]]
    if doc["took"] is not None:
        rows.append(("Time", f"{doc['took']:.1f} s, {doc['pages']} page{'' if doc['pages'] == 1 else 's'}"))
    head = _line(f"---- #{doc['id']} {doc['filename']} ----")
    log.info("%s", "\n".join([head, *(f"     {name + ':':<12}{_line(text)}" for name, text in rows), "     ----"]))


def totals(docs):
    count = {}
    for doc in docs:
        count[doc["status"]] = count.get(doc["status"], 0) + 1
    names = {"registered": "registered", "review": "on hold", "rejected": "rejected", "waiting": "not run yet"}
    running = sum(count.get(s, 0) for s in ("queued", "reading", "read"))
    parts = [f"{count[s]} {name}" for s, name in names.items() if s in count] + ([f"{running} running"] if running else [])
    log.info("So far: %s", ", ".join(parts) or "no invoices")


def _line(text):
    return " ".join(str(text).split())  # a file name with a line break must not look like a log line of its own
