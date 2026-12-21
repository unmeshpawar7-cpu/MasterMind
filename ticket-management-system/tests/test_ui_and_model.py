"""Modules 16-19: the UI's API client, CORS, data reasoning, features and the scoring endpoint."""
import httpx
import pandas as pd
import pytest

from app import reasoning as r
from app.ml.features import FEATURE_COLUMNS, add_features
from app.ui.client import ApiClient, UiError, friendly_error

SCORE = "/api/v1/tickets/score"
BODY = {"estimate_hours": 8.0, "attachments": 2, "is_urgent": 1, "customer_past_breaches": 1, "queue_size": 40,
        "channel": "phone"}


def error(status: int, code: str, message: str, details=None) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message, "details": details}})


def test_friendly_error_gives_one_sentence_per_answer():
    assert friendly_error(error(401, "unauthorized", "Wrong username or password")) == "Wrong username or password"
    assert friendly_error(error(403, "forbidden", "Needs the clerk role")) == "Your role can't do this. Ask a clerk."
    details = [{"field": "body.ticket_id", "problem": "bad id"}, {"field": "body.estimate_hours", "problem": "negative"}]
    assert friendly_error(error(422, "validation_error", "x", details)) == "ticket_id: bad id; estimate_hours: negative"
    assert friendly_error(httpx.Response(502, text="Bad Gateway")) == "Unexpected answer from the API (502)"


def test_api_client_logs_in_pages_and_reports_errors(client):
    ui = ApiClient(base_url="http://testserver")
    ui.http = client                                   # the TestClient is an httpx.Client: no server needed
    with pytest.raises(UiError, match="Wrong username or password"):
        ui.login("vera", "wrong")
    assert ui.login("vera", "vera-pass-1") == ui.token
    page = ui.list_page(limit=10)
    assert (len(page["items"]), page["next_offset"]) == (10, 10)
    assert {row["status"] for row in ui.list_page("new", limit=100)["items"]} == {"new"}
    with pytest.raises(UiError, match="Your role can't do this"):
        ui.create({"ticket_id": "T-131", "customer": "Northwind", "estimate_hours": 1, "opened_on": "2027-01-15"})


def test_cors_allows_only_the_configured_browser_apps(client):
    def preflight(origin):
        return client.options("/api/v1/tickets", headers={"Origin": origin, "Access-Control-Request-Method": "GET",
                                                          "Access-Control-Request-Headers": "authorization"})
    assert preflight("http://localhost:5173").headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert preflight("http://localhost:4200").headers.get("access-control-allow-origin") == "http://localhost:4200"
    assert "access-control-allow-origin" not in preflight("https://evil.example").headers


def test_reasoning_scores_and_time_split():
    df = r.load_history()
    train, test = r.time_split(df)
    assert len(train) + len(test) == len(df) and train[r.DATE].max() < r.CUTOFF <= test[r.DATE].min()
    assert r.LABEL not in r.FEATURES and "resolution_hours" not in r.FEATURES      # no label, no leak
    assert r.scores(pd.Series([1, 0]), pd.Series([0, 0]))["precision"] == 0.0     # no division by zero


def test_features_are_added_without_changing_the_input():
    rows = r.load_history().head(3)
    before = rows.copy()
    out = add_features(rows)
    pd.testing.assert_frame_equal(rows, before)
    assert set(FEATURE_COLUMNS) <= set(out.columns) and r.LABEL in rows.columns


@pytest.fixture
def scoring_model(monkeypatch):
    """A small champion-like model fitted on the history, served without touching models/."""
    from sklearn.linear_model import LogisticRegression

    from app.api import scoring
    from app.ml.pipeline import build_pipeline, three_way_split

    train, _, _ = three_way_split(r.load_history())
    model = build_pipeline(LogisticRegression(class_weight="balanced", max_iter=1000))
    model.fit(train[FEATURE_COLUMNS], train[r.LABEL])
    monkeypatch.setattr(scoring, "load_model", lambda: model)
    monkeypatch.setattr(scoring, "model_name", lambda: "logistic regression")
    return model


def test_score_needs_a_viewer_and_valid_input(client, as_user, scoring_model):
    assert client.post(SCORE, json=BODY).status_code == 401
    assert client.post(SCORE, json=BODY, headers=as_user("uma")).status_code == 403          # requesters may not
    r200 = client.post(SCORE, json=BODY, headers=as_user("vera"))
    assert r200.status_code == 200
    got = r200.json()
    assert 0 <= got["score"] <= 1 and got["flag"] == (got["score"] >= 0.5) and got["model"] == "logistic regression"
    bad = client.post(SCORE, json={**BODY, "channel": "fax"}, headers=as_user("vera"))
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "validation_error"
    assert client.post(SCORE, json={**BODY, "attachments": 0}, headers=as_user("vera")).status_code == 422


def test_score_says_clearly_when_no_model_is_deployed(client, as_user, monkeypatch):
    from app.api import scoring

    def missing():
        raise FileNotFoundError("models/final.joblib")
    monkeypatch.setattr(scoring, "load_model", missing)
    r503 = client.post(SCORE, json=BODY, headers=as_user("vera"))
    assert r503.status_code == 503 and "No model deployed" in r503.json()["error"]["message"]
