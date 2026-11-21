from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from wsudreview import Case, InputError
from wsudreview.model import parse_date, parse_ts

from .conftest import minimal_case


def test_wallet_case_parses(wallet_case: dict[str, Any]) -> None:
    c = Case.from_dict(wallet_case)
    assert c.claim.entry.amount_cents == 480000
    assert c.claim.entry.sec_code == "WEB"
    assert len(c.ach) == 3
    assert [e.at for e in c.events] == sorted(e.at for e in c.events)
    assert c.account.first_deposit == dt.date(2026, 9, 15)


def test_timestamps_get_utc_when_naive() -> None:
    assert parse_ts("2026-10-01T10:00:00", "x").tzinfo is dt.UTC
    assert parse_ts("2026-10-01T10:00:00Z", "x").utcoffset() == dt.timedelta(0)
    assert parse_ts(dt.date(2026, 1, 2), "x").tzinfo is dt.UTC


def test_parse_date_accepts_timestamp_prefix() -> None:
    assert parse_date("2026-10-01T23:00:00Z", "x") == dt.date(2026, 10, 1)


@pytest.mark.parametrize("bad", [5, None, "2026-13-01", "soon"])
def test_parse_date_errors_name_the_field(bad: Any) -> None:
    with pytest.raises(InputError, match="where"):
        parse_date(bad, "where")


def test_amount_must_be_int_cents() -> None:
    c = minimal_case()
    c["claim"]["entry"]["amount_cents"] = 50.0
    with pytest.raises(InputError, match="cents"):
        Case.from_dict(c)
    c["claim"]["entry"]["amount_cents"] = True
    with pytest.raises(InputError, match="cents"):
        Case.from_dict(c)


def test_claim_entry_must_be_debit() -> None:
    c = minimal_case()
    c["claim"]["entry"]["direction"] = "credit"
    with pytest.raises(InputError, match="debit"):
        Case.from_dict(c)


def test_bad_reason_and_kind() -> None:
    with pytest.raises(InputError, match="reason"):
        Case.from_dict(minimal_case(reason="buyer_remorse"))
    c = minimal_case()
    c["history"] = [{"kind": "telepathy", "at": "2026-09-01"}]
    with pytest.raises(InputError, match="unknown kind"):
        Case.from_dict(c)


def test_claim_before_settlement_rejected() -> None:
    with pytest.raises(InputError, match="before the entry settled"):
        Case.from_dict(minimal_case(received="2026-08-01"))


def test_missing_holder_names() -> None:
    c = minimal_case()
    c["account"]["holder_names"] = []
    with pytest.raises(InputError, match="holder_names"):
        Case.from_dict(c)


def test_history_must_be_list_of_objects() -> None:
    c = minimal_case()
    c["history"] = "nope"
    with pytest.raises(InputError):
        Case.from_dict(c)
    c["history"] = [1]
    with pytest.raises(InputError, match="object"):
        Case.from_dict(c)
