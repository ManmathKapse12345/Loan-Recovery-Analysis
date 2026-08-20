"""
Phase 1 loader: loan.csv -> loans / borrowers / payments / recovery_actions

Usage (from project root):
    python src/load_data.py --inspect     # preview columns/dtypes, no DB writes
    python src/load_data.py --load        # apply schema, load, validate

IMPORTANT — read this before trusting the output:
LendingClub's public CSV gives snapshot fields, not real event history.
Two of the four tables here are DERIVED/APPROXIMATED, not raw facts:

  payments:
    Source only has last_pymnt_d / last_pymnt_amnt (one known payment
    per loan) plus aggregate totals — no installment-by-installment
    history. We load ONE row per loan from the last known payment,
    with days_past_due estimated from current_status via a bucket
    midpoint (see DPD_BUCKET_MIDPOINT below). This is a snapshot,
    not a ledger.

  recovery_actions:
    Source has no per-action channel log. We synthesize rows using
    this rule, in order, per loan:
      - settlement_amount > 0            -> channel = 'settlement'
      - recoveries > 0 (no settlement)   -> channel = 'collections'
      - charged off, recoveries == 0     -> channel = 'write-off'
    'calls' and 'legal' are not derivable from this dataset at all —
    included in the schema CHECK constraint for future/manual use,
    but this loader will never populate them. Document this in
    notes/phase1_schema_notes.md.
"""
import argparse
import sys
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

from config import DB_CONFIG

CSV_PATH = "../data/raw/loan.csv"       # adjust if running from a different cwd
SCHEMA_SQL_PATH = "../db/schema.sql"

# current_status -> assumed midpoint days past due (documented assumption)
DPD_BUCKET_MIDPOINT = {
    "Current": 0,
    "Fully Paid": 0,
    "In Grace Period": 10,
    "Late (16-30 days)": 23,
    "Late (31-120 days)": 75,
    "Default": 120,
    "Charged Off": 150,
}

LOANS_SRC = ["id", "grade", "sub_grade", "loan_amnt", "int_rate", "issue_d", "term", "loan_status"]
BORROWERS_SRC = ["id", "annual_inc", "emp_length", "addr_state"]
PAYMENTS_SRC = ["id", "last_pymnt_d", "last_pymnt_amnt", "loan_status"]
RECOVERY_SRC = ["id", "recoveries", "collection_recovery_fee", "debt_settlement_flag",
                "settlement_date", "settlement_amount", "loan_status"]

DATE_COLS = {"issue_d", "last_pymnt_d", "settlement_date"}


def inspect(csv_path):
    df = pd.read_csv(csv_path, nrows=5000, low_memory=False)
    needed = set(LOANS_SRC + BORROWERS_SRC + PAYMENTS_SRC + RECOVERY_SRC)
    present = set(df.columns)
    missing = needed - present
    print(f"Sample: {len(df)} rows, {len(df.columns)} total columns\n")
    print("Missing columns this loader needs:", sorted(missing) or "None")
    print("\nDtypes for needed columns present:")
    for c in sorted(needed & present):
        print(f"  {c:25s} {df[c].dtype}")


def build_borrowers(df):
    out = df[BORROWERS_SRC].rename(columns={
        "id": "borrower_id", "annual_inc": "income",
        "emp_length": "employment_length", "addr_state": "state",
    })
    return out


def build_loans(df):
    out = df[LOANS_SRC].rename(columns={
        "id": "loan_id", "issue_d": "issue_date", "loan_status": "current_status",
    })
    out["borrower_id"] = df["id"]  # 1:1 surrogate, see module docstring
    return out


def build_payments(df):
    out = df[PAYMENTS_SRC].rename(columns={
        "id": "loan_id", "last_pymnt_d": "payment_date", "last_pymnt_amnt": "amount_paid",
    })
    out["days_past_due"] = out["loan_status"].map(DPD_BUCKET_MIDPOINT).fillna(0).astype(int)
    out = out.drop(columns=["loan_status"])
    out = out[out["amount_paid"].notna() & (out["amount_paid"] > 0)]  # skip loans with no known payment
    return out


