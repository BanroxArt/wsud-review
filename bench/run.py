"""Micro-benchmarks. Run: PYTHONPATH=src python bench/run.py

Standard library timeit, best of five repeats. Numbers are per operation on
one CPU core; compare runs on the same machine, not across machines.
"""

from __future__ import annotations

import datetime as dt
import json
import platform
import sys
import timeit
from collections.abc import Callable
from pathlib import Path

from wsudreview import Case, extended_return_deadline, lint_file, reg_e_windows, review, review_budget
from wsudreview.ach import build_entry, build_header, read

EX = Path(__file__).resolve().parents[1] / "examples"


def bench(name: str, fn: Callable[[], object], number: int) -> None:
    best = min(timeit.repeat(fn, number=number, repeat=5)) / number
    print(f"{name:<44} {best * 1e6:10.1f} us")


def big_case(n: int) -> dict[str, object]:
    base = json.loads((EX / "case-wallet-cashout.json").read_text())
    hist = list(base["history"])
    day = dt.date(2025, 11, 1)
    for i in range(n):
        d = day + dt.timedelta(days=i % 330)
        hist.append(
            {
                "kind": "ach",
                "direction": "debit",
                "company_id": f"{i % 40:010d}",
                "amount_cents": 1000 + i,
                "settlement": d.isoformat(),
                "trace": f"b{i}",
            }
        )
        hist.append({"kind": "login", "at": f"{d.isoformat()}T12:00:00Z", "device_id": f"d{i % 3}"})
    base["history"] = hist
    return base


def main() -> None:
    print(f"python {sys.version.split()[0]} on {platform.machine()}")
    settle = dt.date(2026, 10, 2)
    bench("extended_return_deadline", lambda: extended_return_deadline(settle), 20000)

    def budget() -> object:
        return review_budget(settle, reg_e_windows(dt.date(2026, 11, 2), transfer=settle))

    bench("reg_e_windows + review_budget", budget, 5000)
    small = Case.from_dict(json.loads((EX / "case-wallet-cashout.json").read_text()))
    bench("review, example case", lambda: review(small), 2000)
    big = Case.from_dict(big_case(2000))
    bench("review, 4,000 history records", lambda: review(big), 20)
    lines = [build_header(company_name="A", company_id="1", sec_code="WEB", description="ADD FUNDS")]
    lines += [build_entry(amount_cents=i, individual_name="X", discretionary="RO") for i in range(10000)]
    bench("read + lint, 10,000 entries", lambda: lint_file(read(lines)), 3)


if __name__ == "__main__":
    main()
