"""Lint Company Entry Descriptions and the indicator positions.

Two kinds of finding, never mixed:

``rule`` findings check requirements that are in force and described on
Nacha's public pages:

- "PAYROLL" for PPD credits paying wages, salaries and similar compensation,
  and "PURCHASE" for consumer e-commerce purchase debits (WEB, or TEL under a
  Standing Authorization), both effective March 20, 2026
  ("Risk Management Topics - Company Entry Descriptions").
- The Company Entry Description is a 10-position required field (ACH Guide
  for Developers). Purpose cannot be read from a file, so the purpose checks
  run only when the caller says what a batch is for.

``proposal`` findings describe the ideas in Nacha's October 2026 RFI. They are
PROPOSALS, NOT CURRENT RULES, and are reported for planning only:

- standard descriptions for account opening transfers, later account
  transfers, subscriptions, wallet loads and wallet payouts. The RFI names the
  use cases but no strings; the strings below are placeholders you replace.
- an authorization indicator (single, recurring, standing) and an account
  information provisioning indicator (direct to Originator, to a third-party
  service provider, open banking API, credential screen scraping), possibly in
  positions 77-78 of PPD, TEL and WEB debits. The RFI gives no values; the
  codec below is a placeholder. Today the Guide for Developers says those
  positions carry codes of significance to the Originator or ODFI with no
  standardized interpretation, so nothing in them is wrong under current rules.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .ach import BatchHeader, EntryRecord

PROPOSAL_NOTE = "proposal, not a current rule"

CURRENT_REQUIRED: Mapping[str, str] = {"payroll": "PAYROLL", "ecommerce_purchase": "PURCHASE"}

# Placeholders for the RFI's use cases. Nacha has proposed no strings.
PLACEHOLDER_PROPOSED: Mapping[str, str] = {
    "account_opening_transfer": "ACCT OPEN",
    "account_transfer": "ACCT XFER",
    "subscription": "SUBSCRIBE",
    "wallet_load": "WALLET LD",
    "wallet_payout": "WALLET OUT",
}

AUTH_TYPES = ("single", "recurring", "standing")
PROVISIONING = ("direct_to_originator", "third_party_service_provider", "open_banking", "screen_scrape")


@dataclass(frozen=True)
class Codec:
    """How positions 77 and 78 would carry the two proposed indicators.

    Placeholder layout: position 77 the authorization type, position 78 how
    account information was provided. Swap in whatever Nacha publishes.
    """

    auth: Mapping[str, str] = field(
        default_factory=lambda: {"S": "single", "R": "recurring", "T": "standing"}
    )
    provisioning: Mapping[str, str] = field(
        default_factory=lambda: {
            "D": "direct_to_originator",
            "P": "third_party_service_provider",
            "O": "open_banking",
            "C": "screen_scrape",
        }
    )

    def decode(self, two: str) -> tuple[str | None, str | None]:
        two = two.ljust(2)
        return self.auth.get(two[0]), self.provisioning.get(two[1])


@dataclass(frozen=True)
class Finding:
    kind: str  # "rule" or "proposal"
    severity: str  # rule: error | warn ; proposal: info
    code: str
    line: int
    message: str

    def to_dict(self) -> dict[str, Any]:
        d = {"kind": self.kind, "severity": self.severity, "code": self.code, "line": self.line}
        d["message"] = self.message if self.kind == "rule" else f"{self.message} [{PROPOSAL_NOTE}]"
        return d


def _desc(s: str) -> str:
    return s.strip().upper()


def lint_description(
    *,
    line: int,
    sec_code: str,
    description: str,
    purpose: str | None,
    debit: bool | None,
    proposed: Mapping[str, str] = PLACEHOLDER_PROPOSED,
) -> list[Finding]:
    out: list[Finding] = []
    d = _desc(description)
    if len(description.rstrip()) > 10:
        out.append(Finding("rule", "error", "CED-TOO-LONG", line, f"{description!r} is over 10 characters"))
    if not d:
        out.append(Finding("rule", "error", "CED-BLANK", line, "Company Entry Description is required"))
    if any(not (32 <= ord(ch) < 127) for ch in description):
        out.append(Finding("rule", "warn", "CED-CHARSET", line, "non-printable or non-ASCII character"))
    if purpose == "payroll":
        if sec_code != "PPD" or debit:
            out.append(Finding("rule", "warn", "CED-PAYROLL-SHAPE", line, "PAYROLL applies to PPD credits"))
        elif d != "PAYROLL":
            out.append(Finding("rule", "error", "CED-PAYROLL", line, f"payroll credit described as {d!r}"))
    elif purpose == "ecommerce_purchase":
        if sec_code not in {"WEB", "TEL"} or debit is False:
            out.append(
                Finding(
                    "rule",
                    "warn",
                    "CED-PURCHASE-SHAPE",
                    line,
                    "PURCHASE applies to consumer debits under WEB, or TEL with a Standing Authorization",
                )
            )
        elif d != "PURCHASE":
            out.append(Finding("rule", "error", "CED-PURCHASE", line, f"e-commerce debit described as {d!r}"))
    elif d in CURRENT_REQUIRED.values():
        out.append(
            Finding(
                "rule",
                "warn",
                "CED-RESERVED-WORD",
                line,
                f"{d!r} is a required description for a specific purpose; this batch's purpose is "
                f"{purpose or 'not given'}",
            )
        )
    if purpose is not None and purpose in proposed:
        want = proposed[purpose]
        if d != want:
            out.append(
                Finding(
                    "proposal",
                    "info",
                    "PROP-CED-" + purpose.upper().replace("_", "-"),
                    line,
                    f"a standard description for {purpose} was floated in the RFI; placeholder {want!r}, "
                    f"found {d!r}",
                )
            )
    return out


def lint_indicators(
    *,
    line: int,
    sec_code: str,
    debit: bool,
    positions_77_78: str,
    codec: Codec,
    declared_auth: str | None = None,
    declared_provisioning: str | None = None,
) -> list[Finding]:
    if not debit or sec_code not in {"PPD", "WEB", "TEL"}:
        return []
    auth, prov = codec.decode(positions_77_78)
    out: list[Finding] = []
    if auth is None:
        out.append(
            Finding(
                "proposal",
                "info",
                "PROP-AUTH-INDICATOR-ABSENT",
                line,
                f"position 77 {positions_77_78[:1]!r} is not a known authorization indicator",
            )
        )
    elif declared_auth and declared_auth != auth:
        out.append(
            Finding(
                "proposal",
                "info",
                "PROP-AUTH-INDICATOR-MISMATCH",
                line,
                f"indicator says {auth}, authorization record says {declared_auth}",
            )
        )
    if prov is None:
        out.append(
            Finding(
                "proposal",
                "info",
                "PROP-PROVISIONING-INDICATOR-ABSENT",
                line,
                f"position 78 {positions_77_78[1:2]!r} is not a known provisioning indicator",
            )
        )
    elif declared_provisioning and declared_provisioning != prov:
        out.append(
            Finding(
                "proposal",
                "info",
                "PROP-PROVISIONING-INDICATOR-MISMATCH",
                line,
                f"indicator says {prov}, authorization record says {declared_provisioning}",
            )
        )
    return out


def lint_file(
    records: Iterable[BatchHeader | EntryRecord],
    *,
    purposes: Mapping[str, str] | None = None,
    codec: Codec | None = None,
    proposals: bool = True,
) -> list[Finding]:
    """Lint a parsed file. ``purposes`` maps Company Identification to a purpose."""
    purposes = purposes or {}
    codec = codec or Codec()
    out: list[Finding] = []
    seen_batch: set[int] = set()
    debit_in_batch: dict[int, bool] = {}
    entries: list[EntryRecord] = []
    headers: list[BatchHeader] = []
    for r in records:
        if isinstance(r, BatchHeader):
            headers.append(r)
        else:
            entries.append(r)
            if not r.is_prenote:
                debit_in_batch[r.batch.line] = debit_in_batch.get(r.batch.line, False) or r.is_debit
    for h in headers:
        if h.line in seen_batch:
            continue
        seen_batch.add(h.line)
        debit = debit_in_batch.get(h.line)
        if h.service_class == "220":
            debit = False
        out += lint_description(
            line=h.line,
            sec_code=h.sec_code,
            description=h.description,
            purpose=purposes.get(h.company_id),
            debit=debit,
        )
    if proposals:
        for e in entries:
            if e.is_prenote:
                continue
            out += lint_indicators(
                line=e.line,
                sec_code=e.batch.sec_code,
                debit=e.is_debit,
                positions_77_78=e.discretionary,
                codec=codec,
            )
    else:
        out = [f for f in out if f.kind == "rule"]
    return sorted(out, key=lambda f: (f.line, f.kind != "rule", f.code))
