"""Printed supplier to partner code. The registration number is the key, the name confirms it."""

import re

from .normalize import squash

LEGAL_FORMS = re.compile(r"株式会社|有限会社|合同会社|\(株\)|\(有\)")


def _name(text):
    return LEGAL_FORMS.sub("", squash(text))


def by_name(name, partners):
    wanted = _name(name)
    for partner in partners:
        if wanted and wanted in {_name(n) for n in [partner["name"], *partner["aliases"]]}:
            return partner
    return None


def by_registration_no(number, partners):
    return next((p for p in partners if number and p["registration_no"] == number), None)
