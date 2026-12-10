"""
GET /api/v1/user/<user_id>/inventory on the real app (main.App) must return an
empty backpack for a player with no items, not sample items. The shared
conftest client has its own copy of this route, so it would not catch that.
Runs against the test DB.
"""

import uuid

import pytest

from main import App


@pytest.fixture
def client():
    app = App(mode=1, skip_models=True, admin_token="test-admin-token")
    app.run()
    return app.app.test_client()


@pytest.mark.parametrize("user_id", [f"u_new_{uuid.uuid4().hex}", "u123", "u_4eaab2a1"])
def test_player_without_items_gets_empty_backpack(client, user_id):
    r = client.get(f"/api/v1/user/{user_id}/inventory")
    assert r.status_code == 200
    data = r.get_json()["data"]
    assert data["user_id"] == user_id
    assert data["inventory"] == []
    assert data["active_challenge_id"] is None
