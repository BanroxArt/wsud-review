"""Proof-of-authorization evidence pack for an ODFI or Originator.

The pack collects what the Originator recorded when the consumer authorized
the debit and lays it next to the disputed entry: the authorization itself,
how the person was authenticated, how the account was validated, the terms
compared with the entry, earlier payments under the same authorization, and
any revocation. It also lists gaps.

The gap list is an evidence-completeness check written from an engineer's
side: what an RDFI reviewer or an arbitrator would reasonably ask for. It is
not the Nacha Rules' authorization requirements, which are in the licensed
Rules and are not reproduced here. A complete pack does not make a debit
authorized; it lets someone else judge.

Nacha's October 2026 RFI asks whether an RDFI should request this proof while
reviewing a WSUD, before it returns, and floats an arbitration process for
higher-dollar disputes. Neither exists yet. Today an RDFI may ask for proof and
the ODFI has 10 banking days to provide it or give permission to return.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .model import InputError, parse_date, parse_ts

SEC_CODES = frozenset({"PPD", "WEB", "TEL", "CCD", "CTX"})
AUTH_TYPES = frozenset({"single", "recurring", "standing"})
VALIDATION_METHODS = frozenset(
    {"prenote", "micro_entry", "open_banking", "screen_scrape", "third_party_service"}
)
PROVISIONING = frozenset(
    {"direct_to_originator", "third_party_service_provider", "open_banking", "screen_scrape"}
)

# Evidence an outside reviewer would expect to see, by SEC code. Engineering
# judgement, not the Rules' text.
EXPECTED: Mapping[str, tuple[tuple[str, str], ...]] = {
    "WEB": (
        ("authorized_at", "timestamp of the consent"),
        ("ip", "source address of the session that consented"),
        ("session_id", "session or request id tying consent to a login"),
        ("consent_text_sha256", "hash of the exact consent wording shown"),
    ),
    "TEL": (
        ("authorized_at", "timestamp of the call"),
        ("recording_id", "call recording or the written notice sent after the call"),
    ),
    "PPD": (
        ("authorized_at", "date the authorization was signed"),
        ("document_sha256", "hash of the signed or similarly authenticated authorization"),
    ),
    "CCD": (("authorized_at", "date of the agreement"), ("document_sha256", "hash of the agreement")),
    "CTX": (("authorized_at", "date of the agreement"), ("document_sha256", "hash of the agreement")),
}


@dataclass(frozen=True)
class Payment:
    settlement: dt.date
    amount_cents: int
    return_code: str = ""
    trace: str = ""

    @property
    def paid(self) -> bool:
        return not self.return_code


@dataclass(frozen=True)
class Authorization:
    originator: str
    company_id: str
    sec_code: str
    auth_type: str
    authorized_at: dt.datetime | None
    receiver_name: str
    account_last4: str
    provisioning: str = ""
    terms_amount_cents: int | None = None
    terms_amount_max_cents: int | None = None
    terms_frequency: str = ""
    terms_first_date: dt.date | None = None
    evidence: Mapping[str, str] = field(default_factory=dict)
    validation_method: str = ""
    validation_result: str = ""
    validation_at: dt.datetime | None = None
    validation_name_match: str = ""
    revoked_at: dt.datetime | None = None


@dataclass(frozen=True)
class Disputed:
    settlement: dt.date
    amount_cents: int
    trace: str
    return_code: str = ""
    individual_name: str = ""


def _opt_ts(d: Mapping[str, Any], key: str, where: str) -> dt.datetime | None:
    return None if d.get(key) in (None, "") else parse_ts(d[key], f"{where}.{key}")


def load_pack_input(d: Mapping[str, Any]) -> tuple[Authorization, Disputed, list[Payment]]:
    a = d.get("authorization")
    e = d.get("entry")
    if not isinstance(a, Mapping) or not isinstance(e, Mapping):
        raise InputError("expected 'authorization' and 'entry' objects")
    sec = str(a.get("sec_code", "")).upper()
    if sec not in SEC_CODES:
        raise InputError(f"authorization.sec_code must be one of {sorted(SEC_CODES)}")
    typ = str(a.get("type", ""))
    if typ not in AUTH_TYPES:
        raise InputError(f"authorization.type must be one of {sorted(AUTH_TYPES)}")
    prov = str(a.get("provisioning", ""))
    if prov and prov not in PROVISIONING:
        raise InputError(f"authorization.provisioning must be one of {sorted(PROVISIONING)}")
    terms = a.get("terms") or {}
    val = a.get("account_validation") or {}
    method = str(val.get("method", ""))
    if method and method not in VALIDATION_METHODS:
        raise InputError(f"account_validation.method must be one of {sorted(VALIDATION_METHODS)}")
    ev = {k: str(v) for k, v in (a.get("evidence") or {}).items() if v not in (None, "")}
    auth = Authorization(
        originator=str(a.get("originator", "")),
        company_id=str(a.get("company_id", "")),
        sec_code=sec,
        auth_type=typ,
        authorized_at=_opt_ts(a, "authorized_at", "authorization"),
        receiver_name=str(a.get("receiver_name", "")),
        account_last4=str(a.get("account_last4", ""))[-4:],
        provisioning=prov,
        terms_amount_cents=terms.get("amount_cents"),
        terms_amount_max_cents=terms.get("amount_max_cents"),
        terms_frequency=str(terms.get("frequency", "")),
        terms_first_date=None if not terms.get("first_date") else parse_date(terms["first_date"], "terms"),
        evidence=ev,
        validation_method=method,
        validation_result=str(val.get("result", "")),
        validation_at=_opt_ts(val, "at", "account_validation"),
        validation_name_match=str(val.get("name_match", "")),
        revoked_at=_opt_ts(a, "revoked_at", "authorization"),
    )
    disputed = Disputed(
        settlement=parse_date(e.get("settlement"), "entry.settlement"),
        amount_cents=int(e.get("amount_cents", 0)),
        trace=str(e.get("trace", "")),
        return_code=str(e.get("return_code", "")).upper(),
        individual_name=str(e.get("individual_name", "")),
    )
    pays: list[Payment] = []
    raw = d.get("payments") or []
    if not isinstance(raw, Sequence):
        raise InputError("payments must be a list")
    for i, p in enumerate(raw):
        pays.append(
            Payment(
                settlement=parse_date(p.get("settlement"), f"payments[{i}].settlement"),
                amount_cents=int(p.get("amount_cents", 0)),
                return_code=str(p.get("return_code", "") or "").upper(),
                trace=str(p.get("trace", "")),
            )
        )
    pays.sort(key=lambda p: p.settlement)
    return auth, disputed, pays


@dataclass(frozen=True)
class Gap:
    code: str
    detail: str


def gaps(auth: Authorization, entry: Disputed, payments: list[Payment]) -> list[Gap]:
    out: list[Gap] = []
    have = dict(auth.evidence)
    if auth.authorized_at is not None:
        have["authorized_at"] = auth.authorized_at.isoformat()
    for key, what in EXPECTED.get(auth.sec_code, ()):
        if key not in have:
            out.append(Gap("POA-MISSING-" + key.upper().replace("_", "-"), f"no {what}"))
    if auth.sec_code == "WEB" and not auth.validation_method:
        out.append(Gap("POA-NO-ACCOUNT-VALIDATION", "no record of how the account number was validated"))
    if auth.validation_result and auth.validation_result != "pass":
        out.append(
            Gap("POA-VALIDATION-NOT-PASSED", f"account validation result was {auth.validation_result}")
        )
    if auth.validation_name_match == "no_match":
        out.append(Gap("POA-VALIDATION-NAME-MISMATCH", "account owner name did not match at validation"))
    if auth.authorized_at is not None and auth.authorized_at.date() > entry.settlement:
        out.append(Gap("POA-AUTH-AFTER-ENTRY", "authorization is dated after the entry settled"))
    if auth.revoked_at is not None and auth.revoked_at.date() <= entry.settlement:
        out.append(Gap("POA-REVOKED-BEFORE-ENTRY", "authorization was revoked on or before settlement"))
    if auth.auth_type == "single" and any(p.paid and p.trace != entry.trace for p in payments):
        out.append(Gap("POA-SINGLE-USED-TWICE", "single-entry authorization but earlier paid entries exist"))
    out.extend(term_mismatches(auth, entry))
    return out


def term_mismatches(auth: Authorization, entry: Disputed) -> list[Gap]:
    """Differences between the entry and the authorized terms (the R11 side)."""
    out: list[Gap] = []
    if (
        auth.terms_amount_cents is not None
        and auth.terms_amount_max_cents is None
        and entry.amount_cents != auth.terms_amount_cents
    ):
        out.append(
            Gap(
                "POA-AMOUNT-DIFFERS",
                f"entry {entry.amount_cents / 100:.2f} vs authorized {auth.terms_amount_cents / 100:.2f}",
            )
        )
    if auth.terms_amount_max_cents is not None and entry.amount_cents > auth.terms_amount_max_cents:
        out.append(
            Gap(
                "POA-AMOUNT-OVER-MAX",
                f"entry {entry.amount_cents / 100:.2f} over max {auth.terms_amount_max_cents / 100:.2f}",
            )
        )
    if auth.terms_first_date is not None and entry.settlement < auth.terms_first_date:
        out.append(
            Gap("POA-EARLIER-THAN-AUTHORIZED", f"entry settled before first date {auth.terms_first_date}")
        )
    return out


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def build_pack(auth: Authorization, entry: Disputed, payments: list[Payment]) -> dict[str, Any]:
    """The pack as a JSON-ready dict with a SHA-256 over its canonical form."""
    prior = [p for p in payments if p.settlement < entry.settlement and p.trace != entry.trace]
    paid = [p for p in prior if p.paid]
    returned = [p for p in prior if not p.paid]
    body: dict[str, Any] = {
        "kind": "wsud-review/poa-pack/v1",
        "authorization": {
            "originator": auth.originator,
            "company_id": auth.company_id,
            "sec_code": auth.sec_code,
            "type": auth.auth_type,
            "authorized_at": auth.authorized_at.isoformat() if auth.authorized_at else None,
            "receiver_name": auth.receiver_name,
            "account_last4": auth.account_last4,
            "provisioning": auth.provisioning or None,
            "terms": {
                "amount_cents": auth.terms_amount_cents,
                "amount_max_cents": auth.terms_amount_max_cents,
                "frequency": auth.terms_frequency or None,
                "first_date": auth.terms_first_date.isoformat() if auth.terms_first_date else None,
            },
            "evidence": dict(sorted(auth.evidence.items())),
            "revoked_at": auth.revoked_at.isoformat() if auth.revoked_at else None,
        },
        "account_validation": {
            "method": auth.validation_method or None,
            "result": auth.validation_result or None,
            "at": auth.validation_at.isoformat() if auth.validation_at else None,
            "name_match": auth.validation_name_match or None,
        },
        "disputed_entry": {
            "settlement": entry.settlement.isoformat(),
            "amount_cents": entry.amount_cents,
            "trace": entry.trace,
            "return_code": entry.return_code or None,
            "individual_name": entry.individual_name,
        },
        "prior_payments": {
            "paid": len(paid),
            "paid_total_cents": sum(p.amount_cents for p in paid),
            "returned": [{"settlement": p.settlement.isoformat(), "code": p.return_code} for p in returned],
            "first_paid": paid[0].settlement.isoformat() if paid else None,
            "last_paid": paid[-1].settlement.isoformat() if paid else None,
        },
        "gaps": [{"code": g.code, "detail": g.detail} for g in gaps(auth, entry, payments)],
        "not_proven": [
            "that the person who consented is the account holder, beyond the evidence listed",
            "anything about the goods or services; the ODFI authorization warranty does not cover them",
        ],
    }
    body["sha256"] = hashlib.sha256(_canon(body).encode()).hexdigest()
    return body


def verify_pack(pack: Mapping[str, Any]) -> bool:
    """True if the pack's sha256 matches its content."""
    body = {k: v for k, v in pack.items() if k != "sha256"}
    return hashlib.sha256(_canon(body).encode()).hexdigest() == pack.get("sha256")


