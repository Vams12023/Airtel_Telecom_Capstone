# Airtel Care and Retention Desk

## Project Overview

An end-to-end synthetic telecom project covering API ingestion, data cleaning, SQL analytics, statistical evidence, churn modelling, structured extraction, grounded retrieval, guardrails, a Streamlit care console and risk-aware ticket prioritisation. All data and policies are fictional.

## A-1: Data audit findings

The audit identified several data-quality issues that could distort downstream analysis. There were 30 exact duplicate rows and another 20 duplicate subscriber IDs after exact duplicates were removed. There were 90 missing tenure values and 90 billing-total mismatches. The raw contract column also contained 13 distinct values instead of the three expected categories.

## A-2: Imputation experiment

I compared three strategies for imputing missing monthly charges using a sample of 200 subscribers. The global mean produced an MAE of ₹194.38, the global median produced an MAE of ₹187.15, and the plan-specific median produced the lowest MAE of ₹50.25. Therefore, I selected the plan-specific median because subscribers on the same plan tend to have similar monthly charges.

Choosing the global median instead would increase the average absolute error by ₹136.90 per subscriber, while choosing the global mean would increase it by ₹144.13 per subscriber. However, a global strategy could be preferable if a plan has very few valid subscribers and its plan-specific median is unreliable; in that situation, a global median can serve as a fallback.

## B-1: SQL engine trade-offs and set operations

I benchmarked SQLite, Pandas, and DuckDB for Queries 7 and 8 using five runs per query and recorded the average execution time.

| Query | SQLite (seconds) | Pandas (seconds) | DuckDB (seconds) |
|---|---:|---:|---:|
| q07_top_per_city | 0.026211 | 0.026327 | 0.012182 |
| q08_usage_trend | 0.177836 | 1.056424 | 0.016540 |

For a nightly analytical workload involving 100 million rows, I would choose DuckDB as the preferred engine. In the latest recorded benchmark, DuckDB was fastest for both queries: 0.012182 seconds for q07 and 0.016540 seconds for q08. For q08, this compares with 0.177836 seconds in SQLite and 1.056424 seconds in Pandas. These are measured averages from five runs on the project dataset; they are not a prediction of 100-million-row performance.

These measurements were taken on the assignment's relatively small dataset and should not be treated as a prediction of execution time on 100 million rows. A production decision should also consider memory requirements, hardware, data layout, concurrency, and benchmarks using representative large datasets.

For Query 5, UNION ALL returned 1,501 subscriber IDs, while UNION returned 1,261 unique subscriber IDs. The difference of 240 represents subscribers appearing in both the billing and router result sets.

UNION ALL retains duplicates between the two result sets, so it is useful when every occurrence must be preserved. UNION removes duplicate rows, so it is appropriate when the goal is a distinct combined list of subscribers. In this project, UNION is the correct choice when counting unique subscribers who have either billing or router tickets.

## B-2: Database constraint tests

I tested five invalid database inserts to confirm that the schema prevents incorrect records.

1. **fk_unknown_plan:** Attempting to insert a subscriber with plan ID P99 fails because that plan does not exist. The foreign key prevents subscribers from referencing invalid plans, avoiding inconsistent plan information in reports.

2. **pk_duplicate:** Attempting to insert an existing subscriber ID such as S0001 fails because the subscriber ID is a primary key. This prevents duplicate subscriber records and incorrect subscriber counts.

3. **unique_phone:** Attempting to reuse an existing phone number fails because the phone column has a UNIQUE constraint. This prevents multiple subscriber records from sharing the same phone number and reduces the risk of incorrect customer identification.

4. **not_null_name:** Attempting to insert a subscriber with a NULL name fails because the name column is NOT NULL. This prevents incomplete subscriber records from entering the database.

5. **fk_unknown_subscriber:** Attempting to insert a ticket for subscriber S9999 fails because that subscriber does not exist. The foreign key prevents orphan tickets that cannot be connected to a valid subscriber.

All five invalid inserts raised the expected integrity errors. The test inserts were rolled back, so the database row counts remained unchanged.

