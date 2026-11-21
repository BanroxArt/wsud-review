from __future__ import annotations

import datetime as dt

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from wsudreview import (
    FEDERAL_RESERVE,
    extended_return_deadline,
    poa_due,
    reg_e_windows,
    return_was_timely,
    return_window,
    review_budget,
    weekdays_only,
    wsud_review_deadline,
)
from wsudreview.timing import is_new_account_transfer

D = dt.date


def test_sixty_day_deadline_is_banking_day_after_day_sixty() -> None:
    # Oct 2 + 60 = Dec 1 (Tue); the next banking day is Dec 2.
    assert extended_return_deadline(D(2026, 10, 2)) == D(2026, 12, 2)


def test_sixty_day_deadline_skips_weekend() -> None:
    # Oct 7 + 60 = Dec 6, a Sunday; the banking day after it is Monday Dec 7.
    assert extended_return_deadline(D(2026, 10, 7)) == D(2026, 12, 7)


def test_sixty_day_deadline_skips_holiday() -> None:
    # Oct 27 + 60 = Dec 26 (Sat); Monday Dec 28 is the next banking day.
    assert extended_return_deadline(D(2026, 10, 27)) == D(2026, 12, 28)
    # Sep 26 2026 + 60 = Nov 25 (Wed); Thanksgiving Nov 26 is closed, so Nov 27.
    assert extended_return_deadline(D(2026, 9, 26)) == D(2026, 11, 27)


def test_wsud_six_banking_days() -> None:
    # Review done Wed Nov 25 2026; Thanksgiving closed: 27, 30, 1, 2, 3, 4.
    assert wsud_review_deadline(D(2026, 11, 25)) == D(2026, 12, 4)


def test_return_window_picks_earlier_clock() -> None:
    w = return_window(D(2026, 10, 2), review_completed=D(2026, 10, 9))
    assert w.binding == "six-banking-days-after-review"
    assert w.deadline == D(2026, 10, 20)  # Oct 12 is Columbus Day
    w2 = return_window(D(2026, 10, 2), review_completed=D(2026, 11, 30))
    assert w2.binding == "sixty-days-after-settlement"
    assert w2.deadline == D(2026, 12, 2)
    assert return_window(D(2026, 10, 2)).six_day is None


def test_return_was_timely_both_clocks() -> None:
    assert return_was_timely(D(2026, 12, 2), D(2026, 10, 2))
    assert not return_was_timely(D(2026, 12, 3), D(2026, 10, 2))
    assert return_was_timely(D(2026, 10, 20), D(2026, 10, 2), review_completed=D(2026, 10, 9))
    assert not return_was_timely(D(2026, 10, 21), D(2026, 10, 2), review_completed=D(2026, 10, 9))


def test_reg_e_standard_windows() -> None:
    w = reg_e_windows(D(2026, 11, 2), transfer=D(2026, 10, 5))
    assert w.determine_by == D(2026, 11, 17)  # Veterans Day Nov 11 closed
    assert w.provisional_credit_by == w.determine_by
    assert w.extended_determine_by == D(2026, 12, 17)
    assert w.standard_business_days == 10
    assert w.extended_days == 45
    assert w.written_confirmation_due is None
    assert w.notice_timely is None


def test_reg_e_new_account_is_twenty_and_ninety() -> None:
    w = reg_e_windows(D(2026, 11, 2), transfer=D(2026, 10, 5), first_deposit=D(2026, 9, 15))
    assert w.new_account and w.long_track
    assert w.standard_business_days == 20
    assert w.extended_determine_by == D(2027, 1, 31)


def test_reg_e_foreign_or_pos_is_ninety_but_ten() -> None:
    w = reg_e_windows(D(2026, 11, 2), transfer=D(2026, 10, 5), foreign_initiated=True)
    assert w.standard_business_days == 10 and w.extended_days == 90
    w = reg_e_windows(D(2026, 11, 2), transfer=D(2026, 10, 5), pos_debit=True)
    assert w.extended_days == 90


def test_reg_e_oral_notice_confirmation() -> None:
    w = reg_e_windows(D(2026, 10, 9), transfer=D(2026, 10, 7), oral=True)
    assert w.written_confirmation_due == D(2026, 10, 26)


