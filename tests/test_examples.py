from __future__ import annotations

import json
from pathlib import Path

from wsudreview import Case, build_pack, load_pack_input, review

ROOT = Path(__file__).resolve().parents[1]


def test_readme_worked_example_numbers() -> None:
    r = review(Case.from_dict(json.loads((ROOT / "examples" / "case-wallet-cashout.json").read_text())))
    readme = (ROOT / "README.md").read_text()
    assert str(r.budget.proposal_recredit_by) in readme
    assert str(r.nacha_return.deadline) in readme
    for code in r.codes():
        if code.startswith("FP-"):
            assert code in readme


def test_every_code_is_documented() -> None:
    import re

    doc = (ROOT / "docs" / "indicators.md").read_text()
    src = (ROOT / "src" / "wsudreview" / "indicators.py").read_text()
    for code in set(re.findall(r'"((?:FP|UA|CX)-[A-Z0-9-]+)"', src)):
        assert code in doc, code


def test_example_pack_clean() -> None:
    pack = build_pack(*load_pack_input(json.loads((ROOT / "examples" / "poa-input.json").read_text())))
    assert pack["gaps"] == []
