"""
Phase 4B: API deployment for the Phase 3 model.

Run (from src/):
    uvicorn api:app --reload

Then POST to http://127.0.0.1:8000/predict, or open
http://127.0.0.1:8000/docs for interactive Swagger UI.
"""
import joblib
import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel, Field

MODEL_PATH = "../models/random_forest.joblib"  # update if logistic_regression.joblib was saved instead

app = FastAPI(
    title="Loan Recovery Prediction API",
    description=(
        "Predicts probability of recovery success (settlement/collections "
        "channel with amount_recovered > 0) for a loan that has already "
        "gone bad. Trained on LendingClub-derived data — ROC-AUC ~0.63, "
        "treat outputs as directional. See project README for the full "
        "leakage-detection story behind this model."
    ),
)

model = joblib.load(MODEL_PATH)


class LoanInput(BaseModel):
    loan_amnt: float = Field(..., example=10000, description="Original loan amount")
    int_rate: float = Field(..., example=13.5, description="Interest rate, percent")
    income: float = Field(..., example=60000, description="Borrower annual income")
    grade: str = Field(..., example="C", description="LendingClub grade, A-G")
    sub_grade: str = Field(..., example="C3")
    term: str = Field(..., example=" 36 months", description="' 36 months' or ' 60 months'")
    employment_length: str = Field(..., example="5 years")
    state: str = Field(..., example="CA", description="2-letter state code")


class PredictionOutput(BaseModel):
    recovery_success_probability: float
    input_echo: LoanInput


@app.get("/")
def root():
    return {"status": "ok", "docs": "/docs"}


@app.post("/predict", response_model=PredictionOutput)
def predict(loan: LoanInput):
    row = pd.DataFrame([loan.dict()])
    proba = float(model.predict_proba(row)[0, 1])
    return PredictionOutput(recovery_success_probability=proba, input_echo=loan)