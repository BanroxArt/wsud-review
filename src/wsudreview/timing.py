"""Clocks that run on an unauthorized-debit claim.

Two rule sets apply to the same claim and they count differently.

Regulation E, 12 CFR 1005.11 (public text):

- notice is timely if received within 60 days after the statement that first
  showed the transfer was sent ((b)(1)(i));
- an oral notice may be followed by a required written confirmation within
  10 business days ((b)(2));
- determine within 10 business days of the notice ((c)(1)), or provisionally
  credit within those 10 business days and finish within 45 calendar days
  ((c)(2)); 20 business days and 90 days when the transfer was within 30 days
  after the first deposit to the account ((c)(3)); 90 days also for transfers
  not initiated within a state or from a point-of-sale debit card;
- tell the consumer about a provisional credit within 2 business days, report
  results within 3 business days of finishing, correct within 1 business day.

Nacha Operating Rules, as described on Nacha's public pages (the Rules
themselves are licensed and not quoted here):

- an unauthorized return to a consumer account (R10, R11) must be available to
  the ODFI by opening of business on the banking day after the 60th calendar
  day following the original entry's settlement date
  ("Limitation on Warranty Claims", "Differentiating Unauthorized Return Reasons");
- since October 1, 2024 the RDFI must also return by the opening of the sixth
  banking day after it finishes reviewing the signed WSUD
  ("Risk Management Topics - October 1, 2024");
- the October 2026 proposal to Section 3.11 says prompt recredit does not
  require recrediting a consumer before the RDFI's Regulation E provisional
  credit obligation arises. It does not move the return deadline and the
  RDFI still recredits before it returns. Proposed effective date June 18, 2027.

Banking days default to Monday to Friday without Federal Reserve holidays.
That is an approximation of the Rules' own definition, which Nacha is also
revising separately; pass your own calendar if yours differs.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass
from typing import Any

from .busdays import FEDERAL_RESERVE, BusinessCalendar

REG_E_NOTICE_DAYS = 60
NACHA_EXTENDED_RETURN_DAYS = 60
WSUD_REVIEW_BANKING_DAYS = 6
POA_RESPONSE_BANKING_DAYS = 10
NEW_ACCOUNT_DAYS = 30


def _iso(v: Any) -> Any:
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: _iso(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [_iso(x) for x in v]
    return v


def is_new_account_transfer(transfer: dt.date, first_deposit: dt.date | None) -> bool:
    """True if the transfer falls within 30 days after the first deposit (1005.11(c)(3))."""
    if first_deposit is None:
        return False
    return 0 <= (transfer - first_deposit).days <= NEW_ACCOUNT_DAYS


@dataclass(frozen=True)
class RegEWindows:
    received: dt.date
    oral: bool
    new_account: bool
    long_track: bool
    notice_deadline: dt.date | None
    notice_timely: bool | None
    written_confirmation_due: dt.date | None
    determine_by: dt.date
    provisional_credit_by: dt.date
    extended_determine_by: dt.date

    @property
    def standard_business_days(self) -> int:
        return 20 if self.new_account else 10

    @property
    def extended_days(self) -> int:
        return 90 if self.long_track else 45

    def to_dict(self) -> dict[str, Any]:
        d = _iso(asdict(self))
        d["standard_business_days"] = self.standard_business_days
        d["extended_days"] = self.extended_days
        return dict(d)


def reg_e_windows(
    received: dt.date,
    *,
    transfer: dt.date,
    oral: bool = False,
    statement_sent: dt.date | None = None,
    first_deposit: dt.date | None = None,
    foreign_initiated: bool = False,
    pos_debit: bool = False,
    calendar: BusinessCalendar = FEDERAL_RESERVE,
) -> RegEWindows:
    """Regulation E error-resolution dates for one notice of error."""
    if received < transfer:
        raise ValueError("notice received before the transfer it disputes")
    new = is_new_account_transfer(transfer, first_deposit)
    std = 20 if new else 10
    long_track = new or foreign_initiated or pos_debit
    notice_deadline = (
        statement_sent + dt.timedelta(days=REG_E_NOTICE_DAYS) if statement_sent is not None else None
    )
    return RegEWindows(
        received=received,
        oral=oral,
        new_account=new,
        long_track=long_track,
        notice_deadline=notice_deadline,
        notice_timely=None if notice_deadline is None else received <= notice_deadline,
        written_confirmation_due=calendar.add(received, 10) if oral else None,
        determine_by=calendar.add(received, std),
        provisional_credit_by=calendar.add(received, std),
        extended_determine_by=received + dt.timedelta(days=90 if long_track else 45),
    )


def extended_return_deadline(settlement: dt.date, calendar: BusinessCalendar = FEDERAL_RESERVE) -> dt.date:
    """Banking day after the 60th calendar day after settlement.

    The return must be available to the ODFI by opening of business on this day.
    """
    return calendar.add(settlement + dt.timedelta(days=NACHA_EXTENDED_RETURN_DAYS), 1)


def wsud_review_deadline(review_completed: dt.date, calendar: BusinessCalendar = FEDERAL_RESERVE) -> dt.date:
    """Sixth banking day after the RDFI finishes reviewing the signed WSUD."""
    return calendar.add(review_completed, WSUD_REVIEW_BANKING_DAYS)


def poa_due(requested: dt.date, calendar: BusinessCalendar = FEDERAL_RESERVE) -> dt.date:
    """When an ODFI's answer to a proof-of-authorization request is due.

    Nacha's July 31, 2026 article: the ODFI must provide the proof within 10
    banking days or give permission to return.
    """
    return calendar.add(requested, POA_RESPONSE_BANKING_DAYS)


@dataclass(frozen=True)
class ReturnWindow:
    settlement: dt.date
    sixty_day: dt.date
    review_completed: dt.date | None
    six_day: dt.date | None
    deadline: dt.date
    binding: str

    def to_dict(self) -> dict[str, Any]:
        return dict(_iso(asdict(self)))


def return_window(
    settlement: dt.date,
    review_completed: dt.date | None = None,
    calendar: BusinessCalendar = FEDERAL_RESERVE,
) -> ReturnWindow:
    """The date an R10/R11 return must be available to the ODFI, and which rule sets it."""
    sixty = extended_return_deadline(settlement, calendar)
    six = wsud_review_deadline(review_completed, calendar) if review_completed else None
    if six is not None and six < sixty:
        return ReturnWindow(settlement, sixty, review_completed, six, six, "six-banking-days-after-review")
    return ReturnWindow(settlement, sixty, review_completed, six, sixty, "sixty-days-after-settlement")


def return_was_timely(
    made_available: dt.date,
    settlement: dt.date,
    review_completed: dt.date | None = None,
    calendar: BusinessCalendar = FEDERAL_RESERVE,
) -> bool:
    """True if a return available on ``made_available`` met both clocks."""
    return made_available <= return_window(settlement, review_completed, calendar).deadline


@dataclass(frozen=True)
class ReviewBudget:
    """How much time an RDFI has to look at a WSUD before it must act.

    ``today_reading`` is the strict reading some RDFIs use now (recredit on the
    day the WSUD arrives), which leaves no review time. ``proposal_recredit_by``
    is the latest consumer recredit under the October 2026 proposal, which is
    the Regulation E provisional credit date. ``last_transmit`` is the last
    banking day to send the return so it is available by the 60-day deadline,
    assuming ``transmit_lead`` banking days between sending and availability.
    ``review_until`` is the earlier of the two, and ``banking_days`` counts the
    banking days after the notice up to and including it.
    """

    received: dt.date
    today_reading: dt.date
    proposal_recredit_by: dt.date
    return_available_by: dt.date
    last_transmit: dt.date
    review_until: dt.date
    banking_days: int
    squeezed_by_return_deadline: bool
    nacha_return_closed: bool
    poa_if_requested_today: dt.date
    poa_arrives_in_time: bool

    def to_dict(self) -> dict[str, Any]:
        return dict(_iso(asdict(self)))


def review_budget(
    settlement: dt.date,
    reg_e: RegEWindows,
    *,
    transmit_lead: int = 1,
    calendar: BusinessCalendar = FEDERAL_RESERVE,
) -> ReviewBudget:
    if transmit_lead < 0:
        raise ValueError("transmit_lead must be >= 0")
    available_by = extended_return_deadline(settlement, calendar)
    last_transmit = calendar.sub(available_by, transmit_lead)
    proposal = reg_e.provisional_credit_by
    review_until = min(proposal, last_transmit)
    closed = reg_e.received > last_transmit
    budget = 0 if closed else calendar.count(reg_e.received, review_until)
    poa = poa_due(reg_e.received, calendar)
    return ReviewBudget(
        received=reg_e.received,
        today_reading=reg_e.received,
        proposal_recredit_by=proposal,
        return_available_by=available_by,
        last_transmit=last_transmit,
        review_until=review_until,
        banking_days=budget,
        squeezed_by_return_deadline=last_transmit < proposal,
        nacha_return_closed=closed,
        poa_if_requested_today=poa,
        poa_arrives_in_time=not closed and poa <= review_until,
    )
