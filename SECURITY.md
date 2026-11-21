# Security

Report a vulnerability privately through GitHub's "Report a vulnerability" button on this repository (Security tab). Please do not open a public issue for it.

In scope: the wsudreview package, its CLI and the examples. Out of scope: the systems that produce case files and the ACH files themselves.

Things worth a private report:

- A case file that makes `review` print a decision, or drop an indicator the docs say should fire.
- A wrong deadline: any input where a Regulation E or Nacha date differs from what the README's table says.
- A pack that `verify-pack` accepts after its content was changed.
- An input that makes the ACH reader or the JSON loaders hang or use unbounded memory.

Never attach real customer data, account numbers or claim files to a report. Reproduce with synthetic data.
