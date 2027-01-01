
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    classification_report,
    confusion_matrix,
    ConfusionMatrixDisplay,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import (
    RandomizedSearchCV,
    StratifiedKFold,
    train_test_split,
)
from sklearn.pipeline import Pipeline


BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.features import extract_features


DATA_PATH = BASE_DIR / "data" / "gigworker-transaction-data.csv"
MODELS_DIR = BASE_DIR / "models"
ACTIVE_CONFIG_PATH = MODELS_DIR / "active_model.json"

MODEL_FEATURES = [
    "total_income",
    "average_income",
    "income_transaction_count",
    "total_expense",
    "average_expense",
    "expense_transaction_count",
    "average_balance",
    "minimum_balance",
    "maximum_balance",
    "transaction_count",
    "income_volatility",
    "expense_volatility",
    "expense_to_income_ratio",
    "savings_rate",
]

RANDOM_STATE = 42
TEST_SIZE = 0.20
VALIDATION_SIZE = 0.50
THRESHOLD = 0.50


def get_next_version(active_version):
    if not active_version.startswith("v"):
        raise ValueError("Invalid active model version.")

    try:
        version_number = int(active_version[1:])
    except ValueError as exc:
        raise ValueError("Invalid active model version.") from exc

    return f"v{version_number + 1}"


def load_active_config():
    if not ACTIVE_CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Active model configuration not found: {ACTIVE_CONFIG_PATH}"
        )

    with open(ACTIVE_CONFIG_PATH, "r", encoding="utf-8") as file:
        config = json.load(file)

    required_fields = {
        "active_version",
        "model_path",
        "metadata_path",
    }

    if not required_fields.issubset(config):
        raise ValueError("Active model configuration is incomplete.")

    return config


def generate_synthetic_labels(features):
    """
    Generate proxy labels using the existing synthetic behavior formula.

    These labels do not represent actual loan repayment or default outcomes.
    """

    savings_rate = features["savings_rate"].replace(
        [np.inf, -np.inf], np.nan
    ).fillna(-1)

    expense_ratio = features["expense_to_income_ratio"].replace(
        [np.inf, -np.inf], np.nan
    ).fillna(2)

    savings_signal = (savings_rate.clip(-1, 1) + 1) / 2

    expense_signal = 1 - (
        expense_ratio.clip(0, 2) / 2
    )

    monthly_income = features["total_income"] / 6

    balance_coverage = (
        features["average_balance"]
        / monthly_income.replace(0, np.nan)
    )

    balance_coverage = (
        balance_coverage.clip(0, 2) / 2
    ).fillna(0)

    relative_volatility = (
        features["income_volatility"]
        / features["average_income"].replace(0, np.nan)
    )

    relative_volatility = (
        relative_volatility.replace(
            [np.inf, -np.inf], np.nan
        ).fillna(100)
    )

    stability_signal = 1 / (
        1 + relative_volatility.clip(0, 100)
    )

    behavior_score = (
        0.35 * savings_signal
        + 0.25 * expense_signal
        + 0.25 * balance_coverage
        + 0.15 * stability_signal
    )

    labels = (behavior_score >= 0.50).astype(int).to_numpy(copy=True)

    rng = np.random.default_rng(RANDOM_STATE)
    noise_mask = rng.random(len(labels)) < 0.10

    labels[noise_mask] = 1 - labels[noise_mask]

    return pd.Series(labels, index=features.index, name="target")


def evaluate_model(model, X, y, threshold):
    probabilities = model.predict_proba(X)[:, 1]
    predictions = (probabilities >= threshold).astype(int)

    return {
        "accuracy": float(accuracy_score(y, predictions)),
        "balanced_accuracy": float(
            balanced_accuracy_score(y, predictions)
        ),
        "precision": float(
            precision_score(y, predictions, zero_division=0)
        ),
        "recall": float(
            recall_score(y, predictions, zero_division=0)
        ),
        "f1_score": float(
            f1_score(y, predictions, zero_division=0)
        ),
        "roc_auc": float(
            roc_auc_score(y, probabilities)
        ),
        "average_precision": float(
            average_precision_score(y, probabilities)
        ),
        "brier_score": float(
            brier_score_loss(y, probabilities)
        ),
    }

