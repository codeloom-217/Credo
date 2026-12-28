
import json
import os
import joblib
import numpy as np
import pandas as pd


class CredoScoringModel:

    def __init__(self):
        models_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "models"
        )

        active_model_path = os.path.join(
            models_dir,
            "active_model.json"
        )

        if not os.path.exists(active_model_path):
            raise FileNotFoundError(
                f"Active model configuration not found: {active_model_path}"
            )

        with open(active_model_path, "r", encoding="utf-8") as file:
            active_config = json.load(file)

        model_path = os.path.join(
            models_dir,
            active_config["model_path"]
        )

        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"CREDO model file not found: {model_path}"
            )

        saved_data = joblib.load(model_path)

        if not isinstance(saved_data, dict):
            raise ValueError(
                "Invalid model file: expected a dictionary."
            )

        required_keys = {"model", "threshold", "model_features"}
        missing_keys = required_keys - saved_data.keys()

        if missing_keys:
            raise ValueError(
                f"Invalid model file. Missing keys: {sorted(missing_keys)}"
            )

        self.model = saved_data["model"]
        self.threshold = float(saved_data["threshold"])
        self.model_features = saved_data["model_features"]
        self.model_version = active_config["active_version"]

        metadata_path = os.path.join(
            models_dir,
            active_config["metadata_path"]
        )

        if not os.path.exists(metadata_path):
            raise FileNotFoundError(
                f"Model metadata not found: {metadata_path}"
            )

        with open(metadata_path, "r", encoding="utf-8") as file:
            self.metadata = json.load(file)

        if self.metadata["model_version"] != self.model_version:
            raise ValueError(
                "Active model version does not match metadata."
            )

        if not hasattr(self.model, "predict_proba"):
            raise TypeError(
                "The loaded model does not support predict_proba()."
            )

        if not 0 <= self.threshold <= 1:
            raise ValueError(
                "The saved threshold must be between 0 and 1."
            )

        if not self.model_features:
            raise ValueError("The saved model feature list is empty.")

    def predict_score(self, features: pd.DataFrame) -> pd.DataFrame:
        if not isinstance(features, pd.DataFrame):
            raise TypeError("Features must be a pandas DataFrame.")

        if features.empty:
            raise ValueError("No customer features were provided.")

        missing_features = [
            column
            for column in self.model_features
            if column not in features.columns
        ]

        if missing_features:
            raise ValueError(
                f"Missing required features: {missing_features}"
            )

        X = features.loc[:, self.model_features].copy()
        X = X.apply(pd.to_numeric, errors="coerce")

        if not np.isfinite(X.to_numpy(dtype=float)).all():
            raise ValueError(
                "Features contain missing, non-numeric, or infinite values."
            )

        class_labels = list(self.model.classes_)

        if 1 not in class_labels:
            raise ValueError(
                "The trained model does not contain positive class 1."
            )

        probabilities = self.model.predict_proba(X)

        positive_class_index = class_labels.index(1)
        probabilities = probabilities[:, positive_class_index]

        if not np.isfinite(probabilities).all():
            raise ValueError(
                "Model produced invalid prediction probabilities."
            )

        if ((probabilities < 0) | (probabilities > 1)).any():
            raise ValueError(
                "Model probabilities must be between 0 and 1."
            )

        result = features.copy()

        result["credo_score"] = (
            300 + (probabilities * 600)
        ).round().astype(int).clip(300, 900)

        result["risk_band"] = result["credo_score"].apply(
            self._risk_band
        )

        result["predicted_outcome"] = (
            probabilities >= self.threshold
        ).astype(int)

        result["predicted_probability"] = probabilities

        return result

    @staticmethod
    def _risk_band(score):
        if score >= 726:
            return "Low"
        elif score >= 546:
            return "Moderate"
        else:
            return "High"
