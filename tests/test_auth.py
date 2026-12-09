import re

import pytest

ORIGIN = {"Origin": "https://koplugins.com"}


def test_login_round_trip_sets_secure_cookie_and_default_name(auth_client):
    r = auth_client.sign_in(return_to="https://koplugins.com/plugin/alice/simpleui#reviews")
    assert r.headers["location"] == "https://koplugins.com/plugin/alice/simpleui#reviews"
    c = r.headers["set-cookie"]
    assert "kop_session=" in c and "HttpOnly" in c and "Secure" in c and "samesite=lax" in c.lower()
    me = auth_client.get("/api/v1/me").json()
    assert me["signed_in"] is True and re.fullmatch(r"Reader \d{4}", me["display_name"])
    assert me["providers"] == [{"key": "google", "label": "Google"}]


@pytest.mark.parametrize("bad", ["https://evil.example/", "//evil.example/", "javascript:alert(1)", "/relative",
                                 "https://koplugins.com.evil.example/"])
def test_return_to_only_our_site(auth_client, bad):
    assert auth_client.sign_in(return_to=bad).headers["location"] == "https://koplugins.com/"


def test_writes_need_our_origin(auth_client):
    auth_client.sign_in()
    r = auth_client.put("/api/v1/me", json={"display_name": "Kim"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


@pytest.mark.parametrize("name,ok", [("Kim", True), ("  Kim Lee ", True), ("K", False), ("x" * 41, False),
                                     ("see example.com", False), ("<b>x</b>", False)])
def test_display_name_rules(auth_client, name, ok):
    auth_client.sign_in()
    r = auth_client.put("/api/v1/me", json={"display_name": name}, headers=ORIGIN)
    assert (r.status_code == 200) is ok
    if ok:
        assert auth_client.get("/api/v1/me").json()["display_name"] == name.strip()


def test_delete_account(auth_client):
    auth_client.sign_in()
    assert auth_client.delete("/api/v1/me", headers=ORIGIN).status_code == 200
    assert auth_client.get("/api/v1/me").json()["signed_in"] is False
    assert auth_client.app.state.db.upsert_user("google", "sub-1")[1] is True  # the row was really gone


def test_logout(auth_client):
    auth_client.sign_in()
    assert auth_client.post("/api/v1/auth/logout", headers=ORIGIN).status_code == 200
    assert auth_client.get("/api/v1/me").json()["signed_in"] is False


def test_bad_state_rejected(auth_client):
    auth_client.get("/api/v1/auth/login/google", params={"return_to": "https://koplugins.com/"})
    r = auth_client.get("/api/v1/auth/callback/google", params={"code": "c", "state": "forged"})
    assert r.status_code == 400 and "kop_session" not in r.headers.get("set-cookie", "")


def test_unknown_provider_404(auth_client):
    assert auth_client.get("/api/v1/auth/login/yahoojp", params={"return_to": "https://koplugins.com/"}).status_code == 404
