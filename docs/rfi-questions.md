# Nacha's first-party fraud RFI: what the tool can inform

Nacha's RFI and Request for Comment (issued October 8, 2026, responses due December 11, 2026) asks
ACH participants for data and opinions. This page maps questions from the published survey to output
this package produces from an institution's own records. It is a way to back answers with numbers,
not a set of answers.

| Survey question (paraphrased) | Output that can inform it |
| --- | --- |
| As an RDFI, what elements of the WSUD do you review, and how long does it take? | `review` records which factors were checked per claim; `review_budget.banking_days` shows the time the deadlines allowed |
| Do you investigate beyond completeness, and how long is the average investigation? | the indicator list per claim, and the distribution of `banking_days` across claims |
| Should the Rules require a review of past activity, or of proof of authorization? | how often `FP-PRIOR-PAID-SAME-ORIGINATOR`, `FP-CREDIT-FROM-ORIGINATOR` or `FP-CLAIM-AFTER-BENEFIT` fire from the RDFI's own data, without any proof from the ODFI |
| Should requirements be limited by risk factors or dollar thresholds? | `CX-AMOUNT-TIER` and the `enhanced` share per tier |
| Should the extended return deadline be longer than the consumer's claim deadline? | `CX-REVIEW-SQUEEZE` and `CX-NACHA-WINDOW-CLOSED` counts; claims where `poa_arrives_in_time` is false |
| Would standard Company Entry Descriptions help? | `CX-FUNDING-DEBIT` relies on guessing purpose from free text; `lint` shows how batches would map to the floated descriptions |
| Would authorization and account-information provisioning indicators help? | `FP-LINKED-BY-HOLDER` and `UA-LINK-FROM-NEW-DEVICE` are the RDFI-side view of provisioning; the codec shows what positions 77-78 would carry |
| How do you send or answer POA requests, and how long do they take? | `poa` produces a pack in one step from the Originator's records; `poa_due` vs `review_until` shows when the answer arrives too late |
| Should originating parties be able to challenge claims, e.g. through arbitration? | `after-return` lists what is open today; the pack is the evidence such a process would look at |
| Does the "prompt" recredit requirement keep you from asking for POA? | `review_budget.today_reading` vs `proposal_recredit_by` |
| Do you support the Section 3.11 clarification? | the same comparison across real claims: how many gain review days, and how many are capped by the 60-day return deadline anyway |

Answers to the survey are given online through the link on Nacha's RFI page. Nothing in this package
submits anything.
