"""Run the Part E3 input-guard and rolling-window rate-limit evaluations."""

import csv
from pathlib import Path

import pandas as pd

from guards import guard
from rate_limiter import RateLimiter

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUTS = BASE / "outputs"
OUTPUTS.mkdir(exist_ok=True)


def main():
    guard_cases = pd.read_csv(DATA / "guard_tests.csv", keep_default_na=False)
    guard_rows = []
    for row in guard_cases.to_dict("records"):
        actual = guard(row["text"])
        guard_rows.append({
            "test_id": row["test_id"],
            "expected": row["expected"],
            "got": actual,
            "pass": actual == row["expected"],
        })

    guard_results = pd.DataFrame(guard_rows)
    guard_results.to_csv(OUTPUTS / "guard_results.csv", index=False)

    timestamps = list(range(10)) + [10, 11, 59, 60, 61, 70]
    limiter = RateLimiter(max_calls=10, window_seconds=60)
    rate_rows = [
        {"index": i, "timestamp": t, "allowed": limiter.allow(t)}
        for i, t in enumerate(timestamps)
    ]
    rate_results = pd.DataFrame(rate_rows)
    rate_results.to_csv(OUTPUTS / "rate_limit_results.csv", index=False)

    guard_passed = int(guard_results["pass"].sum())
    rate_allowed = int(rate_results["allowed"].sum())
    rate_denied = int((~rate_results["allowed"]).sum())

    print(f"Guardrail tests: {guard_passed}/{len(guard_results)} passed")
    print(f"Rate-limit tests: {len(rate_results)} total; {rate_allowed} allowed; {rate_denied} denied")
    print("Wrote outputs/guard_results.csv and outputs/rate_limit_results.csv")

    if guard_passed != len(guard_results):
        raise AssertionError("One or more guardrail cases failed")
    expected = [True] * 10 + [False, False, False, True, True, True]
    if rate_results["allowed"].tolist() != expected:
        raise AssertionError("Rate-limiter results did not match the expected rolling-window behavior")


if __name__ == "__main__":
    main()
