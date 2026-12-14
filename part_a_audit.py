
import pandas as pd
import os

os.makedirs("outputs", exist_ok=True)

df = pd.read_csv(
    "data/raw_subscribers.csv",
    dtype=str,
    keep_default_na=False
)

def missing_count(column):
    return df[column].str.strip().str.lower().isin(
        ["", "na", "null", "none"]
    ).sum()

checks = [
    ("rows", len(df)),
    ("exact_duplicate_rows", df.duplicated().sum()),
    ("key_duplicate_rows_after_exact",
     df.loc[~df.duplicated()].duplicated(
         subset=["subscriber_id"]
     ).sum()),
    ("missing_tenure_months", missing_count("tenure_months")),
    ("missing_monthly_charges_inr", missing_count("monthly_charges_inr")),
    ("missing_support_calls_30d", missing_count("support_calls_30d")),
    ("missing_plan_id", missing_count("plan_id")),
    ("contract_distinct_raw", df["contract"].nunique()),
    ("city_distinct_raw", df["city"].nunique()),
    ("tenure_out_of_range",
     ((pd.to_numeric(df["tenure_months"], errors="coerce") < 1) |
      (pd.to_numeric(df["tenure_months"], errors="coerce") > 72)).sum()),
    ("monthly_charges_not_positive",
     (pd.to_numeric(df["monthly_charges_inr"], errors="coerce") <= 0).sum()),
    ("billing_total_mismatch",
     (
         (
             pd.to_numeric(df["total_billed_inr"], errors="coerce")
             !=
             pd.to_numeric(df["tenure_months"], errors="coerce")
             * pd.to_numeric(df["monthly_charges_inr"], errors="coerce")
         )
         &
         pd.to_numeric(df["total_billed_inr"], errors="coerce").notna()
         &
         pd.to_numeric(df["tenure_months"], errors="coerce").between(1, 72)
         &
         (pd.to_numeric(df["monthly_charges_inr"], errors="coerce") > 0)
     ).sum()),
    ("unparseable_signup_date",
     pd.to_datetime(df["signup_date"], errors="coerce").isna().sum()),
    ("unknown_plan_id", (~df["plan_id"].isin(
        ["P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08"]
    ) & (df["plan_id"] != "")).sum())
]

report = pd.DataFrame(checks, columns=["check", "value"])
report.to_csv("outputs/audit_report.csv", index=False)

print(report.to_string(index=False))
print("\nAudit report saved successfully!")
