
import numpy as np
import pandas as pd
import pytest

from app.scoring import CredoScoringModel


def test_model_loading():
    model = CredoScoringModel()

    assert model.model is not None
    assert model.model_version == model.metadata["model_version"]
    assert 0 <= model.threshold <= 1
    assert len(model.model_features) > 0


def test_score_prediction():
    model = CredoScoringModel()

    customer_features = {
        feature: 1.0
        for feature in model.model_features
    }

    customer_features["customer_id"] = "C001"

    features = pd.DataFrame([customer_features])

    result = model.predict_score(features)

    probability = result.iloc[0]["predicted_probability"]
    expected_score = round(300 + probability * 600)

    assert result.iloc[0]["credo_score"] == expected_score
    assert 300 <= result.iloc[0]["credo_score"] <= 900

    assert result.iloc[0]["risk_band"] in [
        "Low",
        "Moderate",
        "High"
    ]

    assert result.iloc[0]["predicted_outcome"] in [0, 1]

    assert 0 <= probability <= 1


@pytest.mark.parametrize(
    "score, expected_band",
    [
        (300, "High"),
        (545, "High"),
        (546, "Moderate"),
        (725, "Moderate"),
        (726, "Low"),
        (900, "Low"),
    ]
)
def test_risk_band_boundaries(score, expected_band):
    assert CredoScoringModel._risk_band(score) == expected_band


@pytest.mark.parametrize(
    "probability, expected_score",
    [
        (0.0, 300),
        (0.25, 450),
        (0.50, 600),
        (0.75, 750),
        (1.0, 900),
    ]
)
def test_probability_to_score_conversion(probability, expected_score):
    score = round(300 + probability * 600)

    assert score == expected_score


def test_empty_features():
    model = CredoScoringModel()

    with pytest.raises(ValueError):
        model.predict_score(pd.DataFrame())


def test_missing_features():
    model = CredoScoringModel()

    features = pd.DataFrame({
        "customer_id": ["C001"]
    })

    with pytest.raises(ValueError, match="Missing required features"):
        model.predict_score(features)


def test_invalid_input_type():
    model = CredoScoringModel()

    with pytest.raises(TypeError):
        model.predict_score([1, 2, 3])


def test_non_finite_features():
    model = CredoScoringModel()

    customer_features = {
        feature: 1.0
        for feature in model.model_features
    }

    customer_features["customer_id"] = "C001"
    customer_features[model.model_features[0]] = np.inf

    features = pd.DataFrame([customer_features])

    with pytest.raises(
        ValueError,
        match="missing, non-numeric, or infinite"
    ):
        model.predict_score(features)
