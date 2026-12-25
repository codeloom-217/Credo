import pandas as pd

df = pd.read_csv("data/gigworker-transaction-data.csv")

df["transaction_date"] = pd.to_datetime(df["transaction_date"])

df["transaction_month"] = df["transaction_date"].dt.to_period("M")

# Transaction amount distribution
print("\n--- TRANSACTION AMOUNTS ---")
print(df["amount"].describe(percentiles=[0.25, 0.50, 0.75, 0.90, 0.99]))

# Monthly income and expenses
df["credit"] = df["amount"].where(
    df["transaction_type"] == "CREDIT", 0
)

df["debit"] = df["amount"].where(
    df["transaction_type"] == "DEBIT", 0
)

monthly = df.groupby(
    ["customer_id", "transaction_month"]
).agg(
    monthly_income=("credit", "sum"),
    monthly_expense=("debit", "sum"),
    transaction_count=("amount", "count")
)

print("\n--- MONTHLY FINANCIAL BEHAVIOUR ---")
print(monthly[["monthly_income", "monthly_expense"]].describe())

# Customer-level income variation
income_variation = monthly.groupby("customer_id")["monthly_income"].agg(
    ["mean", "std", "min", "max"]
)

income_variation["income_cv"] = (
    income_variation["std"] / income_variation["mean"]
)

print("\n--- CUSTOMER INCOME VARIABILITY ---")
print(income_variation.describe())

# Transaction distribution by month
print("\n--- MONTHLY TRANSACTION COUNTS ---")
print(df.groupby("transaction_month").size())