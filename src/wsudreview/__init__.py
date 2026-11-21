"""wsud-review: claims of unauthorized ACH debits, from both ends.

RDFI side: explainable first-party fraud indicators and the Regulation E and
Nacha clocks for one claim. ODFI side: a proof-of-authorization pack and what
can and cannot be done after an R10 or R11. Plus a linter for Company Entry
Descriptions and the indicator fields floated in Nacha's October 2026 RFI.
Standard library only. Engineering checklist, not legal advice.
"""

from __future__ import annotations

from .after_return import Action, after_return
from .busdays import FEDERAL_RESERVE, MON_FRI, MON_SAT, BusinessCalendar, from_iterable, weekdays_only
from .holidays import federal_reserve_closures, federal_reserve_holidays
from .indicators import Config, Indicator, Lean, Review, Strength, amount_tier, name_match, review
from .lint import Codec, Finding, lint_description, lint_file, lint_indicators
from .model import Account, AchEntry, Case, Claim, Event, InputError
from .poa import build_pack, gaps, load_pack_input, pack_markdown, verify_pack
from .report import review_markdown
from .timing import (
    RegEWindows,
    ReturnWindow,
    ReviewBudget,
    extended_return_deadline,
    poa_due,
    reg_e_windows,
    return_was_timely,
    return_window,
    review_budget,
    wsud_review_deadline,
)

__version__ = "0.1.0"

__all__ = [
    "FEDERAL_RESERVE",
    "MON_FRI",
    "MON_SAT",
    "Account",
    "AchEntry",
    "Action",
    "BusinessCalendar",
    "Case",
    "Claim",
    "Codec",
    "Config",
    "Event",
    "Finding",
    "Indicator",
    "InputError",
    "Lean",
    "RegEWindows",
    "ReturnWindow",
    "Review",
    "ReviewBudget",
    "Strength",
    "__version__",
    "after_return",
    "amount_tier",
    "build_pack",
    "extended_return_deadline",
    "federal_reserve_closures",
    "federal_reserve_holidays",
    "from_iterable",
    "gaps",
    "lint_description",
    "lint_file",
    "lint_indicators",
    "load_pack_input",
    "name_match",
    "pack_markdown",
    "poa_due",
    "reg_e_windows",
    "return_was_timely",
    "return_window",
    "review",
    "review_budget",
    "review_markdown",
    "verify_pack",
    "weekdays_only",
    "wsud_review_deadline",
]
