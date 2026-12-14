
import json
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "outputs"

OUTPUT_DIR.mkdir(exist_ok=True)


def build_queues():

    # Load datasets
    extractions = pd.read_csv(
        OUTPUT_DIR / "extraction_results.csv"
    )

    tickets = pd.read_csv(
        DATA_DIR / "clean" / "tickets.csv"
    )

    churn = pd.read_csv(
        OUTPUT_DIR / "churn_scores.csv"
    )

    features = pd.read_csv(
        OUTPUT_DIR / "subscriber_features.csv"
    )

    # Keep accepted extractions only
    accepted = extractions[
        extractions["status"] == "accepted"
    ].copy()

    # Join ticket details
    merged = accepted.merge(
        tickets[
            ["ticket_id", "subscriber_id", "created_at"]
        ],
        on="ticket_id",
        how="left",
        validate="one_to_one"
    )

    # Join churn predictions
    merged = merged.merge(
        churn[
            ["subscriber_id", "churn_probability", "risk_band"]
        ],
        on="subscriber_id",
        how="left",
        validate="many_to_one"
    )

    # Check required join fields
    required = [
        "subscriber_id",
        "created_at",
        "churn_probability",
        "risk_band"
    ]

    if merged[required].isna().any().any():
        raise ValueError(
            "Missing values found after joining the datasets."
        )

    # Define sorting order
    urgency_order = {
        "urgent": 0,
        "normal": 1,
        "low": 2
    }

    risk_order = {
        "High": 0,
        "Medium": 1,
        "Low": 2
    }

    merged["urgency_rank"] = merged["urgency"].map(
        urgency_order
    )

    merged["risk_rank"] = merged["risk_band"].map(
        risk_order
    )

    if merged["urgency_rank"].isna().any():
        raise ValueError("Unexpected urgency value found.")

    if merged["risk_rank"].isna().any():
        raise ValueError("Unexpected risk band found.")

    # Queue 1: Urgency only
    urgency_only = (
        merged.sort_values(
            ["urgency_rank", "created_at", "ticket_id"],
            kind="stable"
        )
        .head(25)
        .copy()
    )

    # Queue 2: Urgency plus churn risk
    risk_aware = (
        merged.sort_values(
            [
                "urgency_rank",
                "risk_rank",
                "created_at",
                "ticket_id"
            ],
            kind="stable"
        )
        .head(25)
        .copy()
    )

    # Required priority queue columns
    queue_columns = [
        "ticket_id",
        "subscriber_id",
        "urgency",
        "issue_type",
        "risk_band",
        "churn_probability"
    ]

    priority_queue = risk_aware[queue_columns].copy()

    priority_queue.to_csv(
        OUTPUT_DIR / "priority_queue.csv",
        index=False
    )

    # Calculate churn rate using distinct subscribers
    def queue_churn_rate(queue):

        distinct_subscribers = (
            queue[["subscriber_id"]]
            .drop_duplicates()
        )

        actual = distinct_subscribers.merge(
            features[["subscriber_id", "churned"]],
            on="subscriber_id",
            how="left",
            validate="one_to_one"
        )

        if actual["churned"].isna().any():
            raise ValueError(
                "Missing actual churn outcome for a subscriber."
            )

        return (
            len(actual),
            float(actual["churned"].mean())
        )

    # Base churn rate
    base_churn_rate = float(features["churned"].mean())

    # Queue churn rates
    urgency_distinct, urgency_churn_rate = (
        queue_churn_rate(urgency_only)
    )

    risk_distinct, risk_churn_rate = (
        queue_churn_rate(risk_aware)
    )

    # Calculate lift
    risk_aware_lift = (
        risk_churn_rate / base_churn_rate
    )

    # Count Low-band tickets in urgency-only queue
    urgency_only_low_band_tickets = int(
        (urgency_only["risk_band"] == "Low").sum()
    )

    # Evaluation results
    evaluation = {
        "base_churn_rate": base_churn_rate,
        "urgency_only_distinct_subscribers": urgency_distinct,
        "urgency_only_churn_rate": urgency_churn_rate,
        "risk_aware_distinct_subscribers": risk_distinct,
        "risk_aware_churn_rate": risk_churn_rate,
        "risk_aware_lift": risk_aware_lift,
        "urgency_only_low_band_tickets": (
            urgency_only_low_band_tickets
        )
    }

    with open(
        OUTPUT_DIR / "queue_evaluation.json",
        "w"
    ) as f:
        json.dump(evaluation, f, indent=2)

    return priority_queue, evaluation


if __name__ == "__main__":

    queue, evaluation = build_queues()

    print("PRIORITY QUEUE CREATED")
    print("-" * 40)

    print("Queue shape:", queue.shape)

    print("\nFirst five priority tickets:")
    print(queue.head().to_string(index=False))

    print("\nQUEUE EVALUATION")
    print("-" * 40)

    for key, value in evaluation.items():
        print(f"{key}: {value}")
