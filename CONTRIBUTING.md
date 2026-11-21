# Contributing

Useful contributions:

- Review factors from a public source (a Nacha article, a regulator's guidance, a published case), each with the link, as a new indicator with a test.
- Corrections to any date rule, with the public source that shows it.
- When Nacha publishes values for the standard descriptions or the indicators, a `Codec` and description map that follow them.
- Importers from common core-banking or case-management exports into the case file format.

Code changes:

- `ruff check .`, `ruff format --check .`, `python scripts/check.py`, `mypy` and `pytest -q` must pass.
- Standard library only at runtime. No network calls.
- Do not paste text from the licensed Nacha Operating Rules. Cite public pages.
- Synthetic data only in tests and examples. Never commit a real customer, account or claim.
- No indicator may produce a decision on a claim.
