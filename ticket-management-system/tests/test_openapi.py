"""The interactive API documentation (/docs): the guide, the endpoint groups, and request examples that work."""
import inspect

from pydantic import BaseModel

from app.api import openapi_docs
from app.api.v2 import pipeline_schemas, schemas


def test_swagger_keeps_the_sign_in_and_describes_every_group(client):
    page = client.get("/docs")
    assert page.status_code == 200 and '"persistAuthorization": true' in page.text
    spec = client.get("/openapi.json").json()
    used = {tag for methods in spec["paths"].values() for op in methods.values() for tag in op.get("tags", [])}
    assert used <= {t["name"] for t in spec["tags"]} and all(t["description"] for t in spec["tags"])
    assert "Authorize" in spec["info"]["description"] and spec["info"]["contact"]["name"] == "Master Mind"


def test_every_v2_request_body_comes_with_an_example(client):
    spec = client.get("/openapi.json").json()
    missing = []
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            body = op.get("requestBody", {}).get("content", {}).get("application/json")
            if path.startswith("/api/v2") and body:
                name = body["schema"]["$ref"].rsplit("/", 1)[-1]
                if not spec["components"]["schemas"][name].get("examples"):
                    missing.append(f"{method.upper()} {path}")
    assert missing == []


def test_the_examples_pass_their_own_validation():
    models = [m for module in (schemas, pipeline_schemas) for _, m in inspect.getmembers(module, inspect.isclass)
              if issubclass(m, BaseModel) and (m.model_config.get("json_schema_extra") or {}).get("examples")]
    assert len(models) >= 12
    for model in models:
        for example in model.model_config["json_schema_extra"]["examples"]:
            model.model_validate(example)


def test_development_accounts_are_listed_except_in_production():
    assert "`admin-pass-1`" in openapi_docs.description("dev")
    assert "pass-1" not in openapi_docs.description("prod")
    switched_off = openapi_docs.description("dev", training_accounts=False)
    assert "pass-1" not in switched_off and "accounts of its own" in switched_off
