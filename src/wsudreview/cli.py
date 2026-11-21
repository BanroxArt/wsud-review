"""Command line. Every subcommand reads local files and prints; none touch a network."""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import __version__
from .ach import FormatError, read
from .after_return import after_return
from .indicators import Config, review
from .lint import lint_file
from .model import Case, InputError
from .poa import build_pack, load_pack_input, pack_markdown, verify_pack
from .report import review_markdown
from .timing import reg_e_windows, return_window, review_budget


def _date(s: str) -> dt.date:
    try:
        return dt.date.fromisoformat(s)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"not an ISO date: {s!r}") from e


def _load_json(path: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise InputError(f"{path}: not valid JSON ({e.msg} at line {e.lineno})") from e


def _config(path: str | None) -> Config:
    if not path:
        return Config()
    raw = _load_json(path)
    names = {f.name for f in dataclasses.fields(Config)}
    unknown = set(raw) - names
    if unknown:
        raise InputError(f"{path}: unknown config keys {sorted(unknown)}")
    for k in ("amount_tiers", "funding_words"):
        if k in raw:
            raw[k] = tuple(raw[k])
    return Config(**raw)


def _print(obj: Any) -> None:
    print(json.dumps(obj, indent=2, sort_keys=False))


def cmd_review(a: argparse.Namespace) -> int:
    r = review(Case.from_dict(_load_json(a.case)), _config(a.config))
    if a.json:
        _print(r.to_dict())
    else:
        print(review_markdown(r), end="")
    return 0


def cmd_clock(a: argparse.Namespace) -> int:
    e = reg_e_windows(
        a.received,
        transfer=a.settlement,
        oral=a.oral,
        statement_sent=a.statement,
        first_deposit=a.first_deposit,
    )
    b = review_budget(a.settlement, e, transmit_lead=a.transmit_lead)
    n = return_window(a.settlement, a.review_completed)
    out = {"reg_e": e.to_dict(), "nacha_return": n.to_dict(), "review_budget": b.to_dict()}
    if a.json:
        _print(out)
    else:
        print(f"Reg E determine or provisionally credit by  {e.provisional_credit_by}")
        print(f"Reg E finish by (if provisionally credited)   {e.extended_determine_by}")
        print(f"Return available to ODFI by                   {n.deadline} ({n.binding})")
        print(f"Last day to transmit                          {b.last_transmit}")
        print(f"Recredit by, Oct 2026 proposal (not a rule)   {b.proposal_recredit_by}")
        print(
            f"Review can run until                          {b.review_until} ({b.banking_days} banking days)"
        )
        print(f"POA if requested on the notice date           {b.poa_if_requested_today}")
        if b.nacha_return_closed:
            print("ACH return window closed; Reg E still applies if the notice was timely.")
    return 0


def cmd_poa(a: argparse.Namespace) -> int:
    pack = build_pack(*load_pack_input(_load_json(a.input)))
    if a.json:
        _print(pack)
    else:
        print(pack_markdown(pack), end="")
    return 0


def cmd_verify_pack(a: argparse.Namespace) -> int:
    ok = verify_pack(_load_json(a.pack))
    print("ok" if ok else "MISMATCH: pack content does not match its sha256")
    return 0 if ok else 1


def cmd_after_return(a: argparse.Namespace) -> int:
    acts = after_return(
        a.code,
        original_settlement=a.settlement,
        return_available=a.available,
        return_settlement=a.return_settlement,
        review_completed=a.review_completed,
        misrouted=a.misrouted,
        error_corrected=a.corrected,
        dishonor_window=a.dishonor_window,
    )
    if a.json:
        _print([x.to_dict() for x in acts])
    else:
        for x in acts:
            by = f" (by {x.by})" if x.by else ""
            print(f"{x.allowed:<11} {x.action}{by}: {x.why}")
    return 0


def cmd_lint(a: argparse.Namespace) -> int:
    purposes = _load_json(a.purposes) if a.purposes else {}
    with open(a.file, encoding="ascii", errors="replace") as fh:
        findings = lint_file(read(fh), purposes=purposes, proposals=not a.no_proposals)
    if a.json:
        _print([f.to_dict() for f in findings])
    else:
        for f in findings:
            d = f.to_dict()
            print(f"line {f.line}: {f.kind} {f.severity} {f.code}: {d['message']}")
        if not findings:
            print("no findings")
    return 1 if any(f.kind == "rule" and f.severity == "error" for f in findings) else 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="wsudreview",
        description="Review unauthorized ACH debit claims (RDFI) and build proof-of-authorization packs "
        "(ODFI). Engineering checklist, not legal advice.",
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("review", help="indicators and clocks for one claim")
    s.add_argument("case")
    s.add_argument("--config")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_review)

    s = sub.add_parser("clock", help="Reg E and Nacha dates for a claim")
    s.add_argument("--settlement", type=_date, required=True)
    s.add_argument("--received", type=_date, required=True)
    s.add_argument("--oral", action="store_true")
    s.add_argument("--statement", type=_date)
    s.add_argument("--first-deposit", type=_date)
    s.add_argument("--review-completed", type=_date)
    s.add_argument("--transmit-lead", type=int, default=1)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_clock)

    s = sub.add_parser("poa", help="proof-of-authorization pack from Originator records")
    s.add_argument("input")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_poa)

    s = sub.add_parser("verify-pack", help="check a JSON pack against its sha256")
    s.add_argument("pack")
    s.set_defaults(fn=cmd_verify_pack)

    s = sub.add_parser("after-return", help="what can and cannot be done after R10/R11")
    s.add_argument("--code", required=True)
    s.add_argument("--settlement", type=_date, required=True, help="original entry settlement date")
    s.add_argument("--available", type=_date, required=True, help="date the return reached the ODFI")
    s.add_argument("--return-settlement", type=_date)
    s.add_argument("--review-completed", type=_date)
    s.add_argument("--misrouted", action="store_true")
    s.add_argument("--corrected", action="store_true")
    s.add_argument("--dishonor-window", type=int, help="banking days, from your copy of the Rules")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_after_return)

    s = sub.add_parser("lint", help="Company Entry Descriptions and proposed indicators in a Nacha file")
    s.add_argument("file")
    s.add_argument("--purposes", help="JSON map of Company Identification to purpose")
    s.add_argument("--no-proposals", action="store_true")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_lint)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    a = parser().parse_args(argv)
    try:
        rc: int = a.fn(a)
    except (InputError, FormatError, ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return rc
