"""What an ODFI or Originator can and cannot do after an unauthorized return.

From Nacha's public pages only (the Rules are licensed):

- An ODFI may dishonor a return bearing an unauthorized return code only for
  certain administrative reasons, "such as the return is untimely or
  misrouted" (RFI, October 8, 2026). The first-party fraud work group did not
  support adding non-administrative dishonor reasons. Proof that the debit was
  authorized is therefore not a dishonor reason.
- An Originator cannot reinitiate a debit returned as unauthorized, except an
  R11 where the Originator corrects the error (RFI). The R11 page adds that the
  corrected entry needs no new authorization, must be sent within 60 days of
  the return's settlement date, and carries the usual ODFI warranties.
- Timeliness here is checked against the two public clocks in ``timing``. The
  full list of administrative dishonor reasons, their return codes and the
  dishonor deadline are in the Rules; this module does not guess them. Pass
  ``dishonor_window`` if you want a date computed.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from .busdays import FEDERAL_RESERVE, BusinessCalendar
from .timing import return_window

UNAUTHORIZED_CODES = frozenset({"R10", "R11"})


@dataclass(frozen=True)
class Action:
    action: str
    allowed: str  # "yes", "no", "only_if", "outside_ach"
    why: str
    by: dt.date | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "allowed": self.allowed,
            "why": self.why,
            "by": self.by.isoformat() if self.by else None,
        }


def after_return(
    code: str,
    *,
    original_settlement: dt.date,
    return_available: dt.date,
    return_settlement: dt.date | None = None,
    review_completed: dt.date | None = None,
    misrouted: bool = False,
    error_corrected: bool = False,
    dishonor_window: int | None = None,
    calendar: BusinessCalendar = FEDERAL_RESERVE,
) -> list[Action]:
    code = code.upper()
    if code not in UNAUTHORIZED_CODES:
        raise ValueError("this check covers R10 and R11 only")
    if return_available < original_settlement:
        raise ValueError("return available before the original entry settled")
    win = return_window(original_settlement, review_completed, calendar)
    late = return_available > win.deadline
    rsettle = return_settlement or return_available
    dishonor_by = calendar.add(rsettle, dishonor_window) if dishonor_window is not None else None
    out = [
        Action(
            "dishonor: return untimely",
            "yes" if late else "no",
            (
                f"return available {return_available}, deadline {win.deadline} ({win.binding})"
                if late
                else f"return available {return_available} met the deadline {win.deadline} ({win.binding})"
            )
            + (
                "" if review_completed else "; WSUD review date unknown, so only the 60-day clock was checked"
            ),
            dishonor_by if late else None,
        ),
        Action(
            "dishonor: misrouted",
            "yes" if misrouted else "no",
            "return was sent to the wrong ODFI" if misrouted else "not flagged as misrouted",
            dishonor_by if misrouted else None,
        ),
        Action(
            "dishonor: debit was authorized",
            "no",
            "only administrative reasons support a dishonor; proof of authorization is not one "
            "(the RFI asks whether a new path such as arbitration should exist)",
        ),
        Action(
            "other administrative dishonor reasons",
            "only_if",
            "listed in the licensed Nacha Rules; check them there",
        ),
    ]
    if code == "R10":
        out.append(
            Action(
                "reinitiate the debit",
                "no",
                "an Originator cannot reinitiate a debit returned R10",
            )
        )
    else:
        out.append(
            Action(
                "send a corrected new entry",
                "only_if" if not error_corrected else "yes",
                "R11 allows a new entry that fixes the error under the original authorization, "
                "within 60 days of the return's settlement date",
                rsettle + dt.timedelta(days=60),
            )
        )
        out.append(
            Action("reinitiate the same entry unchanged", "no", "only a corrected entry is allowed after R11")
        )
    out.append(
        Action(
            "pursue the customer outside the ACH Network",
            "outside_ach",
            "not covered here; it turns on the Originator's agreement with the customer and on "
            "applicable law",
        )
    )
    return out
