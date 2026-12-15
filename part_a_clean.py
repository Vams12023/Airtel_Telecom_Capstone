
import os
import json
import hashlib
import random
import statistics
from collections import Counter
from pathlib import Path

import pandas as pd

from schema_check import SCHEMA, validate_record
from part_a_ingest import fetch_all, INGEST_STATS
from mock_api import MockTicketAPI


BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
CLEAN = DATA / "clean"
OUTPUTS = BASE / "outputs"

CLEAN.mkdir(parents=True, exist_ok=True)
OUTPUTS.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# 1. HELPER FUNCTIONS
# --------------------------------------------------

def is_missing(value):
    """Check whether a value is empty or a recognized missing value."""
    return str(value).strip().lower() in ("", "na", "null", "none")


def read_csv_strings(path):
    """Read a CSV without automatically converting missing values."""
    return pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False
    )


def save_csv(df, path):
    """Save a CSV without writing the pandas index."""
    df.to_csv(path, index=False)


# --------------------------------------------------
# 2. AUDIT RAW SUBSCRIBER DATA
# --------------------------------------------------

def create_audit_report(raw, plans):

    valid_plan_ids = set(plans["plan_id"].astype(str))

    exact_duplicate_rows = int(raw.duplicated().sum())

    after_exact = raw.drop_duplicates(keep="first")
    key_duplicate_rows = int(
        after_exact.duplicated(subset=["subscriber_id"]).sum()
    )

    tenure = pd.to_numeric(
        raw["tenure_months"], errors="coerce"
    )

    charges = pd.to_numeric(
        raw["monthly_charges_inr"], errors="coerce"
    )

    total_billed = pd.to_numeric(
        raw["total_billed_inr"], errors="coerce"
    )

    valid_billing_rows = (
        tenure.between(1, 72)
        & (charges > 0)
    )

    billing_mismatch = (
        valid_billing_rows
        & (total_billed != tenure * charges)
    )

    signup_dates = pd.to_datetime(
        raw["signup_date"], errors="coerce"
    )

    checks = [
        ("rows", len(raw)),
        ("exact_duplicate_rows", exact_duplicate_rows),
        ("key_duplicate_rows_after_exact", key_duplicate_rows),
        ("missing_tenure_months", sum(raw["tenure_months"].map(is_missing))),
        ("missing_monthly_charges_inr", sum(raw["monthly_charges_inr"].map(is_missing))),
        ("missing_support_calls_30d", sum(raw["support_calls_30d"].map(is_missing))),
        ("missing_plan_id", sum(raw["plan_id"].map(is_missing))),
        ("contract_distinct_raw", raw["contract"].nunique()),
        ("city_distinct_raw", raw["city"].nunique()),
        ("tenure_out_of_range", int((~tenure.between(1, 72) & tenure.notna()).sum())),
        ("monthly_charges_not_positive", int(((charges <= 0) & charges.notna()).sum())),
        ("billing_total_mismatch", int(billing_mismatch.sum())),
        ("unparseable_signup_date", int(signup_dates.isna().sum())),
        (
            "unknown_plan_id",
            int(sum(
                not is_missing(value) and value not in valid_plan_ids
                for value in raw["plan_id"]
            ))
        ),
    ]

    audit = pd.DataFrame(checks, columns=["check", "value"])
    save_csv(audit, OUTPUTS / "audit_report.csv")

    print("\nAUDIT REPORT")
    print(audit.to_string(index=False))

    return audit


# --------------------------------------------------
# 3. VALIDATE RAW AND CLEANED RECORDS
# --------------------------------------------------

def validate_dataframe(df, stage):

    counts = Counter()
    rows_with_violations = 0

    for _, row in df.iterrows():

        record = row.to_dict()
        violations = validate_record(record, SCHEMA)

        if violations:
            rows_with_violations += 1

        for field, rule in violations:
            counts[(field, rule)] += 1

    report_rows = []

    for (field, rule), count in sorted(counts.items()):
        report_rows.append({
            "stage": stage,
            "field": field,
            "rule": rule,
            "violations": count
        })

    report_rows.append({
        "stage": stage,
        "field": "ALL",
        "rule": "rows_with_any_violation",
        "violations": rows_with_violations
    })

    return report_rows


