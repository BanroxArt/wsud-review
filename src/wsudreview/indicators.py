"""Explainable indicators for one claim of an unauthorized ACH debit.

Each indicator says which way it leans (``authorized``: the claim may be
false; ``unauthorized``: the claim looks genuine or the account may be taken
over; ``context``: neither), how strong it is, and the records behind it.

Nothing here decides a claim. Regulation E requires an investigation and a
written explanation when an institution finds no error (12 CFR 1005.11(d)),
and a list of signals is neither. The output picks a review depth and the
questions a person should answer; the result field always says no decision
was made.

Most indicators follow the factors in Nacha's July 31, 2026 article "How Some
RDFIs Review Customer Written Statements of Unauthorized Debits for First-Party
Fraud": dollar amount, name match, account validation, history with the same
Originator, negative balance, account age, type of transaction, and prior
claims. The ones marked ``engineering`` are additions from this package and
are not in that article.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

from .busdays import FEDERAL_RESERVE, BusinessCalendar
from .model import AchEntry, Case, Event
from .timing import RegEWindows, ReturnWindow, ReviewBudget, reg_e_windows, return_window, review_budget

NACHA_REVIEW_ARTICLE = "nacha-2026-07-31"
ENGINEERING = "engineering"


class Lean(StrEnum):
    AUTHORIZED = "authorized"
    UNAUTHORIZED = "unauthorized"
    CONTEXT = "context"


class Strength(StrEnum):
    STRONG = "strong"
    MODERATE = "moderate"
    WEAK = "weak"
    INFO = "info"


@dataclass(frozen=True)
class Indicator:
    code: str
    lean: Lean
    strength: Strength
    summary: str
    evidence: tuple[str, ...] = ()
    source: str = NACHA_REVIEW_ARTICLE

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["lean"] = self.lean.value
        d["strength"] = self.strength.value
        d["evidence"] = list(self.evidence)
        return d


# Words in a Company Name or Company Entry Description that suggest the debit
# funds an account elsewhere. Nacha's article names debits from another
# financial institution, a crypto exchange, a brokerage or a digital wallet.
DEFAULT_FUNDING_WORDS = (
    "ACCT FUND",
    "FUNDING",
    "ADD FUNDS",
    "TRANSFER",
    "XFER",
    "WALLET",
    "CRYPTO",
    "BROKERAGE",
    "INVEST",
    "DEPOSIT",
    "TOP UP",
    "TOPUP",
    "LOAD",
)


@dataclass(frozen=True)
class Config:
    """Thresholds. The defaults are examples to start from, not guidance.

    ``amount_tiers`` are cents boundaries; a claim at or above the last one is
    tier ``len(amount_tiers)``. Nacha leaves tiers to each RDFI.
    """

    amount_tiers: tuple[int, ...] = (25_000, 250_000, 1_000_000)
    enhanced_from_tier: int = 2
    new_account_days: int = 60
    lookback_days: int = 365
    repeat_claims: int = 2
    takeover_window_days: int = 7
    late_claim_days: int = 30
    active_logins_for_late_claim: int = 3
    known_device_min_logins: int = 2
    short_budget_banking_days: int = 3
    funding_words: tuple[str, ...] = DEFAULT_FUNDING_WORDS


_PUNCT = re.compile(r"[^A-Z0-9 ]+")
_SUFFIX = frozenset({"JR", "SR", "II", "III", "IV", "MR", "MRS", "MS", "DR"})


def _tokens(name: str) -> list[str]:
    return [t for t in _PUNCT.sub(" ", name.upper()).split() if t not in _SUFFIX]


def name_match(individual_name: str, holders: Iterable[str]) -> str:
    """``match``, ``partial``, ``mismatch`` or ``absent``.

    The Individual Name field is 22 characters and free text, so word order and
    truncation vary. A match is every word of one name found in the other, with
    a single letter matching any word that starts with it. A partial is a
    shared surname-like word (three letters or more) without a full match.
    """
    ind = _tokens(individual_name)
    if not ind:
        return "absent"
    best = "mismatch"
    for h in holders:
        ht = _tokens(h)
        if not ht:
            continue

        def covered(a: list[str], b: list[str]) -> bool:
            return all(any(x == y or (len(x) == 1 and y.startswith(x)) for y in b) for x in a)

        if covered(ind, ht) or covered(ht, ind):
            return "match"
        # Truncated last word in a 22-character field.
        if (
            len(individual_name.strip()) >= 21
            and covered(ind[:-1], ht)
            and any(y.startswith(ind[-1]) for y in ht)
        ):
            return "match"
        if {t for t in ind if len(t) >= 3} & {t for t in ht if len(t) >= 3}:
            best = "partial"
    return best


def amount_tier(amount_cents: int, tiers: tuple[int, ...]) -> int:
    return sum(1 for t in tiers if amount_cents >= t)


def _fmt(a: AchEntry) -> str:
    who = a.company_name or a.company_id
    return f"{a.settlement.isoformat()} {a.direction} {a.amount_cents / 100:.2f} {who}"


def _ev(e: Event, *keys: str) -> str:
    bits = [f"{k}={e.get(k)}" for k in keys if e.get(k)]
    return f"{e.at.isoformat()} {e.kind} " + " ".join(bits)


@dataclass
class _Ctx:
    case: Case
    cfg: Config
    disputed: AchEntry
    debit_day: dt.datetime
    out: list[Indicator] = field(default_factory=list)

    def add(self, *a: Any, **k: Any) -> None:
        self.out.append(Indicator(*a, **k))


def _known_devices(case: Case, before: dt.datetime, cfg: Config) -> set[str]:
    seen: dict[str, int] = {}
    for e in case.events:
        if e.kind == "login" and e.at < before and e.get("device_id"):
            seen[e.get("device_id")] = seen.get(e.get("device_id"), 0) + 1
    return {d for d, n in seen.items() if n >= cfg.known_device_min_logins} | set(case.account.known_devices)


def _history_with_originator(c: _Ctx) -> None:
    d = c.disputed
    lookback = d.settlement - dt.timedelta(days=c.cfg.lookback_days)
    prior = [
        a
        for a in c.case.ach
        if a.company_id == d.company_id and lookback <= a.settlement < d.settlement and a.trace != d.trace
    ]
    paid = [a for a in prior if a.direction == "debit" and not a.disputed and not a.return_code]
    credits = [a for a in prior if a.direction == "credit" and not a.disputed and not a.return_code]
    if paid:
        c.add(
            "FP-PRIOR-PAID-SAME-ORIGINATOR",
            Lean.AUTHORIZED,
            Strength.STRONG if len(paid) >= 2 else Strength.MODERATE,
            f"{len(paid)} earlier debit(s) from company ID {d.company_id} posted and were not disputed",
            tuple(_fmt(a) for a in paid[-5:]),
        )
    if credits:
        c.add(
            "FP-CREDIT-FROM-ORIGINATOR",
            Lean.AUTHORIZED,
            Strength.MODERATE,
            "undisputed credit(s) from the same company ID before the debit, as with a loan "
            "disbursed and then repaid",
            tuple(_fmt(a) for a in credits[-5:]),
        )
    after = [
        a
        for a in c.case.ach
        if a.direction == "credit"
        and not a.return_code
        and d.settlement <= a.settlement <= c.case.claim.received
        and (a.company_id == d.company_id or (d.company_name and a.company_name == d.company_name))
    ]
    if after:
        c.add(
            "FP-CLAIM-AFTER-BENEFIT",
            Lean.AUTHORIZED,
            Strength.STRONG,
            "money came back to this account from the same originator after the disputed debit and "
            "before the claim (a wallet or account funded, then cashed out)",
            tuple(_fmt(a) for a in after),
            source=ENGINEERING,
        )
    if not prior and not after and not _validations(c):
        c.add(
            "UA-NO-RELATIONSHIP",
            Lean.UNAUTHORIZED,
            Strength.MODERATE,
            f"no earlier entry from company ID {d.company_id} and no account validation in "
            f"{c.cfg.lookback_days} days",
        )


def _validations(c: _Ctx) -> list[Event]:
    d = c.disputed
    out = []
    for e in c.case.events:
        if e.kind != "validation" or e.at > c.debit_day:
            continue
        if e.get("company_id") and e.get("company_id") != d.company_id:
            continue
        out.append(e)
    return out


def _validation_and_links(c: _Ctx) -> None:
    vals = _validations(c)
    if vals:
        c.add(
            "FP-ACCOUNT-VALIDATED",
            Lean.AUTHORIZED,
            Strength.MODERATE,
            "the account was validated before the debit (prenote, micro-entry or an account check the "
            "RDFI answered)",
            tuple(_ev(e, "method", "party", "company_id") for e in vals),
        )
    links = [e for e in c.case.events if e.kind == "link" and e.at <= c.debit_day]
    for link in links:
        known = _known_devices(c.case, link.at, c.cfg)
        dev = link.get("device_id")
        recent_change = [
            p
            for p in c.case.events
            if p.kind == "profile_change"
            and link.at - dt.timedelta(days=c.cfg.takeover_window_days) <= p.at <= link.at
        ]
        if dev and dev in known and not recent_change:
            c.add(
                "FP-LINKED-BY-HOLDER",
                Lean.AUTHORIZED,
                Strength.STRONG,
                "the account was linked through an aggregator or open banking consent in a session on a "
                "device the holder had used before, with no credential or contact change around it",
                (_ev(link, "via", "party", "device_id"),),
                source=ENGINEERING,
            )
        elif dev and dev not in known:
            c.add(
                "UA-LINK-FROM-NEW-DEVICE",
                Lean.UNAUTHORIZED,
                Strength.MODERATE,
                "the account link came from a device not seen on this account before",
                (_ev(link, "via", "party", "device_id"),),
                source=ENGINEERING,
            )


def _takeover(c: _Ctx) -> None:
    lo = c.debit_day - dt.timedelta(days=c.cfg.takeover_window_days)
    changes = [p for p in c.case.events if p.kind == "profile_change" and lo <= p.at <= c.debit_day]
    if changes:
        c.add(
            "UA-ACCOUNT-TAKEOVER-SIGNS",
            Lean.UNAUTHORIZED,
            Strength.STRONG,
            f"credential or contact changes in the {c.cfg.takeover_window_days} days before the debit",
            tuple(_ev(p, "field", "device_id") for p in changes),
            source=ENGINEERING,
        )


def _name(c: _Ctx) -> None:
    m = name_match(c.disputed.individual_name, c.case.account.holder_names)
    if m == "match":
        c.add(
            "FP-NAME-MATCH",
            Lean.AUTHORIZED,
            Strength.WEAK,
            "Individual Name on the entry matches a name on the account",
            (c.disputed.individual_name,),
        )
    elif m == "mismatch":
        c.add(
            "UA-NAME-MISMATCH",
            Lean.UNAUTHORIZED,
            Strength.MODERATE,
            "Individual Name on the entry does not match any name on the account",
            (c.disputed.individual_name,),
        )
    elif m == "partial":
        c.add(
            "CX-NAME-PARTIAL",
            Lean.CONTEXT,
            Strength.INFO,
            "Individual Name shares a surname with the account but is not a full match (household member?)",
            (c.disputed.individual_name,),
        )


def _balance_age_type(c: _Ctx) -> None:
    d = c.disputed
    if d.balance_after_cents is not None and d.balance_after_cents < 0:
        c.add(
            "FP-NEGATIVE-BALANCE",
            Lean.AUTHORIZED,
            Strength.WEAK,
            "the debit took the account negative; a claim also clears the overdraft",
            (f"balance after posting {d.balance_after_cents / 100:.2f}",),
        )
    age = (c.case.claim.received - c.case.account.opened).days
    if age < c.cfg.new_account_days:
        c.add(
            "FP-NEW-ACCOUNT",
            Lean.AUTHORIZED,
            Strength.WEAK,
            f"account opened {age} days before the claim",
            (f"opened {c.case.account.opened.isoformat()}",),
        )
    text = f"{d.company_name} {d.description}".upper()
    hits = [w for w in c.cfg.funding_words if w in text]
    if hits:
        c.add(
            "CX-FUNDING-DEBIT",
            Lean.CONTEXT,
            Strength.INFO,
            "the entry looks like it funds an account elsewhere (wallet, brokerage, exchange, new account)",
            (f"{d.company_name} / {d.description}", "matched: " + ", ".join(hits)),
        )


def _received_at(c: _Ctx) -> dt.datetime:
    return dt.datetime.combine(c.case.claim.received, dt.time(), tzinfo=dt.UTC)


def _claims(c: _Ctx) -> None:
    received = _received_at(c)
    lo = received - dt.timedelta(days=c.cfg.lookback_days)
    prior = [e for e in c.case.events if e.kind == "claim" and lo <= e.at < received]
    if len(prior) >= c.cfg.repeat_claims:
        c.add(
            "FP-REPEAT-CLAIMANT",
            Lean.AUTHORIZED,
            Strength.MODERATE,
            f"{len(prior)} earlier dispute(s) on this account in {c.cfg.lookback_days} days "
            "(could also be a customer who needs help securing the account)",
            tuple(_ev(e, "channel", "outcome") for e in prior),
        )


def _late_claim(c: _Ctx) -> None:
    days = (c.case.claim.received - c.disputed.settlement).days
    if days < c.cfg.late_claim_days:
        return
    received = _received_at(c)
    logins = [e for e in c.case.events if e.kind == "login" and c.debit_day <= e.at < received]
    if len(logins) >= c.cfg.active_logins_for_late_claim:
        c.add(
            "FP-LATE-CLAIM-ACTIVE-HOLDER",
            Lean.AUTHORIZED,
            Strength.WEAK,
            f"claim made {days} days after settlement while the holder signed in {len(logins)} times "
            "in between",
            (f"first {logins[0].at.isoformat()}", f"last {logins[-1].at.isoformat()}"),
            source=ENGINEERING,
        )


def _r11_shape(c: _Ctx) -> None:
    if c.case.claim.reason in {"wrong_amount", "wrong_date"}:
        c.add(
            "CX-R11-NOT-R10",
            Lean.CONTEXT,
            Strength.INFO,
            "the customer describes an error in an authorized debit; Nacha's public R11 page covers "
            "wrong amount or date, and an R11 lets the Originator correct and send a new entry",
            (c.case.claim.reason,),
            source="nacha-r11",
        )
    elif c.case.claim.reason == "revoked":
        c.add(
            "CX-REVOKED",
            Lean.CONTEXT,
            Strength.INFO,
            "customer says authorization was revoked with the Originator; ask for when and how",
            (c.case.claim.reason,),
        )


def _wsud_intake(c: _Ctx) -> None:
    cl = c.case.claim
    if cl.wsud_signed is None:
        c.add(
            "CX-WSUD-NOT-SIGNED",
            Lean.CONTEXT,
            Strength.INFO,
            "no signed WSUD on file yet; the RDFI needs one before an R10 or R11 return",
            source="nacha-public-pages",
        )
        return
    presented = cl.presented or cl.entry.settlement
    if cl.wsud_signed < presented:
        c.add(
            "CX-WSUD-DATED-EARLY",
            Lean.CONTEXT,
            Strength.INFO,
            "WSUD is dated before the entry was presented (posted or shown as pending); since October 1, "
            "2024 it may be signed on or after that date, not before",
            (f"signed {cl.wsud_signed}", f"presented {presented}"),
            source="nacha-public-pages",
        )


def _timing(c: _Ctx, reg_e: RegEWindows, budget: ReviewBudget) -> None:
    if budget.nacha_return_closed:
        c.add(
            "CX-NACHA-WINDOW-CLOSED",
            Lean.CONTEXT,
            Strength.INFO,
            "the extended return window has passed; Regulation E error resolution still applies if "
            "the notice was timely, without an ACH return to recover through",
            (f"return had to be available by {budget.return_available_by.isoformat()}",),
            source="nacha-public-pages",
        )
    elif budget.banking_days <= c.cfg.short_budget_banking_days:
        c.add(
            "CX-REVIEW-SQUEEZE",
            Lean.CONTEXT,
            Strength.INFO,
            f"only {budget.banking_days} banking day(s) to review before the return must be sent",
            (
                f"last transmit {budget.last_transmit.isoformat()}",
                f"proof of authorization requested today is due {budget.poa_if_requested_today.isoformat()}",
            ),
            source=ENGINEERING,
        )
    if reg_e.notice_timely is False:
        c.add(
            "CX-REG-E-NOTICE-LATE",
            Lean.CONTEXT,
            Strength.INFO,
            "notice arrived more than 60 days after the statement was sent (1005.11(b)(1)(i)); check "
            "1005.6(b)(4) for extensions before treating it as late",
            (f"statement sent {c.case.account.statement_sent}",),
            source="12 CFR 1005.11",
        )


@dataclass(frozen=True)
class Review:
    claim_id: str
    indicators: tuple[Indicator, ...]
    review_level: str
    reasons: tuple[str, ...]
    questions: tuple[str, ...]
    amount_tier: int
    reg_e: RegEWindows
    nacha_return: ReturnWindow
    budget: ReviewBudget
    decision: str = "none: signals for a reviewer; this tool never approves or denies a claim"

    def codes(self) -> list[str]:
        return [i.code for i in self.indicators]

    def leaning(self, lean: Lean) -> list[Indicator]:
        return [i for i in self.indicators if i.lean is lean]

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "decision": self.decision,
            "review_level": self.review_level,
            "reasons": list(self.reasons),
            "amount_tier": self.amount_tier,
            "indicators": [i.to_dict() for i in self.indicators],
            "questions": list(self.questions),
            "reg_e": self.reg_e.to_dict(),
            "nacha_return": self.nacha_return.to_dict(),
            "review_budget": self.budget.to_dict(),
        }


def _questions(ind: list[Indicator], budget: ReviewBudget, tier: int, cfg: Config) -> list[str]:
    codes = {i.code for i in ind}
    q: list[str] = []
    if "FP-PRIOR-PAID-SAME-ORIGINATOR" in codes:
        q.append("Ask the customer about the earlier payments to this company. Same company, same terms?")
    if "FP-CLAIM-AFTER-BENEFIT" in codes:
        q.append("Where did the money that came back from this originator go?")
    if "UA-ACCOUNT-TAKEOVER-SIGNS" in codes or "UA-LINK-FROM-NEW-DEVICE" in codes:
        q.append("Treat as possible account takeover first: confirm the profile changes with the customer.")
    if "FP-REPEAT-CLAIMANT" in codes:
        q.append("Review the earlier claims and how each was resolved.")
    if "CX-R11-NOT-R10" in codes:
        q.append("Is this an error in an authorized debit (R11) rather than no authorization (R10)?")
    if tier >= cfg.enhanced_from_tier and not budget.nacha_return_closed:
        if budget.poa_arrives_in_time:
            q.append(f"Request proof of authorization from the ODFI; due {budget.poa_if_requested_today}.")
        else:
            q.append(
                "Proof of authorization requested today would be due "
                f"{budget.poa_if_requested_today}, after the review must end on {budget.review_until}."
            )
    return q


def review(case: Case, cfg: Config | None = None, calendar: BusinessCalendar = FEDERAL_RESERVE) -> Review:
    """Indicators, review depth and clocks for one claim."""
    cfg = cfg or Config()
    d = case.claim.entry
    debit_day = dt.datetime.combine(d.settlement, dt.time(23, 59, 59), tzinfo=dt.UTC)
    c = _Ctx(case=case, cfg=cfg, disputed=d, debit_day=debit_day)
    reg_e = reg_e_windows(
        case.claim.received,
        transfer=d.settlement,
        oral=case.claim.oral,
        statement_sent=case.account.statement_sent,
        first_deposit=case.account.first_deposit,
        calendar=calendar,
    )
    budget = review_budget(d.settlement, reg_e, calendar=calendar)
    nacha = return_window(d.settlement, case.claim.review_completed, calendar)
    _history_with_originator(c)
    _validation_and_links(c)
    _takeover(c)
    _name(c)
    _balance_age_type(c)
    _claims(c)
    _late_claim(c)
    _r11_shape(c)
    _wsud_intake(c)
    _timing(c, reg_e, budget)
    tier = amount_tier(d.amount_cents, cfg.amount_tiers)
    c.add(
        "CX-AMOUNT-TIER",
        Lean.CONTEXT,
        Strength.INFO,
        f"amount {d.amount_cents / 100:.2f} is tier {tier} of {len(cfg.amount_tiers)}",
    )
    strong_auth = [i for i in c.out if i.lean is Lean.AUTHORIZED and i.strength is Strength.STRONG]
    moderate_auth = [i for i in c.out if i.lean is Lean.AUTHORIZED and i.strength is Strength.MODERATE]
    unauth = [i for i in c.out if i.lean is Lean.UNAUTHORIZED]
    reasons: list[str] = []
    if strong_auth:
        reasons.append("strong first-party indicator: " + ", ".join(i.code for i in strong_auth))
    if len(moderate_auth) >= 2:
        reasons.append("two or more moderate first-party indicators")
    if tier >= cfg.enhanced_from_tier:
        reasons.append(f"amount tier {tier}")
    strong_unauth = [i for i in unauth if i.strength is Strength.STRONG]
    if strong_unauth:
        reasons.append("strong account-takeover indicator: " + ", ".join(i.code for i in strong_unauth))
    if strong_auth and unauth:
        reasons.append("indicators point both ways: " + ", ".join(i.code for i in unauth))
    level = "enhanced" if reasons else "standard"
    order = {Lean.UNAUTHORIZED: 0, Lean.AUTHORIZED: 1, Lean.CONTEXT: 2}
    rank = {Strength.STRONG: 0, Strength.MODERATE: 1, Strength.WEAK: 2, Strength.INFO: 3}
    ind = sorted(c.out, key=lambda i: (order[i.lean], rank[i.strength], i.code))
    return Review(
        claim_id=case.claim.claim_id,
        indicators=tuple(ind),
        review_level=level,
        reasons=tuple(reasons),
        questions=tuple(_questions(ind, budget, tier, cfg)),
        amount_tier=tier,
        reg_e=reg_e,
        nacha_return=nacha,
        budget=budget,
    )
