from __future__ import annotations

import copy
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from wsudreview import Case, Config, Lean, Strength, amount_tier, name_match, review

from .conftest import minimal_case


def codes(case: dict[str, Any], cfg: Config | None = None) -> set[str]:
    return set(review(Case.from_dict(case), cfg).codes())


def test_wallet_cashout_flags(wallet_case: dict[str, Any]) -> None:
    r = review(Case.from_dict(wallet_case))
    got = set(r.codes())
    assert {
        "FP-CLAIM-AFTER-BENEFIT",
        "FP-LINKED-BY-HOLDER",
        "FP-ACCOUNT-VALIDATED",
        "FP-PRIOR-PAID-SAME-ORIGINATOR",
        "FP-REPEAT-CLAIMANT",
        "FP-NAME-MATCH",
        "FP-NEGATIVE-BALANCE",
        "FP-NEW-ACCOUNT",
        "CX-FUNDING-DEBIT",
        "CX-AMOUNT-TIER",
    } <= got
    assert not any(c.startswith("UA-") for c in got)
    assert r.review_level == "enhanced"
    assert r.reg_e.new_account
    assert "never approves or denies" in r.decision


def test_takeover_flags(takeover_case: dict[str, Any]) -> None:
    r = review(Case.from_dict(takeover_case))
    got = set(r.codes())
    assert {"UA-ACCOUNT-TAKEOVER-SIGNS", "UA-LINK-FROM-NEW-DEVICE", "UA-NAME-MISMATCH"} <= got
    assert "UA-NO-RELATIONSHIP" in got
    assert "CX-WSUD-NOT-SIGNED" in got
    assert not any(c.startswith("FP-") for c in got)
    assert r.review_level == "enhanced"
    assert any("takeover" in x for x in r.reasons)
    # Unauthorized-leaning indicators are listed first.
    assert r.indicators[0].lean is Lean.UNAUTHORIZED


def test_day59_squeeze(day59_case: dict[str, Any]) -> None:
    r = review(Case.from_dict(day59_case))
    assert "CX-REVIEW-SQUEEZE" in r.codes()
    assert r.budget.banking_days == 1
    assert r.budget.squeezed_by_return_deadline


def test_quiet_case_is_standard() -> None:
    r = review(Case.from_dict(minimal_case()))
    assert r.review_level == "standard"
    assert set(r.codes()) == {"UA-NO-RELATIONSHIP", "FP-NAME-MATCH", "CX-AMOUNT-TIER"}


def test_prior_paid_strength_scales() -> None:
    c = minimal_case()
    prior = {
        "kind": "ach",
        "direction": "debit",
        "company_id": "1000000001",
        "amount_cents": 5000,
        "settlement": "2026-08-01",
        "trace": "091000010000000",
    }
    c["history"] = [prior]
    r = review(Case.from_dict(c))
    ind = {i.code: i for i in r.indicators}
    assert ind["FP-PRIOR-PAID-SAME-ORIGINATOR"].strength is Strength.MODERATE
    second = dict(prior, settlement="2026-07-01", trace="091000010000009")
    c["history"].append(second)
    ind = {i.code: i for i in review(Case.from_dict(c)).indicators}
    assert ind["FP-PRIOR-PAID-SAME-ORIGINATOR"].strength is Strength.STRONG


def test_returned_or_disputed_prior_debits_do_not_count() -> None:
    c = minimal_case()
    c["history"] = [
        {
            "kind": "ach",
            "company_id": "1000000001",
            "amount_cents": 5000,
            "settlement": "2026-08-01",
            "return_code": "R10",
        },
        {
            "kind": "ach",
            "company_id": "1000000001",
            "amount_cents": 5000,
            "settlement": "2026-07-01",
            "disputed": True,
        },
    ]
    assert "FP-PRIOR-PAID-SAME-ORIGINATOR" not in codes(c)


def test_other_originator_and_lookback_ignored() -> None:
    c = minimal_case()
    c["history"] = [
        {"kind": "ach", "company_id": "2000000002", "amount_cents": 5000, "settlement": "2026-08-01"},
        {"kind": "ach", "company_id": "1000000001", "amount_cents": 5000, "settlement": "2025-01-01"},
    ]
    got = codes(c)
    assert "FP-PRIOR-PAID-SAME-ORIGINATOR" not in got
    assert "UA-NO-RELATIONSHIP" in got


