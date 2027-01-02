
import traceback

import pandas as pd
from fastapi import FastAPI, HTTPException

from app.schemas import ScoreRequest
from app.features import extract_features
from app.scoring import CredoScoringModel
from app.momentum import calculate_momentum
from app.explain import explain_score


app = FastAPI(
    title="CREDO ML Service",
    description="Alternative credit scoring and underwriting API",
    version="1.0.0"
)

scoring_model = CredoScoringModel()


@app.get("/")
def home():
    return {
        "message": "CREDO ML Service is running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "CREDO ML Service"
    }


@app.post(
    "/score",
    summary="Generate alternative credit scores",
    description=(
        "Generates CREDO scores ranging from 300 to 900, "
        "along with risk bands, predicted outcomes, "
        "momentum indicators and financial assessments."
    )
)
def score(request: ScoreRequest):
    try:
        transaction_data = pd.DataFrame(
            [
                transaction.model_dump()
                for transaction in request.transactions
            ]
        )

        if transaction_data.empty:
            raise HTTPException(
                status_code=400,
                detail="At least one transaction is required."
            )

        income_evidence_data = pd.DataFrame(
            [
                evidence.model_dump()
                for evidence in request.income_evidence
            ]
        )

        if not income_evidence_data.empty:
            transaction_customer_ids = set(
                transaction_data["customer_id"]
            )

            evidence_customer_ids = set(
                income_evidence_data["customer_id"]
            )

            unknown_customers = (
                evidence_customer_ids - transaction_customer_ids
            )

            if unknown_customers:
                raise HTTPException(
                    status_code=400,
                    detail="Income evidence contains customers without transaction data."
                )

        features = extract_features(
            transaction_data,
            income_evidence_data
        )

        if features.empty:
            raise HTTPException(
                status_code=400,
                detail="No valid customer features could be extracted."
            )

        results = scoring_model.predict_score(features)

        result_records = results.to_dict(orient="records")

        for result in result_records:
            customer_id = result["customer_id"]

            customer_transactions = transaction_data[
                transaction_data["customer_id"] == customer_id
            ]

            momentum_result = calculate_momentum(
                customer_transactions
            )

            customer_features = features[
                features["customer_id"] == customer_id
            ].iloc[0]

            explanation = explain_score(
                customer_features,
                result["credo_score"],
                result["risk_band"]
            )

            result.update(momentum_result)

            result["borrower_category"] = request.borrower_category

            result["financial_assessment"] = {
                "total_income": float(customer_features["total_income"]),
                "total_expense": float(customer_features["total_expense"]),
                "average_balance": float(customer_features["average_balance"]),
                "savings_rate": float(customer_features["savings_rate"]),
                "expense_to_income_ratio": float(
                    customer_features["expense_to_income_ratio"]
                ),
                "income_consistency": None
            }

            result["reasons"] = explanation["reasons"]

        return {
            "status": "success",
            "results": result_records
        }

    except HTTPException:
        raise

    except (ValueError, KeyError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception:
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail="An internal error occurred while scoring."
        )