def plot_reliability_diagram(y_true, probability_sets, output_path):
    plt.figure()

    for label, probabilities in probability_sets.items():
        observed_rate, predicted_probability = calibration_curve(
            y_true,
            probabilities,
            n_bins=10,
            strategy="quantile"
        )

        plt.plot(
            predicted_probability,
            observed_rate,
            marker="o",
            label=label
        )

    plt.plot(
        [0, 1],
        [0, 1],
        linestyle="--",
        label="Perfect calibration"
    )

    plt.xlabel("Mean predicted probability")
    plt.ylabel("Observed positive rate")
    plt.title("Probability Reliability Diagram")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=300)
    plt.close()


def main():
    print("Loading transaction dataset...")

    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATA_PATH}"
        )

    transactions = pd.read_csv(DATA_PATH)

    if transactions.empty:
        raise ValueError("Transaction dataset is empty.")

    print("Extracting customer features...")

    features = extract_features(transactions)

    if features.empty:
        raise ValueError("Feature extraction returned no records.")

    missing_features = [
        feature
        for feature in MODEL_FEATURES
        if feature not in features.columns
    ]

    if missing_features:
        raise ValueError(
            f"Missing model features: {missing_features}"
        )

    X = features[MODEL_FEATURES].copy()

    for column in X.columns:
        X[column] = pd.to_numeric(
            X[column],
            errors="coerce"
        )

    X = X.replace([np.inf, -np.inf], np.nan)

    if X.isna().all().any():
        raise ValueError(
            "At least one model feature contains no usable values."
        )

    print("Generating synthetic proxy labels...")

    y = generate_synthetic_labels(features)

    class_counts = y.value_counts()

    if len(class_counts) != 2:
        raise ValueError(
            "Training requires both target classes."
        )

    if class_counts.min() < 5:
        raise ValueError(
            "Not enough samples in the minority class for 5-fold CV."
        )

    print("\nTarget distribution:")
    print(class_counts)

    print("\nSplitting dataset...")

    X_train, X_temp, y_train, y_temp = train_test_split(
        X,
        y,
        test_size=TEST_SIZE,
        stratify=y,
        random_state=RANDOM_STATE,
    )

    X_validation, X_test, y_validation, y_test = train_test_split(
        X_temp,
        y_temp,
        test_size=VALIDATION_SIZE,
        stratify=y_temp,
        random_state=RANDOM_STATE,
    )

    print(f"Training records: {len(X_train)}")
    print(f"Validation records: {len(X_validation)}")
    print(f"Test records: {len(X_test)}")

    print("\nBuilding preprocessing and model pipeline...")

    pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            (
                "model",
                RandomForestClassifier(
                    random_state=RANDOM_STATE,
                    n_jobs=1,
                ),
            ),
        ]
    )

    parameter_grid = {
        "model__n_estimators": [200, 300, 400, 500],
        "model__max_depth": [4, 6, 8, 12, None],
        "model__min_samples_split": [2, 5, 10, 20],
        "model__min_samples_leaf": [2, 5, 10, 20],
        "model__max_features": ["sqrt", 0.8, 1.0],
        "model__class_weight": [None, "balanced"],
    }

    cross_validation = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=RANDOM_STATE,
    )

    search = RandomizedSearchCV(
        estimator=pipeline,
        param_distributions=parameter_grid,
        n_iter=40,
        scoring="roc_auc",
        cv=cross_validation,
        random_state=RANDOM_STATE,
        n_jobs=-1,
        refit=True,
        verbose=1,
    )

    print("\nTraining model...")

    search.fit(X_train, y_train)

    best_model = search.best_estimator_

    print("\nTraining baseline models...")

    baseline_models = {
        "dummy_prior": Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("model", DummyClassifier(strategy="prior")),
            ]
        ),
        "logistic_regression": Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                (
                    "model",
                    LogisticRegression(
                        max_iter=2000,
                        random_state=RANDOM_STATE,
                    ),
                ),
            ]
        ),
    }

    for model_name, baseline_model in baseline_models.items():
        print(f"Training {model_name}...")
        baseline_model.fit(X_train, y_train)

    print("\nBest parameters:")
    print(search.best_params_)

    print(
        "\nBest cross-validation ROC-AUC:",
        round(search.best_score_, 4),
    )


    print("\nEvaluating probability calibration...")

    calibration_cv = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=RANDOM_STATE
    )

    calibrated_models = {}

    for method in ["sigmoid", "isotonic"]:
        print(f"\nTraining {method} calibration...")

        calibrated_model = CalibratedClassifierCV(
            estimator=best_model,
            method=method,
            cv=calibration_cv,
            ensemble=True
        )

        calibrated_model.fit(X_train, y_train)

        calibrated_models[method] = calibrated_model

    print("\nComparing models on validation data...")

    validation_comparison = {
        "uncalibrated": evaluate_model(
            best_model,
            X_validation,
            y_validation,
            THRESHOLD
        )
    }

    for method, calibrated_model in calibrated_models.items():
        validation_comparison[method] = evaluate_model(
            calibrated_model,
            X_validation,
            y_validation,
            THRESHOLD
        )

    print("\nValidation comparison:")
    print(json.dumps(validation_comparison, indent=4))

    selected_method = min(
        validation_comparison,
        key=lambda method: validation_comparison[method]["brier_score"]
    )

    if selected_method == "uncalibrated":
        selected_model = best_model
    else:
        selected_model = calibrated_models[selected_method]

    print("\nComparing baseline models on validation data...")

    validation_model_comparison = {
        "dummy_prior": evaluate_model(
            baseline_models["dummy_prior"],
            X_validation,
            y_validation,
            THRESHOLD,
        ),
        "logistic_regression": evaluate_model(
            baseline_models["logistic_regression"],
            X_validation,
            y_validation,
            THRESHOLD,
        ),
        "random_forest_uncalibrated": evaluate_model(
            best_model,
            X_validation,
            y_validation,
            THRESHOLD,
        ),
        "random_forest_selected": evaluate_model(
            selected_model,
            X_validation,
            y_validation,
            THRESHOLD,
        ),
    }

    print("\nValidation baseline comparison:")
    print(json.dumps(validation_model_comparison, indent=4))

    print(f"\nSelected calibration method: {selected_method}")

    print("\nEvaluating selected model on training data...")

    train_metrics = evaluate_model(
        selected_model,
        X_train,
        y_train,
        THRESHOLD
    )

    print("\nEvaluating selected model on validation data...")

    validation_metrics = validation_comparison[selected_method]

    print("\nFinal test evaluation...")

    uncalibrated_test_metrics = evaluate_model(
        best_model,
        X_test,
        y_test,
        THRESHOLD
    )

    test_metrics = evaluate_model(
        selected_model,
        X_test,
        y_test,
        THRESHOLD
    )

    test_comparison = {
        "uncalibrated": uncalibrated_test_metrics
    }

    if selected_method != "uncalibrated":
        test_comparison["selected_calibrated"] = test_metrics

    test_model_comparison = {
        "dummy_prior": evaluate_model(
            baseline_models["dummy_prior"],
            X_test,
            y_test,
            THRESHOLD,
        ),
        "logistic_regression": evaluate_model(
            baseline_models["logistic_regression"],
            X_test,
            y_test,
            THRESHOLD,
        ),
        "random_forest_uncalibrated": uncalibrated_test_metrics,
        "random_forest_selected": test_metrics,
    }

    baseline_comparison = {
        "validation": validation_model_comparison,
        "test": test_model_comparison,
    }

    print("\nFinal test baseline comparison:")
    print(json.dumps(test_model_comparison, indent=4))

    print("\nTraining metrics:")
    print(json.dumps(train_metrics, indent=4))

    print("\nValidation metrics:")
    print(json.dumps(validation_metrics, indent=4))

    print("\nTest comparison:")
    print(json.dumps(test_comparison, indent=4))

    test_probabilities = selected_model.predict_proba(X_test)[:, 1]

    test_predictions = (
        test_probabilities >= THRESHOLD
    ).astype(int)

    print("\nTest classification report:")
    print(
        classification_report(
            y_test,
            test_predictions,
            zero_division=0
        )
    )

    print("\nTest confusion matrix:")
    print(confusion_matrix(y_test, test_predictions))

    print("\nPreparing model version...")

    active_config = load_active_config()

    new_version = get_next_version(
        active_config["active_version"]
    )

    version_number = new_version[1:]

    version_model_path = (
        MODELS_DIR
        / "versions"
        / f"credo_model_{new_version}.pkl"
    )

    version_metadata_path = (
        MODELS_DIR
        / "metadata"
        / f"{new_version}.json"
    )

    if version_model_path.exists():
        raise FileExistsError(
            f"Model version already exists: {version_model_path}"
        )

    if version_metadata_path.exists():
        raise FileExistsError(
            f"Metadata version already exists: {version_metadata_path}"
        )

    version_model_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    version_metadata_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    results_dir = BASE_DIR / "results" / new_version
    results_dir.mkdir(parents=True, exist_ok=True)

    model_artifact = {
        "model": selected_model,
        "threshold": THRESHOLD,
        "model_features": MODEL_FEATURES,
        "label_source": "synthetic",
        "calibration_method": selected_method,
    }

    print("\nSaving versioned model...")

    joblib.dump(
        model_artifact,
        version_model_path,
    )

    best_rf = best_model.named_steps["model"]

    metadata = {
        "model_version": new_version,
        "model_type": "RandomForestClassifier",
        "threshold": THRESHOLD,
        "model_features": MODEL_FEATURES,
        "hyperparameters": best_rf.get_params(),
        "label_source": "synthetic",
        "label_definition": (
            "Proxy labels generated from savings, expense, "
            "balance coverage and income stability signals, "
            "with 10 percent random label noise."
        ),
        "training_dataset": "gigworker-transaction-data.csv",
        "training_records": int(len(X_train)),
        "validation_records": int(len(X_validation)),
        "test_records": int(len(X_test)),
        "best_cross_validation_roc_auc": float(
            search.best_score_
        ),
        "metrics": {
            "training": train_metrics,
            "validation": validation_metrics,
            "test": test_metrics,
        },
        "baseline_comparison": baseline_comparison,
        "calibration": {
            "selected_method": selected_method,
            "methods_evaluated": [
                "uncalibrated",
                "sigmoid",
                "isotonic",
            ],
            "selection_metric": "validation_brier_score",
            "validation_comparison": validation_comparison,
            "test_comparison": test_comparison,
            "fitting_strategy": (
                "Five-fold cross-validation using training data only."
            ),
        },
        "limitations": [
            "Training labels are synthetic proxy labels.",
            "Metrics do not measure actual loan repayment or default prediction.",
            "Independent validation on real borrower repayment outcomes is required.",
            "The model has not been established as production-ready for lending decisions.",
        ],
        "metadata_created_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    with open(
        version_metadata_path,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(metadata, file, indent=4)

    print("\nSaving evaluation plots...")

    ConfusionMatrixDisplay.from_predictions(
        y_test,
        test_predictions,
    )

    plt.title(f"Confusion Matrix - {new_version}")
    plt.tight_layout()
    plt.savefig(
        results_dir / "confusion_matrix.png",
        dpi=300,
    )
    plt.close()

    false_positive_rate, true_positive_rate, _ = roc_curve(
        y_test,
        test_probabilities,
    )

    plt.figure()
    plt.plot(
        false_positive_rate,
        true_positive_rate,
        label=f"ROC-AUC = {test_metrics['roc_auc']:.4f}",
    )
    plt.plot([0, 1], [0, 1], linestyle="--")
    plt.xlabel("False Positive Rate")
    plt.ylabel("True Positive Rate")
    plt.title(f"ROC Curve - {new_version}")
    plt.legend()
    plt.tight_layout()
    plt.savefig(
        results_dir / "roc_curve.png",
        dpi=300,
    )
    plt.close()

    print("\nSaving reliability diagram...")

    reliability_probabilities = {
        "Uncalibrated": best_model.predict_proba(X_test)[:, 1]
    }

    if selected_method != "uncalibrated":
        reliability_probabilities["Selected calibrated"] = (
            selected_model.predict_proba(X_test)[:, 1]
        )

    plot_reliability_diagram(
        y_test,
        reliability_probabilities,
        results_dir / "reliability_diagram.png"
    )

    print("\nUpdating active model configuration...")

    new_active_config = {
        "active_version": new_version,
        "model_path": (
            f"versions/credo_model_{new_version}.pkl"
        ),
        "metadata_path": f"metadata/{new_version}.json",
    }

    temporary_config_path = (
        MODELS_DIR / "active_model.tmp.json"
    )

    with open(
        temporary_config_path,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(new_active_config, file, indent=4)

    temporary_config_path.replace(ACTIVE_CONFIG_PATH)

    print("\nTraining completed successfully.")
    print(f"New model version: {new_version}")
    print(f"Model saved: {version_model_path}")
    print(f"Metadata saved: {version_metadata_path}")
    print(f"Active configuration: {ACTIVE_CONFIG_PATH}")


if __name__ == "__main__":
    main()
