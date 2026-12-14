
"""
Part B - SQLite, Pandas and DuckDB reconciliation.

Numeric comparisons use absolute tolerance 0.01 + 1e-9 because
SQLite and Pandas can differ at half-way rounding boundaries
(e.g. subscriber S1861 in q08: -15.63 versus -15.62).
"""

import re
import sqlite3
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd


BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "data" / "care.db"
SQL_PATH = BASE / "queries.sql"
OUTPUT_DIR = BASE / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

TOLERANCE = 0.01 + 1e-9
REPEATS = 5


def load_named_queries():
    text = SQL_PATH.read_text(encoding="utf-8")
    parts = re.split(r"-- name:\s*(\w+)\s*", text)
    queries = {}
    for i in range(1, len(parts), 2):
        full_name = parts[i]
        short_name = (
            "q01_filter" if full_name.startswith("q01_")
            else full_name.split("_")[0]
        )
        queries[short_name] = parts[i + 1].strip().rstrip(";")
    return queries


def load_tables(conn):
    names = ["plans", "subscribers", "agents", "tickets", "monthly_usage"]
    return {
        name: pd.read_sql_query(f"SELECT * FROM {name}", conn)
        for name in names
    }


def pandas_q02(t):
    merged = t["plans"].merge(t["subscribers"], on="plan_id")
    result = (
        merged.groupby("plan_id", as_index=False)
        .agg(
            subscribers=("subscriber_id", "count"),
            avg_charges_inr=("monthly_charges_inr", "mean"),
            churned_sum=("churned", "sum"),
        )
    )
    result["churn_rate_pct"] = (
        result["churned_sum"] * 100.0 / result["subscribers"]
    )
    return (
        result[["plan_id", "subscribers", "avg_charges_inr", "churn_rate_pct"]]
        .sort_values("plan_id")
        .reset_index(drop=True)
    )


def pandas_q03(t):
    result = t["plans"][["plan_id", "plan_name"]].merge(
        t["subscribers"].groupby("plan_id").size().rename("subscribers"),
        on="plan_id",
        how="left",
    )
    result["subscribers"] = result["subscribers"].fillna(0).astype(int)
    return result.sort_values("plan_id").reset_index(drop=True)


def pandas_q05(t):
    billing = set(
        t["tickets"].loc[
            t["tickets"]["category"] == "billing", "subscriber_id"
        ].dropna()
    )
    router = set(
        t["tickets"].loc[
            t["tickets"]["category"] == "router", "subscriber_id"
        ].dropna()
    )
    return pd.DataFrame([{
        "n_union_all": len(billing) + len(router),
        "n_union": len(billing | router),
        "n_intersect": len(billing & router),
        "n_billing_only": len(billing - router),
    }])


def pandas_q07(t):
    df = t["subscribers"][
        ["city", "subscriber_id", "monthly_charges_inr"]
    ].copy()

    df = df.sort_values(
        ["city", "monthly_charges_inr", "subscriber_id"],
        ascending=[True, False, True],
    ).reset_index(drop=True)

    grouped = df.groupby("city", sort=False)
    df["row_num"] = grouped.cumcount() + 1
    df["rnk"] = df.groupby("city")["monthly_charges_inr"].rank(
        method="min", ascending=False
    ).astype(int)
    df["dense_rnk"] = df.groupby("city")["monthly_charges_inr"].rank(
        method="dense", ascending=False
    ).astype(int)
    df["city_avg_charges_inr"] = (
        df.groupby("city")["monthly_charges_inr"].transform("mean")
    )

    return (
        df.loc[df["row_num"] <= 3, [
            "city", "subscriber_id", "monthly_charges_inr",
            "row_num", "rnk", "dense_rnk", "city_avg_charges_inr"
        ]]
        .sort_values(["city", "row_num"])
        .reset_index(drop=True)
    )


def pandas_q08(t):
    usage = t["monthly_usage"].copy()
    usage = usage.sort_values(["subscriber_id", "month"]).reset_index(drop=True)

    grouped = usage.groupby("subscriber_id", sort=False)
    usage["previous_month_gb"] = grouped["data_gb"].shift(1)
    usage["moving_avg_gb"] = grouped["data_gb"].transform(
        lambda s: s.rolling(window=3, min_periods=1).mean()
    )

    oct_df = usage.loc[
        usage["month"] == "2026-10",
        ["subscriber_id", "data_gb", "previous_month_gb", "moving_avg_gb"]
    ].copy()

    sep_df = usage.loc[
        usage["month"] == "2026-09",
        ["subscriber_id", "data_gb"]
    ].rename(columns={"data_gb": "usage_sep_gb"})

    result = oct_df.rename(columns={"data_gb": "usage_oct_gb"})
    result = result.merge(sep_df, on="subscriber_id", how="left")

    result["usage_change_pct"] = (
        (result["usage_oct_gb"] - result["previous_month_gb"])
        * 100.0 / result["previous_month_gb"].replace(0, np.nan)
    ).round(2)

    result["usage_3m_avg_gb"] = result["moving_avg_gb"].round(2)

    return (
        result[[
            "subscriber_id", "usage_oct_gb", "usage_sep_gb",
            "usage_change_pct", "usage_3m_avg_gb"
        ]]
        .sort_values("subscriber_id")
        .reset_index(drop=True)
    )


PANDAS_FUNCTIONS = {
    "q02": pandas_q02,
    "q03": pandas_q03,
    "q05": pandas_q05,
    "q07": pandas_q07,
    "q08": pandas_q08,
}


