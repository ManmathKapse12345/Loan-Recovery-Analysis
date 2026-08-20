"""
Phase 3: predicts whether a bad loan gets any recovery action
(has_recovery_action), using only features known at/before the
loan going bad.

Usage (from src/):
    python phase3_modeling.py --train

This pulls from loan_features (Phase 2 view), filters to the
"bad loan" population, splits, trains a logistic regression
baseline + a random forest, evaluates both, saves the better
model + a feature importance plot.

LEAKAGE NOTE: amount_recovered, recovery_channel, and recovery_rate
are excluded from features on purpose — they are downstream of (or
literally define) the recovery outcome. days_past_due is included
but flagged in the writeup, since it was derived in Phase 1 from
current_status via a bucket-midpoint rule, not observed independently.
"""
import argparse
import os

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import psycopg2
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (classification_report, confusion_matrix,
                              roc_auc_score)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from config import DB_CONFIG

MODELS_DIR = "../models"
NOTES_PATH = "../notes/phase3_modeling_notes.md"
IMPORTANCE_PLOT_PATH = "../models/feature_importance.png"

# Loans that were ever in a "bad" state — the only population where
# a recovery action is even possible/meaningful.
BAD_STATUSES = (
    "Charged Off", "Default", "Late (31-120 days)",
    "Late (16-30 days)", "In Grace Period",
)

# days_past_due excluded: it's derived from current_status (Phase 1
# bucket-midpoint rule), which is also what drives the old target's
# write-off branch — including it caused near-perfect, meaningless
# 0.998 AUC by leaking the label's own construction back in as a feature.
NUMERIC_FEATURES = ["loan_amnt", "int_rate", "income"]
CATEGORICAL_FEATURES = ["grade", "sub_grade", "term", "employment_length", "state"]

# Redefined target: a write-off with $0 recovered is NOT a successful
# recovery outcome. Only settlement/collections rows with real money
# recovered count as a positive. This is computed in the SQL query below
# rather than reusing loan_features.has_recovery_action.
TARGET = "recovery_success"


def load_data():
    print("Pulling bad-loan population from loan_features...")
    conn = psycopg2.connect(**DB_CONFIG)
    placeholders = ",".join(["%s"] * len(BAD_STATUSES))
    query = f"""
        SELECT loan_amnt, int_rate, income,
               grade, sub_grade, term, employment_length, state,
               (recovery_channel IN ('settlement', 'collections')
                AND amount_recovered > 0)   AS recovery_success
        FROM loan_features
        WHERE current_status IN ({placeholders})
    """
    df = pd.read_sql(query, conn, params=BAD_STATUSES)
    conn.close()
    print(f"  {len(df)} bad loans loaded")
    print(f"  positive rate (has_recovery_action): {df[TARGET].mean():.3f}")
    return df


def build_pipeline(model):
    preprocessor = ColumnTransformer([
        ("num", StandardScaler(), NUMERIC_FEATURES),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
    ])
    return Pipeline([("prep", preprocessor), ("model", model)])


def evaluate(name, pipe, X_test, y_test):
    proba = pipe.predict_proba(X_test)[:, 1]
    preds = pipe.predict(X_test)
    auc = roc_auc_score(y_test, proba)
    print(f"\n=== {name} ===")
    print(f"ROC-AUC: {auc:.4f}")
    print(classification_report(y_test, preds, digits=3))
    print("Confusion matrix:")
    print(confusion_matrix(y_test, preds))
    return auc


def feature_importance_plot(pipe, out_path):
    prep = pipe.named_steps["prep"]
    cat_names = prep.named_transformers_["cat"].get_feature_names_out(CATEGORICAL_FEATURES)
    feature_names = list(NUMERIC_FEATURES) + list(cat_names)
    importances = pipe.named_steps["model"].feature_importances_

    top = sorted(zip(feature_names, importances), key=lambda x: -x[1])[:20]
    names, vals = zip(*top)

    plt.figure(figsize=(8, 8))
    plt.barh(range(len(names)), vals)
    plt.yticks(range(len(names)), names)
    plt.gca().invert_yaxis()
    plt.xlabel("Feature importance")
    plt.title("Random Forest — top 20 feature importances")
    plt.tight_layout()
    plt.savefig(out_path)
    print(f"\nSaved feature importance plot to {out_path}")

    return top


