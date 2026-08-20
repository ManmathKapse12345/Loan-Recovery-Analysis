# Phase 3 — Modeling Notes

- Population: bad loans only (302851 rows), statuses: Charged Off, Default, Late (31-120 days), Late (16-30 days), In Grace Period
- Target: `has_recovery_action` (positive rate: 0.626)
- Logistic Regression ROC-AUC: 0.6041
- Random Forest ROC-AUC: 0.6280
- Best model saved: `random_forest`

## Features excluded (leakage)
`amount_recovered`, `recovery_channel`, `recovery_rate` — these are the outcome itself or directly downstream of it, not predictors known beforehand.

`days_past_due` — excluded after an earlier run showed it dominating feature importance (~0.92) with a suspicious 0.998 ROC-AUC. Root cause: this column is derived from `current_status`, and the original target definition (any `recovery_actions` row, including $0 write-offs) was ALSO effectively derived from `current_status == 'Charged Off'`. The model was learning the label's own construction, not real signal.

## Target redefinition
Changed from `has_recovery_action` (any row in recovery_actions, including $0 write-offs) to `recovery_success` (settlement or collections channel AND amount_recovered > 0). This is a real business outcome — money actually recovered — rather than an artifact of how write-off rows were synthesized in Phase 1.

## Top features (Random Forest)
- int_rate: 0.2977
- loan_amnt: 0.1325
- income: 0.0795
- employment_length_NaN: 0.0696
- state_NY: 0.0270
- grade_A: 0.0251
- term_ 36 months: 0.0231
- state_WV: 0.0210
- term_ 60 months: 0.0206
- grade_F: 0.0177
- state_CT: 0.0152
- state_IL: 0.0149
- grade_E: 0.0135
- state_GA: 0.0127
- sub_grade_B2: 0.0126
- state_TX: 0.0084
- grade_B: 0.0074
- sub_grade_B3: 0.0070
- state_OR: 0.0068
- sub_grade_A1: 0.0060

## What I'd do differently with more time
- Real payment-history data instead of a single last-known-payment snapshot
- A real per-action recovery log instead of one synthesized row per loan
- Try the regression target (`recovery_rate`) for loans that did get a recovery action
