
import pandas as pd
import numpy as np


def extract_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    required_columns = [
        "customer_id",
        "transaction_date",
        "amount",
        "balance",
        "transaction_type"
    ]

    missing_columns = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required transaction columns: {missing_columns}"
        )

    df["transaction_date"] = pd.to_datetime(
        df["transaction_date"],
        errors="coerce"
    )

    df["amount"] = pd.to_numeric(
        df["amount"],
        errors="coerce"
    )

    df["balance"] = pd.to_numeric(
        df["balance"],
        errors="coerce"
    )

    df = df.replace([np.inf, -np.inf], np.nan)

    df = df.dropna(
        subset=[
            "customer_id",
            "transaction_date",
            "amount",
            "balance"
        ]
    )

    df["transaction_type"] = (
        df["transaction_type"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    df["transaction_type"] = df["transaction_type"].fillna("UNKNOWN")

    if "transaction_mode" not in df.columns:
        df["transaction_mode"] = "UNKNOWN"

    df["transaction_mode"] = (
        df["transaction_mode"]
        .astype("string")
        .str.strip()
        .str.upper()
        .replace("", "UNKNOWN")
        .fillna("UNKNOWN")
    )

    df["credit_amount"] = np.where(
        df["transaction_type"] == "CREDIT",
        df["amount"],
        0
    )

    df["debit_amount"] = np.where(
        df["transaction_type"] == "DEBIT",
        df["amount"],
        0
    )

    df["transaction_month"] = (
        df["transaction_date"].dt.to_period("M")
    )

    grouped = df.groupby("customer_id")

    features = grouped.agg(
        total_income=("credit_amount", "sum"),

        average_income=(
            "credit_amount",
            lambda x: x[x > 0].mean()
        ),

        income_transaction_count=(
            "credit_amount",
            lambda x: (x > 0).sum()
        ),

        total_expense=("debit_amount", "sum"),

        average_expense=(
            "debit_amount",
            lambda x: x[x > 0].mean()
        ),

        expense_transaction_count=(
            "debit_amount",
            lambda x: (x > 0).sum()
        ),

        average_balance=("balance", "mean"),
        minimum_balance=("balance", "min"),
        maximum_balance=("balance", "max"),

        transaction_count=("amount", "count"),

        income_volatility=(
            "credit_amount",
            lambda x: x[x > 0].std()
        ),

        expense_volatility=(
            "debit_amount",
            lambda x: x[x > 0].std()
        ),

        mode_diversity=("transaction_mode", "nunique"),

        transaction_type_diversity=(
            "transaction_type",
            "nunique"
        )
    ).reset_index()

    monthly_activity = (
        df.groupby(["customer_id", "transaction_month"])
        .size()
        .groupby("customer_id")
        .mean()
        .rename("average_monthly_transactions")
    )

    features = features.merge(
        monthly_activity,
        on="customer_id",
        how="left"
    )

    features["expense_to_income_ratio"] = np.where(
        features["total_income"] > 0,
        features["total_expense"] / features["total_income"],
        0
    )

    features["savings_rate"] = np.where(
        features["total_income"] > 0,
        (
            features["total_income"]
            - features["total_expense"]
        ) / features["total_income"],
        0
    )

    features["income_volatility"] = (
        features["income_volatility"].fillna(0)
    )

    features["expense_volatility"] = (
        features["expense_volatility"].fillna(0)
    )

    return features
