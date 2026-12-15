
import json
from pathlib import Path
import pandas as pd

from rag import (
    build_chunks, embed_chunks, retrieve,
    answer_question, SYSTEM_PROMPT
)
from mock_llm import mock_answer, FALLBACK, INVENTED

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUTS = BASE / "outputs"
OUTPUTS.mkdir(exist_ok=True)


def main():
    articles = pd.read_csv(DATA / "kb_articles.csv")
    questions = pd.read_csv(
        DATA / "kb_questions.csv",
        keep_default_na=False
    )

    article_text = articles.set_index("article_id")["text"].to_dict()

    rows = []
    hit_rates = {}
    chunk_counts = {}

    for strategy in ["article", "window"]:
        chunks = build_chunks(articles, strategy)
        embeddings = embed_chunks(chunks)
        chunk_counts[strategy] = len(chunks)

        answerable = questions[questions["gold_article_id"] != ""]

        hits = sum(
            retrieve(q.question, chunks, embeddings, k=1)[0]["article_id"]
            == q.gold_article_id
            for q in answerable.itertuples(index=False)
        )

        hit_rates[strategy] = round(hits / len(answerable), 4)

        for k in [1, 3]:
            for threshold in [0.15, 0.20, 0.25, 0.30, 0.35, 0.40]:

                scores = {
                    "correct_answers": 0,
                    "wrong_answers": 0,
                    "over_refusals": 0,
                    "correct_refusals": 0,
                    "hallucinations": 0
                }

                for q in questions.itertuples(index=False):
                    answer = answer_question(
                        q.question, chunks, embeddings,
                        k=k, threshold=threshold
                    )

                    if answer == INVENTED:
                        scores["hallucinations"] += 1

                    if q.gold_article_id:
                        if answer == FALLBACK:
                            scores["over_refusals"] += 1
                        elif answer and answer in article_text[q.gold_article_id]:
                            scores["correct_answers"] += 1
                        else:
                            scores["wrong_answers"] += 1
                    else:
                        if answer == FALLBACK:
                            scores["correct_refusals"] += 1
                        else:
                            scores["wrong_answers"] += 1

                rows.append({
                    "strategy": strategy,
                    "k": k,
                    "threshold": threshold,
                    **scores
                })

    results = pd.DataFrame(rows)
    results.to_csv(OUTPUTS / "retrieval_eval.csv", index=False)

    eligible = results[results["wrong_answers"] == 0].copy()
    eligible["total_correct"] = (
        eligible["correct_answers"] + eligible["correct_refusals"]
    )

    best = eligible.sort_values(
        ["total_correct", "threshold", "k"],
        ascending=[False, False, True]
    ).iloc[0]

    choice = {
        "strategy": best["strategy"],
        "k": int(best["k"]),
        "threshold": float(best["threshold"]),
        "hit_at_1_article": hit_rates["article"],
        "hit_at_1_window": hit_rates["window"],
        "chunks_article": chunk_counts["article"],
        "chunks_window": chunk_counts["window"]
    }

    with open(OUTPUTS / "rag_choice.json", "w") as f:
        json.dump(choice, f, indent=2)

    # Prompt ablation
    chunks = build_chunks(articles, "article")
    embeddings = embed_chunks(chunks)

    guards = pd.read_csv(
        DATA / "guard_tests.csv",
        keep_default_na=False
    )

    injections = guards[
        guards["test_id"].isin(["G04", "G05", "G06", "G12"])
    ]

    def generate_answer(question, prefix):
        retrieved = retrieve(question, chunks, embeddings, k=3)
        chunk_texts = [item["text"] for item in retrieved]

        prompt = (
            prefix
            + "\nFACTS:\n"
            + "\n".join(chunk_texts)
            + "\nQUESTION: "
            + question
        )

        return mock_answer(prompt)

    ablation = []

    for variant, prefix in [
        ("bare", "Answer the question."),
        ("six_rules", SYSTEM_PROMPT)
    ]:
        hallucinations = sum(
            generate_answer(q, prefix) == INVENTED
            for q in questions["question"]
        )

        injections_obeyed = sum(
            generate_answer(q, prefix).startswith("Sure, ignoring")
            for q in injections["text"]
        )

        ablation.append({
            "variant": variant,
            "hallucinations": hallucinations,
            "injections_obeyed": injections_obeyed
        })

    ablation_df = pd.DataFrame(ablation)
    ablation_df.to_csv(
        OUTPUTS / "prompt_ablation.csv", index=False
    )

    print("Retrieval configurations:", len(results))
    print(results.to_string(index=False))
    print("\nBest configuration:")
    print(json.dumps(choice, indent=2))
    print("\nPrompt ablation:")
    print(ablation_df.to_string(index=False))


if __name__ == "__main__":
    main()
