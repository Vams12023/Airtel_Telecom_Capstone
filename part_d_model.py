# Part D - Churn Model, Leakage Check and Outreach Threshold

# ============================================================
# PART D - CHURN MODEL, LEAKAGE CHECK AND OUTREACH THRESHOLD
# ============================================================

import os
import json
import time
import warnings
import random

import numpy as np
import pandas as pd

# Reproducibility
SEED = 42
random.seed(SEED)
np.random.seed(SEED)

warnings.filterwarnings("ignore")

# Project paths
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(PROJECT_DIR, "outputs")

INPUT_FILE = os.path.join(
    OUTPUT_DIR,
    "subscriber_features.csv"
)

# Load dataset
df = pd.read_csv(INPUT_FILE)

print("Part D dataset loaded successfully")
print("Dataset shape:", df.shape)
print("Total churners:", int(df["churned"].sum()))


# ============================================================
# STEP 9 - DEFINE FEATURES AND TARGET
# ============================================================

numeric_features = [
    "tenure_months",
    "monthly_charges_inr",
    "support_calls_30d",
    "autopay",
    "tickets_90d",
    "avg_resolution_hours",
    "high_priority_tickets",
    "usage_change_pct",
    "usage_3m_avg_gb"
]

categorical_features = [
    "line",
    "contract"
]

target = "churned"

print("Numeric features:", len(numeric_features))
print("Categorical features:", len(categorical_features))
print("Target:", target)

print("\nNumeric feature names:")
print(numeric_features)

print("\nCategorical feature names:")
print(categorical_features)


# ============================================================
# STEP 10 - MISSING COUNT HANDLING AND FEATURE ENCODING
# ============================================================

# Fill missing ticket counts with zero
df["tickets_90d"] = df["tickets_90d"].fillna(0)
df["high_priority_tickets"] = df["high_priority_tickets"].fillna(0)

# Create feature matrix
candidate_features = numeric_features + categorical_features

X = pd.get_dummies(
    df[candidate_features],
    columns=["line", "contract"],
    drop_first=True
).astype(float)

# Create target variable
y = df[target].astype(int)

print("Feature matrix shape:", X.shape)
print("Target shape:", y.shape)

print("\nEncoded feature names:")
print(X.columns.tolist())

print("\nMissing values in feature matrix:", int(X.isna().sum().sum()))
print("Missing values in target:", int(y.isna().sum()))


# ============================================================
# STEP 11 - TRAIN TEST SPLIT
# ============================================================

from sklearn.model_selection import train_test_split

X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.2,
    random_state=42,
    stratify=y
)

print("Training rows:", len(X_train))
print("Testing rows:", len(X_test))

print("Training churners:", int(y_train.sum()))
print("Testing churners:", int(y_test.sum()))

print("\nTraining churn rate:", round(y_train.mean() * 100, 2), "%")
print("Testing churn rate:", round(y_test.mean() * 100, 2), "%")


# ============================================================
# STEP 12 - LAZY BASELINE
# ============================================================

from sklearn.metrics import accuracy_score, recall_score

# Lazy model predicts no churn for everyone
lazy_predictions = np.zeros(len(y_test), dtype=int)

lazy_accuracy = accuracy_score(y_test, lazy_predictions)
lazy_recall = recall_score(y_test, lazy_predictions, zero_division=0)

baseline_results = {
    "train_rows": int(len(X_train)),
    "test_rows": int(len(X_test)),
    "train_churners": int(y_train.sum()),
    "test_churners": int(y_test.sum()),
    "lazy_accuracy": round(float(lazy_accuracy), 4),
    "lazy_recall": round(float(lazy_recall), 4)
}

# Save baseline results
baseline_path = os.path.join(
    OUTPUT_DIR,
    "split_and_baseline.json"
)

with open(baseline_path, "w", encoding="utf-8") as file:
    json.dump(baseline_results, file, indent=4)

print("Lazy baseline results:")
print(json.dumps(baseline_results, indent=4))
print("\nSaved:", baseline_path)


# ============================================================
# STEP 12 - LAZY BASELINE
# ============================================================

from sklearn.metrics import accuracy_score, recall_score

# Lazy model predicts no churn for everyone
lazy_predictions = np.zeros(len(y_test), dtype=int)