def test_credit_before_debit_is_loan_shape() -> None:
    c = minimal_case()
    c["history"] = [
        {
            "kind": "ach",
            "direction": "credit",
            "company_id": "1000000001",
            "amount_cents": 90000,
            "settlement": "2026-08-01",
        }
    ]
    got = codes(c)
    assert "FP-CREDIT-FROM-ORIGINATOR" in got
    assert "FP-CLAIM-AFTER-BENEFIT" not in got


def test_benefit_after_claim_does_not_count() -> None:
    c = minimal_case()
    c["history"] = [
        {
            "kind": "ach",
            "direction": "credit",
            "company_id": "1000000001",
            "amount_cents": 90000,
            "settlement": "2026-09-20",
        }
    ]
    assert "FP-CLAIM-AFTER-BENEFIT" not in codes(c)


def test_link_on_new_device_after_password_change(wallet_case: dict[str, Any]) -> None:
    c = copy.deepcopy(wallet_case)
    c["history"].append({"kind": "profile_change", "at": "2026-09-30T22:00:00Z", "field": "password"})
    got = codes(c)
    assert "FP-LINKED-BY-HOLDER" not in got
    assert "UA-ACCOUNT-TAKEOVER-SIGNS" in got


def test_validation_for_other_company_ignored() -> None:
    c = minimal_case()
    c["history"] = [
        {"kind": "validation", "at": "2026-08-01T00:00:00Z", "method": "prenote", "company_id": "9"}
    ]
    assert "FP-ACCOUNT-VALIDATED" not in codes(c)
    c["history"][0]["company_id"] = "1000000001"
    assert "FP-ACCOUNT-VALIDATED" in codes(c)


def test_validation_after_debit_ignored() -> None:
    c = minimal_case()
    c["history"] = [{"kind": "validation", "at": "2026-09-05T00:00:00Z", "method": "micro_entry"}]
    assert "FP-ACCOUNT-VALIDATED" not in codes(c)


def test_repeat_claimant_threshold_and_window() -> None:
    c = minimal_case()
    c["history"] = [{"kind": "claim", "at": "2026-05-01T00:00:00Z", "channel": "ach_unauthorized"}]
    assert "FP-REPEAT-CLAIMANT" not in codes(c)
    c["history"].append({"kind": "claim", "at": "2026-06-01T00:00:00Z", "channel": "card_dispute"})
    assert "FP-REPEAT-CLAIMANT" in codes(c)
    c["history"] = [
        {"kind": "claim", "at": "2025-01-01T00:00:00Z"},
        {"kind": "claim", "at": "2025-02-01T00:00:00Z"},
    ]
    assert "FP-REPEAT-CLAIMANT" not in codes(c)


def test_late_claim_with_active_holder() -> None:
    c = minimal_case(received="2026-10-20")
    c["history"] = [
        {"kind": "login", "at": f"2026-09-{d:02d}T10:00:00Z", "device_id": "d"} for d in (5, 12, 19)
    ]
    assert "FP-LATE-CLAIM-ACTIVE-HOLDER" in codes(c)
    c["history"] = c["history"][:2]
    assert "FP-LATE-CLAIM-ACTIVE-HOLDER" not in codes(c)


def test_r11_shaped_and_revoked() -> None:
    assert "CX-R11-NOT-R10" in codes(minimal_case(reason="wrong_amount"))
    assert "CX-R11-NOT-R10" in codes(minimal_case(reason="wrong_date"))
    assert "CX-REVOKED" in codes(minimal_case(reason="revoked"))


def test_wsud_dated_before_presentment() -> None:
    assert "CX-WSUD-DATED-EARLY" in codes(minimal_case(wsud_signed="2026-08-30"))
    assert "CX-WSUD-DATED-EARLY" not in codes(minimal_case(wsud_signed="2026-08-30", presented="2026-08-29"))


def test_nacha_window_closed_and_late_notice() -> None:
    c = minimal_case(received="2026-11-20")
    c["account"]["statement_sent"] = "2026-09-15"
    got = codes(c)
    assert "CX-NACHA-WINDOW-CLOSED" in got
    assert "CX-REG-E-NOTICE-LATE" in got