## How to run

Run from the repository root. Install the pinned dependencies and use the committed synthetic inputs. To regenerate those inputs intentionally, run `python generate_data.py` before Part A.

```bash
python -m pip install -r requirements.txt
python part_a_ingest.py
python part_a_audit.py
python part_a_clean.py
python build_db.py
python run_queries.py
python part_b_reconcile.py
python part_c_stats.py
python part_d_model.py
python part_e_extract.py
python part_e_retrieval.py
python part_e_guardrails.py
python part_e_queue.py
python -m pytest -q tests/test_charts.py
python -m pytest -q tests/test_app.py
streamlit run app.py
```

The database `data/care.db` is generated locally and excluded from version control. The full clean-clone sequence still requires final verification.

## Project structure

- `data/`, `data/clean/`: synthetic inputs and cleaned datasets.
- `outputs/`: generated CSV, JSON and text evidence.
- `generate_data.py`, `mock_api.py`, `mock_llm.py`, `run_queries.py`: supplied utilities.
- `part_a_ingest.py`, `part_a_audit.py`, `schema_check.py`, `part_a_clean.py`: ingestion and cleaning.
- `schema.sql`, `queries.sql`, `build_db.py`, `part_b_reconcile.py`: database and reconciliation.
- `part_c_stats.py`, `charts.py`, `part_d_model.py`: statistics, charts and churn modelling.
- `contract.py`, `part_e_extract.py`, `rag.py`, `part_e_retrieval.py`, `guards.py`, `rate_limiter.py`, `part_e_guardrails.py`, `app.py`, `part_e_queue.py`: care assistant and queue.
- `tests/`, `pytest.ini`, `requirements.txt`, `.gitignore`: tests and configuration.

## Part C — Statistical Evidence

### C-1. Hypothesis Testing

Five statistical tests were conducted using the cleaned telecom ticket and agent data. A significance level of 0.05 was used for all tests.

#### T1 — Average ticket resolution time compared with 24 hours

- **H0:** The population mean ticket resolution time is 24 hours.
- **H1:** The population mean ticket resolution time is different from 24 hours.
- **Test selected:** One-sample t-test. This test compares the mean of one sample with a specified reference value. A one-sample test is appropriate because there is one group of closed tickets and one benchmark.
- **Result:** t = 7.30, p < 0.001. Reject H0.
- **Care manager interpretation:** The average ticket resolution time is statistically different from the 24-hour benchmark. The observed average is approximately 26.07 hours, indicating that tickets are taking longer than the benchmark on average.

#### T2 — Weekday compared with weekend resolution time

- **H0:** The mean resolution time for weekday tickets equals the mean resolution time for weekend tickets.
- **H1:** The two mean resolution times are different.
- **Test selected:** Independent two-sample t-test. Weekday and weekend tickets are separate groups, not matched observations. A paired test would therefore not be appropriate.
- **Result:** t = -1.34, p = 0.180. Fail to reject H0.
- **Care manager interpretation:** The data does not provide sufficient statistical evidence of a difference in average resolution time between weekday and weekend tickets. This does not prove that the two averages are exactly equal.

#### T3 — Agent performance before and after

- **H0:** The mean difference between hours before and hours after is zero.
- **H1:** The mean difference between hours before and hours after is not zero.
- **Test selected:** Paired t-test. The before-and-after measurements belong to the same 30 agents, so the observations are related. A paired test accounts for this matching.
- **Result:** t = 4.82, p < 0.001. Reject H0.
- **Care manager interpretation:** There is a statistically significant change in the before-and-after measurements. The average improvement is approximately 2.47 hours, based on hours before minus hours after.

#### T4 — Average resolution time across four cities

- **H0:** The mean ticket resolution times are equal across Bengaluru, Delhi, Hyderabad, and Mumbai.
- **H1:** At least one city's mean resolution time differs from the others.
- **Test selected:** One-way ANOVA. It compares the means of more than two independent groups in one test. Running multiple two-sample tests would increase the risk of false-positive findings.
- **Result:** F = 12.38, p < 0.001. Reject H0.
- **Care manager interpretation:** Average ticket resolution time is not the same across all four cities. The care team should investigate which city-level processes or conditions may explain the differences.