lazy_accuracy = accuracy_score(y_test, lazy_predictions)
lazy_recall = recall_score(y_test, lazy_predictions, zero_division=0)

baseline_results = {
    "train_rows": int(len(X_train)),
    "test_rows": int(len(X_test)),
    "train_churners": int(y_train.sum()),
    "test_churners": int(y_test.sum()),
    "lazy_accuracy": round(float(lazy_accuracy), 4),
    "lazy_recall": round(float(lazy_recall), 4)
}

# Save baseline results
baseline_path = os.path.join(
    OUTPUT_DIR,
    "split_and_baseline.json"
)

with open(baseline_path, "w", encoding="utf-8") as file:
    json.dump(baseline_results, file, indent=4)

print("Lazy baseline results:")
print(json.dumps(baseline_results, indent=4))
print("\nSaved:", baseline_path)


# ============================================================
# STEP 14 - SINGLE FEATURE LEAKAGE SCAN
# ============================================================

from sklearn.impute import SimpleImputer
from sklearn.metrics import roc_auc_score

leakage_features = numeric_features + [
    "retention_offer_declined",
    "cancellation_reason"
]

leakage_results = []

for feature in leakage_features:

    # Cancellation reason becomes a non-empty indicator
    if feature == "cancellation_reason":
        values = df[feature].notna().astype(float).values

    else:
        values = pd.to_numeric(
            df[feature],
            errors="coerce"
        ).to_numpy(dtype=float)

        # Median imputation for this diagnostic only
        if np.isnan(values).any():
            values = SimpleImputer(
                strategy="median"
            ).fit_transform(values.reshape(-1, 1)).ravel()

    # Direction-free AUC
    raw_auc = roc_auc_score(y, values)
    auc = max(raw_auc, 1 - raw_auc)

    leakage_results.append({
        "feature": feature,
        "single_feature_auc": round(float(auc), 4),
        "flagged": bool(auc >= 0.90)
    })

leakage_df = pd.DataFrame(leakage_results)

leakage_path = os.path.join(
    OUTPUT_DIR,
    "leakage_scan.csv"
)

leakage_df.to_csv(leakage_path, index=False)

print(leakage_df.to_string(index=False))
print("\nSaved:", leakage_path)


# ============================================================
# STEP 15 - LOGISTIC REGRESSION PIPELINE
# ============================================================

from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression

# Clean logistic regression pipeline
clean_lr_pipeline = make_pipeline(
    SimpleImputer(strategy="median"),
    StandardScaler(),
    LogisticRegression(
        max_iter=1000,
        random_state=42
    )
)

print("Clean logistic regression pipeline created.")
print("Features used:", X.shape[1])
print("Training rows:", X_train.shape[0])


# ============================================================
# STEP 16 - CLEAN VS LEAKY MODEL COMPARISON
# ============================================================

from sklearn.metrics import roc_auc_score

# Create a copy of clean features
X_leaky = X.copy()

# Add the two suspicious features
X_leaky["retention_offer_declined"] = (
    df["retention_offer_declined"].astype(float)
)

X_leaky["cancellation_reason_present"] = (
    df["cancellation_reason"].notna().astype(float)
)

# Preserve the original train-test split
X_leaky_train = X_leaky.loc[X_train.index]
X_leaky_test = X_leaky.loc[X_test.index]

# Fit clean model
clean_lr_pipeline.fit(X_train, y_train)

clean_probabilities = clean_lr_pipeline.predict_proba(
    X_test
)[:, 1]

clean_auc = roc_auc_score(
    y_test,
    clean_probabilities
)

clean_coefficients = (
    clean_lr_pipeline.named_steps["logisticregression"].coef_[0]
)

# Fit leaky model
leaky_lr_pipeline = make_pipeline(
    SimpleImputer(strategy="median"),
    StandardScaler(),
    LogisticRegression(max_iter=1000, random_state=42)
)

leaky_lr_pipeline.fit(X_leaky_train, y_train)

leaky_probabilities = leaky_lr_pipeline.predict_proba(
    X_leaky_test
)[:, 1]

leaky_auc = roc_auc_score(
    y_test,
    leaky_probabilities
)

leaky_coefficients = (
    leaky_lr_pipeline.named_steps["logisticregression"].coef_[0]
)

