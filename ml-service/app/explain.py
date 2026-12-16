
def explain_score(features, credo_score, risk_band):
    reasons = []

    savings_rate = features["savings_rate"]
    expense_ratio = features["expense_to_income_ratio"]
    average_balance = features["average_balance"]

    if savings_rate >= 0.15:
        reasons.append(
            f"Positive savings rate of {savings_rate:.1%}"
        )
    else:
        reasons.append(
            f"Low or negative savings rate of {savings_rate:.1%}"
        )

    if expense_ratio <= 0.80:
        reasons.append(
            f"Expenses account for {expense_ratio:.1%} of total income"
        )
    else:
        reasons.append(
            f"Expenses account for {expense_ratio:.1%} of total income, indicating a high expense burden"
        )

    if average_balance >= 5000:
        reasons.append(
            f"Average balance is ₹{average_balance:,.2f}, meeting the prototype threshold"
        )
    else:
        reasons.append(
            f"Average balance is ₹{average_balance:,.2f}, below the prototype threshold"
        )