#### T5 — Relationship between city and support channel

- **H0:** City and support channel are independent; there is no association between them.
- **H1:** City and support channel are associated.
- **Test selected:** Chi-square test of independence. City and support channel are categorical variables, and the analysis compares ticket counts in a contingency table rather than comparing numerical means.
- **Result:** Chi-square = 42.39, df = 6, p < 0.001. Reject H0.
- **Care manager interpretation:** The distribution of support channels differs by city. The care team can examine channel usage in each city when planning staffing and support capacity.



### C-2. Type I Error, Statistical Power, and Review Cost

A simulation of 2,000 studies was conducted for each combination of population mean and sample size, using a significance level of 0.05.

| True population mean (hours) | Sample size | Rejection rate |
|---:|---:|---:|
| 24 | 40 | 6.85% |
| 28 | 40 | 26.00% |
| 24 | 160 | 5.55% |
| 28 | 160 | 89.15% |

**Type I error rate:** When the true population mean is 24 hours, the null hypothesis is correct. The simulation's rejection rates estimate the Type I error rate: 6.85% with 40 tickets and 5.55% with 160 tickets. Both are reasonably close to the intended 5% significance level.

**Statistical power:** When the true population mean is 28 hours, the null hypothesis of a 24-hour mean is false. The rejection rate estimates statistical power. Power increases from 26.00% with 40 tickets to 89.15% with 160 tickets. This means the larger sample is much more likely to detect the four-hour difference.

**Review cost:** Increasing the sample size from 40 to 160 requires reviewing 120 additional tickets per study, or four times the original sample size. This additional review effort provides a substantial improvement in the ability to detect a real increase in resolution time.

**Conclusion:** A larger sample requires more review effort, but it provides much stronger evidence when the actual average resolution time increases from 24 to 28 hours.



### C-3. Chart Interpretation and Business Communication

The intended audience for these visualizations is telecom care managers, regional operations leaders, workforce planners, and data analysts. Each chart communicates a different aspect of customer support performance.

**1. City-wise average resolution time — Bar chart**

- **Audience:** Care managers and regional operations leaders.
- **Key message:** Hyderabad has the highest average resolution time at approximately 30.12 hours, compared with Bengaluru at approximately 23.55 hours.
- **Why this chart:** A bar chart makes it easy to compare average resolution times across four cities and identify locations that may need operational attention.

**2. Ticket resolution-time distribution — Histogram**

- **Audience:** Customer support managers and workforce planners.
- **Key message:** The average resolution time is 26.07 hours, while the median is 21.9 hours. The positive skew of approximately 2.06 indicates that a smaller number of tickets take considerably longer to resolve.
- **Why this chart:** A histogram displays the distribution of resolution times, helping managers understand where most tickets fall and whether unusually long cases form a tail.

**3. Subscriber feature relationships — Correlation heatmap**

- **Audience:** Data analysts and customer retention teams.
- **Key message:** Usage change and churn have a correlation of approximately −0.30; this is an association, not causation.
- **Why this chart:** A heatmap uses visual intensity to make positive and negative correlations across multiple numerical variables easier to compare.



### C-4. Outlier Analysis and Manual Review Recommendation

Outliers were identified using three IQR thresholds and a Z-score rule on closed-ticket resolution times.

| Detection method | Number of tickets identified |
|---|---:|
| IQR with 1.0 multiplier | 254 |
| IQR with 1.5 multiplier | 160 |
| IQR with 3.0 multiplier | 34 |
| Z-score greater than 3 standard deviations | 64 |

**Recommended rule:** Use the 1.5 × IQR rule as the initial trigger for manual review. It identifies 160 unusually slow tickets and provides a practical balance between sensitivity and review workload.

