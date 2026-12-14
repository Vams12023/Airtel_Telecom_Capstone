
import os
import json
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Project directory
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(PROJECT_DIR)

# Load datasets
tickets = pd.read_csv("data/clean/tickets.csv")
agents = pd.read_csv("data/agents.csv")
features = pd.read_csv("outputs/subscriber_features.csv")

# Select closed tickets
closed = tickets[
    tickets["resolution_hours"].notna()
].copy()

# Resolution time values
values = closed["resolution_hours"].astype(float)

# Create outputs folder if needed
os.makedirs("outputs", exist_ok=True)

# --------------------------------
# C1: DESCRIPTIVE STATISTICS
# --------------------------------

descriptives = pd.DataFrame([
    ["n", len(values)],
    ["mean", values.mean()],
    ["median", values.median()],
    ["std_sample", values.std(ddof=1)],
    ["std_population", values.std(ddof=0)],
    ["skew", values.skew()],
    ["q1", values.quantile(0.25)],
    ["q3", values.quantile(0.75)]
], columns=["metric", "value"])

descriptives.to_csv(
    "outputs/descriptives.csv",
    index=False
)

# --------------------------------
# C1: OUTLIER DETECTION
# --------------------------------

q1 = values.quantile(0.25)
q3 = values.quantile(0.75)
iqr = q3 - q1

outlier_results = []

# IQR upper-fence methods
for multiplier in [1.0, 1.5, 3.0]:
    upper_fence = q3 + multiplier * iqr
    count = (values > upper_fence).sum()

    outlier_results.append([
        f"IQR_{multiplier}",
        multiplier,
        int(count)
    ])

# Z-score method using population standard deviation
z_scores = (
    values - values.mean()
) / values.std(ddof=0)

z_count = (z_scores.abs() > 3).sum()

outlier_results.append([
    "z_score",
    3,
    int(z_count)
])

outliers = pd.DataFrame(
    outlier_results,
    columns=["method", "parameter", "count"]
)

outliers.to_csv(
    "outputs/outliers.csv",
    index=False
)

print("DESCRIPTIVE STATISTICS")
print(descriptives.to_string(index=False))

print("\nOUTLIER RESULTS")
print(outliers.to_string(index=False))

print("\nFILES CREATED:")
print("outputs/descriptives.csv")
print("outputs/outliers.csv")

# --------------------------------
# C2: SAMPLING METHODS
# --------------------------------

population_mean = values.mean()
population_city_share = closed["city"].value_counts(normalize=True)

# 1. Simple Random Sampling
srs_sample = closed.sample(n=400, random_state=7)

# 2. Stratified Sampling
stratified_sample = (
    closed.groupby("city", group_keys=False)
    .sample(frac=400 / len(closed), random_state=7)
)

# 3. Convenience Sampling
convenience_sample = (
    closed.sort_values(["city", "ticket_id"]).head(400)
)

def calculate_sample_metrics(sample):
    mean_error = abs(
        sample["resolution_hours"].mean() - population_mean
    )

    sample_city_share = sample["city"].value_counts(
        normalize=True
    ).reindex(population_city_share.index, fill_value=0)

    city_tvd = 0.5 * (
        sample_city_share - population_city_share
    ).abs().sum()

    return mean_error, city_tvd

sampling_results = []

for method, sample in [
    ("SRS", srs_sample),
    ("stratified", stratified_sample),
    ("convenience", convenience_sample)
]:
    mean_error, city_tvd = calculate_sample_metrics(sample)

    sampling_results.append([
        method, len(sample), mean_error, city_tvd
    ])

sampling = pd.DataFrame(
    sampling_results,
    columns=["method", "n", "mean_error", "city_tvd"]
)

sampling.to_csv("outputs/sampling.csv", index=False)

print("\nSAMPLING RESULTS")
print(sampling.to_string(index=False))


# --------------------------------
# C2: CENTRAL LIMIT THEOREM
# --------------------------------

rng = np.random.default_rng(42)
population_values = values.to_numpy()

sample_means = []

for _ in range(500):
    sample = rng.choice(
        population_values,
        size=50,
        replace=True
    )
    sample_means.append(sample.mean())

empirical_sd = np.std(sample_means, ddof=1)
theoretical_se = values.std(ddof=0) / np.sqrt(50)

clt_results = {
    "empirical_sd_of_means": float(empirical_sd),
    "theoretical_se": float(theoretical_se),
    "ratio": float(empirical_sd / theoretical_se),
    "skew_of_means": float(pd.Series(sample_means).skew()),
    "skew_of_population": float(values.skew())
}

with open("outputs/clt.json", "w") as file:
    json.dump(clt_results, file, indent=4)

