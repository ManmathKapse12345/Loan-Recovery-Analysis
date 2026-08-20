

"""
Phase 4A: Streamlit dashboard.
 
Run (from src/):
    streamlit run dashboard_app.py
 
Reads live from loan_features (Postgres) for the analysis tabs, and
loads the saved Phase 3 model for the prediction tab. Uses SQLAlchemy
for pd.read_sql to avoid the raw-psycopg2 warning seen in earlier phases.
"""
import joblib
import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine
 
from config import DB_CONFIG
 
MODEL_PATH = "../models/random_forest.joblib"  # update if logistic_regression.joblib was saved instead
 
st.set_page_config(page_title="Loan Recovery Analytics", layout="wide")
 
 
@st.cache_resource
def get_engine():
    url = (
        f"postgresql+psycopg2://{DB_CONFIG['user']}:{DB_CONFIG['password']}"
        f"@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['dbname']}"
    )
    return create_engine(url)
 
 
@st.cache_data(ttl=600)
def load_grade_channel():
    q = """
        SELECT l.grade, ra.channel,
               SUM(ra.amount_recovered) AS total_recovered,
               SUM(l.loan_amnt) AS total_loan_amnt,
               ROUND(SUM(ra.amount_recovered)/NULLIF(SUM(l.loan_amnt),0)*100, 2) AS recovery_rate_pct
        FROM loans l
        JOIN recovery_actions ra ON ra.loan_id = l.loan_id
        GROUP BY l.grade, ra.channel
        ORDER BY l.grade
    """
    return pd.read_sql(q, get_engine())
 
 
@st.cache_data(ttl=600)
def load_cohort():
    q = """
        WITH cohort AS (
            SELECT DATE_TRUNC('month', l.issue_date)::date AS cohort_month,
                   l.loan_id, l.loan_amnt, l.current_status,
                   COALESCE(ra.amount_recovered, 0) AS amount_recovered
            FROM loans l
            LEFT JOIN recovery_actions ra ON ra.loan_id = l.loan_id
        )
        SELECT cohort_month, COUNT(*) AS n_loans,
               ROUND(100.0*SUM(CASE WHEN current_status='Charged Off' THEN 1 ELSE 0 END)/COUNT(*),2) AS charge_off_rate_pct,
               ROUND(SUM(amount_recovered)/NULLIF(SUM(loan_amnt),0)*100,2) AS recovery_rate_pct
        FROM cohort
        WHERE cohort_month IS NOT NULL
        GROUP BY cohort_month ORDER BY cohort_month
    """
    return pd.read_sql(q, get_engine())
 
 
@st.cache_data(ttl=600)
def load_state_risk():
    q = """
        SELECT b.state, COUNT(DISTINCT l.loan_id) AS n_loans,
               ROUND(100.0*SUM(CASE WHEN l.current_status='Charged Off' THEN 1 ELSE 0 END)/COUNT(DISTINCT l.loan_id),2) AS charge_off_rate_pct,
               ROUND(COALESCE(SUM(ra.amount_recovered),0)/NULLIF(SUM(l.loan_amnt),0)*100,2) AS recovery_rate_pct
        FROM borrowers b
        JOIN loans l ON l.borrower_id = b.borrower_id
        LEFT JOIN recovery_actions ra ON ra.loan_id = l.loan_id
        GROUP BY b.state
        ORDER BY charge_off_rate_pct DESC
    """
    return pd.read_sql(q, get_engine())
 
 
@st.cache_resource
def load_model():
    return joblib.load(MODEL_PATH)
 
 
st.title("Loan Recovery Analytics")
st.caption(
    "Note: days_past_due and recovery channel are derived from LendingClub's "
    "snapshot fields, not observed event-level data — see project README for details."
)
 
tab1, tab2, tab3, tab4 = st.tabs(["Recovery by Grade", "Cohort Trend", "State Risk", "Predict"])
 
with tab1:
    df = load_grade_channel()
    fig = px.bar(df, x="grade", y="recovery_rate_pct", color="channel", barmode="group",
                 title="Recovery rate (%) by grade and channel")
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(df)
 
with tab2:
    df = load_cohort()
    fig = px.line(df, x="cohort_month", y=["charge_off_rate_pct", "recovery_rate_pct"],
                   title="Charge-off and recovery rate by issue-month cohort")
    st.plotly_chart(fig, use_container_width=True)
 
with tab3:
    df = load_state_risk()
    fig = px.bar(df.head(20), x="state", y="charge_off_rate_pct",
                 title="Top 20 states by charge-off rate")
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(df)
 
with tab4:
    st.subheader("Predict recovery success for a hypothetical bad loan")
    st.caption(
        "Model predicts recovery_success = settlement/collections channel with "
        "amount_recovered > 0, trained only on loans that already went bad "
        "(charged off / defaulted / late). ROC-AUC ~0.63 — treat outputs as "
        "directional, not precise. See notes/phase3_modeling_notes.md for the full story."
    )
    col1, col2, col3 = st.columns(3)
    with col1:
        loan_amnt = st.number_input("Loan amount", 1000, 40000, 10000)
        int_rate = st.number_input("Interest rate (%)", 5.0, 31.0, 13.0)
        income = st.number_input("Annual income", 0, 500000, 60000)
    with col2:
        grade = st.selectbox("Grade", list("ABCDEFG"))
        sub_grade = st.selectbox("Sub-grade", [f"{grade}{i}" for i in range(1, 6)])
        term = st.selectbox("Term", [" 36 months", " 60 months"])
    with col3:
        employment_length = st.selectbox(
            "Employment length",
            ["< 1 year", "1 year", "2 years", "3 years", "4 years", "5 years",
             "6 years", "7 years", "8 years", "9 years", "10+ years"]
        )
        state = st.text_input("State (2-letter)", "CA")
 
    if st.button("Predict"):
        model = load_model()
        row = pd.DataFrame([{
            "loan_amnt": loan_amnt, "int_rate": int_rate, "income": income,
            "grade": grade, "sub_grade": sub_grade, "term": term,
            "employment_length": employment_length, "state": state.upper(),
        }])
        proba = model.predict_proba(row)[0, 1]
        st.metric("Predicted probability of recovery success", f"{proba:.1%}")
 
