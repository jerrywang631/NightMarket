"""
The admin page sets who says a line (speaker_type: NPC / PLAYER / empty) through
PUT /api/admin/dialogues/<node_id> and reads it back from the admin GET routes.
Runs on a throwaway DB, so the test DB is not written.
"""

import sqlite3

import pytest

from main import App

TOKEN = "test-admin-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
URL = "/api/admin/dialogues/n_a"


@pytest.fixture
def client(tmp_path):
    path = tmp_path / "speaker_admin.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE dialogues (node_id TEXT, dialogue_id TEXT, dialogue TEXT, "
                "translation_HAN TEXT, translation_POJ TEXT, audio_clip TEXT, npc_id TEXT, "
                "speaker_type TEXT)")
    con.execute("CREATE TABLE dialogue_nodes (node_id TEXT, parent_node_id TEXT, npc_id TEXT)")
    con.execute("INSERT INTO dialogues VALUES ('n_a', 'd_n_a', 'Hi.', '你好。', 'Lí hó.', '', "
                "'npc_1', NULL)")
    con.execute("INSERT INTO dialogue_nodes VALUES ('n_a', 'n_000', 'npc_1')")
    con.commit()
    con.close()

    app = App(mode=1, skip_models=True, admin_token=TOKEN)
    app.run()  # creates the managers
    app.dialogue_manager.db.db_path = str(path)
    return app.app.test_client()


def put(client, **fields):
    body = {"dialogue": "Hi.", "translationHAN": "你好。", "translationPOJ": "Lí hó."}
    body.update(fields)
    return client.put(URL, json=body, headers=AUTH)


def speaker(client):
    return client.get(URL, headers=AUTH).get_json()["data"]["speaker_type"]


def test_set_and_read_back(client):
    assert speaker(client) == ""
    assert put(client, speakerType="player").status_code == 200
    assert speaker(client) == "PLAYER"

    nodes = client.get("/api/admin/dialogue-nodes?npc_id=npc_1", headers=AUTH).get_json()["data"]
    assert nodes[0]["dialogue"]["speaker_type"] == "PLAYER"


def test_left_out_keeps_the_stored_value(client):
    put(client, speakerType="NPC")
    assert put(client).status_code == 200
    assert speaker(client) == "NPC"


def test_empty_clears_it(client):
    put(client, speakerType="NPC")
    put(client, speakerType="")
    assert speaker(client) == ""


def test_invalid_value_writes_nothing(client):
    put(client, speakerType="NPC")
    r = put(client, dialogue="Changed.", speakerType="vendor")
    assert r.status_code == 400
    data = client.get(URL, headers=AUTH).get_json()["data"]
    assert data["dialogue"] == "Hi."
    assert data["speaker_type"] == "NPC"