**Trade-offs:**
- The 1.0 × IQR rule is more sensitive and identifies 254 tickets, but it may create a larger review workload and include less unusual cases.
- The 1.5 × IQR rule identifies 160 tickets and provides a balanced starting point for investigation.
- The 3.0 × IQR rule is stricter and identifies only 34 tickets, but it may miss moderately unusual delays.
- The Z-score rule identifies 64 tickets and provides a complementary way to detect observations far from the population mean.

**Business interpretation:** These statistical rules identify unusually long resolution times; they do not automatically prove that a ticket represents a service failure. Care managers should manually examine flagged tickets to identify possible causes such as complex customer issues, escalation delays, or operational bottlenecks.



## Part D — Churn Model, Leakage Check and Outreach Threshold

## D-1. Data Leakage Investigation

The churn dataset contains 2,388 subscribers, including 331 churners (13.9%). Before training the model, a leakage scan was performed on nine numeric candidate features and two suspicious fields: `retention_offer_declined` and `cancellation_reason`.

The leakage scan identified:

- `retention_offer_declined`: single-feature ROC-AUC of 0.9233.
- `cancellation_reason`: single-feature ROC-AUC of 1.0000.

Both features were flagged because they contain information closely connected to an already-made cancellation decision. In particular, cancellation reason is recorded as a result of churn rather than as information reliably available before churn prediction. Using these fields would allow the model to learn from future information and produce misleadingly strong performance.

The clean logistic regression model achieved a test ROC-AUC of 0.8602. When the two leakage fields were added, test ROC-AUC increased to 1.0000. This artificial improvement confirms why these fields must be excluded.

In production, the feature-generation process should only use information available at the prediction date. A data validation check should reject `retention_offer_declined` and `cancellation_reason` from the model input.

## D-2. Model Comparison and Selection

Sixteen models were compared using five-fold stratified cross-validation on the training data. Imputation and scaling were performed inside each pipeline to avoid preprocessing leakage.

Logistic regression was selected as the preferred model because it achieved the highest mean cross-validation ROC-AUC of 0.8783, with a standard deviation of 0.0279. Its mean F1 score was 0.5447 and mean training accuracy was 0.9024.

Its ROC-AUC range using mean ± two standard deviations was approximately 0.8225 to 0.9340. This indicates reasonably consistent validation performance across the five folds.

Two rejected alternatives illustrate the trade-offs:

- The unrestricted entropy decision tree achieved mean CV ROC-AUC of 0.6708 and training accuracy of 1.0000. The perfect training accuracy alongside much weaker validation performance indicates severe overfitting.
- The 100-tree random forest achieved mean CV ROC-AUC of 0.8509 and training accuracy of 0.9999. It performed better than the decision tree but remained below logistic regression in validation ROC-AUC and required more training time.

The train/CV accuracy pairs are 0.9024/0.8984 for logistic regression, 1.0000/0.8419 for the entropy tree and 0.9999/0.8906 for the 100-tree forest. The rejected models’ mean ± 2 SD AUC ranges are 0.6493–0.6923 and 0.7753–0.9266 respectively.

Logistic regression also offers faster training and easier interpretation through its coefficients. Although more complex models can capture nonlinear patterns, the measured results support logistic regression as a strong balance of predictive performance, speed and interpretability.

## D-3. Class Imbalance Strategy

Only 331 of the 2,388 subscribers churned, so the target is imbalanced. The majority-class baseline achieved 86.19% accuracy but zero churn recall, demonstrating why accuracy alone is insufficient.

Three logistic regression strategies were compared on the held-out test set:

| Strategy | Accuracy | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| No correction | 0.8849 | 0.6571 | 0.3485 | 0.4554 |
| Class-weight balanced | 0.7908 | 0.3731 | 0.7576 | 0.5000 |
| SMOTE | 0.7929 | 0.3740 | 0.7424 | 0.4975 |

Class weighting was selected for the retention call-list strategy because it achieved the highest recall (75.76%) and F1 score (0.5000). It identifies more potential churners than the uncorrected model, although it also creates more false positives and reduces accuracy.

