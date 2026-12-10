"""
Ids from the URL go into SQL as parameters, not pasted into the query text, so
a quote in an id cannot change the query. Runs against the test DB (mode 1).
"""

import pytest

from main import App

TOKEN = "test-admin-token"
INJECTED = "nope' OR '1'='1"


@pytest.fixture(scope="module")
def app():
    app = App(mode=1, skip_models=True, admin_token=TOKEN)
    app.run()
    return app


def test_manager_lookups_treat_quotes_as_text(app):
    dm = app.dialogue_manager
    assert dm.db.get_data("SELECT COUNT(*) FROM dialogues")[0][0] > 0
    assert dm.get_dialogue(INJECTED) == []
    assert dm.get_nodes_for_npc(INJECTED) == []
    assert dm.get_next_nodes(INJECTED) == []
    assert dm.get_node_options(INJECTED) == []


def test_admin_nodes_with_injected_npc_id_returns_nothing(app):
    r = app.app.test_client().get("/api/admin/dialogue-nodes", query_string={"npc_id": INJECTED},
                                  headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 200
    assert r.get_json()["data"] == []
