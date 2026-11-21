from __future__ import annotations

import datetime as dt

import pytest

from wsudreview import after_return

D = dt.date


def by_action(acts: list) -> dict:  # type: ignore[type-arg]
    return {a.action: a for a in acts}


def test_r10_timely_return_leaves_nothing_in_ach() -> None:
    acts = by_action(
        after_return("R10", original_settlement=D(2026, 10, 2), return_available=D(2026, 11, 20))
    )
    assert acts["dishonor: return untimely"].allowed == "no"
    assert acts["dishonor: misrouted"].allowed == "no"
    assert acts["dishonor: debit was authorized"].allowed == "no"
    assert acts["reinitiate the debit"].allowed == "no"
    assert acts["pursue the customer outside the ACH Network"].allowed == "outside_ach"
    assert "only the 60-day clock" in acts["dishonor: return untimely"].why


def test_r10_late_return_can_be_dishonored() -> None:
    acts = by_action(
        after_return(
            "r10",
            original_settlement=D(2026, 10, 2),
            return_available=D(2026, 12, 3),
            dishonor_window=5,
        )
    )
    late = acts["dishonor: return untimely"]
    assert late.allowed == "yes"
    assert late.by == D(2026, 12, 10)
    assert "2026-12-02" in late.why


def test_six_day_clock_makes_return_late() -> None:
    acts = by_action(
        after_return(
            "R10",
            original_settlement=D(2026, 10, 2),
            return_available=D(2026, 10, 21),
            review_completed=D(2026, 10, 9),
        )
    )
    assert acts["dishonor: return untimely"].allowed == "yes"
    assert acts["dishonor: return untimely"].by is None


def test_misrouted() -> None:
    acts = by_action(
        after_return(
            "R10", original_settlement=D(2026, 10, 2), return_available=D(2026, 10, 5), misrouted=True
        )
    )
    assert acts["dishonor: misrouted"].allowed == "yes"


def test_r11_allows_corrected_entry_within_60_days() -> None:
    acts = by_action(
        after_return(
            "R11",
            original_settlement=D(2026, 10, 2),
            return_available=D(2026, 10, 20),
            return_settlement=D(2026, 10, 20),
        )
    )
    fix = acts["send a corrected new entry"]
    assert fix.allowed == "only_if"
    assert fix.by == D(2026, 12, 19)
    assert acts["reinitiate the same entry unchanged"].allowed == "no"
    assert "reinitiate the debit" not in acts
    corrected = by_action(
        after_return(
            "R11", original_settlement=D(2026, 10, 2), return_available=D(2026, 10, 20), error_corrected=True
        )
    )
    assert corrected["send a corrected new entry"].allowed == "yes"


@pytest.mark.parametrize("code", ["R01", "R29", ""])
def test_other_codes_rejected(code: str) -> None:
    with pytest.raises(ValueError):
        after_return(code, original_settlement=D(2026, 10, 2), return_available=D(2026, 10, 5))


def test_return_before_settlement_rejected() -> None:
    with pytest.raises(ValueError):
        after_return("R10", original_settlement=D(2026, 10, 2), return_available=D(2026, 10, 1))


def test_to_dict() -> None:
    d = [
        a.to_dict()
        for a in after_return("R11", original_settlement=D(2026, 10, 2), return_available=D(2026, 10, 9))
    ]
    assert all(set(x) == {"action", "allowed", "why", "by"} for x in d)
    assert any(x["by"] == "2026-12-08" for x in d)