SMOTE produced a similar result. It was applied only to the scaled training data, increasing the training set to 3,290 rows with 1,645 churners. The test data was never resampled.

For a retention campaign, the cost of missing a likely churner may justify accepting additional false-positive contacts. The final contact threshold should still be chosen using outreach economics.

## D-4. Outreach Threshold and Business Economics

The plain logistic regression model generated churn probabilities for the held-out test set. Thresholds from 0.10 to 0.70 were evaluated.

The financial assumptions were:

- Contact cost: INR 500 per subscriber.
- Retention success rate: 35% of contacted actual churners.
- Value of each retained subscriber: INR 4,800.

Net value was calculated as:

`TP × 0.35 × 4800 − (TP + FP) × 500`

The maximum net value was achieved at a threshold of 0.30:

- True positives: 37
- False positives: 33
- False negatives: 29
- Precision: 52.86%
- Recall: 56.06%
- Net value: INR 27,160

The F1-optimal threshold was 0.25, with an F1 score of 0.5442 and net value of INR 26,700. The business-value threshold of 0.30 therefore generated INR 460 more net value under the stated assumptions.

When the contact cost doubled to INR 1,000, the best tested threshold moved to 0.70, with net value of INR 8,880. This shows that higher outreach costs require more selective targeting. The best threshold depends on business economics, not simply on a conventional probability cutoff.

## D-5. Coefficient Interpretation and Business Actions

The logistic regression coefficients were calculated using standardised features. Positive coefficients indicate higher predicted churn log-odds, while negative coefficients indicate lower predicted churn log-odds, holding other features constant.

Important positive coefficients included:

- Monthly charges: +0.8951
- Tickets in the previous 90 days: +0.6118
- Support calls in the previous 30 days: +0.3314

Important negative coefficients included:

- Usage change percentage: -0.9399
- Two-year contract: -0.5593
- One-year contract: -0.4344
- Tenure: -0.4282
- Autopay: -0.4106

Two practical business actions follow:

1. Prioritise subscribers with high monthly charges and frequent support interactions for proactive service reviews. Investigate unresolved customer issues and consider appropriate service recovery.
2. Use targeted engagement for newer subscribers and customers without longer-term contracts. Encourage suitable contract options and convenient autopay adoption without assuming these changes will automatically prevent churn.

These coefficients represent associations learned by the model. They do not prove that changing a feature will cause churn to increase or decrease. Business actions should be tested through controlled retention experiments.

### Part D Conclusion

The final clean logistic regression model achieved an out-of-fold ROC-AUC of 0.8727. At the selected business threshold of 0.30, subscribers were classified into:

- High risk: 352 subscribers, with an actual churn rate of 56.25%.
- Medium risk: 260 subscribers, with an actual churn rate of 19.23%.
- Low risk: 1,776 subscribers, with an actual churn rate of 4.67%.

These risk groups provide a practical basis for prioritising retention outreach while keeping leakage, class imbalance and contact economics in consideration.

## Part E — Extraction, RAG, Guardrails and Application

## E-1. Structured Information Extraction

A structured extraction pipeline was developed to convert customer-support messages into records following a predefined JSON contract.

The contract validates the required fields, data types, nullable values, and permitted categories. Prompt cleaning removes unnecessary characters and normalises whitespace before sending text for extraction.

Results:
- Accepted records: 293
- Rejected records: 7
- Issue-type agreement: 100%
- Prompt input size reduced from 30,747 to 28,469 characters.
- Prompt cleaning reduction: 7.41%.

Two attempts recover 63 additional records (230 to 293), increasing mean attempts from 1.0000 to 1.2333. Three attempts increase mean attempts to 1.2567 without recovering another record. I choose two attempts; the seven remaining failures must be rejected or reviewed, not accepted as valid JSON.

The contract validator checks extracted records before they are accepted. Invalid or incomplete records are not treated as valid structured outputs.

## E-2. Retrieval-Augmented Generation (RAG)

Two retrieval approaches were evaluated: article-based chunks and smaller text-window chunks.

