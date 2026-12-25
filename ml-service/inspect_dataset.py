import pandas as pd

df = pd.read_csv("data/gigworker-transaction-data.csv")

df["transaction_date"] = pd.to_datetime(
    df["transaction_date"],
    errors="coerce"
)

print("\n--- DATASET OVERVIEW ---")
print("Total transactions:", len(df))
print("Unique customers:", df["customer_id"].nunique())
print("Date range:", df["transaction_date"].min(), "to", df["transaction_date"].max())

print("\n--- MISSING VALUES ---")
print(df.isnull().sum())

print("\n--- DUPLICATE TRANSACTIONS ---")
print("Exact duplicate rows:", df.duplicated().sum())

print("\n--- TRANSACTION TYPES ---")
print(df["transaction_type"].value_counts(dropna=False))

print("\n--- TRANSACTION MODES ---")
print(df["transaction_mode"].value_counts(dropna=False))

print("\n--- AMOUNT VALIDATION ---")
print("Negative amounts:", (df["amount"] < 0).sum())
print("Zero amounts:", (df["amount"] == 0).sum())

print("\n--- CUSTOMER TRANSACTION HISTORY ---")
customer_stats = df.groupby("customer_id").agg(
    transaction_count=("transaction_date", "count"),
    first_transaction=("transaction_date", "min"),
    last_transaction=("transaction_date", "max"),
    active_months=("transaction_date", lambda x: x.dt.to_period("M").nunique())
)

print(customer_stats.describe())

print("\n--- CUSTOMERS BY HISTORY LENGTH ---")
print(customer_stats["active_months"].value_counts().sort_index())