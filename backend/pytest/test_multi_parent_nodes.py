"""
A dialogue line can have several parents (dialogue_nodes is keyed on
(node_id, parent_node_id)), so answers can lead through the player's echo line
and merge again. The admin API returns one row per parent, each carrying the
line, which the admin page uses to draw the line once and count its parents.
Runs against the test DB (mode 1) with ML models skipped.
"""

import pytest

from main import App

TOKEN = "test-admin-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture(scope="module")
def app():
    app = App(mode=1, skip_models=True, admin_token=TOKEN)
    app.run()
    return app


@pytest.fixture
def shared_line(app):
    """An existing line given a second parent for the test; removed afterwards."""
    db = app.dialogue_manager.db
    node, parent, npc = db.get_data(
        "SELECT n.node_id, n.parent_node_id, n.npc_id FROM dialogue_nodes n "
        "JOIN dialogues d ON d.node_id = n.node_id "
        "WHERE n.npc_id IS NOT NULL ORDER BY n.node_id LIMIT 1")[0]
    other = db.get_data(
        "SELECT node_id FROM dialogue_nodes WHERE npc_id = ? AND node_id NOT IN (?, ?) LIMIT 1",
        (npc, node, parent))[0][0]
    app.dialogue_manager.create_node(node, other, npc)
    try:
        yield node, {parent, other}, npc
    finally:
        db.delete("dialogue_nodes", "node_id = ? AND parent_node_id = ?", (node, other))


def test_second_parent_is_stored(app, shared_line):
    node, parents, _ = shared_line
    rows = app.dialogue_manager.db.get_data(
        "SELECT parent_node_id FROM dialogue_nodes WHERE node_id = ?", (node,))
    assert {r[0] for r in rows} == parents


def test_admin_returns_the_line_under_each_parent(app, shared_line):
    node, parents, npc = shared_line
    r = app.app.test_client().get(f"/api/admin/dialogue-nodes?npc_id={npc}", headers=AUTH)
    assert r.status_code == 200
    rows = [n for n in r.get_json()["data"] if n["node_id"] == node]
    assert len(rows) == 2
    assert {n["parent_node_id"] for n in rows} == parents
    assert rows[0]["dialogue"] is not None
    assert rows[0]["dialogue"] == rows[1]["dialogue"]