def write_validation_report(raw, clean=None):

    rows = validate_dataframe(raw, "raw")

    if clean is not None:
        rows.extend(validate_dataframe(clean, "clean"))

    report = pd.DataFrame(
        rows,
        columns=["stage", "field", "rule", "violations"]
    )

    save_csv(report, OUTPUTS / "validation_report.csv")

    print("\nVALIDATION REPORT")
    print(report.to_string(index=False))

    return report


# --------------------------------------------------
# 4. INITIAL INPUT LOADING
# --------------------------------------------------

def load_inputs():

    raw = read_csv_strings(DATA / "raw_subscribers.csv")
    plans = read_csv_strings(DATA / "plans.csv")
    usage = read_csv_strings(DATA / "monthly_usage.csv")

    return raw, plans, usage

# --------------------------------------------------
# 5. CLEAN SUBSCRIBER DATA
# --------------------------------------------------

SUBSCRIBER_OUTPUT_COLUMNS = [
    "subscriber_id",
    "name",
    "phone",
    "city",
    "plan_id",
    "contract",
    "tenure_months",
    "monthly_charges_inr",
    "support_calls_30d",
    "autopay",
    "signup_date",
    "cancellation_reason",
    "retention_offer_declined",
    "churned",
    "tenure_months_imputed",
    "monthly_charges_inr_imputed",
    "support_calls_30d_imputed",
    "billing_mismatch",
    "signup_date_invalid"
]