| Evaluation measure | Article strategy | Window strategy |
|---|---:|---:|
| Hit@1 | 70.00% | 73.33% |
| Number of chunks | 16 | 44 |

The article-based strategy was selected because it uses fewer chunks while retaining useful retrieval performance.

Selected configuration:
- Strategy: Article-based retrieval
- Top-k: 3
- Similarity threshold: 0.30

The selection rule requires zero wrong answers and maximises correct answers plus correct refusals. Article k=3 at 0.30 gives 19 correct answers, 10 correct refusals and 11 over-refusals. At 0.20 it gives 21 correct answers but 3 wrong answers; at 0.40 it gives only 9 correct answers and 21 over-refusals. Window k=3 at 0.20 gives 9 wrong answers: overlapping fragments can introduce competing lexical matches and distract the answer selector. Hash embeddings match shared words rather than meaning, limiting article Hit@1 to 70% on this dataset.

## E-3. Guardrails and Rate Limiting

Guardrails were implemented to validate inputs and outputs and to control request frequency. The project includes checks intended to prevent invalid requests and protect the extraction and response workflow.

Empty-input checks prevent accidental blank requests but not irrelevant nonempty text. Length checks limit oversized input but not short attacks. Blocked keywords catch explicit injection phrases but not paraphrases. Repeated-character checks catch spam but not varied-character spam. The customer-text-as-data instruction separates data from instructions but cannot guarantee resistance to novel attacks. In the offline ablation, hallucinations fell from 16 to 0 and obeyed injections from 4 to 0.

Rate-limiting and guardrail test results are saved in the `outputs/` directory. These controls provide a basic application-level safety layer; they do not replace production authentication, monitoring, or infrastructure-level protection.

## Care console — Streamlit Application and Testing

A Streamlit application was created to bring the telecom support workflow together. It uses the extraction contract, retrieval configuration, knowledge-base articles, and supporting response logic.

The application tests were executed using Streamlit AppTest:
- Application tests: 5 passed.
- Chart tests: 3 passed.

These tests verify the covered application and chart behaviours. They do not constitute a complete production deployment or security assessment.

## E-4. Priority Queue and Retention Evaluation

A priority-queue workflow was implemented to compare urgency-based ticket selection with a risk-aware approach.

| Measure | Result |
|---|---:|
| Overall base churn rate | 13.86% |
| Urgency-only distinct subscribers | 25 |
| Urgency-only churn rate | 12.00% |
| Risk-aware distinct subscribers | 23 |
| Risk-aware churn rate | 60.87% |
| Risk-aware lift over base churn rate | 4.39× |
| Low-band tickets in urgency-only selection | 17 |

The risk-aware queue identified a smaller group of distinct subscribers with a substantially higher observed churn rate than the overall base rate. This supports prioritising customers using both ticket urgency and churn risk, rather than urgency alone.

The risk-aware queue pushes down low-risk urgent cases (17 Low-band tickets appeared in the urgency-only queue). I would use urgency-only ordering if contractual service deadlines or equal waiting-time treatment take precedence over retention targeting.

These results are based on the project dataset and should be treated as an evaluation of the selection approach, not a guarantee of future retention outcomes.

### Part E Conclusion

Part E combines structured extraction, retrieval-augmented generation, guardrails, a Streamlit interface, and risk-aware queue prioritisation. The completed tests and evaluation outputs provide evidence for the implemented workflow while highlighting that production use would require additional operational, security, and monitoring controls.

### Guardrail and rate-limit validation details

The input guardrail suite contains 14 test cases, and all 14 passed. The reusable rolling-window implementation is in `rate_limiter.py`; `part_e_guardrails.py` runs the guard and rate-limit evaluations and regenerates both CSV outputs. The guard cases cover accepted input and rejection outcomes represented in `outputs/guard_results.csv`, including empty input, blocked-keyword input, over-length input, and repeated-character input.

