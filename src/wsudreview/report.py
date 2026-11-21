"""Markdown for a claim review, written for the person deciding it."""

from __future__ import annotations

from .indicators import Lean, Review

_HEAD = {
    Lean.UNAUTHORIZED: "Points toward a genuine claim or account takeover",
    Lean.AUTHORIZED: "Points toward an authorized debit (possible first-party fraud)",
    Lean.CONTEXT: "Context",
}


def review_markdown(r: Review) -> str:
    b = r.budget
    e = r.reg_e
    n = r.nacha_return
    out = [
        f"# Claim {r.claim_id}: review notes",
        "",
        f"Review level: **{r.review_level}**. Decision: {r.decision}.",
        "",
    ]
    if r.reasons:
        out += ["Why this level:", ""] + [f"- {x}" for x in r.reasons] + [""]
    for lean in (Lean.UNAUTHORIZED, Lean.AUTHORIZED, Lean.CONTEXT):
        items = r.leaning(lean)
        if not items:
            continue
        out += [f"## {_HEAD[lean]}", ""]
        for i in items:
            out.append(f"- `{i.code}` ({i.strength.value}, {i.source}): {i.summary}")
            out += [f"  - {x}" for x in i.evidence]
        out.append("")
    out += [
        "## Clocks",
        "",
        "| What | Date | Basis |",
        "| --- | --- | --- |",
        f"| Notice received | {e.received} | |",
    ]
    if e.notice_deadline:
        out.append(
            f"| Notice deadline (60 days after statement) | {e.notice_deadline} "
            f"({'timely' if e.notice_timely else 'late'}) | 12 CFR 1005.11(b)(1)(i) |"
        )
    if e.written_confirmation_due:
        out.append(
            f"| Written confirmation due (oral notice) | {e.written_confirmation_due} | 1005.11(b)(2) |"
        )
    out += [
        f"| Determine, or provisionally credit ({e.standard_business_days} business days) | "
        f"{e.provisional_credit_by} | 1005.11(c)(1), (c)(2)(i) |",
        f"| Finish if provisionally credited ({e.extended_days} days) | {e.extended_determine_by} | "
        "1005.11(c)(2), (c)(3) |",
        f"| R10/R11 return available to ODFI by | {n.sixty_day} | Nacha public pages, 60 calendar days |",
    ]
    if n.six_day:
        out.append(
            f"| Return by (6 banking days after WSUD review) | {n.six_day} | Nacha, Oct 1, 2024 rule |"
        )
    out += [
        f"| Binding return deadline | {n.deadline} | {n.binding} |",
        f"| Latest consumer recredit under the Oct 2026 proposal | {b.proposal_recredit_by} | proposal, "
        "not a current rule |",
        f"| Last day to transmit the return | {b.last_transmit} | assumes 1 banking day to availability |",
        f"| Review can run until | {b.review_until} | {b.banking_days} banking day(s) |",
        f"| Proof of authorization if requested today | {b.poa_if_requested_today} | 10 banking days |",
        "",
    ]
    if b.nacha_return_closed:
        out += ["The ACH return window has closed. Regulation E duties continue.", ""]
    elif b.squeezed_by_return_deadline:
        out += [
            "The return deadline ends the review before the Regulation E provisional credit date, so the "
            "proposal adds no review time on this claim.",
            "",
        ]
    if r.questions:
        out += ["## Questions for the reviewer", ""] + [f"- {q}" for q in r.questions] + [""]
    out += ["Engineering checklist, not legal advice.", ""]
    return "\n".join(out)