def clean_subscribers(raw, plans):

    df = raw.copy()

    # Keep original row order for duplicate tie-breaking.
    df["_file_order"] = range(len(df))

    # Trim every column and collapse repeated inner spaces.
    for col in df.columns:
        if col == "_file_order":
            continue

        df[col] = (
            df[col].astype(str)
            .str.strip()
            .str.replace(r"\s+", " ", regex=True)
        )

    # Convert recognized missing values to empty strings.
    # An empty cancellation_reason is legitimate.
    for col in df.columns:
        if col in ("_file_order", "cancellation_reason"):
            continue

        df[col] = df[col].apply(
            lambda x: "" if is_missing(x) else x
        )

    # Normalize text fields.
    df["name"] = df["name"].str.title()
    df["city"] = df["city"].str.title()

    df["phone"] = (
        df["phone"]
        .str.replace(r"\D", "", regex=True)
        .str[-10:]
    )

    df["contract"] = (
        df["contract"]
        .str.lower()
        .str.replace(" ", "-", regex=False)
        .replace({"mnth-to-month": "month-to-month"})
    )

    # Drop exact duplicates after trimming.
    exact_before = len(df)
    df = df.drop_duplicates(
        subset=raw.columns.tolist(),
        keep="first"
    ).copy()

    exact_duplicates_dropped = exact_before - len(df)

    # Resolve duplicate subscriber IDs:
    # latest last_updated wins; ties use later file row.
    df["_last_updated_sort"] = pd.to_datetime(
        df["last_updated"],
        errors="coerce"
    )

    df = df.sort_values(
        ["_last_updated_sort", "_file_order"],
        kind="stable"
    )

    before_key_dedup = len(df)

    df = df.drop_duplicates(
        subset=["subscriber_id"],
        keep="last"
    ).copy()

    stale_key_duplicates_dropped = before_key_dedup - len(df)

    # Reject missing or unknown plan IDs.
    valid_plan_ids = set(plans["plan_id"].astype(str))

    rejected = []

    for _, row in df.iterrows():
        plan_id = row["plan_id"]

        if is_missing(plan_id):
            rejected.append({
                "entity": "subscriber",
                "record_id": row["subscriber_id"],
                "reason": "missing_plan_id"
            })

        elif plan_id not in valid_plan_ids:
            rejected.append({
                "entity": "subscriber",
                "record_id": row["subscriber_id"],
                "reason": "unknown_plan_id"
            })

    rejected_subscribers = len(rejected)

    df = df[
        df["plan_id"].isin(valid_plan_ids)
    ].copy()

    # Convert numeric fields.
    df["tenure_months"] = pd.to_numeric(
        df["tenure_months"],
        errors="coerce"
    )

    df["monthly_charges_inr"] = pd.to_numeric(
        df["monthly_charges_inr"],
        errors="coerce"
    )

    df["support_calls_30d"] = pd.to_numeric(
        df["support_calls_30d"],
        errors="coerce"
    )

    df["total_billed_inr"] = pd.to_numeric(
        df["total_billed_inr"],
        errors="coerce"
    )

    # Mark original missing and invalid values for imputation.
    df["tenure_months_imputed"] = (
        df["tenure_months"].isna()
        | ~df["tenure_months"].between(1, 72)
    )

    df["monthly_charges_inr_imputed"] = (
        df["monthly_charges_inr"].isna()
        | (df["monthly_charges_inr"] <= 0)
    )

    df["support_calls_30d_imputed"] = (
        df["support_calls_30d"].isna()
    )

    # Invalid tenure and charges become missing.
    df.loc[
        ~df["tenure_months"].between(1, 72),
        "tenure_months"
    ] = float("nan")

    df.loc[
        df["monthly_charges_inr"] <= 0,
        "monthly_charges_inr"
    ] = float("nan")

    # Impute tenure using the median of remaining values.
    tenure_median = df["tenure_months"].median()

    df["tenure_months"] = df["tenure_months"].fillna(
        tenure_median
    ).round().astype(int)

    # Impute support calls using the median.
    support_median = df["support_calls_30d"].median()

    df["support_calls_30d"] = (
        df["support_calls_30d"]
        .fillna(support_median)
        .round()
        .astype(int)
    )

    # Impute charges using the median within each plan.
    overall_charge_median = df["monthly_charges_inr"].median()

    for plan_id in df["plan_id"].unique():

        plan_mask = df["plan_id"] == plan_id

        plan_median = df.loc[
            plan_mask,
            "monthly_charges_inr"
        ].median()

        if pd.isna(plan_median):
            plan_median = overall_charge_median

        missing_mask = (
            plan_mask
            & df["monthly_charges_inr"].isna()
        )

        df.loc[
            missing_mask,
            "monthly_charges_inr"
        ] = plan_median

    df["monthly_charges_inr"] = (
        df["monthly_charges_inr"].round().astype(int)
    )

    # Parse signup dates.
    parsed_dates = pd.to_datetime(
        df["signup_date"],
        errors="coerce"
    )

    df["signup_date_invalid"] = parsed_dates.isna()

    df["signup_date"] = parsed_dates.dt.strftime("%Y-%m-%d")
    df["signup_date"] = df["signup_date"].fillna("")

    # Billing mismatch only when neither value was imputed.
    df["billing_mismatch"] = (
        (df["tenure_months_imputed"] == False)
        & (df["monthly_charges_inr_imputed"] == False)
        & (
            df["total_billed_inr"]
            != df["tenure_months"] * df["monthly_charges_inr"]
        )
    )

    # Convert remaining integer fields.
    df["retention_offer_declined"] = pd.to_numeric(
        df["retention_offer_declined"],
        errors="coerce"
    ).fillna(0).astype(int)

    df["churned"] = pd.to_numeric(
        df["churned"],
        errors="coerce"
    ).fillna(0).astype(int)

    # Convert flags to booleans.
    flag_columns = [
        "tenure_months_imputed",
        "monthly_charges_inr_imputed",
        "support_calls_30d_imputed",
        "billing_mismatch",
        "signup_date_invalid"
    ]

    for col in flag_columns:
        df[col] = df[col].astype(bool)

    # Remove internal/helper columns.
    df = df[SUBSCRIBER_OUTPUT_COLUMNS].copy()

    # Sort and reset index.
    df = df.sort_values(
        "subscriber_id",
        kind="stable"
    ).reset_index(drop=True)

    # Save clean subscriber data.
    save_csv(
        df,
        CLEAN / "subscribers.csv"
    )

    stats = {
        "exact_duplicates_dropped": exact_duplicates_dropped,
        "stale_key_duplicates_dropped": stale_key_duplicates_dropped,
        "rejected_subscribers": rejected_subscribers,
        "imputed_tenure_months": int(df["tenure_months_imputed"].sum()),
        "imputed_monthly_charges_inr": int(df["monthly_charges_inr_imputed"].sum()),
        "imputed_support_calls_30d": int(df["support_calls_30d_imputed"].sum()),
        "billing_mismatch_flagged": int(df["billing_mismatch"].sum()),
        "signup_date_invalid_flagged": int(df["signup_date_invalid"].sum()),
        "subscribers_out": len(df)
    }

    print("\nSUBSCRIBER CLEANING RESULTS")
    print(json.dumps(stats, indent=4))

    return df, rejected, stats

