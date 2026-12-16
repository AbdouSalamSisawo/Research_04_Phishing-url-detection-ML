"""Exactness of the per-URL explanations for every deployable model family (RQ2, notebook section 15)."""
import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import GaussianNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from threatlens_features.explanation_service import compute_model_evidence, contributions_for_boosting
from threatlens_features.feature_extractor import FEATURE_NAMES, extract_features

MODELS = {
    "coefficient_log_odds": lambda: Pipeline([("scaler", StandardScaler()),
                                              ("clf", LogisticRegression(max_iter=2000))]),
    "tree_path/random_forest": lambda: Pipeline([("clf", RandomForestClassifier(n_estimators=25, random_state=0))]),
    "tree_path/extra_trees": lambda: Pipeline([("clf", ExtraTreesClassifier(n_estimators=25, random_state=0))]),
    "tree_path_log_odds": lambda: Pipeline([("clf", HistGradientBoostingClassifier(
        max_iter=40, max_leaf_nodes=15, min_samples_leaf=5, random_state=0))]),
}


@pytest.fixture(scope="module")
def data(synthetic_corpus):
    urls, y = synthetic_corpus
    X = pd.DataFrame([extract_features(u) for u in urls], columns=FEATURE_NAMES).astype(float)
    return urls, X, np.asarray(y)


@pytest.mark.parametrize("name", MODELS)
def test_contributions_reproduce_predict_proba(name, data):
    urls, X, y = data
    model = MODELS[name]().fit(X.values, y)
    expected_method = name.split("/")[0]
    for url in urls[::7]:
        evidence = compute_model_evidence(model, extract_features(url))
        assert evidence["method"] == expected_method
        check = evidence["probability_check"]
        assert check["exact"], (url, check)
        assert set(evidence["contributions"]) <= set(FEATURE_NAMES)  # trees report only features they split on


def test_boosting_contributions_average_to_zero_over_training_data(data):
    """With expected (not Newton-step) node values the bias is the mean log-odds,
    so each feature's contribution averages to ~0 over the data the trees were fit on."""
    urls, X, y = data
    model = MODELS["tree_path_log_odds"]().fit(X.values, y)
    contribs = pd.DataFrame([compute_model_evidence(model, extract_features(u))["contributions"] for u in urls]).fillna(0.0)
    assert np.abs(contribs.mean()).max() < 1e-6


def test_unsupported_model_falls_back_without_fabricating_numbers(data):
    urls, X, y = data
    model = Pipeline([("clf", GaussianNB())]).fit(X.values, y)
    evidence = compute_model_evidence(model, extract_features(urls[0]))
    assert evidence["method"] == "rule_based_fallback"
    assert evidence["contributions"] == {} and evidence["bias"] is None


# ---------------------------------------------------------------------------
# Correct attribution, not just a correct total. A wrong expected value at a
# tree's root cancels between the bias and the first split, so the exactness
# check above cannot see it. These tests use deep trees on noisy labels.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def deep_booster():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(1500, len(FEATURE_NAMES)))
    y = (X[:, 0] + X[:, 1] * X[:, 2] + 0.5 * X[:, 3] + rng.normal(scale=1.0, size=len(X)) > 0.4).astype(int)
    clf = HistGradientBoostingClassifier(max_iter=40, max_leaf_nodes=31, min_samples_leaf=5, random_state=0).fit(X, y)
    assert max(p[0].nodes["depth"].max() for p in clf._predictors) >= 4
    return clf, X


def _attributions(clf, X):
    model = Pipeline([("clf", clf)])
    rows = [contributions_for_boosting(model, x) for x in X]
    values = np.array([[contrib.get(name, 0.0) for name in FEATURE_NAMES] for _, contrib in rows])
    return rows[0][0], values


def test_boosting_bias_is_mean_log_odds_for_deep_trees(deep_booster):
    clf, X = deep_booster
    bias, values = _attributions(clf, X)
    assert bias == pytest.approx(clf.decision_function(X).mean(), abs=1e-9)
    assert np.abs(values.mean(axis=0)).max() < 1e-9


def test_boosting_attributions_match_shap_path_method(deep_booster):
    """SHAP's approximate=True is the Saabas path method this service implements."""
    shap = pytest.importorskip("shap")
    clf, X = deep_booster
    bias, values = _attributions(clf, X[:100])
    explainer = shap.TreeExplainer(clf)
    expected = explainer.shap_values(X[:100], approximate=True, check_additivity=False)
    np.testing.assert_allclose(values, expected, atol=1e-9)
    assert bias == pytest.approx(float(np.ravel(explainer.expected_value)[0]), abs=1e-9)
