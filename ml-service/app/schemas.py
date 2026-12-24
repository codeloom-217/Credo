from enum import Enum
from pydantic import BaseModel, Field
from typing import List, Optional


class Transaction(BaseModel):
    customer_id: str = Field(min_length=1)
    transaction_date: str
    transaction_type: str
    amount: float = Field(ge=0)
    balance: float
    transaction_mode: str
    narration: str

class BorrowerCategory(str, Enum):
    GIG_WORKER = "GIG_WORKER"
    SALARIED = "SALARIED"
    SELF_EMPLOYED = "SELF_EMPLOYED"
    SMALL_BUSINESS_OWNER = "SMALL_BUSINESS_OWNER" 

class ScoreRequest(BaseModel):
    borrower_category: Optional[BorrowerCategory] = None
    transactions: List[Transaction] = Field(min_length=1)

class FinancialAssessment(BaseModel):
    total_income: float = Field(ge=0)
    total_expense: float = Field(ge=0)
    average_balance: float
    savings_rate: float
    expense_to_income_ratio: float = Field(ge=0)
    income_consistency: Optional[float] = None

class CustomerScore(BaseModel):
    customer_id: str
    credo_score: int = Field(ge=1, le=100)
    risk_band: str
    predicted_outcome: int = Field(ge=0, le=1)
    predicted_probability: float = Field(ge=0, le=1)
    momentum: str
    momentum_change_percent: Optional[float] = None
    borrower_category: Optional[BorrowerCategory] = None
    financial_assessment: Optional[FinancialAssessment] = None
    reasons: List[str] = Field(default_factory=list)


class ScoreResponse(BaseModel):
    status: str
    results: List[CustomerScore] 

   
