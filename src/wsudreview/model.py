"""Input records for an RDFI claim review, parsed from plain JSON.

Every date is ISO 8601. Timestamps may carry a zone; a bare date is read as
midnight UTC. Amounts are integer cents. Unknown keys are kept in ``extra`` so
a caller's own fields survive a round trip, but nothing here reads them.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any


class InputError(ValueError):
    """A case file that cannot be read. The message names the field."""


def parse_date(v: Any, where: str) -> dt.date:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if not isinstance(v, str):
        raise InputError(f"{where}: expected an ISO date, got {type(v).__name__}")
    try:
        return dt.date.fromisoformat(v[:10])
    except ValueError as e:
        raise InputError(f"{where}: bad date {v!r}") from e


def parse_ts(v: Any, where: str) -> dt.datetime:
    if isinstance(v, dt.datetime):
        ts = v
    elif isinstance(v, str):
        try:
            ts = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError as e:
            raise InputError(f"{where}: bad timestamp {v!r}") from e
    elif isinstance(v, dt.date):
        ts = dt.datetime(v.year, v.month, v.day)
    else:
        raise InputError(f"{where}: expected an ISO timestamp, got {type(v).__name__}")
    return ts if ts.tzinfo else ts.replace(tzinfo=dt.UTC)


def _req(d: Mapping[str, Any], key: str, where: str) -> Any:
    if key not in d or d[key] is None:
        raise InputError(f"{where}: missing {key!r}")
    return d[key]


def _int(v: Any, where: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise InputError(f"{where}: expected integer cents")
    return v


def _str(d: Mapping[str, Any], key: str) -> str:
    v = d.get(key)
    return "" if v is None else str(v)


@dataclass(frozen=True)
class AchEntry:
    """One ACH entry as the RDFI posted it."""

    direction: str  # "debit" or "credit"
    company_id: str
    company_name: str
    description: str
    sec_code: str
    amount_cents: int
    settlement: dt.date
    individual_name: str = ""
    trace: str = ""
    disputed: bool = False
    return_code: str = ""
    balance_after_cents: int | None = None

    @classmethod
    def from_dict(cls, d: Mapping[str, Any], where: str) -> AchEntry:
        direction = str(d.get("direction", "debit"))
        if direction not in {"debit", "credit"}:
            raise InputError(f"{where}: direction must be debit or credit")
        bal = d.get("balance_after_cents")
        return cls(
            direction=direction,
            company_id=str(_req(d, "company_id", where)).strip(),
            company_name=_str(d, "company_name").strip(),
            description=_str(d, "description").strip(),
            sec_code=_str(d, "sec_code").strip().upper(),
            amount_cents=_int(_req(d, "amount_cents", where), f"{where}.amount_cents"),
            settlement=parse_date(_req(d, "settlement", where), f"{where}.settlement"),
            individual_name=_str(d, "individual_name"),
            trace=_str(d, "trace"),
            disputed=bool(d.get("disputed", False)),
            return_code=_str(d, "return_code").upper(),
            balance_after_cents=None if bal is None else _int(bal, f"{where}.balance_after_cents"),
        )


@dataclass(frozen=True)
class Event:
    """Anything else in the account's history.

    kinds: ``validation`` (prenote, micro_entry, open_banking, api_check),
    ``link`` (an aggregator or open banking consent), ``login``,
    ``profile_change`` (password, email, phone, address, device_enrolled),
    ``claim`` (an earlier dispute on any channel).
    """

    kind: str
    at: dt.datetime
    attrs: Mapping[str, str] = field(default_factory=dict)

    def get(self, key: str) -> str:
        return self.attrs.get(key, "")

    @classmethod
    def from_dict(cls, d: Mapping[str, Any], where: str) -> Event:
        kind = str(_req(d, "kind", where))
        if kind not in EVENT_KINDS:
            raise InputError(f"{where}: unknown kind {kind!r}")
        attrs = {k: str(v) for k, v in d.items() if k not in {"kind", "at"} and v is not None}
        return cls(kind=kind, at=parse_ts(_req(d, "at", where), f"{where}.at"), attrs=attrs)


EVENT_KINDS = frozenset({"validation", "link", "login", "profile_change", "claim"})
CLAIM_REASONS = frozenset(
    {"not_authorized", "no_relationship", "unknown_originator", "revoked", "wrong_amount", "wrong_date"}
)


@dataclass(frozen=True)
class Account:
    opened: dt.date
    holder_names: tuple[str, ...]
    first_deposit: dt.date | None = None
    statement_sent: dt.date | None = None
    known_devices: frozenset[str] = frozenset()

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> Account:
        names = d.get("holder_names") or []
        if not isinstance(names, list) or not names:
            raise InputError("account: holder_names must be a non-empty list")
        fd = d.get("first_deposit")
        st = d.get("statement_sent")
        return cls(
            opened=parse_date(_req(d, "opened", "account"), "account.opened"),
            holder_names=tuple(str(n) for n in names),
            first_deposit=None if fd is None else parse_date(fd, "account.first_deposit"),
            statement_sent=None if st is None else parse_date(st, "account.statement_sent"),
            known_devices=frozenset(str(x) for x in d.get("known_devices") or []),
        )


@dataclass(frozen=True)
class Claim:
    claim_id: str
    received: dt.date
    oral: bool
    reason: str
    entry: AchEntry
    review_completed: dt.date | None = None
    wsud_signed: dt.date | None = None
    presented: dt.date | None = None

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> Claim:
        reason = str(d.get("reason", "not_authorized"))
        if reason not in CLAIM_REASONS:
            raise InputError(f"claim: reason must be one of {sorted(CLAIM_REASONS)}")
        rc = d.get("review_completed")
        ws = d.get("wsud_signed")
        pr = d.get("presented")
        entry = AchEntry.from_dict(_req(d, "entry", "claim"), "claim.entry")
        if entry.direction != "debit":
            raise InputError("claim.entry: only a debit can be claimed as unauthorized")
        return cls(
            claim_id=str(_req(d, "id", "claim")),
            received=parse_date(_req(d, "received", "claim"), "claim.received"),
            oral=str(d.get("channel", "written")) == "oral",
            reason=reason,
            entry=entry,
            review_completed=None if rc is None else parse_date(rc, "claim.review_completed"),
            wsud_signed=None if ws is None else parse_date(ws, "claim.wsud_signed"),
            presented=None if pr is None else parse_date(pr, "claim.presented"),
        )


@dataclass(frozen=True)
class Case:
    claim: Claim
    account: Account
    ach: tuple[AchEntry, ...]
    events: tuple[Event, ...]

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> Case:
        claim = Claim.from_dict(_req(d, "claim", "case"))
        account = Account.from_dict(_req(d, "account", "case"))
        ach: list[AchEntry] = []
        events: list[Event] = []
        hist = d.get("history") or []
        if not isinstance(hist, Sequence) or isinstance(hist, str):
            raise InputError("history must be a list")
        for i, h in enumerate(hist):
            where = f"history[{i}]"
            if not isinstance(h, Mapping):
                raise InputError(f"{where}: expected an object")
            if h.get("kind") == "ach":
                ach.append(AchEntry.from_dict(h, where))
            else:
                events.append(Event.from_dict(h, where))
        events.sort(key=lambda e: e.at)
        ach.sort(key=lambda a: a.settlement)
        if claim.received < claim.entry.settlement:
            raise InputError("claim: received before the entry settled")
        return cls(claim, account, tuple(ach), tuple(events))
