"""Two shapes on purpose.

`Reading` is what the AI copied from the page: strings, exactly as printed.
`Invoice` is what our code made of it: real dates and numbers. The AI transcribes, code interprets,
so a conversion mistake is ours, repeatable and testable, rather than a model's guess.
"""

from typing import Literal, Optional, Union

from pydantic import BaseModel, Field


class ReadLine(BaseModel):
    description: str
    quantity: Optional[str] = None
    unit: Optional[str] = None
    unit_price: Optional[str] = None
    tax_rate: Optional[str] = None
    amount: str


class ReadTax(BaseModel):
    rate: str
    taxable: Optional[str] = None
    tax: str


class Reading(BaseModel):
    supplier_name: str
    registration_no: Optional[str] = None
    addressee: Optional[str] = None
    invoice_number: str
    issue_date: str
    due_date: str
    columns: list[str] = Field(default_factory=list)  # naming the headings first keeps cells in their column
    lines: list[ReadLine]
    subtotal: str
    taxes: list[ReadTax]
    total: str
    bank_details: Optional[str] = None
    handwriting: list[str] = Field(default_factory=list)


Number = Union[int, float]


class Line(BaseModel):
    description: str = ""
    quantity: Optional[Number] = None
    unit: str = ""
    unit_price: Optional[Number] = None
    tax_rate: Optional[int] = None
    amount: Optional[int] = None


class Tax(BaseModel):
    rate: Optional[int] = None
    taxable: Optional[int] = None
    tax: Optional[int] = None


class Invoice(BaseModel):
    supplier_name: str = ""
    registration_no: str = ""
    partner_code: Optional[str] = None
    addressee: str = ""
    invoice_number: str = ""
    issue_date: Optional[str] = None
    due_date: Optional[str] = None
    due_terms: str = ""  # set when the date was worked out from words such as 翌月末払い
    lines: list[Line] = Field(default_factory=list)
    subtotal: Optional[int] = None
    taxes: list[Tax] = Field(default_factory=list)
    total: Optional[int] = None
    bank_details: str = ""
    handwriting: list[str] = Field(default_factory=list)
    tax_included: bool = False  # the paper shows prices with tax; the lines here are converted to without


class Finding(BaseModel):
    """block: cannot be registered until the data or the master changes.
    review: a person must look and confirm; they may approve as is."""

    code: str
    level: Literal["block", "review"]
    field: str
    message: str
    message_ja: str = ""