# --------------------------------------------------
# 6. INGEST AND CLEAN TICKETS
# --------------------------------------------------

TICKET_COLUMNS = [
    "ticket_id",
    "subscriber_id",
    "created_at",
    "category",
    "channel",
    "priority",
    "city",
    "agent_id",
    "resolution_hours",
    "text"
]


def ingest_and_clean_tickets(clean_subscribers):

    # Reset counters before this fresh ingestion run.
    for key in INGEST_STATS:
        INGEST_STATS[key] = 0

    # Test authentication separately.
    auth_api = MockTicketAPI()

    auth_response = auth_api.get(
        page=1,
        per_page=50,
        headers={"Authorization": "Bearer wrong-key"}
    )

    # Fetch all records. Avoid real waiting; still record simulated waits.
    api = MockTicketAPI()

    raw_tickets = fetch_all(
        api,
        per_page=50,
        sleep=lambda seconds: None
    )

    # Remove duplicate ticket IDs, keeping the first occurrence.
    unique_tickets = []
    seen_ids = set()

    for ticket in raw_tickets:
        ticket_id = ticket["ticket_id"]

        if ticket_id not in seen_ids:
            seen_ids.add(ticket_id)
            unique_tickets.append(ticket)

    duplicates_removed = len(raw_tickets) - len(unique_tickets)

    # Save ingestion report.
    ingest_report = {
        "raw_rows_fetched": len(raw_tickets),
        "unique_tickets": len(unique_tickets),
        "duplicates_removed": duplicates_removed,
        "api_calls": api.calls,
        "pages_with_data": INGEST_STATS["pages_with_data"],
        "rate_limited_429": INGEST_STATS["rate_limited_429"],
        "timeouts": INGEST_STATS["timeouts"],
        "simulated_wait_seconds": INGEST_STATS["simulated_wait_seconds"],
        "auth_failure_status": auth_response.status_code,
        "auth_failure_retried": False
    }

    with open(
        OUTPUTS / "ingest_report.json",
        "w",
        encoding="utf-8"
    ) as f:
        json.dump(ingest_report, f, indent=4)

    # Keep tickets belonging to cleaned subscribers.
    valid_subscriber_ids = set(
        clean_subscribers["subscriber_id"]
    )

    clean_tickets = []
    rejected_tickets = []

    for ticket in unique_tickets:

        if ticket["subscriber_id"] not in valid_subscriber_ids:
            rejected_tickets.append({
                "entity": "ticket",
                "record_id": ticket["ticket_id"],
                "reason": "orphan_subscriber"
            })
            continue

        clean_tickets.append(ticket.copy())

    tickets_df = pd.DataFrame(
        clean_tickets,
        columns=TICKET_COLUMNS
    )

    # Parse ticket timestamps.
    parsed_created = pd.to_datetime(
        tickets_df["created_at"],
        errors="coerce"
    )

    tickets_df["created_at"] = (
        parsed_created.dt.strftime("%Y-%m-%dT%H:%M:%S")
    )

    tickets_df["created_at"] = tickets_df["created_at"].fillna("")

    # Keep open resolution hours empty.
    tickets_df["resolution_hours"] = tickets_df[
        "resolution_hours"
    ].apply(
        lambda value: ""
        if pd.isna(value) or str(value).strip() == ""
        else value
    )

    tickets_df = tickets_df.sort_values(
        "ticket_id",
        kind="stable"
    ).reset_index(drop=True)

    save_csv(
        tickets_df,
        CLEAN / "tickets.csv"
    )

    print("\nINGESTION REPORT")
    print(json.dumps(ingest_report, indent=4))

    print("\nTICKET CLEANING")
    print("Tickets out:", len(tickets_df))
    print("Rejected tickets:", len(rejected_tickets))
    print(
        "Open tickets:",
        (tickets_df["resolution_hours"] == "").sum()
    )

    return tickets_df, rejected_tickets, ingest_report


