from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from wsudreview import Codec, lint_description, lint_file, lint_indicators
from wsudreview.ach import RECORD_LEN, FormatError, build_entry, build_header, read
from wsudreview.lint import PROPOSAL_NOTE

EX = Path(__file__).resolve().parents[1] / "examples"


def rule_codes(findings: list) -> set[str]:  # type: ignore[type-arg]
    return {f.code for f in findings if f.kind == "rule"}


def prop_codes(findings: list) -> set[str]:  # type: ignore[type-arg]
    return {f.code for f in findings if f.kind == "proposal"}


def test_header_and_entry_positions() -> None:
    h = build_header(
        company_name="ZEPHYR WALLET", company_id="9876543210", sec_code="WEB", description="ADD FUNDS"
    )
    e = build_entry(amount_cents=12345, individual_name="JORDAN Q SAMPLE", discretionary="RD")
    assert len(h) == len(e) == RECORD_LEN
    assert h[50:53] == "WEB" and h[53:63] == "ADD FUNDS "
    recs = list(read([h, e, "8" + " " * 93]))
    entry = recs[1]
    assert entry.amount_cents == 12345  # type: ignore[union-attr]
    assert entry.discretionary == "RD"  # type: ignore[union-attr]
    assert entry.individual_name == "JORDAN Q SAMPLE"  # type: ignore[union-attr]
    assert entry.is_debit  # type: ignore[union-attr]


def test_reader_errors() -> None:
    with pytest.raises(FormatError, match="94"):
        list(read(["5short"]))
    with pytest.raises(FormatError, match="before any batch"):
        list(read([build_entry(amount_cents=1, individual_name="A")]))
    bad = build_entry(amount_cents=1, individual_name="A")
    bad = bad[:29] + "00000000X1" + bad[39:]
    h = build_header(company_name="A", company_id="1", sec_code="PPD", description="X")
    with pytest.raises(FormatError, match="amount"):
        list(read([h, bad]))


def test_reader_skips_filler_and_crlf() -> None:
    h = build_header(company_name="A", company_id="1", sec_code="PPD", description="X")
    out = list(read([h + "\r\n", "9" * 94 + "\n", ""]))
    assert len(out) == 1


def test_example_file() -> None:
    import json

    purposes = json.loads((EX / "purposes.json").read_text())
    with open(EX / "batch.ach") as fh:
        f = lint_file(read(fh), purposes=purposes)
    assert {"CED-PURCHASE", "CED-PAYROLL"} <= rule_codes(f)
    assert "PROP-CED-WALLET-LOAD" in prop_codes(f)
    # Second entry in batch 1 carries "R " which the placeholder codec reads as recurring, no provisioning.
    assert "PROP-PROVISIONING-INDICATOR-ABSENT" in prop_codes(f)
    for x in f:
        if x.kind == "proposal":
            assert PROPOSAL_NOTE in x.to_dict()["message"]
            assert x.severity == "info"


def test_no_proposals_flag() -> None:
    with open(EX / "batch.ach") as fh:
        f = lint_file(read(fh), proposals=False)
    assert all(x.kind == "rule" for x in f)


def test_purchase_rules() -> None:
    ok = lint_description(
        line=1, sec_code="WEB", description="PURCHASE", purpose="ecommerce_purchase", debit=True
    )
    assert ok == []
    bad = lint_description(
        line=1, sec_code="WEB", description="ORDER", purpose="ecommerce_purchase", debit=True
    )
    assert rule_codes(bad) == {"CED-PURCHASE"}
    shape = lint_description(
        line=1, sec_code="PPD", description="PURCHASE", purpose="ecommerce_purchase", debit=True
    )
    assert rule_codes(shape) == {"CED-PURCHASE-SHAPE"}
    tel = lint_description(
        line=1, sec_code="TEL", description="purchase", purpose="ecommerce_purchase", debit=True
    )
    assert tel == []


