"""Minimal reader for the fields of a Nacha-format file this package needs.

Positions are from Nacha's public ACH Guide for Developers
(achdevguide.nacha.org): Company/Batch Header (record type 5) and Entry
Detail (record type 6). Only the fields the linter reads are extracted; this
is not a full file validator.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

RECORD_LEN = 94

DEBIT_CODES = frozenset({"27", "28", "29", "37", "38", "39"})
CREDIT_CODES = frozenset({"22", "23", "24", "32", "33", "34"})
PRENOTE_CODES = frozenset({"23", "28", "33", "38"})


class FormatError(ValueError):
    pass


@dataclass(frozen=True)
class BatchHeader:
    line: int
    service_class: str
    company_name: str
    company_id: str
    sec_code: str
    description: str
    descriptive_date: str
    effective_date: str


@dataclass(frozen=True)
class EntryRecord:
    line: int
    batch: BatchHeader
    transaction_code: str
    rdfi: str
    amount_cents: int
    individual_id: str
    individual_name: str
    discretionary: str  # positions 77-78: Discretionary Data or Payment Type Code
    addenda: str
    trace: str

    @property
    def is_debit(self) -> bool:
        return self.transaction_code in DEBIT_CODES

    @property
    def is_prenote(self) -> bool:
        return self.transaction_code in PRENOTE_CODES


def _f(rec: str, a: int, b: int) -> str:
    """1-based inclusive positions, as the guide writes them."""
    return rec[a - 1 : b]


def parse_header(rec: str, line: int) -> BatchHeader:
    return BatchHeader(
        line=line,
        service_class=_f(rec, 2, 4),
        company_name=_f(rec, 5, 20).rstrip(),
        company_id=_f(rec, 41, 50).strip(),
        sec_code=_f(rec, 51, 53),
        description=_f(rec, 54, 63),
        descriptive_date=_f(rec, 64, 69),
        effective_date=_f(rec, 70, 75),
    )


def parse_entry(rec: str, line: int, batch: BatchHeader) -> EntryRecord:
    amount = _f(rec, 30, 39)
    if not amount.isdigit():
        raise FormatError(f"line {line}: amount is not numeric")
    return EntryRecord(
        line=line,
        batch=batch,
        transaction_code=_f(rec, 2, 3),
        rdfi=_f(rec, 4, 12),
        amount_cents=int(amount),
        individual_id=_f(rec, 40, 54).rstrip(),
        individual_name=_f(rec, 55, 76).rstrip(),
        discretionary=_f(rec, 77, 78),
        addenda=_f(rec, 79, 79),
        trace=_f(rec, 80, 94),
    )


def read(lines: Iterable[str]) -> Iterator[EntryRecord | BatchHeader]:
    """Yield batch headers and entries in file order. Other records are skipped."""
    batch: BatchHeader | None = None
    for i, raw in enumerate(lines, 1):
        rec = raw.rstrip("\r\n")
        if not rec or set(rec) == {"9"}:
            continue  # blocking filler
        if len(rec) != RECORD_LEN:
            raise FormatError(f"line {i}: record is {len(rec)} characters, expected {RECORD_LEN}")
        kind = rec[0]
        if kind == "5":
            batch = parse_header(rec, i)
            yield batch
        elif kind == "6":
            if batch is None:
                raise FormatError(f"line {i}: entry before any batch header")
            yield parse_entry(rec, i, batch)
        elif kind == "8":
            batch = None


def build_header(
    *,
    company_name: str,
    company_id: str,
    sec_code: str,
    description: str,
    effective_date: str = "261102",
    service_class: str = "225",
    odfi: str = "09100001",
    batch_number: int = 1,
) -> str:
    """A batch header record, for tests and examples."""
    rec = (
        "5"
        + service_class[:3].rjust(3, "0")
        + company_name[:16].ljust(16)
        + " " * 20
        + company_id[:10].ljust(10)
        + sec_code[:3].ljust(3)
        + description[:10].ljust(10)
        + " " * 6
        + effective_date[:6].ljust(6)
        + "   "
        + "1"
        + odfi[:8].ljust(8)
        + str(batch_number).rjust(7, "0")
    )
    assert len(rec) == RECORD_LEN
    return rec


def build_entry(
    *,
    transaction_code: str = "27",
    rdfi: str = "091000019",
    account: str = "000123456789",
    amount_cents: int,
    individual_id: str = "",
    individual_name: str,
    discretionary: str = "  ",
    trace: str = "091000010000001",
) -> str:
    """An entry detail record, for tests and examples."""
    rec = (
        "6"
        + transaction_code[:2]
        + rdfi[:9].rjust(9, "0")
        + account[:17].ljust(17)
        + str(amount_cents).rjust(10, "0")
        + individual_id[:15].ljust(15)
        + individual_name[:22].ljust(22)
        + discretionary[:2].ljust(2)
        + "0"
        + trace[:15].rjust(15, "0")
    )
    assert len(rec) == RECORD_LEN
    return rec