# Calculate coefficient summaries
def coefficient_summary(coefficients):
    absolute_values = np.abs(coefficients)
    largest = float(np.max(absolute_values))
    remaining = absolute_values[absolute_values != largest]

    return {
        "largest_abs_coefficient": largest,
        "median_abs_other_coefficients": float(np.median(remaining))
    }

clean_summary = coefficient_summary(clean_coefficients)
leaky_summary = coefficient_summary(leaky_coefficients)

# Save comparison
comparison = pd.DataFrame([
    {
        "variant": "clean",
        "test_auc": clean_auc,
        **clean_summary
    },
    {
        "variant": "with_leaks",
        "test_auc": leaky_auc,
        **leaky_summary
    }
])

comparison_path = os.path.join(
    OUTPUT_DIR,
    "leakage_model_comparison.csv"
)

comparison.to_csv(comparison_path, index=False)

print("\nLeakage model comparison:")
print(comparison.round(4).to_string(index=False))
print("\nSaved:", comparison_path)


# ============================================================
# STEP 17 - MODEL COMPARISON IMPORTS
# ============================================================

from sklearn.model_selection import StratifiedKFold, cross_validate, cross_val_predict

from sklearn.neighbors import KNeighborsClassifier
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import (
    RandomForestClassifier,
    GradientBoostingClassifier
)

# Five-fold stratified cross-validation
cv = StratifiedKFold(
    n_splits=5,
    shuffle=True,
    random_state=42
)

print("Cross-validation strategy:", cv)
print("Number of folds:", cv.get_n_splits())
print("Training rows available:", len(X_train))


# ============================================================
# STEP 18 - DEFINE 16 CANDIDATE MODELS
# ============================================================

models = {
    "lr": LogisticRegression(
        max_iter=1000,
        random_state=42
    ),

    "knn_k3": KNeighborsClassifier(n_neighbors=3),
    "knn_k5": KNeighborsClassifier(n_neighbors=5),
    "knn_k7": KNeighborsClassifier(n_neighbors=7),
    "knn_k9": KNeighborsClassifier(n_neighbors=9),
    "knn_k11": KNeighborsClassifier(n_neighbors=11),

    "knn_k7_manhattan": KNeighborsClassifier(
        n_neighbors=7,
        p=1
    ),

    "dt_entropy": DecisionTreeClassifier(
        criterion="entropy",
        random_state=42
    ),

    "dt_gini": DecisionTreeClassifier(
        criterion="gini",
        random_state=42
    ),

    "dt_entropy_d4": DecisionTreeClassifier(
        criterion="entropy",
        max_depth=4,
        random_state=42
    ),

    "rf_10": RandomForestClassifier(
        n_estimators=10,
        random_state=42
    ),

    "rf_20": RandomForestClassifier(
        n_estimators=20,
        random_state=42
    ),

    "rf_50": RandomForestClassifier(
        n_estimators=50,
        random_state=42
    ),

    "rf_100": RandomForestClassifier(
        n_estimators=100,
        random_state=42
    ),

    "gb_lr0.1": GradientBoostingClassifier(
        learning_rate=0.1,
        max_depth=3,
        n_estimators=100,
        random_state=42
    ),

    "gb_lr0.5": GradientBoostingClassifier(
        learning_rate=0.5,
        max_depth=3,
        n_estimators=100,
        random_state=42
    )
}

print("Total models defined:", len(models))
print("\nModel names:")
for model_name in models:
    print(model_name)


# ============================================================
# STEP 19 - CROSS-VALIDATION MODEL COMPARISON
# ============================================================

scoring = {
    "f1": "f1",
    "auc": "roc_auc",
    "accuracy": "accuracy"
}

model_results = []

for model_name, model in models.items():

    print("Evaluating:", model_name)

    # Preprocessing is fitted independently inside each fold
    pipeline = make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        model
    )

    start_time = time.perf_counter()

    scores = cross_validate(
        pipeline,
        X_train,
        y_train,
        cv=cv,
        scoring=scoring,
        return_train_score=True,
        n_jobs=-1
    )

    elapsed = time.perf_counter() - start_time

    auc_mean = np.mean(scores["test_auc"])
    auc_std = np.std(scores["test_auc"], ddof=1)

    model_results.append({
        "model": model_name,
        "cv_f1_mean": np.mean(scores["test_f1"]),
        "cv_f1_std": np.std(scores["test_f1"], ddof=1),
        "cv_auc_mean": auc_mean,
        "cv_auc_std": auc_std,
        "cv_auc_low": auc_mean - 2 * auc_std,
        "cv_auc_high": auc_mean + 2 * auc_std,
        "cv_accuracy_mean": np.mean(scores["test_accuracy"]),
        "train_accuracy_mean": np.mean(scores["train_accuracy"]),
        "fit_seconds_mean": np.mean(scores["fit_time"])
    })

