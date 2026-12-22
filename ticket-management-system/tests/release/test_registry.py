"""Module 29, Lab E: model versions, promotion, rollback, and the champion/challenger decision."""
import pytest

from app.challenger import decide
from app.registry import Registry


def make(tmp_path):
    reg = Registry(tmp_path / "models")
    reg.register("risk", {"w": 1}, {"acc": 0.80}, "reference", stage="production")
    reg.register("risk", {"w": 2}, {"acc": 0.85}, "weeks 2-3")
    return reg


def test_promote_makes_one_production_and_archives_the_old(tmp_path):
    reg = make(tmp_path)
    reg.promote("risk", 2)
    stages = {e["version"]: e["stage"] for e in reg.versions("risk")}
    assert stages == {1: "archived", 2: "production"}
    entry, model = reg.get("risk")
    assert entry["version"] == 2 and model == {"w": 2} and "promoted" in entry


def test_rollback_is_promoting_the_previous_version(tmp_path):
    reg = make(tmp_path)
    reg.promote("risk", 2)
    reg.promote("risk", 1)
    assert {e["version"]: e["stage"] for e in reg.versions("risk")} == {1: "production", 2: "archived"}


def test_promoting_an_unknown_version_fails(tmp_path):
    with pytest.raises(LookupError):
        make(tmp_path).promote("risk", 9)


def test_a_changed_model_file_is_refused(tmp_path):
    reg = make(tmp_path)
    (tmp_path / "models" / "risk-v1.json").write_text('{"w": 666}')
    with pytest.raises(ValueError):
        reg.get("risk")


@pytest.mark.parametrize("champ, chall, agree, expected", [(0.70, 0.71, 0.95, "keep"), (0.70, 0.79, 0.90, "promote"),
                                                           (0.70, 0.79, 0.60, "review"), (0.80, 0.75, 0.99, "keep")])
def test_decide(champ, chall, agree, expected):
    assert decide(champ, chall, agree) == expected
