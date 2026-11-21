# Sources

Public documents only. The Nacha Operating Rules are licensed and are not quoted or reproduced here;
where this package needs a rule, it uses what Nacha's public pages say about it, at that level of
detail.

## Nacha first-party fraud RFI and RFC (October 8, 2026)

- RFI/RFC page, deadline December 11, 2026:
  https://www.nacha.org/rules/request-informationrequest-comment-first-party-fraud-topics
  The scenarios, the R10 framing, standardized descriptions and indicators, the administrative-only
  dishonor and no-reinitiation statements, proof of authorization, arbitration, Pay by Bank, and the
  proposed Section 3.11 language with a June 18, 2027 effective date.
- Presentation (PDF on the same page). Slide 5 lists what is not unauthorized, including fraudulent
  intent by the Receiver and dissatisfaction with goods or services. Slide 6 names the three
  variants. Slides 9 and 10 ask about RDFI reviews and give the day-59 example. Slides 11 and 12
  describe the description and indicator ideas and positions 77-78. Slides 14 to 16 cover dishonor,
  proof of authorization and arbitration. Slide 26 links the proposal with the six-banking-day return
  rule.
- Proposed Modifications to the Rules (PDF on the same page): the added sentence in Section 3.11.
- ACH Participant Survey (DOCX on the same page): the questions mapped in
  [rfi-questions.md](rfi-questions.md).

## Nacha articles and rule pages

- "What Does 'Prompt' Recredit Actually Require?", May 26, 2026:
  https://www.nacha.org/news/what-does-prompt-recredit-actually-require-0
  WSUD under Rule 3.12.4, prompt recredit under 3.11.1, return within six banking days of finishing
  the WSUD review under 3.13.1, and the comparison with Regulation E.
- "How Some RDFIs Review Customer Written Statements of Unauthorized Debits for First-Party Fraud",
  July 31, 2026:
  https://www.nacha.org/news/how-some-rdfis-review-customer-written-statements-unauthorized-debits-first-party-fraud
  The review factors most indicators follow, and the ODFI's 10 banking days to provide proof of
  authorization or give permission to return.
- "Limitation on Warranty Claims":
  https://www.nacha.org/rules/limitation-warranty-claims
  Unauthorized consumer returns available to the ODFI by opening of business on the banking day
  following the 60th calendar day after settlement, with a WSUD.
- "Differentiating Unauthorized Return Reasons":
  https://www.nacha.org/rules/differentiating-unauthorized-return-reasons
  R10 and R11 definitions, the 60-day return timeframe for R11, and the corrected new entry within 60
  days of the R11 return's settlement date.
- "Risk Management Topics - October 1, 2024":
  https://www.nacha.org/rules/risk-management-topics-october-1-2024
  Return by the opening of the sixth banking day after completing review of the signed WSUD; WSUD may
  be signed on or after the date the entry is presented.
- "Risk Management Topics - Company Entry Descriptions" (effective March 20, 2026):
  https://www.nacha.org/rules/risk-management-topics-company-entry-descriptions
  `PAYROLL` for PPD credits paying wages, `PURCHASE` for consumer e-commerce purchase debits.
- ACH Guide for Developers, ACH file details: https://achdevguide.nacha.org/ach-file-details
  Record positions for the batch header and entry detail; positions 77-78 described as codes of
  significance to the Originator or ODFI.

## Regulation E

- 12 CFR 1005.11, Procedures for resolving errors:
  https://www.ecfr.gov/current/title-12/chapter-X/part-1005/subpart-A/section-1005.11
- 12 CFR 1005.2(d), business day, and its commentary (via the business-day calendar ported from
  dispute-clock).

## Holidays

- Federal Reserve Board, "Holidays Observed by the Federal Reserve System" (K.8).

## Secondary

- Orrick InfoBytes, "Nacha issues first-party fraud RFI, proposes aligning recredit timing with
  Regulation E", October 29, 2026. Used for orientation only; every point used here was checked
  against the Nacha documents above.
