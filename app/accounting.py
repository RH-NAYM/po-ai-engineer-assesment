"""Client for the existing accounting system. Its specification is fixed; every constraint is handled here."""

import math

import httpx

from . import config
from .models import Invoice

TAX_CODES = {10: "T10", 8: "T08"}


class AccountingError(Exception):
    def __init__(self, code, message, details=None, message_ja=""):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details
        self.message_ja = message_ja or message


class Unreachable(AccountingError):
    def __init__(self):
        super().__init__(
            "UNREACHABLE",
            "The accounting system is not responding. Nothing is lost; try again later.",
            message_ja="会計システムから応答がありません。データは失われていません。しばらくしてからもう一度お試しください。",
        )


def api_tax(taxable, rate):
    """The API computes floor(subtotal * 0.10) in floating point. Use the same expression so we always agree."""
    return math.floor(taxable * {10: 0.10, 8: 0.08}[rate])


class AccountingClient:
    def __init__(self, url=None, api_key=None, transport=None):
        self._http = httpx.Client(
            base_url=url or config.ACCOUNTING_URL,
            headers={"X-API-Key": api_key or config.ACCOUNTING_API_KEY},
            timeout=10,
            transport=transport,
        )

    def _call(self, method, path, **kwargs):
        try:
            response = self._http.request(method, path, **kwargs)
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise Unreachable() from exc
        if not body.get("success"):
            raise AccountingError(**body["error"])
        return body["data"]

    def partners(self):
        return self._call("GET", "/partners")["partners"]

    def invoices(self):
        return self._call("GET", "/invoices")["invoices"]

    def register(self, payload):
        """Register once, then read the record back and compare it with what we sent."""
        try:
            record = self._call("POST", "/invoices", json=payload)
        except Unreachable:
            # The request may have arrived although the answer did not. Look before anyone retries.
            record = self._find(payload)
            if record is None:
                raise
        stored = self._find(payload)
        keys = ("issue_date", "due_date", "subtotal", "tax_amount", "total_amount")
        if stored is None or any(stored[k] != payload[k] for k in keys):
            raise AccountingError(
                "READ_BACK_MISMATCH",
                "The stored record differs from what was sent.",
                stored,
                "登録された内容が送信した内容と一致しません。",
            )
        return record

    def _find(self, payload):
        for record in self.invoices():
            if all(record[k] == payload[k] for k in ("partner_code", "invoice_number")):
                return record
        return None


def build_payload(invoice: Invoice) -> dict:
    return {
        "partner_code": invoice.partner_code,
        "invoice_number": invoice.invoice_number,
        "issue_date": invoice.issue_date,
        "due_date": invoice.due_date,
        "currency": "JPY",
        "lines": [_line(line) for line in invoice.lines],
        "subtotal": invoice.subtotal,
        "tax_amount": sum(t.tax for t in invoice.taxes),
        "total_amount": invoice.total,
    }


def _line(line):
    quantity, unit_price, description = line.quantity, line.unit_price, line.description
    if isinstance(quantity, float) or isinstance(unit_price, float):
        # The API takes whole numbers or null. Keep "1.5 hours" in the description instead of rounding it.
        description = f"{description} ({quantity}{line.unit} x {unit_price})"
        quantity = unit_price = None
    return {
        "description": description,
        "quantity": quantity,
        "unit": line.unit or "-",  # required by the API, sometimes blank on paper
        "unit_price": unit_price,
        "amount": line.amount,
        "tax_code": TAX_CODES[line.tax_rate],
    }
