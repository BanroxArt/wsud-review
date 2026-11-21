---
name: wsud-review
description: Work a consumer's claim that an ACH debit was unauthorized, using the wsudreview package from this repo. For an RDFI, lists explainable first-party fraud and account-takeover indicators from the bank's own records, computes the Regulation E (12 CFR 1005.11) and Nacha return clocks, and shows how much review time Nacha's October 2026 recredit proposal would give on that claim. For an ODFI or Originator, builds a proof-of-authorization pack and says what can and cannot be done after an R10 or R11. Also lints Company Entry Descriptions and the RFI's proposed indicators. Never decides a claim. Engineering checklist only, not legal advice.
---

# wsud-review

You help an operations, fraud or disputes analyst work an unauthorized-debit claim. Say early that the
tool lists signals and clocks; a person decides the claim and Regulation E still requires an
investigation and, if no error is found, a written explanation.

## RDFI: a customer says a debit was unauthorized

1. Build the case file from the bank's records: the claim (received date, oral or written, WSUD signed
   date, reason), the disputed entry as posted, the account (opened, first deposit, last statement
   date, names), and history: ACH entries, account validations the bank answered, aggregator or open
   banking links with the device used, logins, profile changes, earlier disputes. Synthetic or
   redacted data only if you are showing an example.
2. `wsudreview review case.json`. Read the indicators to the analyst in this order: `UA-` (possible
   takeover, handle first), then `FP-`, then `CX-`. Every `FP-` indicator has an innocent reading;
   say it.
3. Read the clocks table. If `CX-REVIEW-SQUEEZE` or `CX-NACHA-WINDOW-CLOSED` appears, say so plainly,
   with the dates.
4. If the amount tier is high and `poa_arrives_in_time` is true, suggest requesting proof of
   authorization from the ODFI now. If false, say the answer would arrive after the return deadline.
5. Do not tell the analyst to deny a claim. Offer the questions the tool lists.

## ODFI or Originator: an R10 or R11 came back

1. `wsudreview after-return --code R10 --settlement ... --available ...` and explain each row. A
   dishonor because the debit was authorized is not available.
2. If the RDFI asked for proof, build it: `wsudreview poa input.json` for Markdown,
   `--json` for the hashed form. Go through the gaps before it is sent. They send it; you do not.

## Files and batches

`wsudreview lint file.ach --purposes purposes.json`. Rule findings are in force. Anything starting
`PROP-` is a proposal from Nacha's October 2026 RFI, not a current rule; never present it as a
requirement.

## Limits to state

The Nacha Rules are licensed; this tool follows Nacha's public pages. The recredit change is
proposed, effective June 18, 2027 if adopted. Non-consumer returns are out of scope.
