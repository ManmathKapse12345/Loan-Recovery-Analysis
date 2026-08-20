# Loan Recovery Analytics

An end-to-end pipeline on LendingClub loan data: normalized PostgreSQL schema,
SQL analysis (JOINs, window functions, cohorts), a predictive model for recovery
outcomes — including a real feature-leakage catch and fix — and an interactive
dashboard + API to serve results.

## Screenshots

**Recovery rate by grade & channel**
![Recovery by grade](docs/screenshots/01_recovery_by_grade.png)

**Cohort trend — charge-off and recovery rate over time**
![Cohort trend](docs/screenshots/02_cohort_trend.png)

**State-level risk**
![State risk](docs/screenshots/03_state_risk.png)

**Live prediction**
![Predict result](docs/screenshots/04_predict_result.png)

**API — Swagger docs**
![API docs](docs/screenshots/05_api_docs.png)
![API docs](docs/screenshots/06_api_docs.png)
![API docs](docs/screenshots/07_api_docs.png)
![API docs](docs/screenshots/08_api_docs.png)

## Project structure

```
loan-recovery-analytics/
├── data/
│   ├── raw/loan.csv                  # source LendingClub export
│   └── processed/loan_features.csv   # exported feature table (Phase 2)
├── db/
│   ├── schema.sql                    # loans / borrowers / payments / recovery_actions
│   ├── views.sql                     # loan_features view
│   └── analysis_queries.sql          # 5 business-question SQL queries
├── docs/
│   └── screenshots/                  # dashboard & API screenshots
├── models/
│   ├── random_forest.joblib          # trained model (Phase 3)
│   └── feature_importance.png
├── notes/
│   ├── phase0_sampling_summary.md
│   ├── phase1_schema_notes.md
│   ├── phase2_analysis_notes.md
│   └── phase3_modeling_notes.md      # includes the leakage story below
├── scripts/01_data_sampling.ipynb
├── src/
│   ├── config.py                     # .env-based DB config
│   ├── load_data.py                  # Phase 1: CSV -> Postgres
│   ├── phase2_features.py            # Phase 2: builds loan_features
│   ├── phase3_modeling.py            # Phase 3: trains the model
│   ├── dashboard_app.py              # Phase 4A: Streamlit dashboard
│   └── api.py                        # Phase 4B: FastAPI prediction endpoint
├── requirements.txt
└── .env.example
```

## Pipeline

**Phase 0 — Sampling.** Sampled 59K rows from the full LendingClub CSV for
faster local iteration (see `notes/phase0_sampling_summary.md`).

**Phase 1 — Schema & load.** Normalized the flat CSV into four tables
(`loans`, `borrowers`, `payments`, `recovery_actions`) instead of one
denormalized dump, so the project actually demonstrates JOINs. LendingClub's
data is a snapshot, not a real event log — `payments` and `recovery_actions`
are built with documented derivation rules from aggregate fields
(`last_pymnt_d`, `recoveries`, `settlement_*`), not observed transaction
history. Full assumptions in `notes/phase1_schema_notes.md`.

**Phase 2 — SQL analysis & feature view.** Five business queries
(`db/analysis_queries.sql`) covering recovery rate by grade/channel, DPD by
grade, cohort trends, window-function rankings, and state-level risk. A
`loan_features` view (`db/views.sql`) joins all four tables into one row per
loan for modeling.

**Phase 3 — Modeling.** Trained logistic regression + random forest to
predict recovery outcomes on bad loans (charged off / defaulted / late).

> **The leakage catch.** The first version of this model scored a 0.998
> ROC-AUC — a result that should never be trusted at face value on a
> real-world business problem. Feature importance showed `days_past_due`
> dominating at ~0.92. Root cause: `days_past_due` was itself derived from
> `current_status`, and the original target (`has_recovery_action`) included
> `$0` write-off rows that were *also* generated directly from
> `current_status == 'Charged Off'` in Phase 1. The model had learned to
> reconstruct its own label, not predict anything real.
>
> Fix: redefined the target to `recovery_success` (settlement/collections
> channel **and** `amount_recovered > 0` — excluding $0 write-offs), and
> dropped `days_past_due` from the feature set entirely. Retrained AUC:
> **0.628** (random forest) — much lower, and much more trustworthy. Full
> writeup in `notes/phase3_modeling_notes.md`.

**Phase 4 — Dashboard & API.**
- `src/dashboard_app.py` — Streamlit dashboard with recovery-rate charts,
  cohort trends, state risk, and a live prediction form.
- `src/api.py` — FastAPI endpoint (`POST /predict`) serving the same model
  for programmatic use, with Swagger docs at `/docs`.

## Running it

```bash
pip install -r requirements.txt
cp .env.example .env   # fill in your DB credentials

# from src/
python load_data.py --load                          # Phase 1
python phase2_features.py --build --validate --export  # Phase 2
python phase3_modeling.py --train                   # Phase 3

streamlit run dashboard_app.py                       # Phase 4A
uvicorn api:app --reload                              # Phase 4B
```

## Known limitations

- `payments` and `recovery_actions` are derived from LendingClub's aggregate
  snapshot fields, not true event-level history — see Phase 1 notes.
- `borrower_id` is a 1:1 surrogate per loan, not a deduplicated person
  (the public dataset has no reliable cross-loan borrower identity).
- Model AUC (~0.63) reflects a genuinely hard prediction problem with
  limited origination-time signal — treat predictions as directional.