def _money(c: int | None) -> str:
    return "-" if c is None else f"{c / 100:,.2f}"


def pack_markdown(pack: Mapping[str, Any]) -> str:
    a = pack["authorization"]
    v = pack["account_validation"]
    e = pack["disputed_entry"]
    p = pack["prior_payments"]
    t = a["terms"]
    lines = [
        f"# Proof of authorization: {a['originator']} ({a['company_id']})",
        "",
        "Prepared from the Originator's records for the RDFI reviewing a claim. Engineering summary, "
        "not legal advice.",
        "",
        "## Disputed entry",
        "",
        f"- Settled {e['settlement']}, amount {_money(e['amount_cents'])}, trace {e['trace']}",
        f"- Individual Name on the entry: {e['individual_name'] or '-'}",
        f"- Return code received: {e['return_code'] or 'none yet'}",
        "",
        "## Authorization",
        "",
        f"- SEC code {a['sec_code']}, {a['type']} authorization",
        f"- Given {a['authorized_at'] or 'unknown'} by {a['receiver_name'] or '-'}, "
        f"account ending {a['account_last4']}",
        f"- Account information provided: {a['provisioning'] or 'not recorded'}",
        f"- Terms: amount {_money(t['amount_cents'])}, max {_money(t['amount_max_cents'])}, "
        f"frequency {t['frequency'] or '-'}, first date {t['first_date'] or '-'}",
        f"- Revoked: {a['revoked_at'] or 'no record'}",
        "",
        "## Authentication and device evidence",
        "",
    ]
    lines += [f"- {k}: {val}" for k, val in a["evidence"].items()] or ["- none recorded"]
    lines += [
        "",
        "## Account validation",
        "",
        f"- Method {v['method'] or 'none recorded'}, result {v['result'] or '-'}, at {v['at'] or '-'}, "
        f"owner name {v['name_match'] or '-'}",
        "",
        "## Earlier payments under this authorization",
        "",
        f"- {p['paid']} paid, total {_money(p['paid_total_cents'])}, from {p['first_paid'] or '-'} "
        f"to {p['last_paid'] or '-'}",
    ]
    lines += [f"- returned {r['settlement']} {r['code']}" for r in p["returned"]]
    lines += ["", "## Gaps", ""]
    lines += [f"- {g['code']}: {g['detail']}" for g in pack["gaps"]] or ["- none found by this check"]
    lines += ["", "## What this pack does not show", ""]
    lines += [f"- {x}" for x in pack["not_proven"]]
    lines += ["", f"Pack SHA-256: `{pack['sha256']}`", ""]
    return "\n".join(lines)
