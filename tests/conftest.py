from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load_example(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return data


@pytest.fixture
def wallet_case() -> dict[str, Any]:
    return copy.deepcopy(load_example("case-wallet-cashout.json"))


@pytest.fixture
def takeover_case() -> dict[str, Any]:
    return copy.deepcopy(load_example("case-takeover.json"))


@pytest.fixture
def day59_case() -> dict[str, Any]:
    return copy.deepcopy(load_example("case-day-59.json"))


@pytest.fixture
def poa_input() -> dict[str, Any]:
    return copy.deepcopy(load_example("poa-input.json"))


def minimal_case(**claim_over: Any) -> dict[str, Any]:
    entry = {
        "direction": "debit",
        "company_id": "1000000001",
        "company_name": "SAMPLE CO",
        "description": "BILL PAY",
        "sec_code": "PPD",
        "amount_cents": 5000,
        "settlement": "2026-09-01",
        "individual_name": "ALEX EXAMPLE",
        "trace": "091000010000001",
    }
    claim = {
        "id": "C-1",
        "received": "2026-09-10",
        "wsud_signed": "2026-09-10",
        "entry": entry,
    }
    claim.update(claim_over)
    return {
        "claim": claim,
        "account": {"opened": "2018-01-02", "holder_names": ["Alex Example"]},
        "history": [],
    }