def train():
    os.makedirs(MODELS_DIR, exist_ok=True)
    df = load_data()

    X = df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y = df[TARGET].astype(int)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # --- Baseline: logistic regression ---
    lr_pipe = build_pipeline(LogisticRegression(max_iter=1000, class_weight="balanced"))
    lr_pipe.fit(X_train, y_train)
    lr_auc = evaluate("Logistic Regression (baseline)", lr_pipe, X_test, y_test)

    # --- Random forest ---
    rf_pipe = build_pipeline(
        RandomForestClassifier(n_estimators=300, max_depth=12, class_weight="balanced",
                                random_state=42, n_jobs=-1)
    )
    rf_pipe.fit(X_train, y_train)
    rf_auc = evaluate("Random Forest", rf_pipe, X_test, y_test)

    top_features = feature_importance_plot(rf_pipe, IMPORTANCE_PLOT_PATH)

    best_name, best_pipe, best_auc = (
        ("random_forest", rf_pipe, rf_auc) if rf_auc >= lr_auc
        else ("logistic_regression", lr_pipe, lr_auc)
    )
    model_path = os.path.join(MODELS_DIR, f"{best_name}.joblib")
    joblib.dump(best_pipe, model_path)
    print(f"\nSaved best model ({best_name}, AUC={best_auc:.4f}) to {model_path}")

    write_notes(df, lr_auc, rf_auc, best_name, top_features)


def write_notes(df, lr_auc, rf_auc, best_name, top_features):
    os.makedirs(os.path.dirname(NOTES_PATH), exist_ok=True)
    lines = [
        "# Phase 3 — Modeling Notes\n",
        f"- Population: bad loans only ({len(df)} rows), statuses: {', '.join(BAD_STATUSES)}",
        f"- Target: `has_recovery_action` (positive rate: {df[TARGET].mean():.3f})",
        f"- Logistic Regression ROC-AUC: {lr_auc:.4f}",
        f"- Random Forest ROC-AUC: {rf_auc:.4f}",
        f"- Best model saved: `{best_name}`\n",
        "## Features excluded (leakage)",
        "`amount_recovered`, `recovery_channel`, `recovery_rate` — these are the outcome "
        "itself or directly downstream of it, not predictors known beforehand.\n",
        "`days_past_due` — excluded after an earlier run showed it dominating feature "
        "importance (~0.92) with a suspicious 0.998 ROC-AUC. Root cause: this column is "
        "derived from `current_status`, and the original target definition (any "
        "`recovery_actions` row, including $0 write-offs) was ALSO effectively derived from "
        "`current_status == 'Charged Off'`. The model was learning the label's own "
        "construction, not real signal.\n",
        "## Target redefinition",
        "Changed from `has_recovery_action` (any row in recovery_actions, including $0 "
        "write-offs) to `recovery_success` (settlement or collections channel AND "
        "amount_recovered > 0). This is a real business outcome — money actually recovered "
        "— rather than an artifact of how write-off rows were synthesized in Phase 1.\n",
        "## Top features (Random Forest)",
    ]
    for name, val in top_features:
        lines.append(f"- {name}: {val:.4f}")
    lines.append(
        "\n## What I'd do differently with more time\n"
        "- Real payment-history data instead of a single last-known-payment snapshot\n"
        "- A real per-action recovery log instead of one synthesized row per loan\n"
        "- Try the regression target (`recovery_rate`) for loans that did get a recovery action\n"
    )
    with open(NOTES_PATH, "w") as f:
        f.write("\n".join(lines))
    print(f"\nWrote modeling notes to {NOTES_PATH}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--train", action="store_true")
    args = p.parse_args()
    if args.train:
        train()
    else:
        print("Use --train")