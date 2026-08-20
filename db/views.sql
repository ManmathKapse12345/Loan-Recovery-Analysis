-- ============================================================
-- Phase 2: loan_features view
-- One row per loan, combining loans + borrowers + payments +
-- recovery_actions into a single feature set for analysis or
-- future modeling.
--
-- NOTE: a loan can have more than one recovery_actions row is
-- NOT possible in this schema (loader writes at most one row
-- per loan — see load_data.py), so the LEFT JOIN here is safe
-- as a 1:1 join. If that assumption changes later, this view
-- would need an aggregation step instead of a plain join.
-- ============================================================

CREATE OR REPLACE VIEW loan_features AS
SELECT
    l.loan_id,
    l.grade,
    l.sub_grade,
    l.loan_amnt,
    l.int_rate,
    l.term,
    l.issue_date,
    l.current_status,

    b.income,
    b.employment_length,
    b.state,

    p.days_past_due,
    p.amount_paid,

    (ra.loan_id IS NOT NULL)              AS has_recovery_action,
    ra.channel                            AS recovery_channel,
    COALESCE(ra.amount_recovered, 0)      AS amount_recovered,
    ROUND(
        COALESCE(ra.amount_recovered, 0) / NULLIF(l.loan_amnt, 0),
        4
    )                                      AS recovery_rate

FROM loans l
LEFT JOIN borrowers b        ON b.borrower_id = l.borrower_id
LEFT JOIN payments p         ON p.loan_id = l.loan_id
LEFT JOIN recovery_actions ra ON ra.loan_id = l.loan_id;

-- ============================================================
-- End of views
-- ============================================================