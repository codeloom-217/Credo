import pandas as pd

df = pd.read_csv("data/gigworker-transaction-data.csv")

df["transaction_date"] = pd.to_datetime(df["transaction_date"])

df["net_amount"] = df.apply(
    lambda row: row["amount"]
    if row["transaction_type"] == "CREDIT"
    else -row["amount"],
    axis=1
)

df["original_order"] = range(len(df))

# Daily net transaction amounts
daily = df.groupby(
    ["customer_id", "transaction_date"]
).agg(
    daily_net=("net_amount", "sum"),
    closing_balance=("balance", lambda x: x.iloc[-1])
).reset_index()

daily = daily.sort_values(
    ["customer_id", "transaction_date"]
)

daily["previous_balance"] = (
    daily.groupby("customer_id")["closing_balance"].shift(1)
)

daily["expected_balance"] = (
    daily["previous_balance"] + daily["daily_net"]
)

daily["balance_difference"] = (
    daily["closing_balance"] - daily["expected_balance"]
)

valid = daily.dropna(subset=["previous_balance"])

print("\n--- BALANCE CONSISTENCY ---")
print("Daily records:", len(daily))
print("Records compared:", len(valid))

print(
    "Exact matches:",
    (valid["balance_difference"].abs() < 0.01).sum()
)

print(
    "Average absolute difference:",
    valid["balance_difference"].abs().mean()
)

print(
    "Maximum absolute difference:",
    valid["balance_difference"].abs().max()
)

print("\n--- SAMPLE MISMATCHES ---")
print(
    valid.loc[
        valid["balance_difference"].abs() >= 0.01,
        ["customer_id", "transaction_date",
         "previous_balance", "daily_net",
         "closing_balance", "balance_difference"]
    ].head(10)
)