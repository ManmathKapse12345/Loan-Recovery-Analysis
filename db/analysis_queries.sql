-- ============================================================
-- Phase 2: Business analysis queries
-- Run individually in psql, or as: psql -d loan_recovery -f analysis_queries.sql
-- ============================================================

-- ------------------------------------------------------------
-- 1. Recovery rate by grade & channel
-- ------------------------------------------------------------
SELECT
    l.grade,
    ra.channel,
    COUNT(*)                                   AS n_actions,
    ROUND(SUM(ra.amount_recovered), 2)         AS total_recovered,
    ROUND(SUM(l.loan_amnt), 2)                 AS total_loan_amnt,
    ROUND(SUM(ra.amount_recovered) / NULLIF(SUM(l.loan_amnt), 0) * 100, 2) AS recovery_rate_pct
FROM loans l
JOIN recovery_actions ra ON ra.loan_id = l.loan_id
GROUP BY l.grade, ra.channel
ORDER BY l.grade, recovery_rate_pct DESC;


-- ------------------------------------------------------------
-- 2. Average days past due by grade / sub_grade
-- ------------------------------------------------------------
SELECT
    l.grade,
    l.sub_grade,
    COUNT(*)                        AS n_loans,
    ROUND(AVG(p.days_past_due), 1)  AS avg_dpd,
    MAX(p.days_past_due)            AS max_dpd
FROM loans l
JOIN payments p ON p.loan_id = l.loan_id
GROUP BY l.grade, l.sub_grade
ORDER BY l.grade, l.sub_grade;


-- ------------------------------------------------------------
-- 3. Cohort view: charge-off & recovery rate by issue month
-- ------------------------------------------------------------
WITH cohort AS (
    SELECT
        DATE_TRUNC('month', l.issue_date)::date AS cohort_month,
        l.loan_id,
        l.loan_amnt,
        l.current_status,
        COALESCE(ra.amount_recovered, 0)        AS amount_recovered
    FROM loans l
    LEFT JOIN recovery_actions ra ON ra.loan_id = l.loan_id
)
SELECT
    cohort_month,
    COUNT(*)                                                   AS n_loans,
    ROUND(100.0 * SUM(CASE WHEN current_status = 'Charged Off' THEN 1 ELSE 0 END)
          / COUNT(*), 2)                                       AS charge_off_rate_pct,
    ROUND(SUM(amount_recovered), 2)                             AS total_recovered,
    ROUND(SUM(amount_recovered) / NULLIF(SUM(loan_amnt), 0) * 100, 2) AS recovery_rate_pct
FROM cohort
WHERE cohort_month IS NOT NULL
GROUP BY cohort_month
ORDER BY cohort_month;


-- ------------------------------------------------------------
-- 4a. Window function: rank loans within each grade by amount recovered
-- ------------------------------------------------------------
SELECT
    l.grade,
    l.loan_id,
    ra.amount_recovered,
    RANK() OVER (PARTITION BY l.grade ORDER BY ra.amount_recovered DESC) AS rank_in_grade
FROM loans l
JOIN recovery_actions ra ON ra.loan_id = l.loan_id
ORDER BY l.grade, rank_in_grade
LIMIT 100;   -- remove LIMIT to see full ranking


-- ------------------------------------------------------------
-- 4b. Window function: running total of recoveries over time
-- ------------------------------------------------------------
SELECT
    action_date,
    amount_recovered,
    SUM(amount_recovered) OVER (ORDER BY action_date) AS running_total_recovered
FROM recovery_actions
WHERE action_date IS NOT NULL
ORDER BY action_date;


-- ------------------------------------------------------------
-- 5. State-level risk: recovery rate & charge-off rate by borrower state
-- ------------------------------------------------------------
SELECT
    b.state,
    COUNT(DISTINCT l.loan_id)                                  AS n_loans,
    ROUND(100.0 * SUM(CASE WHEN l.current_status = 'Charged Off' THEN 1 ELSE 0 END)
          / COUNT(DISTINCT l.loan_id), 2)                      AS charge_off_rate_pct,
    ROUND(COALESCE(SUM(ra.amount_recovered), 0), 2)            AS total_recovered,
    ROUND(COALESCE(SUM(ra.amount_recovered), 0) / NULLIF(SUM(l.loan_amnt), 0) * 100, 2) AS recovery_rate_pct
FROM borrowers b
JOIN loans l ON l.borrower_id = b.borrower_id
LEFT JOIN recovery_actions ra ON ra.loan_id = l.loan_id
GROUP BY b.state
ORDER BY charge_off_rate_pct DESC;

-- ============================================================
-- End of Phase 2 analysis queries
-- ============================================================