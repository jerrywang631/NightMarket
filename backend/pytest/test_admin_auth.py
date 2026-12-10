"""
The admin API (/api/admin/*) needs the ADMIN_TOKEN bearer token; the game's own
routes do not. Without a configured token the admin API is closed, unless the
app was started for local use (allow_open_admin). Runs against the test DB.
"""

import pytest

from main import App

TOKEN = "test-admin-token"
ADMIN_URL = "/api/admin/npcs"


def make_client(monkeypatch, **kwargs):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    app = App(mode=1, skip_models=True, **kwargs)
    app.run()
    return app.app.test_client()


@pytest.fixture
def client(monkeypatch):
    return make_client(monkeypatch, admin_token=TOKEN)


def test_missing_token_refused(client):
    r = client.get(ADMIN_URL)
    assert r.status_code == 401
    assert r.get_json()["status"] == "error"


def test_wrong_token_refused(client):
    r = client.get(ADMIN_URL, headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_other_scheme_refused(client):
    r = client.get(ADMIN_URL, headers={"Authorization": TOKEN})
    assert r.status_code == 401


def test_right_token_accepted(client):
    r = client.get(ADMIN_URL, headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 200


def test_write_needs_token(client):
    r = client.post(ADMIN_URL, json={"npc_id": "npc_auth_test", "npc_name": "x"})
    assert r.status_code == 401


def test_cors_preflight_passes(client):
    r = client.options(ADMIN_URL, headers={
        "Origin": "http://example.com", "Access-Control-Request-Method": "GET"})
    assert r.status_code == 200


def test_game_routes_need_no_token(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/quizzes/level_1").status_code != 401


def test_admin_page_itself_is_served(client):
    # The page is static; the data behind it is what the token protects.
    assert client.get("/admin").status_code == 200


def test_token_from_environment(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "from-env")
    app = App(mode=1, skip_models=True)
    app.run()
    c = app.app.test_client()
    assert c.get(ADMIN_URL).status_code == 401
    assert c.get(ADMIN_URL, headers={"Authorization": "Bearer from-env"}).status_code == 200


def test_no_token_configured_closes_admin(monkeypatch):
    c = make_client(monkeypatch)
    r = c.get(ADMIN_URL)
    assert r.status_code == 503
    assert "ADMIN_TOKEN" in r.get_json()["message"]


def test_local_run_without_token_is_open(monkeypatch):
    c = make_client(monkeypatch, allow_open_admin=True)
    assert c.get(ADMIN_URL).status_code == 200
