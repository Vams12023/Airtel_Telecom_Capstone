import csv
from pathlib import Path

from guards import guard
from rate_limiter import RateLimiter

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_all_supplied_guardrail_cases():
    with (PROJECT_ROOT / "data" / "guard_tests.csv").open(
        newline="", encoding="utf-8"
    ) as file:
        cases = list(csv.DictReader(file))

    assert len(cases) == 14
    assert all(guard(row["text"]) == row["expected"] for row in cases)


def test_rolling_window_rate_limiter_boundary_cases():
    limiter = RateLimiter(max_calls=10, window_seconds=60)
    timestamps = list(range(10)) + [10, 11, 59, 60, 61, 70]
    actual = [limiter.allow(timestamp) for timestamp in timestamps]
    expected = [True] * 10 + [False, False, False, True, True, True]
    assert actual == expected
