DROP TABLE IF EXISTS recovery_actions CASCADE;
DROP TABLE IF EXISTS payments CASCADE;
DROP TABLE IF EXISTS loans CASCADE;
DROP TABLE IF EXISTS borrowers CASCADE;

CREATE TABLE borrowers (
    borrower_id       BIGINT PRIMARY KEY,   -- = loan_id from source, see note above
    income            NUMERIC(14,2),        -- source: annual_inc
    employment_length VARCHAR(20),          -- source: emp_length
    state             CHAR(2)               -- source: addr_state
);

CREATE TABLE loans (
    loan_id        BIGINT PRIMARY KEY,      -- source: id
    borrower_id    BIGINT REFERENCES borrowers(borrower_id),
    grade          CHAR(1),
    sub_grade      VARCHAR(3),
    loan_amnt      NUMERIC(12,2),
    int_rate       NUMERIC(6,3),
    issue_date     DATE,                    -- source: issue_d
    term           VARCHAR(20),             -- e.g. '36 months'
    current_status VARCHAR(100)              -- source: loan_status, kept for DPD derivation
);

CREATE INDEX idx_loans_grade ON loans(grade);
CREATE INDEX idx_loans_status ON loans(current_status);

CREATE TABLE payments (
    payment_id     SERIAL PRIMARY KEY,
    loan_id        BIGINT REFERENCES loans(loan_id) ON DELETE CASCADE,
    payment_date   DATE,
    amount_paid    NUMERIC(12,2),
    days_past_due  SMALLINT
);
 
CREATE INDEX idx_payments_loan_id ON payments(loan_id);

CREATE TABLE recovery_actions (
    action_id         SERIAL PRIMARY KEY,
    loan_id           BIGINT REFERENCES loans(loan_id) ON DELETE CASCADE,
    channel           VARCHAR(20),
    action_date       DATE,
    amount_recovered  NUMERIC(12,2)
);

CREATE INDEX idx_recovery_actions_loan_id
    ON recovery_actions(loan_id);