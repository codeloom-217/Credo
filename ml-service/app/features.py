
import pandas as pd
import numpy as np


def extract_features(
    df: pd.DataFrame,
    income_evidence: pd.DataFrame = None
) -> pd.DataFrame:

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

    # Validate and normalize transaction data.

    df["customer_id"] = (
        df["customer_id"].astype("string").str.strip()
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

    if (
        df["customer_id"].isna().any()
        or df["customer_id"].eq("").any()
    ):
        raise ValueError("Transaction data contains invalid customer IDs.")

    if (
        df["transaction_date"].isna().any()
        or df["amount"].isna().any()
        or df["balance"].isna().any()
    ):
        raise ValueError("Transaction data contains invalid values.")

    if (df["amount"] < 0).any():
        raise ValueError("Transaction amounts cannot be negative.")

    df["transaction_type"] = (
        df["transaction_type"]
        .astype("string")
        .str.strip()
        .str.upper()
        .fillna("UNKNOWN")
    )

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

    # Separate income and expense transactions.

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

    # Existing financial features.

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

    # Income evidence availability features.

    evidence_features = [
        "evidence_type_count",
        "has_platform_statement",
        "has_freelance_invoice",
        "has_bank_statement",
        "income_evidence_coverage"
    ]

    for column in evidence_features:
        features[column] = 0

    # Reconciliation is unavailable for monthly aggregate
    # evidence because it does not contain individual payout records.

    features["income_reconciliation_available"] = 0
    features["income_reconciliation_difference"] = np.nan

    if income_evidence is not None and not income_evidence.empty:

        evidence = income_evidence.copy()

        evidence_columns = [
            "customer_id",
            "evidence_type",
            "income_period",
            "reported_income"
        ]

        missing_evidence_columns = [
            column for column in evidence_columns
            if column not in evidence.columns
        ]

        if missing_evidence_columns:
            raise ValueError(
                f"Missing income evidence columns: "
                f"{missing_evidence_columns}"
            )

        # Normalize evidence data.

        evidence["customer_id"] = (
            evidence["customer_id"]
            .astype("string")
            .str.strip()
        )

        evidence["evidence_type"] = (
            evidence["evidence_type"]
            .astype("string")
            .str.strip()
            .str.upper()
        )

        evidence["reported_income"] = pd.to_numeric(
            evidence["reported_income"],
            errors="coerce"
        )

        evidence["income_period"] = pd.to_datetime(
            evidence["income_period"],
            format="%Y-%m",
            errors="coerce"
        ).dt.to_period("M")

        if (
            evidence["customer_id"].isna().any()
            or evidence["customer_id"].eq("").any()
            or evidence["evidence_type"].isna().any()
            or evidence["evidence_type"].eq("").any()
            or evidence["income_period"].isna().any()
            or evidence["reported_income"].isna().any()
            or not np.isfinite(
                evidence["reported_income"].to_numpy(dtype=float)
            ).all()
            or (evidence["reported_income"] < 0).any()
        ):
            raise ValueError(
                "Income evidence contains invalid values."
            )

        valid_types = {
            "PLATFORM_STATEMENT",
            "FREELANCE_INVOICE",
            "BANK_STATEMENT"
        }

        invalid_types = (
            set(evidence["evidence_type"].unique())
            - valid_types
        )

        if invalid_types:
            raise ValueError(
                f"Unsupported evidence types: {sorted(invalid_types)}"
            )

        # Each customer can have only one aggregate record
        # per evidence type and reporting month.

        if evidence.duplicated(
            subset=[
                "customer_id",
                "evidence_type",
                "income_period"
            ]
        ).any():
            raise ValueError(
                "Duplicate customer, evidence type and income period records."
            )

        # Evidence must belong to customers with transaction data.

        transaction_customers = set(
            features["customer_id"]
        )

        evidence_customers = set(
            evidence["customer_id"]
        )

        unknown_customers = (
            evidence_customers - transaction_customers
        )

        if unknown_customers:
            raise ValueError(
                "Income evidence contains customers without "
                "corresponding transaction data."
            )

        # Calculate evidence availability and reporting coverage.

        evidence_summary = evidence.groupby("customer_id").agg(
            evidence_type_count=("evidence_type", "nunique"),
            income_evidence_coverage=("income_period", "nunique")
        )

        availability_columns = {
            "PLATFORM_STATEMENT": "has_platform_statement",
            "FREELANCE_INVOICE": "has_freelance_invoice",
            "BANK_STATEMENT": "has_bank_statement"
        }

        for evidence_type, column in availability_columns.items():

            availability = (
                evidence.groupby("customer_id")["evidence_type"]
                .apply(lambda values: int(
                    evidence_type in set(values)
                ))
                .rename(column)
            )

            evidence_summary = evidence_summary.join(
                availability,
                how="left"
            )

        features = features.merge(
            evidence_summary,
            left_on="customer_id",
            right_index=True,
            how="left",
            suffixes=("", "_evidence")
        )

        for column in evidence_features:

            evidence_column = f"{column}_evidence"

            if evidence_column in features.columns:
                features[column] = (
                    features[evidence_column]
                    .fillna(0)
                    .astype(int)
                )

                features.drop(
                    columns=[evidence_column],
                    inplace=True
                )

    return features
