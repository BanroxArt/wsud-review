# Indicators

Each indicator has a code, a direction, a strength, a one-line summary, the records that triggered it,
and a `source`:

- `nacha-2026-07-31`: one of the factors in Nacha's article "How Some RDFIs Review Customer Written
  Statements of Unauthorized Debits for First-Party Fraud" (July 31, 2026): dollar amount, name match,
  account validation, transaction history with the same Originator, negative balance, age of the
  account, type of transaction, history of unauthorized claims.
- `nacha-public-pages`, `nacha-r11`: Nacha's public rule pages listed in [sources.md](sources.md).
- `12 CFR 1005.11`: Regulation E.
- `engineering`: added by this package. Not in any Nacha document.

Thresholds are fields of `Config` and can be set with `--config`.

## Toward an authorized debit (`FP-`)

| Code | Strength | Triggers when | Source |
| --- | --- | --- | --- |
| `FP-PRIOR-PAID-SAME-ORIGINATOR` | strong at 2+, else moderate | earlier debits from the same Company Identification in `lookback_days`, posted, not disputed, not returned | nacha-2026-07-31 |
| `FP-CREDIT-FROM-ORIGINATOR` | moderate | an undisputed credit from the same Company Identification before the debit (loan disbursed, then repayment disputed) | nacha-2026-07-31 |
| `FP-CLAIM-AFTER-BENEFIT` | strong | a credit from the same originator (same Company Identification or Company Name) settled between the disputed debit and the claim | engineering |
| `FP-ACCOUNT-VALIDATED` | moderate | a prenote, micro-entry, or an open banking or API account check before the debit, for this company or not tied to one | nacha-2026-07-31 |
| `FP-LINKED-BY-HOLDER` | strong | an aggregator or open banking link before the debit, made on a device with `known_device_min_logins` earlier logins (or listed in `known_devices`), with no profile change in the `takeover_window_days` before it | engineering |
| `FP-NAME-MATCH` | weak | the entry's Individual Name matches a name on the account | nacha-2026-07-31 |
| `FP-NEGATIVE-BALANCE` | weak | the disputed debit left the balance below zero | nacha-2026-07-31 |
| `FP-NEW-ACCOUNT` | weak | the account was opened less than `new_account_days` before the claim | nacha-2026-07-31 |
| `FP-REPEAT-CLAIMANT` | moderate | `repeat_claims` or more earlier disputes on any channel within `lookback_days` of the claim | nacha-2026-07-31 |
| `FP-LATE-CLAIM-ACTIVE-HOLDER` | weak | the claim came `late_claim_days` or more after settlement and the holder signed in `active_logins_for_late_claim` times in between | engineering |

## Toward a genuine claim or account takeover (`UA-`)

| Code | Strength | Triggers when | Source |
| --- | --- | --- | --- |
| `UA-ACCOUNT-TAKEOVER-SIGNS` | strong | a password, email, phone, address or device change in the `takeover_window_days` before the debit | engineering |
| `UA-LINK-FROM-NEW-DEVICE` | moderate | an account link came from a device not seen on the account before | engineering |
| `UA-NAME-MISMATCH` | moderate | the Individual Name matches no name on the account | nacha-2026-07-31 |
| `UA-NO-RELATIONSHIP` | moderate | no earlier entry from this Company Identification in `lookback_days`, no credit back from it, and no account validation before the debit | engineering |

## Context (`CX-`)

| Code | Triggers when | Source |
| --- | --- | --- |
| `CX-AMOUNT-TIER` | always; the claim's tier under `amount_tiers` | nacha-2026-07-31 |
| `CX-FUNDING-DEBIT` | Company Name or Company Entry Description contains a word from `funding_words` (wallet, transfer, crypto, brokerage and similar) | nacha-2026-07-31 |
| `CX-NAME-PARTIAL` | the Individual Name shares a surname-like word with the account but is not a full match | engineering |
| `CX-R11-NOT-R10` | the customer says wrong amount or wrong date, which is R11 territory | nacha-r11 |
| `CX-REVOKED` | the customer says authorization was revoked | nacha-public-pages |
| `CX-WSUD-NOT-SIGNED` | no signed WSUD date on file | nacha-public-pages |
| `CX-WSUD-DATED-EARLY` | the WSUD is dated before the entry was presented (posted, or shown as pending) | nacha-public-pages |
| `CX-REVIEW-SQUEEZE` | `short_budget_banking_days` or fewer banking days to review before the return must be sent | engineering |
| `CX-NACHA-WINDOW-CLOSED` | the claim arrived after the last day to send an extended return | nacha-public-pages |
| `CX-REG-E-NOTICE-LATE` | notice more than 60 days after the statement was sent | 12 CFR 1005.11 |

## Review level

`enhanced` if any of: a strong `FP-` indicator, a strong `UA-` indicator, two or more moderate `FP-`
indicators, or an amount tier at or above `enhanced_from_tier`. Otherwise `standard`. When strong
`FP-` and any `UA-` indicators appear together, the reasons say so.

No combination produces a decision. `Review.decision` is a fixed string saying none was made.

## Name matching

The Individual Name field is 22 characters of free text. Names are upper-cased, punctuation and
suffixes (JR, SR, II, III, IV, MR, MRS, MS, DR) dropped. A match is every word of one name found in
the other, where a single letter matches any word starting with it, so `JORDAN Q SAMPLE` matches
`Jordan Quinn Sample` and `SAMPLE JORDAN` matches too. When the field is full (21 or 22 characters)
the last word may be cut and is matched as a prefix. A partial is a shared word of three letters or
more without a full match.