The rolling-window rate limiter is configured for a maximum of 10 accepted calls in a 60-second window. The 16 recorded timestamp tests produced 13 allowed calls and 3 denied calls. The boundary behavior is consistent with a rolling interval of `(current_time - 60, current_time]`: calls at timestamps 0–9 are allowed; calls at 10, 11 and 59 are denied while the first ten calls remain in the window; calls at 60, 61 and 70 are allowed as older calls leave the window. The recorded test cases are in `outputs/rate_limit_results.csv`.

## Project limitations and risks

1. **Synthetic data:** The subscriber, ticket, plan, usage and support data are synthetic. Statistical relationships, churn rates, model performance and business-value estimates may not generalise to real Airtel customers or production operations.
2. **Stand-in language model:** Extraction and answer generation use the offline mock implementation in `mock_llm.py`, not a deployed or externally hosted language model. The extraction agreement and acceptance results demonstrate the project workflow against the supplied mock, not production LLM quality.
3. **Stand-in embedding model:** Retrieval uses the deterministic hashed bag-of-words embedding in `mock_llm.py`. It captures token overlap rather than semantic meaning, so the measured Hit@1 results should not be interpreted as the expected performance of a production embedding model.

Additional operational limitations include the absence of production authentication, observability, deployment hardening and a real customer-data privacy assessment. The application tests validate the implemented test cases, not a complete production security review.

## Ten-row trade-off ledger

| Answer | Alternatives compared | Measured numbers and file | Choice | Cost |
|---|---|---|---|---|
| A-2 | Mean, median, plan median | MAE ₹194.38, ₹187.15, ₹50.25; `outputs/imputation_experiment.csv` | Plan median | Needs valid plan records |
| B-1 | SQLite, pandas, DuckDB | Q08 0.177836, 1.056424, 0.016540 s; `outputs/engine_comparison.csv` | DuckDB | Small benchmark |
| C-2 | 40 vs 160 | Power 26% vs 89.15%; `outputs/error_rates.csv` | 160 | 120 extra reviews |
| C-4 | IQR 1, 1.5, 3; Z-score | 254, 160, 34, 64; `outputs/outliers.csv` | 1.5 IQR | Manual review |
| D-2 | LR, entropy tree, RF100 | AUC 0.8783, 0.6708, 0.8509; `outputs/model_comparison.csv` | LR | Limited nonlinear effects |
| D-3 | Plain, weighted, SMOTE | Recall 34.85%, 75.76%, 74.24%; `outputs/imbalance_comparison.csv` | Weighted | More false positives |
| D-4 | F1 vs net value | ₹26,700 vs ₹27,160; `outputs/threshold_table.csv` | 0.30 | Cost assumptions |
| E-1 | 1, 2, 3 attempts | Accepted 230, 293, 293; `outputs/extraction_tradeoff.csv` | 2 | Extra prompt processing |
| E-2 | Article vs window; k and threshold grid | 19 correct, 10 correct refusals, 0 wrong at article k=3 T=0.30; `outputs/retrieval_eval.csv` | Article k=3 T=0.30 | 11 over-refusals |
| E-4 | Urgency-only vs risk-aware | 12% vs 60.87% churn, lift 4.39; `outputs/queue_evaluation.json` | Risk-aware | Low-risk cases move down |

## Decision memo

I would present the care team with a risk-aware queue and a grounded care console, supported by logistic regression (CV ROC-AUC 0.8783). Use the plain model’s business threshold of 0.30, yielding estimated net value ₹27,160. The risk-aware queue reaches 60.87% observed churn versus 12% for urgency-only ordering, a 4.39× lift over the base rate.

Set max_attempts to two (293 of 300 accepted), and use article chunks, k=3, threshold 0.30 (19 correct answers, 10 correct refusals, zero wrong answers). The six-rule prompt reduces hallucinations from 16 to zero and obeyed injections from four to zero. Route rejected extractions and uncertain answers to human review.

The three biggest risks are synthetic data that may not generalise, a mock language model that cannot establish real-world extraction or safety performance, and a lexical stand-in embedding that misses semantic matches. Validate with representative data and approved production models before deployment.