# --------------------------------------------------
# 7. CLEAN MONTHLY USAGE
# --------------------------------------------------

def clean_monthly_usage(usage, clean_subscribers):

    valid_subscriber_ids = set(
        clean_subscribers["subscriber_id"]
    )

    clean_rows = []
    rejected_usage = []

    for _, row in usage.iterrows():

        subscriber_id = row["subscriber_id"]

        if subscriber_id not in valid_subscriber_ids:

            rejected_usage.append({
                "entity": "monthly_usage",
                "record_id": (
                    str(subscriber_id) + "|" + str(row["month"])
                ),
                "reason": "orphan_subscriber"
            })

        else:
            clean_rows.append(row.to_dict())

    usage_df = pd.DataFrame(
        clean_rows,
        columns=["subscriber_id", "month", "data_gb"]
    )

    usage_df = usage_df.sort_values(
        ["subscriber_id", "month"],
        kind="stable"
    ).reset_index(drop=True)

    save_csv(
        usage_df,
        CLEAN / "monthly_usage.csv"
    )

    print("\nMONTHLY USAGE CLEANING")
    print("Usage rows out:", len(usage_df))
    print("Rejected usage rows:", len(rejected_usage))

    return usage_df, rejected_usage

# --------------------------------------------------
# 8. WRITE REJECTED ROWS REPORT
# --------------------------------------------------

def write_rejected_report(
    rejected_subscribers,
    rejected_tickets,
    rejected_usage
):

    all_rejected = (
        rejected_subscribers
        + rejected_tickets
        + rejected_usage
    )

    rejected_df = pd.DataFrame(
        all_rejected,
        columns=["entity", "record_id", "reason"]
    )

    rejected_df = rejected_df.sort_values(
        ["entity", "record_id"],
        kind="stable"
    ).reset_index(drop=True)

    save_csv(
        rejected_df,
        OUTPUTS / "rejected_rows.csv"
    )

    print("\nREJECTED ROWS REPORT")
    print(rejected_df.groupby(
        ["entity", "reason"]
    ).size().to_string())

    print("\nTotal rejected rows:", len(rejected_df))

    return rejected_df


# --------------------------------------------------
# 9. WRITE CLEANING LOG
# --------------------------------------------------

def write_clean_log(
    subscriber_stats,
    tickets,
    usage,
    rejected_tickets,
    rejected_usage,
    sha256_run1,
    sha256_run2
):

    clean_log = {
        "exact_duplicates_dropped":
            subscriber_stats["exact_duplicates_dropped"],

        "stale_key_duplicates_dropped":
            subscriber_stats["stale_key_duplicates_dropped"],

        "rejected_subscribers":
            subscriber_stats["rejected_subscribers"],

        "imputed_tenure_months":
            subscriber_stats["imputed_tenure_months"],

        "imputed_monthly_charges_inr":
            subscriber_stats["imputed_monthly_charges_inr"],

        "imputed_support_calls_30d":
            subscriber_stats["imputed_support_calls_30d"],

        "billing_mismatch_flagged":
            subscriber_stats["billing_mismatch_flagged"],

        "signup_date_invalid_flagged":
            subscriber_stats["signup_date_invalid_flagged"],

        "subscribers_out":
            subscriber_stats["subscribers_out"],

        "tickets_out":
            len(tickets),

        "usage_rows_out":
            len(usage),

        "rejected_tickets":
            len(rejected_tickets),

        "rejected_usage_rows":
            len(rejected_usage),

        "sha256_run1": sha256_run1,

        "sha256_run2": sha256_run2
    }

    with open(
        OUTPUTS / "clean_log.json",
        "w",
        encoding="utf-8"
    ) as f:
        json.dump(clean_log, f, indent=4)

    print("\nCLEAN LOG")
    print(json.dumps(clean_log, indent=4))

    return clean_log