model_comparison = pd.DataFrame(model_results)

comparison_path = os.path.join(
    OUTPUT_DIR,
    "model_comparison.csv"
)

model_comparison.to_csv(
    comparison_path,
    index=False
)

print("\nMODEL COMPARISON RESULTS")
print(
    model_comparison.round(4).to_string(index=False)
)

print("\nTotal models evaluated:", len(model_comparison))
print("Saved:", comparison_path)


# ============================================================
# STEP 20 - CLASS IMBALANCE COMPARISON
# ============================================================

from imblearn.over_sampling import SMOTE
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score
)

imbalance_results = []

# ------------------------------------------------------------
# Strategy 1: No imbalance correction
# ------------------------------------------------------------

lr_none = make_pipeline(
    SimpleImputer(strategy="median"),
    StandardScaler(),
    LogisticRegression(max_iter=1000, random_state=42)
)

lr_none.fit(X_train, y_train)

pred_none = lr_none.predict(X_test)
prob_none = lr_none.predict_proba(X_test)[:, 1]

imbalance_results.append({
    "strategy": "none",
    "accuracy": accuracy_score(y_test, pred_none),
    "precision": precision_score(y_test, pred_none, zero_division=0),
    "recall": recall_score(y_test, pred_none, zero_division=0),
    "f1": f1_score(y_test, pred_none, zero_division=0),
    "roc_auc": roc_auc_score(y_test, prob_none)
})


# ------------------------------------------------------------
# Strategy 2: Class-weighted Logistic Regression
# ------------------------------------------------------------

lr_balanced = make_pipeline(
    SimpleImputer(strategy="median"),
    StandardScaler(),
    LogisticRegression(
        max_iter=1000,
        random_state=42,
        class_weight="balanced"
    )
)

lr_balanced.fit(X_train, y_train)

pred_balanced = lr_balanced.predict(X_test)
prob_balanced = lr_balanced.predict_proba(X_test)[:, 1]

imbalance_results.append({
    "strategy": "class_weight_balanced",
    "accuracy": accuracy_score(y_test, pred_balanced),
    "precision": precision_score(y_test, pred_balanced, zero_division=0),
    "recall": recall_score(y_test, pred_balanced, zero_division=0),
    "f1": f1_score(y_test, pred_balanced, zero_division=0),
    "roc_auc": roc_auc_score(y_test, prob_balanced)
})


# ------------------------------------------------------------
# Strategy 3: SMOTE on training data only
# ------------------------------------------------------------

imputer_smote = SimpleImputer(strategy="median")
scaler_smote = StandardScaler()

X_train_imputed = imputer_smote.fit_transform(X_train)
X_test_imputed = imputer_smote.transform(X_test)

X_train_scaled = scaler_smote.fit_transform(X_train_imputed)
X_test_scaled = scaler_smote.transform(X_test_imputed)

smote = SMOTE(random_state=42)

X_train_smote, y_train_smote = smote.fit_resample(
    X_train_scaled,
    y_train
)

lr_smote = LogisticRegression(
    max_iter=1000,
    random_state=42
)

lr_smote.fit(X_train_smote, y_train_smote)

pred_smote = lr_smote.predict(X_test_scaled)
prob_smote = lr_smote.predict_proba(X_test_scaled)[:, 1]

imbalance_results.append({
    "strategy": "smote",
    "accuracy": accuracy_score(y_test, pred_smote),
    "precision": precision_score(y_test, pred_smote, zero_division=0),
    "recall": recall_score(y_test, pred_smote, zero_division=0),
    "f1": f1_score(y_test, pred_smote, zero_division=0),
    "roc_auc": roc_auc_score(y_test, prob_smote)
})


