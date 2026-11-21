# wsud-review

Work an unauthorized ACH debit claim from both ends: what the RDFI can see in its own records before it returns the debit, and what the ODFI or Originator can show and still do afterwards.

Built and maintained by Art Akopian, CEO of [Banrox](https://banrox.com).

Engineering checklist, not legal advice.

## Why

On October 8, 2026 Nacha issued a
[Request for Information and Request for Comment on first-party fraud](https://www.nacha.org/rules/request-informationrequest-comment-first-party-fraud-topics),
with responses due December 11, 2026. In every scenario it describes, a person tells their bank (the
RDFI) that a debit they authorized was unauthorized, and the RDFI returns it, usually as R10 on the
strength of a signed Written Statement of Unauthorized Debit (WSUD). The three variants Nacha's work
group named are debits that funded a newly opened account, false claims on bill payments,
subscriptions, donations or purchases, and debits that funded a digital wallet or other third-party
account.

Once the return is sent, the originating side has little room. Per the RFI, an ODFI can dishonor an
unauthorized return only for administrative reasons such as untimeliness or misrouting, and an
Originator cannot reinitiate an R10. So whatever review happens, happens at the RDFI, before the
return. Two things limit that today:

- Some RDFIs read "promptly recredit" as same day, which leaves no time to look at the claim. Nacha
  proposes adding to Section 3.11 that prompt recredit does not require recrediting a consumer before
  the RDFI's Regulation E provisional credit obligation arises (proposed effective June 18, 2027).
  The return deadline does not move, and the RDFI still recredits before it returns.
- The extended return window is 60 calendar days from settlement. A claim on day 59 leaves one
  banking day, as the RFI itself points out, and a proof-of-authorization request has a 10 banking
  day answer time.

This package turns that into code an operations or fraud team can run on its own data:

1. **RDFI review** (`review`): explainable indicators for one claim, each with a code, a direction
   (toward an authorized debit, toward a genuine claim or account takeover, or context), a strength
   and the records behind it. Most follow the factors in Nacha's July 31, 2026 article on how some
   RDFIs review WSUDs. It also computes the Regulation E clocks (12 CFR 1005.11) and the Nacha return
   clocks side by side and shows how much review time the proposal actually buys on this claim.
   **It never approves or denies a claim.** The output is a review depth and questions for a person.
2. **ODFI/Originator side** (`poa`, `after-return`): a proof-of-authorization pack in Markdown and
   JSON with a SHA-256 over its content, a list of evidence gaps, and a check of what can and cannot
   be done after an R10 or R11.
3. **Linter** (`lint`): Company Entry Descriptions in force today (`PAYROLL`, `PURCHASE`), plus the
   RFI's floated standard descriptions and authorization and account-information indicators, reported
   separately and always labelled **proposal, not a current rule**.

## Install

```
pip install git+https://github.com/BanroxArt/wsud-review
```

Python 3.11 or later, standard library only. Nothing in it opens a network connection.

## RDFI: review one claim

The case file is JSON: the claim, the account, and its history. Amounts are integer cents, dates ISO
8601. All examples in this repo are synthetic.

```json
{
  "claim": {
    "id": "CLM-2026-0412", "received": "2026-11-02", "channel": "written",
    "wsud_signed": "2026-11-02", "reason": "not_authorized",
    "entry": {"company_id": "9876543210", "company_name": "ZEPHYR WALLET", "description": "ADD FUNDS",
              "sec_code": "WEB", "amount_cents": 480000, "settlement": "2026-10-05",
              "individual_name": "JORDAN Q SAMPLE", "trace": "091000010000412", "balance_after_cents": -31250}
  },
  "account": {"opened": "2026-09-14", "first_deposit": "2026-09-15", "statement_sent": "2026-10-31",
              "holder_names": ["Jordan Quinn Sample"]},
  "history": [
    {"kind": "login", "at": "2026-09-30T21:15:00Z", "device_id": "dev-a1"},
    {"kind": "link", "at": "2026-10-01T21:17:00Z", "via": "open_banking", "party": "aggregator-one", "device_id": "dev-a1"},
    {"kind": "ach", "direction": "credit", "company_id": "9876543210", "amount_cents": 465000, "settlement": "2026-10-07"}
  ]
}
```

History kinds: `ach` (any posted entry, with `direction`, `disputed`, `return_code`), `validation`
(prenote, micro-entry, open banking or API account check the RDFI answered), `link` (aggregator or
open banking consent, with the `device_id` of the session), `login`, `profile_change` (password,
email, phone, address, device enrolment) and `claim` (an earlier dispute on any channel).

```
wsudreview review examples/case-wallet-cashout.json          # Markdown for the reviewer
wsudreview review examples/case-wallet-cashout.json --json   # same, as JSON
```

### Worked example

`examples/case-wallet-cashout.json` is a 49-day-old account that linked to a wallet through open
banking on the holder's usual device, paid a $25 test debit, then a $4,800 one that took the balance
negative, received a $4,650 cash-out from the same wallet two days later, and claimed the $4,800 debit
as unauthorized 26 days after that, with two card disputes already on file. The review comes back
`enhanced` with:

| Code | Leans | Strength | Basis |
| --- | --- | --- | --- |
| `FP-CLAIM-AFTER-BENEFIT` | authorized | strong | money came back from the same originator before the claim |
| `FP-LINKED-BY-HOLDER` | authorized | strong | link made on a device with earlier logins, no credential change |
| `FP-ACCOUNT-VALIDATED` | authorized | moderate | open banking account check answered before the debit |
| `FP-PRIOR-PAID-SAME-ORIGINATOR` | authorized | moderate | $25 debit from the same company ID, not disputed |
| `FP-REPEAT-CLAIMANT` | authorized | moderate | two earlier disputes in a year |
| `FP-NAME-MATCH` | authorized | weak | Individual Name matches the account |
| `FP-NEGATIVE-BALANCE` | authorized | weak | the debit overdrew the account |
| `FP-NEW-ACCOUNT` | authorized | weak | opened 49 days before the claim |
| `CX-FUNDING-DEBIT` | context | info | "WALLET", "ADD FUNDS" |

The debit was within 30 days of the first deposit, so Regulation E gives 20 business days and 90
days (1005.11(c)(3)). The clocks:

| | Date |
| --- | --- |
| Determine, or provisionally credit (20 business days) | 2026-12-02 |
| Latest consumer recredit under the October 2026 proposal | 2026-12-02 |
| Return available to the ODFI by (60 days after settlement) | 2026-12-07 |
| Proof of authorization if requested on the notice date | 2026-11-17 |

Here the proposal gives the RDFI 20 banking days to look, and a proof-of-authorization request made on
day one comes back in time. Run `examples/case-day-59.json` for the other end: the same 60-day window
leaves one banking day, the proposal adds nothing, and proof requested that day would be due on
December 14, after the December 2 return deadline. `examples/case-takeover.json` shows the indicators that point the
other way: a password and email change from a new device, a screen-scraping link from that device,
and a name that does not match.

### Indicators

Full list with sources in [docs/indicators.md](docs/indicators.md). Prefixes: `FP-` leans toward an
authorized debit, `UA-` toward a genuine claim or account takeover, `CX-` is context. Strength is
`strong`, `moderate`, `weak` or `info`.

The level is `enhanced` when there is any strong indicator in either direction, two or more moderate
first-party indicators, or the amount is at or above the configured tier. Otherwise `standard`.
Indicators that point both ways are called out. The thresholds (`Config`, or `--config file.json`)
are starting points with no regulatory standing; Nacha leaves tiers to each RDFI.

### Why it never denies

Regulation E requires an investigation, and when the institution finds no error, a written
explanation and the documents it relied on on request (1005.11(d)). A score is neither. Every
first-party indicator here also has an innocent reading: a repeat claimant may be a customer whose
credentials keep leaking, and a matched name may be a household member. The output is meant to decide
how hard to look and what to ask, not what to conclude.

## Clocks

```
wsudreview clock --settlement 2026-10-02 --received 2026-11-30
```

| Clock | Rule | Source |
| --- | --- | --- |
| Notice timely | within 60 days after the statement was sent | 12 CFR 1005.11(b)(1)(i) |
| Written confirmation of an oral notice | 10 business days | 1005.11(b)(2) |
| Determine, or provisionally credit | 10 business days (20 for a new account) | 1005.11(c)(1), (c)(2)(i), (c)(3)(i) |
| Finish if provisionally credited | 45 days (90 for new account, out of state, POS) | 1005.11(c)(2), (c)(3)(ii) |
| R10/R11 return available to the ODFI | opening of business, banking day after the 60th calendar day after settlement | Nacha public pages |
| Return after WSUD review | by the sixth banking day after the review is complete | Nacha, effective Oct 1, 2024 |
| Proof of authorization answer | 10 banking days, or permission to return | Nacha article, Jul 31, 2026 |
| Recredit, proposed | not before the Reg E provisional credit obligation | Nacha RFC, Oct 2026 (proposal) |

Business and banking days default to Monday to Friday without Federal Reserve holidays (ported from
dispute-clock). Regulation E business days are each institution's own, and Nacha is revising the
definition of Banking Day separately; pass a `BusinessCalendar` if yours differs. `transmit_lead`
(default 1) is the assumed number of banking days between sending a return and it being available to
the ODFI; set it to match your ACH operator schedule.

## ODFI and Originator

### Proof-of-authorization pack

```
wsudreview poa examples/poa-input.json            # Markdown
wsudreview poa examples/poa-input.json --json > pack.json
wsudreview verify-pack pack.json
```

Input: the authorization record (SEC code, single, recurring or standing, timestamp, receiver name,
last four of the account, how the account information was provided, terms, evidence such as source
address, session id, device id, a hash of the consent text or signed document, call recording id),
the account validation result, the disputed entry and earlier payments. The pack lays these out and
lists gaps such as `POA-MISSING-IP` on a WEB authorization, `POA-AUTH-AFTER-ENTRY`,
`POA-REVOKED-BEFORE-ENTRY`, `POA-AMOUNT-OVER-MAX`, `POA-SINGLE-USED-TWICE`. The gap list is an
engineer's view of what a reviewer would ask for, not the Rules' authorization requirements, which are
in the licensed Rules. A pack with no gaps does not prove the debit was authorized.

The JSON form carries a SHA-256 over its canonical content so the receiving side can tell whether it
was edited. That is an integrity check, not a signature.

### After the return

```
wsudreview after-return --code R10 --settlement 2026-10-05 --available 2026-12-08
```

| Action | R10 | R11 |
| --- | --- | --- |
| Dishonor because the return was late | yes, if it missed either clock | same |
| Dishonor because it was misrouted | yes, if flagged | same |
| Dishonor because the debit was authorized | no | no |
| Other administrative dishonor reasons | check the licensed Rules | same |
| Reinitiate | no | no, unchanged |
| Send a corrected new entry | n/a | yes, within 60 days of the return's settlement date, no new authorization needed |

The dishonor deadline and full list of reasons are in the Rules, not on Nacha's public pages, so the
tool does not assume them. Pass `--dishonor-window N` from your copy of the Rules to get a date.

## Linter

```
wsudreview lint file.ach --purposes purposes.json
```

`purposes.json` maps Company Identification to what the batch is for, because purpose cannot be read
from the file. Rule findings, in force today:

| Code | Check |
| --- | --- |
| `CED-PAYROLL` | PPD credits for wages and similar compensation use `PAYROLL` (from March 20, 2026) |
| `CED-PURCHASE` | consumer e-commerce purchase debits (WEB, or TEL under a Standing Authorization) use `PURCHASE` |
| `CED-*-SHAPE` | the purpose was given but the SEC code or direction does not fit the rule |
| `CED-RESERVED-WORD` | `PAYROLL` or `PURCHASE` used without that purpose (warning) |
| `CED-TOO-LONG`, `CED-BLANK`, `CED-CHARSET` | the field is 10 positions and required |

Proposal findings, all severity `info`, all labelled **proposal, not a current rule**:

| Code | What the RFI floated |
| --- | --- |
| `PROP-CED-ACCOUNT-OPENING-TRANSFER`, `PROP-CED-ACCOUNT-TRANSFER` | standard descriptions for a transfer funding a new account, and later transfers |
| `PROP-CED-SUBSCRIPTION` | a standard description for subscription debits |
| `PROP-CED-WALLET-LOAD`, `PROP-CED-WALLET-PAYOUT` | standard descriptions for wallet funding and payouts |
| `PROP-AUTH-INDICATOR-*` | an indicator for single, recurring or standing authorization |
| `PROP-PROVISIONING-INDICATOR-*` | an indicator for how account information reached the Originator: directly, through a third-party service provider, an open banking API, or screen scraping |

The RFI names the use cases and suggests the indicators could sit in positions 77-78 (Discretionary
Data or Payment Type Code) of PPD, TEL and WEB entries, but proposes no values. The description strings
and the `Codec` (position 77 authorization type, position 78 provisioning) are placeholders to replace.
Today the ACH Guide for Developers says positions 77-78 carry codes of significance to the Originator
or ODFI with no standardized interpretation, so nothing in them is wrong under current rules.
`--no-proposals` drops the proposal findings. Exit code is 1 only on a rule error.

## Limits

- Nacha's Operating Rules are licensed. Everything here comes from Nacha's public pages, the RFI
  documents and articles listed in [docs/sources.md](docs/sources.md), at the level of detail those
  pages give. Check the Rules themselves before relying on a date or a list.
- The October 2026 recredit language is a proposal. The tool shows its effect next to today's
  strict reading; it does not assume it has been adopted.
- Indicators are only as good as the history you pass in. An RDFI usually cannot see the Originator's
  session data; the `FP-LINKED-BY-HOLDER` indicator relies on the link or consent event the RDFI
  itself observed.
- Non-consumer accounts (R29, CCD and CTX, two-day returns) are out of scope.
- The ACH reader extracts the fields the linter needs. It is not a file validator.

## Documentation

- [docs/indicators.md](docs/indicators.md): every indicator, what triggers it, and its source.
- [docs/rfi-questions.md](docs/rfi-questions.md): which RFI questions the tool's output can inform.
- [docs/sources.md](docs/sources.md): primary sources.
- [SKILL.md](SKILL.md): agent skill for working a claim.

## Development

```
pip install -e '.[dev]'
ruff check . && ruff format --check . && python scripts/check.py && mypy && pytest -q
PYTHONPATH=src python bench/run.py
```

## License

MIT. See [LICENSE](LICENSE).
