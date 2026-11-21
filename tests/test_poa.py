from __future__ import annotations

import copy
import json
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from wsudreview import InputError, build_pack, gaps, load_pack_input, pack_markdown, verify_pack


def codes(d: dict[str, Any]) -> set[str]:
    return {g.code for g in gaps(*load_pack_input(d))}


def test_example_pack_is_clean(poa_input: dict[str, Any]) -> None:
    pack = build_pack(*load_pack_input(poa_input))
    assert pack["gaps"] == []
    assert pack["prior_payments"]["paid"] == 1
    assert pack["prior_payments"]["paid_total_cents"] == 2500
    assert pack["authorization"]["provisioning"] == "open_banking"
    assert verify_pack(pack)


def test_pack_hash_detects_edit(poa_input: dict[str, Any]) -> None:
    pack = build_pack(*load_pack_input(poa_input))
    edited = copy.deepcopy(pack)
    edited["authorization"]["evidence"]["ip"] = "198.51.100.9"
    assert not verify_pack(edited)
    assert verify_pack(json.loads(json.dumps(pack)))


def test_pack_is_deterministic(poa_input: dict[str, Any]) -> None:
    a = build_pack(*load_pack_input(poa_input))
    shuffled = copy.deepcopy(poa_input)
    shuffled["authorization"]["evidence"] = dict(
        reversed(list(shuffled["authorization"]["evidence"].items()))
    )
    b = build_pack(*load_pack_input(shuffled))
    assert a["sha256"] == b["sha256"]


def test_web_missing_evidence(poa_input: dict[str, Any]) -> None:
    poa_input["authorization"]["evidence"] = {}
    del poa_input["authorization"]["account_validation"]
    got = codes(poa_input)
    assert {
        "POA-MISSING-IP",
        "POA-MISSING-SESSION-ID",
        "POA-MISSING-CONSENT-TEXT-SHA256",
        "POA-NO-ACCOUNT-VALIDATION",
    } <= got
    assert "POA-MISSING-AUTHORIZED-AT" not in got


def test_tel_and_ppd_expectations(poa_input: dict[str, Any]) -> None:
    poa_input["authorization"]["sec_code"] = "TEL"
    assert "POA-MISSING-RECORDING-ID" in codes(poa_input)
    poa_input["authorization"]["sec_code"] = "PPD"
    assert "POA-MISSING-DOCUMENT-SHA256" in codes(poa_input)
    poa_input["authorization"]["authorized_at"] = None
    assert "POA-MISSING-AUTHORIZED-AT" in codes(poa_input)


def test_validation_problems(poa_input: dict[str, Any]) -> None:
    poa_input["authorization"]["account_validation"]["result"] = "fail"
    poa_input["authorization"]["account_validation"]["name_match"] = "no_match"
    got = codes(poa_input)
    assert {"POA-VALIDATION-NOT-PASSED", "POA-VALIDATION-NAME-MISMATCH"} <= got


def test_dates_against_entry(poa_input: dict[str, Any]) -> None:
    poa_input["authorization"]["authorized_at"] = "2026-10-06T00:00:00Z"
    poa_input["authorization"]["revoked_at"] = "2026-10-04T00:00:00Z"
    got = codes(poa_input)
    assert {"POA-AUTH-AFTER-ENTRY", "POA-REVOKED-BEFORE-ENTRY"} <= got


def test_revocation_after_entry_is_not_a_gap(poa_input: dict[str, Any]) -> None:
    poa_input["authorization"]["revoked_at"] = "2026-10-20T00:00:00Z"
    assert "POA-REVOKED-BEFORE-ENTRY" not in codes(poa_input)


def test_terms_mismatch(poa_input: dict[str, Any]) -> None:
    poa_input["authorization"]["terms"] = {"amount_max_cents": 100000, "first_date": "2026-10-10"}
    got = codes(poa_input)
    assert {"POA-AMOUNT-OVER-MAX", "POA-EARLIER-THAN-AUTHORIZED"} <= got
    poa_input["authorization"]["terms"] = {"amount_cents": 2500}
    assert "POA-AMOUNT-DIFFERS" in codes(poa_input)
    poa_input["authorization"]["terms"] = {"amount_cents": 480000}
    assert "POA-AMOUNT-DIFFERS" not in codes(poa_input)


def test_single_authorization_used_twice(poa_input: dict[str, Any]) -> None:
    poa_input["authorization"]["type"] = "single"
    assert "POA-SINGLE-USED-TWICE" in codes(poa_input)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("authorization", "sec_code"), "XYZ"),
        (("authorization", "type"), "forever"),
        (("authorization", "provisioning"), "carrier_pigeon"),
        (("authorization", "account_validation", "method"), "vibes"),
    ],
)
def test_bad_enums(poa_input: dict[str, Any], path: tuple[str, ...], value: str) -> None:
    obj = poa_input
    for k in path[:-1]:
        obj = obj[k]
    obj[path[-1]] = value
    with pytest.raises(InputError):
        load_pack_input(poa_input)


def test_missing_objects() -> None:
    with pytest.raises(InputError):
        load_pack_input({"authorization": {}})


def test_markdown_has_sections(poa_input: dict[str, Any]) -> None:
    md = pack_markdown(build_pack(*load_pack_input(poa_input)))
    for h in ("## Disputed entry", "## Authorization", "## Account validation", "## Gaps", "does not show"):
        assert h in md
    assert "none found by this check" in md
    assert "account ending 6789" in md


def test_markdown_lists_gaps_and_returns(poa_input: dict[str, Any]) -> None:
    poa_input["authorization"]["evidence"] = {}
    poa_input["payments"].insert(0, {"settlement": "2026-09-01", "amount_cents": 100, "return_code": "R01"})
    md = pack_markdown(build_pack(*load_pack_input(poa_input)))
    assert "POA-MISSING-IP" in md
    assert "returned 2026-09-01 R01" in md
    assert "- none recorded" in md


@settings(max_examples=150, deadline=None)
@given(
    st.dictionaries(
        st.sampled_from(["ip", "session_id", "device_id", "recording_id", "document_sha256", "note"]),
        st.text(alphabet="abcdef0123456789.-", min_size=1, max_size=20),
    ),
    st.sampled_from(["PPD", "WEB", "TEL", "CCD", "CTX"]),
)
def test_pack_round_trips_and_verifies(evidence: dict[str, str], sec: str) -> None:
    from .conftest import load_example

    d = load_example("poa-input.json")
    d["authorization"]["evidence"] = evidence
    d["authorization"]["sec_code"] = sec
    pack = build_pack(*load_pack_input(d))
    assert verify_pack(json.loads(json.dumps(pack)))
    assert all(g["code"].startswith("POA-") for g in pack["gaps"])