print("\nCENTRAL LIMIT THEOREM RESULTS")
print(json.dumps(clt_results, indent=4))

# --------------------------------
# C3: HYPOTHESIS TESTS T1 AND T2
# --------------------------------

alpha = 0.05
hypothesis_results = []

# T1: One-sample t-test
# H0: Mean resolution time = 24 hours

n = len(values)
sample_mean = values.mean()
sample_sd = values.std(ddof=1)

t1_stat = (
    sample_mean - 24
) / (sample_sd / np.sqrt(n))

t1_df = n - 1

t1_p = 2 * stats.t.sf(
    abs(t1_stat),
    df=t1_df
)

t1_decision = (
    "reject_H0" if t1_p < alpha
    else "fail_to_reject_H0"
)

hypothesis_results.append([
    "T1",
    "One-sample test: mean resolution time differs from 24 hours",
    t1_stat,
    t1_df,
    t1_p,
    t1_decision
])


# T2: Independent two-sample t-test
# H0: Weekday mean = Weekend mean

closed["created_at"] = pd.to_datetime(
    closed["created_at"]
)

weekday_mask = closed["created_at"].dt.dayofweek < 5

weekday = closed.loc[
    weekday_mask, "resolution_hours"
].astype(float)

weekend = closed.loc[
    ~weekday_mask, "resolution_hours"
].astype(float)

n1 = len(weekday)
n2 = len(weekend)

mean1 = weekday.mean()
mean2 = weekend.mean()

sd1 = weekday.std(ddof=1)
sd2 = weekend.std(ddof=1)

t2_stat = (
    mean1 - mean2
) / np.sqrt(
    (sd1 ** 2 / n1) + (sd2 ** 2 / n2)
)

# Assignment specifies this simplified df formula
t2_df = n1 + n2 - 2

t2_p = 2 * stats.t.sf(
    abs(t2_stat),
    df=t2_df
)

t2_decision = (
    "reject_H0" if t2_p < alpha
    else "fail_to_reject_H0"
)

hypothesis_results.append([
    "T2",
    "Independent test: weekday and weekend mean resolution times differ",
    t2_stat,
    t2_df,
    t2_p,
    t2_decision
])


# Save T1 and T2 results
hypothesis_tests = pd.DataFrame(
    hypothesis_results,
    columns=[
        "test_id",
        "description",
        "statistic",
        "df",
        "p_value",
        "decision"
    ]
)

hypothesis_tests.to_csv(
    "outputs/hypothesis_tests.csv",
    index=False
)

print("\nHYPOTHESIS TEST RESULTS — T1 AND T2")
print(hypothesis_tests.to_string(index=False))

print("\nWEEKDAY TICKETS:", n1)
print("WEEKEND TICKETS:", n2)

# --------------------------------
# C3: T3 — PAIRED T-TEST
# --------------------------------

# Calculate the improvement for each agent
differences = (
    agents["hours_before"] - agents["hours_after"]
)

n_agents = len(differences)

mean_difference = differences.mean()
sd_difference = differences.std(ddof=1)

# Paired t-statistic
t3_stat = (
    mean_difference /
    (sd_difference / np.sqrt(n_agents))
)

t3_df = n_agents - 1

t3_p = 2 * stats.t.sf(
    abs(t3_stat),
    df=t3_df
)

t3_decision = (
    "reject_H0" if t3_p < alpha
    else "fail_to_reject_H0"
)

hypothesis_results.append([
    "T3",
    "Paired test: mean agent resolution time improvement differs from zero",
    t3_stat,
    t3_df,
    t3_p,
    t3_decision
])

# Save updated hypothesis test results
hypothesis_tests = pd.DataFrame(
    hypothesis_results,
    columns=[
        "test_id",
        "description",
        "statistic",
        "df",
        "p_value",
        "decision"
    ]
)

hypothesis_tests.to_csv(
    "outputs/hypothesis_tests.csv",
    index=False
)

print("\nT3 — PAIRED T-TEST")
print("Number of agents:", n_agents)
print("Average improvement:", round(mean_difference, 4), "hours")
print("t-statistic:", round(t3_stat, 4))
print("Degrees of freedom:", t3_df)
print("p-value:", t3_p)
print("Decision:", t3_decision)

# --------------------------------
# C3: T4 — ONE-WAY ANOVA
# --------------------------------

metro_cities = [
    "Bengaluru",
    "Delhi",
    "Hyderabad",
    "Mumbai"
]

city_groups = [
    closed.loc[
        closed["city"] == city,
        "resolution_hours"
    ].astype(float).to_numpy()
    for city in metro_cities
]

f_stat, t4_p = stats.f_oneway(*city_groups)

t4_df = len(metro_cities) - 1

t4_decision = (
    "reject_H0" if t4_p < alpha
    else "fail_to_reject_H0"
)