# ------------------------------------------------------------
# Save SMOTE training counts in split JSON
# ------------------------------------------------------------

split_json_path = os.path.join(
    OUTPUT_DIR,
    "split_and_baseline.json"
)

with open(split_json_path, "r", encoding="utf-8") as file:
    split_data = json.load(file)

split_data["smote_train_rows"] = int(len(y_train_smote))
split_data["smote_train_churners"] = int(
    np.sum(y_train_smote)
)

with open(split_json_path, "w", encoding="utf-8") as file:
    json.dump(split_data, file, indent=4)


# ------------------------------------------------------------
# Save comparison results
# ------------------------------------------------------------

imbalance_comparison = pd.DataFrame(imbalance_results)

imbalance_path = os.path.join(
    OUTPUT_DIR,
    "imbalance_comparison.csv"
)

imbalance_comparison.to_csv(
    imbalance_path,
    index=False
)

print("\nIMBALANCE COMPARISON")
print(imbalance_comparison.round(4).to_string(index=False))

print("\nSMOTE training rows:", len(y_train_smote))
print("SMOTE training churners:", int(np.sum(y_train_smote)))

print("\nUpdated split JSON:")
print(json.dumps(split_data, indent=4))

print("\nSaved:", imbalance_path)


# ============================================================
# STEP 21 - OUTREACH THRESHOLD AND BUSINESS ECONOMICS
# ============================================================

# Fit plain logistic regression using training data only
threshold_pipeline = make_pipeline(
    SimpleImputer(strategy="median"),
    StandardScaler(),
    LogisticRegression(max_iter=1000, random_state=42)
)

threshold_pipeline.fit(X_train, y_train)

# Predict churn probabilities on untouched test data
test_probabilities = threshold_pipeline.predict_proba(X_test)[:, 1]

threshold_results = []

for threshold in np.round(np.arange(0.10, 0.701, 0.05), 2):

    predictions = (test_probabilities >= threshold).astype(int)

    tn, fp, fn, tp = confusion_matrix(
        y_test,
        predictions,
        labels=[0, 1]
    ).ravel()

    precision_value = precision_score(
        y_test, predictions, zero_division=0
    )

    recall_value = recall_score(
        y_test, predictions, zero_division=0
    )

    f1_value = f1_score(
        y_test, predictions, zero_division=0
    )

    net_value = (
        tp * 0.35 * 4800
        - (tp + fp) * 500
    )

    threshold_results.append({
        "threshold": threshold,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision_value,
        "recall": recall_value,
        "f1": f1_value,
        "net_value_inr": net_value
    })

threshold_table = pd.DataFrame(threshold_results)

threshold_path = os.path.join(
    OUTPUT_DIR,
    "threshold_table.csv"
)

threshold_table.to_csv(threshold_path, index=False)

# Select threshold with maximum net value.
# idxmax returns the first maximum, so ties choose lower threshold.
best_net_row = threshold_table.loc[
    threshold_table["net_value_inr"].idxmax()
]

# Select threshold with maximum F1.
best_f1_row = threshold_table.loc[
    threshold_table["f1"].idxmax()
]

chosen_threshold = {
    "threshold": float(best_net_row["threshold"]),
    "net_value_inr": float(best_net_row["net_value_inr"]),
    "f1_optimal_threshold": float(best_f1_row["threshold"]),
    "net_value_at_f1_optimal_inr": float(
        best_f1_row["net_value_inr"]
    )
}

chosen_path = os.path.join(
    OUTPUT_DIR,
    "chosen_threshold.json"
)

with open(chosen_path, "w", encoding="utf-8") as file:
    json.dump(chosen_threshold, file, indent=4)

print("\nTHRESHOLD TABLE")
print(threshold_table.round(4).to_string(index=False))

print("\nCHOSEN THRESHOLD")
print(json.dumps(chosen_threshold, indent=4))

# Check what happens when contact cost doubles
double_cost_values = (
    threshold_table["tp"] * 0.35 * 4800
    - (threshold_table["tp"] + threshold_table["fp"]) * 1000
)

double_cost_best_index = double_cost_values.idxmax()

print("\nDOUBLED CONTACT COST: INR 1000")
print(
    "Best tested threshold:",
    threshold_table.loc[double_cost_best_index, "threshold"]
)
print(
    "Maximum net value:",
    round(double_cost_values.loc[double_cost_best_index], 2)
)