def test_payroll_rules() -> None:
    assert (
        lint_description(line=1, sec_code="PPD", description="PAYROLL", purpose="payroll", debit=False) == []
    )
    assert rule_codes(
        lint_description(line=1, sec_code="PPD", description="WAGES", purpose="payroll", debit=False)
    ) == {"CED-PAYROLL"}
    assert rule_codes(
        lint_description(line=1, sec_code="CCD", description="PAYROLL", purpose="payroll", debit=False)
    ) == {"CED-PAYROLL-SHAPE"}


def test_reserved_word_without_purpose() -> None:
    f = lint_description(line=1, sec_code="WEB", description="PURCHASE", purpose=None, debit=True)
    assert rule_codes(f) == {"CED-RESERVED-WORD"}
    assert f[0].severity == "warn"


def test_length_blank_charset() -> None:
    assert "CED-TOO-LONG" in rule_codes(
        lint_description(line=1, sec_code="PPD", description="SUBSCRIPTION", purpose=None, debit=True)
    )
    assert "CED-BLANK" in rule_codes(
        lint_description(line=1, sec_code="PPD", description="   ", purpose=None, debit=True)
    )
    assert "CED-CHARSET" in rule_codes(
        lint_description(line=1, sec_code="PPD", description="CAF\u00c9", purpose=None, debit=True)
    )


@pytest.mark.parametrize(
    "purpose",
    ["account_opening_transfer", "account_transfer", "subscription", "wallet_load", "wallet_payout"],
)
def test_proposed_descriptions_are_info_only(purpose: str) -> None:
    f = lint_description(line=1, sec_code="WEB", description="SOMETHING", purpose=purpose, debit=True)
    assert rule_codes(f) == set()
    assert len(prop_codes(f)) == 1


def test_indicator_codec() -> None:
    c = Codec()
    assert c.decode("RO") == ("recurring", "open_banking")
    assert c.decode("T") == ("standing", None)
    assert lint_indicators(line=1, sec_code="WEB", debit=True, positions_77_78="SD", codec=c) == []
    f = lint_indicators(
        line=1,
        sec_code="WEB",
        debit=True,
        positions_77_78="SD",
        codec=c,
        declared_auth="recurring",
        declared_provisioning="open_banking",
    )
    assert prop_codes(f) == {"PROP-AUTH-INDICATOR-MISMATCH", "PROP-PROVISIONING-INDICATOR-MISMATCH"}


def test_indicators_only_for_consumer_debits() -> None:
    c = Codec()
    assert lint_indicators(line=1, sec_code="CCD", debit=True, positions_77_78="  ", codec=c) == []
    assert lint_indicators(line=1, sec_code="PPD", debit=False, positions_77_78="  ", codec=c) == []
    assert len(lint_indicators(line=1, sec_code="TEL", debit=True, positions_77_78="  ", codec=c)) == 2


def test_prenotes_are_not_linted_for_indicators() -> None:
    h = build_header(company_name="A", company_id="1", sec_code="WEB", description="X")
    e = build_entry(transaction_code="28", amount_cents=0, individual_name="A")
    assert prop_codes(lint_file(read([h, e]))) == set()


printable = st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=22)


@settings(max_examples=200, deadline=None)
@given(
    name=st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=16),
    desc=st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=10),
    sec=st.sampled_from(["PPD", "WEB", "TEL", "CCD"]),
    ind=printable,
    amount=st.integers(0, 9_999_999_999),
    disc=st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), min_size=2, max_size=2),
)
def test_round_trip_any_printable_fields(
    name: str, desc: str, sec: str, ind: str, amount: int, disc: str
) -> None:
    h = build_header(company_name=name, company_id="1234567890", sec_code=sec, description=desc)
    e = build_entry(amount_cents=amount, individual_name=ind, discretionary=disc)
    head, entry = list(read([h, e]))
    assert head.description == desc.ljust(10)  # type: ignore[union-attr]
    assert entry.amount_cents == amount  # type: ignore[union-attr]
    assert entry.discretionary == disc  # type: ignore[union-attr]
    assert entry.individual_name == ind.rstrip()  # type: ignore[union-attr]
    for f in lint_file([head, entry]):
        assert f.kind in {"rule", "proposal"}
        if f.kind == "proposal":
            assert f.severity == "info"