def build_recovery_actions(df):
    rows = []
    for _, r in df[RECOVERY_SRC].iterrows():
        loan_id = r["id"]
        if pd.notna(r["settlement_amount"]) and r["settlement_amount"] > 0:
            rows.append((loan_id, "settlement", r["settlement_date"], r["settlement_amount"]))
        elif pd.notna(r["recoveries"]) and r["recoveries"] > 0:
            rows.append((loan_id, "collections", None, r["recoveries"]))
        elif r["loan_status"] == "Charged Off":
            rows.append((loan_id, "write-off", None, 0))
    out = pd.DataFrame(rows, columns=["loan_id", "channel", "action_date", "amount_recovered"])
    return out


def parse_dates(df):
    for col in DATE_COLS & set(df.columns):
        df[col] = pd.to_datetime(df[col], errors="coerce").dt.date
    return df


def bulk_insert(conn, table, df):
    if df.empty:
        print(f"  [skip] {table}: no rows")
        return
    df = df.where(pd.notnull(df), None)
    cols = list(df.columns)
    rows = [tuple(x) for x in df.itertuples(index=False, name=None)]
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES %s ON CONFLICT DO NOTHING"
    with conn.cursor() as cur:
        execute_values(cur, sql, rows, page_size=5000)
    conn.commit()
    print(f"  [ok] {table}: {len(rows)} rows")


def load(csv_path, schema_path):
    print("Reading CSV...")
    df = pd.read_csv(csv_path, low_memory=False)

    # LendingClub's raw export sometimes appends junk footer rows
    # (e.g. "Total amount funded in policy code 1: ...") instead of
    # real loan records. Drop any row where 'id' isn't a valid integer.
    before = len(df)
    df["id"] = pd.to_numeric(df["id"], errors="coerce")
    df = df[df["id"].notna()].copy()
    df["id"] = df["id"].astype("int64")
    dropped = before - len(df)
    if dropped:
        print(f"  Dropped {dropped} junk/footer rows with invalid id")

    df = parse_dates(df)
    print(f"  {len(df)} rows\n")

    print("Applying schema...")
    conn = psycopg2.connect(**DB_CONFIG)
    with conn.cursor() as cur, open(schema_path) as f:
        cur.execute(f.read())
    conn.commit()

    print("Loading tables (order matters: borrowers -> loans -> payments/recovery_actions)...")
    bulk_insert(conn, "borrowers", build_borrowers(df))
    bulk_insert(conn, "loans", build_loans(df))
    bulk_insert(conn, "payments", parse_dates(build_payments(df)))
    bulk_insert(conn, "recovery_actions", parse_dates(build_recovery_actions(df)))

    validate(conn, len(df))
    conn.close()


def validate(conn, source_rows):
    print("\nValidating...")
    with conn.cursor() as cur:
        for t in ("borrowers", "loans", "payments", "recovery_actions"):
            cur.execute(f"SELECT COUNT(*) FROM {t}")
            print(f"  {t:20s} {cur.fetchone()[0]} rows")
        print(f"  (source csv rows: {source_rows} — borrowers/loans should match this)")

        cur.execute("""
            SELECT l.loan_id, l.grade, l.current_status, p.days_past_due, ra.channel, ra.amount_recovered
            FROM loans l
            LEFT JOIN payments p ON p.loan_id = l.loan_id
            LEFT JOIN recovery_actions ra ON ra.loan_id = l.loan_id
            WHERE ra.channel IS NOT NULL
            LIMIT 1
        """)
        print("  spot check (loan with a recovery action):", cur.fetchone())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--inspect", action="store_true")
    p.add_argument("--load", action="store_true")
    p.add_argument("--csv", default=CSV_PATH)
    args = p.parse_args()

    if args.inspect:
        inspect(args.csv)
    elif args.load:
        load(args.csv, SCHEMA_SQL_PATH)
    else:
        print("Use --inspect or --load")
        sys.exit(1)