hypothesis_results.append([
    "T4",
    "One-way ANOVA: mean resolution times differ across four metro cities",
    f_stat,
    t4_df,
    t4_p,
    t4_decision
])

# Save updated results
hypothesis_tests = pd.DataFrame(
    hypothesis_results,
    columns=[
        "test_id",
        "description",
        "statistic",
        "df",
        "p_value",
        "decision"
    ]
)

hypothesis_tests.to_csv(
    "outputs/hypothesis_tests.csv",
    index=False
)

print("\nT4 — ONE-WAY ANOVA")
print("Cities:", metro_cities)
print("F-statistic:", round(f_stat, 4))
print("Degrees of freedom:", t4_df)
print("p-value:", t4_p)
print("Decision:", t4_decision)

# --------------------------------
# C3: T5 — CHI-SQUARE INDEPENDENCE
# --------------------------------

metro_tickets = closed[
    closed["city"].isin(metro_cities)
].copy()

# Create city versus channel contingency table
contingency_table = pd.crosstab(
    metro_tickets["city"],
    metro_tickets["channel"]
)

chi2_stat, t5_p, t5_df, expected = stats.chi2_contingency(
    contingency_table
)

t5_decision = (
    "reject_H0" if t5_p < alpha
    else "fail_to_reject_H0"
)

hypothesis_results.append([
    "T5",
    "Chi-square test: ticket channel and city are associated",
    chi2_stat,
    t5_df,
    t5_p,
    t5_decision
])

# Save updated hypothesis results
hypothesis_tests = pd.DataFrame(
    hypothesis_results,
    columns=[
        "test_id",
        "description",
        "statistic",
        "df",
        "p_value",
        "decision"
    ]
)

hypothesis_tests.to_csv(
    "outputs/hypothesis_tests.csv",
    index=False
)

print("\nT5 — CHI-SQUARE TEST")
print("\nCONTINGENCY TABLE:")
print(contingency_table)

print("\nChi-square statistic:", round(chi2_stat, 4))
print("Degrees of freedom:", t5_df)
print("p-value:", t5_p)
print("Decision:", t5_decision)

# --------------------------------
# C4: CONFIDENCE INTERVALS
# --------------------------------

confidence_results = []

for city in metro_cities:

    city_values = closed.loc[
        closed["city"] == city,
        "resolution_hours"
    ].astype(float)

    n = len(city_values)
    mean = city_values.mean()
    sample_sd = city_values.std(ddof=1)

    # 95% t critical value
    t_critical = stats.t.ppf(0.975, df=n - 1)

    # Margin of error
    margin_error = t_critical * sample_sd / np.sqrt(n)

    ci_low = mean - margin_error
    ci_high = mean + margin_error

    confidence_results.append([
        city,
        n,
        mean,
        ci_low,
        ci_high
    ])

confidence_intervals = pd.DataFrame(
    confidence_results,
    columns=["city", "n", "mean", "ci_low", "ci_high"]
)

confidence_intervals.to_csv(
    "outputs/confidence_intervals.csv",
    index=False
)

print("\n95% CONFIDENCE INTERVALS")
print(confidence_intervals.to_string(index=False))
print("\nCreated: outputs/confidence_intervals.csv")

# --------------------------------
# C5: TYPE I ERROR AND POWER
# --------------------------------

error_rate_results = []

scenarios = [
    (24, 40),
    (28, 40),
    (24, 160),
    (28, 160)
]

for true_mean, sample_size in scenarios:

    # Shift population to the required true mean
    shifted_values = (
        values.to_numpy()
        - values.mean()
        + true_mean
    )

    # Fresh random generator for each scenario
    rng = np.random.default_rng(11)

    rejection_count = 0
    studies = 2000

    for _ in range(studies):

        sample = rng.choice(
            shifted_values,
            size=sample_size,
            replace=True
        )

        sample_mean = sample.mean()
        sample_sd = sample.std(ddof=1)

        standard_error = sample_sd / np.sqrt(sample_size)

        t_stat = (sample_mean - 24) / standard_error

        critical_value = stats.t.ppf(
            0.975,
            df=sample_size - 1
        )

        if abs(t_stat) > critical_value:
            rejection_count += 1

    rejection_rate = rejection_count / studies

    error_rate_results.append([
        true_mean,
        sample_size,
        rejection_rate
    ])

error_rates = pd.DataFrame(
    error_rate_results,
    columns=["true_mean", "sample_size", "rejection_rate"]
)

error_rates.to_csv(
    "outputs/error_rates.csv",
    index=False
)

print("\nTYPE I ERROR AND POWER RESULTS")
print(error_rates.to_string(index=False))

print("\nCreated: outputs/error_rates.csv")