def test_reg_e_notice_timeliness() -> None:
    w = reg_e_windows(D(2026, 12, 30), transfer=D(2026, 10, 5), statement_sent=D(2026, 10, 31))
    assert w.notice_timely is True
    w = reg_e_windows(D(2026, 12, 31), transfer=D(2026, 10, 5), statement_sent=D(2026, 10, 31))
    assert w.notice_timely is False


def test_reg_e_rejects_notice_before_transfer() -> None:
    with pytest.raises(ValueError):
        reg_e_windows(D(2026, 1, 1), transfer=D(2026, 1, 2))


@pytest.mark.parametrize(
    ("transfer", "first", "new"),
    [
        (D(2026, 10, 15), D(2026, 9, 15), True),
        (D(2026, 10, 16), D(2026, 9, 15), False),
        (D(2026, 9, 15), D(2026, 9, 15), True),
        (D(2026, 9, 14), D(2026, 9, 15), False),
        (D(2026, 9, 14), None, False),
    ],
)
def test_new_account_boundary(transfer: dt.date, first: dt.date | None, new: bool) -> None:
    assert is_new_account_transfer(transfer, first) is new


def test_day_59_claim_leaves_one_banking_day() -> None:
    # The RFI's example: a claim on day 59 after settlement leaves one day.
    settle = D(2026, 10, 2)
    e = reg_e_windows(settle + dt.timedelta(days=59), transfer=settle)
    b = review_budget(settle, e)
    assert b.banking_days == 1
    assert b.squeezed_by_return_deadline
    assert not b.poa_arrives_in_time
    assert b.today_reading == e.received


def test_early_claim_gets_full_reg_e_window_under_proposal() -> None:
    settle = D(2026, 10, 5)
    e = reg_e_windows(D(2026, 10, 7), transfer=settle)
    b = review_budget(settle, e)
    assert b.review_until == e.provisional_credit_by
    assert b.banking_days == 10
    assert not b.squeezed_by_return_deadline
    assert b.poa_arrives_in_time


def test_claim_after_window_closed() -> None:
    settle = D(2026, 8, 3)
    e = reg_e_windows(D(2026, 10, 20), transfer=settle, statement_sent=D(2026, 8, 31))
    b = review_budget(settle, e)
    assert b.nacha_return_closed
    assert b.banking_days == 0
    assert e.notice_timely is True


def test_transmit_lead_zero_and_negative() -> None:
    settle = D(2026, 10, 2)
    e = reg_e_windows(D(2026, 11, 30), transfer=settle)
    assert review_budget(settle, e, transmit_lead=0).last_transmit == D(2026, 12, 2)
    with pytest.raises(ValueError):
        review_budget(settle, e, transmit_lead=-1)


def test_poa_due_ten_banking_days() -> None:
    assert poa_due(D(2026, 11, 2)) == D(2026, 11, 17)
    assert poa_due(D(2026, 11, 2), weekdays_only()) == D(2026, 11, 16)


dates = st.dates(min_value=D(2001, 1, 1), max_value=D(2190, 1, 1))


@settings(max_examples=300, deadline=None)
@given(dates)
def test_sixty_day_deadline_properties(settle: dt.date) -> None:
    d = extended_return_deadline(settle)
    assert FEDERAL_RESERVE.is_business_day(d)
    assert d > settle + dt.timedelta(days=60)
    # No banking day strictly between day 60 and the deadline.
    day60 = settle + dt.timedelta(days=60)
    assert FEDERAL_RESERVE.count(day60, d) == 1


@settings(max_examples=300, deadline=None)
@given(dates, st.integers(0, 120))
def test_budget_never_negative_and_never_past_either_limit(settle: dt.date, lag: int) -> None:
    e = reg_e_windows(settle + dt.timedelta(days=lag), transfer=settle)
    b = review_budget(settle, e)
    assert b.banking_days >= 0
    assert b.review_until <= b.proposal_recredit_by
    assert b.review_until <= b.last_transmit
    assert b.last_transmit < b.return_available_by
    if b.nacha_return_closed:
        assert b.banking_days == 0 and not b.poa_arrives_in_time


@settings(max_examples=200, deadline=None)
@given(dates, st.one_of(st.none(), st.integers(0, 70)))
def test_return_window_deadline_is_min(settle: dt.date, review_lag: int | None) -> None:
    rc = None if review_lag is None else settle + dt.timedelta(days=review_lag)
    w = return_window(settle, rc)
    assert w.deadline == min(x for x in (w.sixty_day, w.six_day) if x is not None)
