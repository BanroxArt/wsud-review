from __future__ import annotations

import json
from pathlib import Path

import pytest

from wsudreview.cli import main

EX = Path(__file__).resolve().parents[1] / "examples"


def test_review_markdown(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["review", str(EX / "case-wallet-cashout.json")]) == 0
    out = capsys.readouterr().out
    assert "Review level: **enhanced**" in out
    assert "FP-CLAIM-AFTER-BENEFIT" in out
    assert "Engineering checklist, not legal advice." in out


def test_review_json_with_config(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"amount_tiers": [1], "enhanced_from_tier": 1}))
    assert main(["review", str(EX / "case-day-59.json"), "--json", "--config", str(cfg)]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["review_level"] == "enhanced"
    assert d["review_budget"]["banking_days"] == 1


def test_bad_config_key(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"auto_deny": True}))
    assert main(["review", str(EX / "case-day-59.json"), "--config", str(cfg)]) == 2
    assert "unknown config keys" in capsys.readouterr().err


def test_bad_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    p = tmp_path / "x.json"
    p.write_text("{nope")
    assert main(["review", str(p)]) == 2
    assert "not valid JSON" in capsys.readouterr().err


def test_clock(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["clock", "--settlement", "2026-10-02", "--received", "2026-11-30"]) == 0
    out = capsys.readouterr().out
    assert "2026-12-02" in out and "(1 banking days)" in out
    assert main(["clock", "--settlement", "2026-08-03", "--received", "2026-10-20", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["review_budget"]["nacha_return_closed"] is True
    assert main(["clock", "--settlement", "2026-08-03", "--received", "2026-10-20"]) == 0
    assert "window closed" in capsys.readouterr().out


def test_poa_and_verify(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["poa", str(EX / "poa-input.json")]) == 0
    assert "# Proof of authorization" in capsys.readouterr().out
    assert main(["poa", str(EX / "poa-input.json"), "--json"]) == 0
    pack = json.loads(capsys.readouterr().out)
    p = tmp_path / "pack.json"
    p.write_text(json.dumps(pack))
    assert main(["verify-pack", str(p)]) == 0
    pack["disputed_entry"]["amount_cents"] = 1
    p.write_text(json.dumps(pack))
    assert main(["verify-pack", str(p)]) == 1


def test_after_return(capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(["after-return", "--code", "R10", "--settlement", "2026-10-02", "--available", "2026-12-03"])
        == 0
    )
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("yes")
    assert (
        main(
            [
                "after-return",
                "--code",
                "R11",
                "--settlement",
                "2026-10-02",
                "--available",
                "2026-10-09",
                "--json",
            ]
        )
        == 0
    )
    assert any(a["action"] == "send a corrected new entry" for a in json.loads(capsys.readouterr().out))
    assert (
        main(["after-return", "--code", "R01", "--settlement", "2026-10-02", "--available", "2026-10-05"])
        == 2
    )


def test_lint_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["lint", str(EX / "batch.ach"), "--purposes", str(EX / "purposes.json")])
    assert rc == 1
    assert "CED-PURCHASE" in capsys.readouterr().out
    assert main(["lint", str(EX / "batch.ach"), "--json"]) == 0
    json.loads(capsys.readouterr().out)
    empty = tmp_path / "empty.ach"
    empty.write_text("")
    assert main(["lint", str(empty)]) == 0
    assert "no findings" in capsys.readouterr().out


def test_bad_date_argument(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["clock", "--settlement", "tomorrow", "--received", "2026-11-30"])
    assert "not an ISO date" in capsys.readouterr().err
