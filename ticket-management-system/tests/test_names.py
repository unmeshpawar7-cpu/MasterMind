"""Full names: one rule for registration, profile and admin edits, and a new name shows at once (Module 14)."""
import pytest

REGISTER = "/api/v2/auth/register"
ME = "/api/v2/auth/me"
USERS = "/api/v2/users"

GOOD_NAMES = [
    ("Jane Doe", "Jane Doe"),
    ("  Jane    Q.   Doe  ", "Jane Q. Doe"),
    ("Siobhán O'Brien-Murphy", "Siobhán O'Brien-Murphy"),
    ("Zoë D’Souza", "Zoë D’Souza"),
    ("Dr. Ana María", "Dr. Ana María"),
    ("李小龍", "李小龍"),
    ("Al", "Al"),
]
BAD_NAMES = ["", "   ", "A", "123", "Jane2", "<b>Jane</b>", "Jane_Doe", "Jane@Doe", "-Jane", ". .", "'", "Ja\u0000ne",
             "J" * 101]


def problems(response):
    return [d["field"] for d in response.json()["error"]["details"]]


@pytest.mark.parametrize("given, stored", GOOD_NAMES)
def test_registration_accepts_real_names_and_tidies_spaces(client, given, stored):
    r = client.post(REGISTER, json={"username": "nina", "email": "nina@example.com", "full_name": given,
                                    "password": "nina-pass-1"})
    assert r.status_code == 201, r.json()
    assert r.json()["user"]["full_name"] == stored
    me = client.get(ME, headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["full_name"] == stored


@pytest.mark.parametrize("name", BAD_NAMES)
def test_registration_rejects_names_that_are_not_names(client, name):
    r = client.post(REGISTER, json={"username": "nina", "email": "nina@example.com", "full_name": name,
                                    "password": "nina-pass-1"})
    assert r.status_code == 422
    assert problems(r) == ["body.full_name"]


@pytest.mark.parametrize("name", BAD_NAMES)
def test_profile_and_admin_edits_use_the_same_rule(client, as_user, user_id, name):
    assert client.patch(ME, headers=as_user("uma"), json={"full_name": name}).status_code == 422
    admin = as_user("admin")
    assert client.patch(f"{USERS}/{user_id('uma')}", headers=admin, json={"full_name": name}).status_code == 422
    created = client.post(USERS, headers=admin, json={"username": "ian", "full_name": name, "password": "ian-pass-1"})
    assert created.status_code == 422 and problems(created) == ["body.full_name"]
    assert client.get(ME, headers=as_user("uma")).json()["full_name"] == "Uma User"


def test_a_new_name_is_what_the_signed_in_person_sees_next(client, as_user, user_id):
    """The dashboard greeting and the name badge read /auth/me, so a rename must show there at once."""
    uma = as_user("uma")
    assert client.patch(ME, headers=uma, json={"full_name": "  Uma   Rao "}).json()["full_name"] == "Uma Rao"
    assert client.get(ME, headers=uma).json()["full_name"] == "Uma Rao"
    renamed = client.patch(f"{USERS}/{user_id('uma')}", headers=as_user("admin"), json={"full_name": "Uma K. Rao"})
    assert renamed.status_code == 200
    me = client.get(ME, headers=uma)        # the same sign-in, still valid after a rename
    assert me.status_code == 200 and me.json()["full_name"] == "Uma K. Rao"