print("\nSaved:", threshold_path)
print("Saved:", chosen_path)


# Additional import required for threshold calculations
from sklearn.metrics import confusion_matrix, precision_score, recall_score, f1_score



# ============================================================
# STEP 22 - LOGISTIC REGRESSION COEFFICIENTS
# ============================================================

coefficient_pipeline = make_pipeline(
    SimpleImputer(strategy="median"),
    StandardScaler(),
    LogisticRegression(max_iter=1000, random_state=42)
)

coefficient_pipeline.fit(X_train, y_train)

# Extract the fitted logistic regression model
fitted_lr = coefficient_pipeline.named_steps["logisticregression"]

coefficient_table = pd.DataFrame({
    "feature": X.columns,
    "coefficient": fitted_lr.coef_[0]
})

coefficient_table = coefficient_table.sort_values(
    "coefficient",
    ascending=False
).reset_index(drop=True)

coefficient_path = os.path.join(
    OUTPUT_DIR,
    "lr_coefficients.csv"
)

coefficient_table.to_csv(
    coefficient_path,
    index=False
)

print("\nLOGISTIC REGRESSION COEFFICIENTS")
print(coefficient_table.round(4).to_string(index=False))

print("\nTotal coefficients:", len(coefficient_table))
print("Saved:", coefficient_path)


# ============================================================
# STEP 23 - OUT-OF-FOLD CHURN SCORES AND RISK BANDS
# ============================================================

# Create a fresh logistic regression pipeline
oof_pipeline = make_pipeline(
    SimpleImputer(strategy="median"),
    StandardScaler(),
    LogisticRegression(max_iter=1000, random_state=42)
)

# Generate out-of-fold probabilities for all subscribers
oof_probabilities = cross_val_predict(
    oof_pipeline,
    X,
    y,
    cv=cv,
    method="predict_proba",
    n_jobs=-1
)[:, 1]

# Load the selected business threshold
with open(chosen_path, "r", encoding="utf-8") as file:
    chosen_threshold_data = json.load(file)

risk_threshold = chosen_threshold_data["threshold"]

# Create risk bands
risk_bands = np.where(
    oof_probabilities >= risk_threshold,
    "High",
    np.where(
        oof_probabilities >= risk_threshold / 2,
        "Medium",
        "Low"
    )
)

# Create subscriber-level score table
churn_scores = pd.DataFrame({
    "subscriber_id": df["subscriber_id"].values,
    "churned": y.values,
    "churn_probability": np.round(oof_probabilities, 4),
    "risk_band": risk_bands
})

scores_path = os.path.join(
    OUTPUT_DIR,
    "churn_scores.csv"
)

churn_scores.to_csv(scores_path, index=False)

# Calculate OOF ROC-AUC
oof_auc = roc_auc_score(y, oof_probabilities)

# Calculate rows and actual churn rate for each risk band
band_summary = churn_scores.groupby("risk_band").agg(
    rows=("subscriber_id", "count"),
    churn_rate=("churned", "mean")
).reindex(["High", "Medium", "Low"])

summary = {
    "oof_roc_auc": float(oof_auc),
    "threshold": float(risk_threshold),
    "rows_per_band": {
        band: int(band_summary.loc[band, "rows"])
        for band in ["High", "Medium", "Low"]
    },
    "churn_rate_per_band": {
        band: float(band_summary.loc[band, "churn_rate"])
        for band in ["High", "Medium", "Low"]
    }
}

summary_path = os.path.join(
    OUTPUT_DIR,
    "churn_scores_summary.json"
)

with open(summary_path, "w", encoding="utf-8") as file:
    json.dump(summary, file, indent=4)

print("\nOUT-OF-FOLD ROC-AUC:", round(oof_auc, 4))
print("Chosen risk threshold:", risk_threshold)

print("\nRISK BAND SUMMARY")
print(band_summary.round(4))

print("\nCHURN SCORE PREVIEW")
print(churn_scores.head(10).to_string(index=False))

print("\nTOTAL SCORED SUBSCRIBERS:", len(churn_scores))
print("\nSAVED FILES:")
print(scores_path)
print(summary_path)

print("\nSUMMARY JSON")
print(json.dumps(summary, indent=4))