def values_match(sql_df, other_df, query):
    """Compare complete result values, allowing 0.01 numeric tolerance."""
    if len(sql_df) != len(other_df):
        return False

    if set(sql_df.columns) != set(other_df.columns):
        return False

    keys = {
        "q02": ["plan_id"],
        "q03": ["plan_id"],
        "q05": [],
        "q07": ["city", "row_num"],
        "q08": ["subscriber_id"],
    }.get(query, [])

    left = sql_df.copy()
    right = other_df.copy()

    if keys:
        left = left.sort_values(keys).reset_index(drop=True)
        right = right.sort_values(keys).reset_index(drop=True)
    else:
        left = left.reset_index(drop=True)
        right = right.reset_index(drop=True)

    right = right[left.columns]

    for col in left.columns:
        for a, b in zip(left[col], right[col]):
            a_missing = pd.isna(a)
            b_missing = pd.isna(b)

            if a_missing and b_missing:
                continue
            if a_missing != b_missing:
                return False

            if isinstance(a, (int, float, np.number)) and isinstance(
                b, (int, float, np.number)
            ):
                if not np.isclose(
                    float(a), float(b), atol=TOLERANCE, rtol=0
                ):
                    return False
            elif a != b:
                return False

    return True


def main():
    queries = load_named_queries()

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        tables = load_tables(conn)

        sql_results = {
            name: pd.read_sql_query(queries[name], conn)
            for name in ["q02", "q03", "q05", "q07", "q08"]
        }

        # Q01 unpaged count: remove LIMIT/OFFSET, retaining its filters/order.
        q01_unpaged_sql = re.sub(
            r"\s+LIMIT\s+\d+\s+OFFSET\s+\d+\s*$",
            "",
            queries["q01_filter"],
            flags=re.IGNORECASE,
        )
        q01_count = pd.read_sql_query(
            f"SELECT COUNT(*) AS n FROM ({q01_unpaged_sql})",
            conn,
        )["n"].iloc[0]

        # Benchmark SQLite queries.
        sqlite_times = {}
        for query_name in ["q07", "q08"]:
            samples = []
            for _ in range(REPEATS):
                start = time.perf_counter()
                pd.read_sql_query(queries[query_name], conn)
                samples.append(time.perf_counter() - start)
            sqlite_times[query_name] = float(np.mean(samples))

    # Pandas comparisons and timings.
    pandas_results = {}
    pandas_times = {}

    for query_name, func in PANDAS_FUNCTIONS.items():
        pandas_results[query_name] = func(tables)

    for query_name in ["q07", "q08"]:
        func = PANDAS_FUNCTIONS[query_name]
        samples = []
        for _ in range(REPEATS):
            start = time.perf_counter()
            func(tables)
            samples.append(time.perf_counter() - start)
        pandas_times[query_name] = float(np.mean(samples))

    # DuckDB comparisons and timings. Register the actual SQLite source tables.
    duck = duckdb.connect()
    try:
        for name, df in tables.items():
            duck.register(name, df)

        duck_results = {
            name: duck.execute(queries[name]).df()
            for name in ["q07", "q08"]
        }

        duck_times = {}
        for query_name in ["q07", "q08"]:
            samples = []
            for _ in range(REPEATS):
                start = time.perf_counter()
                duck.execute(queries[query_name]).df()
                samples.append(time.perf_counter() - start)
            duck_times[query_name] = float(np.mean(samples))
    finally:
        duck.close()

    # Full-value reconciliation.
    reconciliation = []

    for query_name in ["q02", "q03", "q05", "q07", "q08"]:
        sql_df = sql_results[query_name]
        other_df = pandas_results[query_name]
        reconciliation.append({
            "query": query_name,
            "engine": "pandas",
            "rows_sql": len(sql_df),
            "rows_other": len(other_df),
            "match": values_match(sql_df, other_df, query_name),
        })

    reconciliation.append({
        "query": "q07",
        "engine": "duckdb",
        "rows_sql": len(sql_results["q07"]),
        "rows_other": len(duck_results["q07"]),
        "match": values_match(
            sql_results["q07"], duck_results["q07"], "q07"
        ),
    })

    reconciliation_df = pd.DataFrame(reconciliation)
    reconciliation_df.to_csv(
        OUTPUT_DIR / "sql_pandas_reconciliation.csv", index=False
    )

    # Engine comparison: five-run average, seconds are informational.
    engine_rows = []
    for query_name in ["q07", "q08"]:
        for engine_name, timing in [
            ("sqlite", sqlite_times[query_name]),
            ("pandas", pandas_times[query_name]),
            ("duckdb", duck_times[query_name]),
        ]:
            engine_rows.append({
                "engine": engine_name,
                "query": (
                    "q07_top_per_city"
                    if query_name == "q07"
                    else "q08_usage_trend"
                ),
                "seconds": timing,
            })

    pd.DataFrame(engine_rows).to_csv(
        OUTPUT_DIR / "engine_comparison.csv", index=False
    )

    (OUTPUT_DIR / "q01_unpaged_rows.txt").write_text(
        f"{int(q01_count)}\n", encoding="utf-8"
    )

    print("PART B RECONCILIATION COMPLETE")
    print("=" * 55)
    print("\nQ01 unpaged rows:", int(q01_count))
    print("\nReconciliation:")
    print(reconciliation_df.to_string(index=False))
    print("\nAll value comparisons passed:",
          bool(reconciliation_df["match"].all()))
    print("\nEngine comparison:")
    print(pd.DataFrame(engine_rows).to_string(index=False))
    print("\nFiles written:")
    print("- outputs/sql_pandas_reconciliation.csv")
    print("- outputs/engine_comparison.csv")
    print("- outputs/q01_unpaged_rows.txt")


if __name__ == "__main__":
    main()
