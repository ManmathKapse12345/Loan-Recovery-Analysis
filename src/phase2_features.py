"""
Phase 2: builds and validates the loan_features view.

Usage (from src/):
    python phase2_features.py --build      # applies db/views.sql
    python phase2_features.py --validate   # sanity checks on loan_features
    python phase2_features.py --export     # dumps loan_features to data/processed/loan_features.csv
"""
import argparse
import psycopg2
import pandas as pd

from config import DB_CONFIG

VIEWS_SQL_PATH = "../db/views.sql"
EXPORT_PATH = "../data/processed/loan_features.csv"


def build(conn):
    print("Applying db/views.sql...")
    with conn.cursor() as cur, open(VIEWS_SQL_PATH) as f:
        cur.execute(f.read())
    conn.commit()
    print("  loan_features view created/updated.")


def validate(conn):
    print("Validating loan_features...")
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM loan_features")
        total = cur.fetchone()[0]
        print(f"  total rows: {total}")

        # nulls in columns that should always be populated
        for col in ("grade", "loan_amnt", "issue_date"):
            cur.execute(f"SELECT COUNT(*) FROM loan_features WHERE {col} IS NULL")
            n = cur.fetchone()[0]
            print(f"  nulls in {col}: {n}")

        # recovery_rate should be within a sane range (0 to slightly over 1
        # is possible if recovered > original loan_amnt due to fees, but
        # large outliers are worth a second look)
        cur.execute("""
            SELECT MIN(recovery_rate), MAX(recovery_rate), AVG(recovery_rate)
            FROM loan_features WHERE recovery_rate IS NOT NULL
        """)
        lo, hi, avg = cur.fetchone()
        print(f"  recovery_rate range: min={lo}, max={hi}, avg={round(float(avg), 4) if avg else None}")
        if hi and hi > 1.5:
            print(f"  [warn] recovery_rate max of {hi} is unusually high — worth spot-checking those loans")

        # has_recovery_action should roughly match recovery_actions row count
        cur.execute("SELECT COUNT(*) FROM loan_features WHERE has_recovery_action")
        n_with_action = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM recovery_actions")
        n_actions = cur.fetchone()[0]
        print(f"  loans with a recovery action: {n_with_action} (recovery_actions table: {n_actions} rows)")
        if n_with_action != n_actions:
            print("  [warn] mismatch — check for loans with more than one recovery_actions row")


def export(conn):
    print(f"Exporting loan_features to {EXPORT_PATH}...")
    df = pd.read_sql("SELECT * FROM loan_features", conn)
    df.to_csv(EXPORT_PATH, index=False)
    print(f"  wrote {len(df)} rows.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--build", action="store_true")
    p.add_argument("--validate", action="store_true")
    p.add_argument("--export", action="store_true")
    args = p.parse_args()

    if not any([args.build, args.validate, args.export]):
        print("Use --build, --validate, and/or --export (any combination).")
        raise SystemExit(1)

    conn = psycopg2.connect(**DB_CONFIG)
    if args.build:
        build(conn)
    if args.validate:
        validate(conn)
    if args.export:
        export(conn)
    conn.close()