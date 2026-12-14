
from contract import build_prompt, parse, check
from mock_llm import mock_extract


def extract(ticket_id, text, max_attempts):

    feedback = ""
    prompt_chars = 0
    failure_reason = ""

    for attempt in range(1, max_attempts + 1):

        prompt = build_prompt(text, feedback)
        prompt_chars += len(prompt)

        raw = mock_extract(prompt, ticket_id, attempt)

        try:
            result = parse(raw)

        except ValueError as error:

            failure_reason = "parse"

            feedback = (
                "Your previous response was invalid: "
                + str(error)
            )

            continue

        problems = check(result)

        if problems:

            failure_reason = "validation"

            feedback = (
                "Your previous response was invalid: "
                + "; ".join(problems)
            )

            continue

        return {
            "ticket_id": ticket_id,
            "status": "accepted",
            "attempts": attempt,
            "failure_reason": "",
            "issue_type": result["issue_type"],
            "urgency": result["urgency"],
            "prompt_chars": prompt_chars
        }

    return {
        "ticket_id": ticket_id,
        "status": "rejected",
        "attempts": max_attempts,
        "failure_reason": failure_reason,
        "issue_type": "",
        "urgency": "",
        "prompt_chars": prompt_chars
    }

import pandas as pd
import json
from pathlib import Path
from contract import clean_for_prompt


def main():

    Path("outputs").mkdir(exist_ok=True)

    tickets = pd.read_csv("data/clean/tickets.csv")

    sample = tickets.sort_values("ticket_id").head(300).copy()

    tradeoff = []

    for max_attempts in [1, 2, 3]:

        results = []

        for row in sample.itertuples(index=False):

            result = extract(
                row.ticket_id,
                clean_for_prompt(row.text),
                max_attempts
            )

            results.append(result)

        df = pd.DataFrame(results)

        accepted = int((df["status"] == "accepted").sum())
        rejected = int((df["status"] == "rejected").sum())

        tradeoff.append({
            "max_attempts": max_attempts,
            "accepted": accepted,
            "rejected": rejected,
            "mean_attempts": round(df["attempts"].mean(), 4),
            "prompt_chars": int(df["prompt_chars"].sum())
        })

        if max_attempts == 2:

            final_results = df.drop(columns=["prompt_chars"])

            final_results.to_csv(
                "outputs/extraction_results.csv",
                index=False
            )

    tradeoff_df = pd.DataFrame(tradeoff)

    tradeoff_df.to_csv(
        "outputs/extraction_tradeoff.csv",
        index=False
    )

    print(tradeoff_df.to_string(index=False))


    # Measure prompt cleaning

    chars_before = int(sample["text"].str.len().sum())

    chars_after = int(
        sample["text"].apply(clean_for_prompt).str.len().sum()
    )

    cleaning = {
        "chars_before": chars_before,
        "chars_after": chars_after,
        "reduction_pct": round(
            (chars_before - chars_after) / chars_before * 100,
            2
        )
    }

    with open("outputs/prompt_cleaning.json", "w") as f:
        json.dump(cleaning, f, indent=4)


    # Measure extraction quality

    category_map = {
        "billing": "billing",
        "router": "technical",
        "roaming": "technical",
        "sim": "technical",
        "cancellation": "cancellation",
        "other": "other"
    }

    merged = final_results.merge(
        sample[["ticket_id", "category"]],
        on="ticket_id"
    )

    accepted_df = merged[
        merged["status"] == "accepted"
    ].copy()

    accepted_df["expected_issue"] = (
        accepted_df["category"].map(category_map)
    )

    agreement = (
        accepted_df["issue_type"]
        == accepted_df["expected_issue"]
    ).mean()

    quality = {
        "accepted": len(accepted_df),
        "issue_type_agreement": round(float(agreement), 4)
    }

    with open("outputs/extraction_quality.json", "w") as f:
        json.dump(quality, f, indent=4)

    print("\nPrompt cleaning:", cleaning)
    print("\nExtraction quality:", quality)


if __name__ == "__main__":
    main()