# --------------------------------------------------
# 10. MONTHLY CHARGE IMPUTATION EXPERIMENT
# --------------------------------------------------

def run_imputation_experiment(clean):

    # Use subscribers whose original charges were valid.
    flag = (
        clean["monthly_charges_inr_imputed"]
        .astype(str)
        .str.strip()
        .str.lower()
    )

    eligible = clean[
        flag.isin(["false", "0", "no"])
    ].copy()

    eligible = eligible.sort_values(
        "subscriber_id",
        kind="stable"
    ).reset_index(drop=True)

    # Preserve the true values for evaluation.
    eligible["true_charge"] = (
        eligible["monthly_charges_inr"].astype(float)
    )

    n = len(eligible)

    if n < 200:
        raise ValueError(
            f"Need at least 200 eligible subscribers; found {n}"
        )

    # Select exactly 200 rows using the specified random seed.
    sampled_indices = random.Random(7).sample(
        range(n),
        200
    )

    hidden = eligible.iloc[sampled_indices].copy()

    # The remaining subscribers are the training data.
    training = eligible.drop(
        index=sampled_indices
    ).copy()

    global_mean = training["true_charge"].mean()
    global_median = training["true_charge"].median()

    plan_medians = training.groupby(
        "plan_id"
    )["true_charge"].median()

    # Strategy 1: global mean.
    mean_predictions = [
        global_mean
    ] * len(hidden)

    # Strategy 2: global median.
    median_predictions = [
        global_median
    ] * len(hidden)

    # Strategy 3: median for the subscriber's plan.
    plan_predictions = hidden["plan_id"].map(
        plan_medians
    ).fillna(global_median)

    actual = hidden["true_charge"]

    results = [
        {
            "strategy": "global_mean",
            "mae_inr": float(
                (actual - mean_predictions).abs().mean()
            )
        },
        {
            "strategy": "global_median",
            "mae_inr": float(
                (actual - median_predictions).abs().mean()
            )
        },
        {
            "strategy": "plan_median",
            "mae_inr": float(
                (actual - plan_predictions).abs().mean()
            )
        }
    ]

    experiment = pd.DataFrame(
        results,
        columns=["strategy", "mae_inr"]
    )

    save_csv(
        experiment,
        OUTPUTS / "imputation_experiment.csv"
    )

    print("\nIMPUTATION EXPERIMENT")
    print(experiment.to_string(index=False))

    print("\nEligible subscribers:", n)
    print("Hidden charges:", len(hidden))
    print("Training subscribers:", len(training))

    return experiment


def main():

    raw, plans, usage = load_inputs()

    create_audit_report(raw, plans)

    clean, rejected_subscribers, stats = clean_subscribers(
        raw, plans
    )

    sha256_run1 = hashlib.sha256(
        (CLEAN / "subscribers.csv").read_bytes()
    ).hexdigest()

    clean, rejected_subscribers, stats = clean_subscribers(
        raw.copy(), plans.copy()
    )

    sha256_run2 = hashlib.sha256(
        (CLEAN / "subscribers.csv").read_bytes()
    ).hexdigest()

    assert sha256_run1 == sha256_run2, "Reproducibility check failed"

    tickets, rejected_tickets, ingest_report = (
        ingest_and_clean_tickets(clean)
    )

    clean_usage, rejected_usage = clean_monthly_usage(
        usage, clean
    )

    write_validation_report(
        raw, read_csv_strings(CLEAN / "subscribers.csv")
    )

    write_rejected_report(
        rejected_subscribers,
        rejected_tickets,
        rejected_usage
    )

    write_clean_log(
        stats,
        tickets,
        clean_usage,
        rejected_tickets,
        rejected_usage,
        sha256_run1,
        sha256_run2
    )

    run_imputation_experiment(clean)

    print("\nPart A completed successfully!")


if __name__ == "__main__":
    main()
