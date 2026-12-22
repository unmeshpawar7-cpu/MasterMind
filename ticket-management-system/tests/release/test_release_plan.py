"""Module 29, Lab A: who serves a request, when to go on, and what a smoke test must check."""
import json
from collections import Counter

import pytest

from app import release_plan as rp


def test_all_traffic_to_one_color():
    assert {rp.pick({"blue": 100, "green": 0}, f"r{i}") for i in range(200)} == {"blue"}
    assert {rp.pick({"blue": 0, "green": 100}, f"r{i}") for i in range(200)} == {"green"}


def test_a_ten_percent_canary_gets_about_ten_percent():
    seen = Counter(rp.pick({"blue": 90, "green": 10}, f"request-{i}") for i in range(2000))
    assert 140 <= seen["green"] <= 260, seen


def test_the_same_key_always_goes_the_same_way():
    assert len({rp.pick({"blue": 50, "green": 50}, "user-42") for _ in range(20)}) == 1


def test_weights_must_add_up_to_100():
    with pytest.raises(ValueError):
        rp.pick({"blue": 90, "green": 20}, "x")


@pytest.mark.parametrize("requests, errors, expected", [(5, 0, "wait"), (19, 19, "wait"), (40, 0, "promote"),
                                                        (100, 2, "promote"), (100, 3, "rollback"), (20, 20, "rollback")])
def test_decide(requests, errors, expected):
    assert rp.decide(requests, errors) == expected


def fake_api(status_list=200, total=30, login=200):
    def get(path, data=None, headers=None):
        if path == "/health":
            return 200, '{"status": "ok"}'
        if path == "/token":
            return (login, json.dumps({"access_token": "t"})) if login == 200 else (login, "{}")
        assert headers and headers.get("Authorization") == "Bearer t", "list must be called with the token"
        return status_list, json.dumps({"total": total})
    return get


def test_smoke_passes_on_a_good_copy():
    assert rp.smoke_checks(fake_api(), "things") == []


def test_smoke_catches_a_broken_database():
    assert any("list" in p for p in rp.smoke_checks(fake_api(status_list=500), "things"))


def test_smoke_catches_broken_logins():
    assert any("login" in p for p in rp.smoke_checks(fake_api(login=401), "things"))


def test_smoke_catches_an_empty_database():
    assert rp.smoke_checks(fake_api(total=0), "things")