def test_mixed_signals_are_called_out(wallet_case: dict[str, Any]) -> None:
    c = copy.deepcopy(wallet_case)
    c["claim"]["entry"]["individual_name"] = "SOMEONE ELSE"
    r = review(Case.from_dict(c))
    assert any("both ways" in x for x in r.reasons)


def test_config_changes_thresholds() -> None:
    c = minimal_case()
    assert review(Case.from_dict(c), Config(amount_tiers=(100, 1000))).review_level == "enhanced"
    assert "FP-NEW-ACCOUNT" in codes(c, Config(new_account_days=10_000))


def test_poa_question_depends_on_budget(day59_case: dict[str, Any], wallet_case: dict[str, Any]) -> None:
    cfg = Config(amount_tiers=(1, 2))
    q = review(Case.from_dict(day59_case), cfg).questions
    assert any("after the review must end" in x for x in q)
    q = review(Case.from_dict(wallet_case), cfg).questions
    assert any(x.startswith("Request proof of authorization") for x in q)


def test_to_dict_is_json_ready(wallet_case: dict[str, Any]) -> None:
    import json

    d = review(Case.from_dict(wallet_case)).to_dict()
    s = json.dumps(d)
    assert "FP-CLAIM-AFTER-BENEFIT" in s
    assert d["reg_e"]["standard_business_days"] == 20


def test_name_match_cases() -> None:
    holders = ["Jordan Quinn Sample"]
    assert name_match("JORDAN Q SAMPLE", holders) == "match"
    assert name_match("SAMPLE JORDAN", holders) == "match"
    assert name_match("PAT SAMPLE", holders) == "partial"
    assert name_match("R ALEXANDER", holders) == "mismatch"
    assert name_match("   ", holders) == "absent"
    assert name_match("JORDAN SAMPLE JR", holders) == "match"
    # 22-character field cuts the last word.
    assert name_match("CHRISTOPHER ALEXANDROV", ["Christopher Alexandrovich"]) == "match"


def test_amount_tier() -> None:
    tiers = (25_000, 250_000)
    assert amount_tier(24_999, tiers) == 0
    assert amount_tier(25_000, tiers) == 1
    assert amount_tier(10**9, tiers) == 2


@st.composite
def random_case(draw: st.DrawFn) -> dict[str, Any]:
    c = minimal_case()
    n = draw(st.integers(0, 12))
    hist: list[dict[str, Any]] = []
    for i in range(n):
        kind = draw(st.sampled_from(["ach", "login", "link", "validation", "claim", "profile_change"]))
        day = draw(st.integers(1, 28))
        month = draw(st.sampled_from([7, 8, 9]))
        if kind == "ach":
            hist.append(
                {
                    "kind": "ach",
                    "direction": draw(st.sampled_from(["debit", "credit"])),
                    "company_id": draw(st.sampled_from(["1000000001", "2000000002"])),
                    "amount_cents": draw(st.integers(1, 10**7)),
                    "settlement": f"2026-{month:02d}-{day:02d}",
                    "trace": f"t{i}",
                    "return_code": draw(st.sampled_from(["", "R10", "R01"])),
                }
            )
        else:
            hist.append(
                {
                    "kind": kind,
                    "at": f"2026-{month:02d}-{day:02d}T12:00:00Z",
                    "device_id": draw(st.sampled_from(["a", "b"])),
                }
            )
    c["history"] = hist
    c["claim"]["entry"]["amount_cents"] = draw(st.integers(1, 10**8))
    c["claim"]["entry"]["individual_name"] = draw(st.sampled_from(["ALEX EXAMPLE", "SOMEONE", ""]))
    return c


@settings(max_examples=200, deadline=None)
@given(random_case())
def test_never_decides_and_always_explains(case: dict[str, Any]) -> None:
    r = review(Case.from_dict(case))
    assert r.review_level in {"standard", "enhanced"}
    assert r.decision.startswith("none")
    assert "CX-AMOUNT-TIER" in r.codes()
    for i in r.indicators:
        assert i.summary
        assert i.code.split("-")[0] in {"FP", "UA", "CX"}
        if i.code.startswith("UA-"):
            assert i.lean is Lean.UNAUTHORIZED
        if i.code.startswith("FP-"):
            assert i.lean is Lean.AUTHORIZED
    if r.review_level == "standard":
        assert not r.reasons
