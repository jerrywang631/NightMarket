"""Authoritative Voucher Adventure session behavior."""

from datetime import datetime, timedelta, timezone
import json

import pytest

from voucher_adventure.content import content_catalog
from voucher_adventure.repository import create_voucher_repository
from voucher_adventure.service import VoucherAdventureService, VoucherAPIError


@pytest.fixture
def voucher_service(tmp_path):
    repository = create_voucher_repository(
        database_url=None, sqlite_path=str(tmp_path / "voucher_sessions.db")
    )
    return VoucherAdventureService(repository)


def create_session(service, difficulty="easy", key="create-1", player="player-1"):
    return service.create_session(
        {
            "player_id": player,
            "difficulty": difficulty,
            "content_version": "v1",
        },
        key,
    )


def reveal(service, session, vendor, key="reveal-1"):
    offer = service.repository.fetch_one(
        "SELECT * FROM voucher_session_offers WHERE offer_instance_id = ?",
        (vendor["offer_instance_id"],),
    )
    return service.reveal_offer(
        session["session_id"],
        vendor["offer_instance_id"],
        {
            "dialogue_node_id": offer["dialogue_offer_node_id"],
            "option_id": offer["confirm_option_id"],
        },
        key,
    )


def answer_current_question(service, session_id, offer_instance_id, key_prefix):
    question = service.repository.fetch_one(
        """SELECT * FROM voucher_session_questions
           WHERE offer_instance_id = ? AND completed_at IS NULL
           ORDER BY order_index LIMIT 1""",
        (offer_instance_id,),
    )
    response, status = service.submit_attempt(
        {
            "session_id": session_id,
            "question_instance_id": question["question_instance_id"],
            "answer": question["correct_answer"],
            "answer_unit": "MONEY_CENTS",
            "attempt_number": question["attempt_count"] + 1,
            "english_support_used": False,
            "response_time_ms": 1000,
        },
        f"{key_prefix}-{question['question_instance_id']}",
    )
    return response, status


def solve_offer(service, session_id, offer_instance_id, key_prefix):
    last_response = None
    while service.repository.fetch_one(
        """SELECT question_instance_id FROM voucher_session_questions
           WHERE offer_instance_id = ? AND completed_at IS NULL LIMIT 1""",
        (offer_instance_id,),
    ):
        last_response, _ = answer_current_question(
            service, session_id, offer_instance_id, key_prefix
        )
    return last_response


def test_catalog_contains_45_questions_and_all_variants_are_selectable():
    catalog = content_catalog()
    assert len(catalog) == 15
    assert sum(len(item["questions"]) for item in catalog) == 45
    selectable = [item for item in catalog if item["selectable_for_session"]]
    assert len(selectable) == 15
    assert {item["variant"] for item in selectable} == {"A", "B", "C"}
    assert all(item["content_status"] == "APPROVED" for item in catalog)


def test_create_is_idempotent_and_prevents_second_active_session(voucher_service):
    first, status = create_session(voucher_service)
    replay, replay_status = create_session(voucher_service)
    assert status == replay_status == 201
    assert first == replay
    assert len(first["vendors"]) == 5
    assert first["identity_mode"] == "MVP/DEVELOPMENT_IDENTITY"

    with pytest.raises(VoucherAPIError) as error:
        create_session(voucher_service, key="create-2")
    assert error.value.status == 409
    assert error.value.code == "ACTIVE_SESSION_EXISTS"


def test_reveal_returns_questions_without_price_answer(voucher_service):
    session, _ = create_session(voucher_service)
    vendor = session["vendors"][0]
    revealed, status = reveal(voucher_service, session, vendor)
    assert status == 200
    assert revealed["revealed"] is True
    assert "bundle_price_cents" not in revealed
    assert "effective_unit_price_cents" not in revealed
    assert len(revealed["questions"]) == 2
    for question in revealed["questions"]:
        assert "answer" not in question
        assert "formula_hint" not in question
        assert "correct_feedback" not in question


def test_attempt_feedback_progression_and_answer_release(voucher_service):
    session, _ = create_session(voucher_service)
    vendor = session["vendors"][0]
    revealed, _ = reveal(voucher_service, session, vendor)
    first_question = revealed["questions"][0]
    correct_answer = voucher_service.repository.fetch_one(
        """SELECT correct_answer FROM voucher_session_questions
           WHERE question_instance_id = ?""",
        (first_question["question_instance_id"],),
    )["correct_answer"]

    wrong, _ = voucher_service.submit_attempt(
        {
            "session_id": session["session_id"],
            "question_instance_id": first_question["question_instance_id"],
            "answer": correct_answer + 1,
            "answer_unit": "MONEY_CENTS",
            "attempt_number": 1,
            "english_support_used": False,
            "response_time_ms": 100,
        },
        "attempt-wrong-1",
    )
    assert wrong["correct"] is False
    assert wrong["feedback_level"] == "RULE_HINT"
    assert "offer_resolved" not in wrong

    second_wrong, _ = voucher_service.submit_attempt(
        {
            "session_id": session["session_id"],
            "question_instance_id": first_question["question_instance_id"],
            "answer": correct_answer + 2,
            "answer_unit": "MONEY_CENTS",
            "attempt_number": 2,
            "english_support_used": False,
            "response_time_ms": 100,
        },
        "attempt-wrong-2",
    )
    assert second_wrong["feedback_level"] == "FORMULA_HINT"

    correct, _ = voucher_service.submit_attempt(
        {
            "session_id": session["session_id"],
            "question_instance_id": first_question["question_instance_id"],
            "answer": correct_answer,
            "answer_unit": "MONEY_CENTS",
            "attempt_number": 3,
            "english_support_used": False,
            "response_time_ms": 100,
        },
        "attempt-correct-3",
    )
    assert correct["correct"] is True
    assert correct["next_question_instance_id"] is not None
    assert "offer_resolved" not in correct

    final = solve_offer(
        voucher_service,
        session["session_id"],
        vendor["offer_instance_id"],
        "solve-final",
    )
    assert final["offer_resolved"]["bundle_price_cents"] > 0


def test_attempt_number_conflict_returns_expected_number(voucher_service):
    session, _ = create_session(voucher_service)
    vendor = session["vendors"][0]
    revealed, _ = reveal(voucher_service, session, vendor)
    question = revealed["questions"][0]
    with pytest.raises(VoucherAPIError) as error:
        voucher_service.submit_attempt(
            {
                "session_id": session["session_id"],
                "question_instance_id": question["question_instance_id"],
                "answer": 0,
                "answer_unit": "MONEY_CENTS",
                "attempt_number": 2,
                "english_support_used": False,
                "response_time_ms": 0,
            },
            "attempt-skipped",
        )
    assert error.value.status == 409
    assert error.value.details["expected_attempt_number"] == 1


def test_successful_attempt_replays_with_same_idempotency_key(voucher_service):
    session, _ = create_session(voucher_service)
    vendor = session["vendors"][0]
    revealed, _ = reveal(voucher_service, session, vendor)
    question_id = revealed["questions"][0]["question_instance_id"]
    answer = voucher_service.repository.fetch_one(
        "SELECT correct_answer FROM voucher_session_questions WHERE question_instance_id = ?",
        (question_id,),
    )["correct_answer"]
    body = {
        "session_id": session["session_id"],
        "question_instance_id": question_id,
        "answer": answer,
        "answer_unit": "MONEY_CENTS",
        "attempt_number": 1,
        "english_support_used": False,
        "response_time_ms": 100,
    }
    first = voucher_service.submit_attempt(body, "attempt-replay-key")
    replay = voucher_service.submit_attempt(body, "attempt-replay-key")
    assert replay == first
    count = voucher_service.repository.fetch_one(
        "SELECT COUNT(*) AS count FROM voucher_attempts WHERE question_instance_id = ?",
        (question_id,),
    )["count"]
    assert count == 1


def test_hard_mode_rejects_english_support(voucher_service):
    session, _ = create_session(voucher_service, difficulty="hard")
    vendor = session["vendors"][0]
    revealed, _ = reveal(voucher_service, session, vendor)
    question = voucher_service.repository.fetch_one(
        "SELECT * FROM voucher_session_questions WHERE question_instance_id = ?",
        (revealed["questions"][0]["question_instance_id"],),
    )
    with pytest.raises(VoucherAPIError) as error:
        voucher_service.submit_attempt(
            {
                "session_id": session["session_id"],
                "question_instance_id": question["question_instance_id"],
                "answer": question["correct_answer"],
                "answer_unit": "MONEY_CENTS",
                "attempt_number": 1,
                "english_support_used": True,
                "response_time_ms": 100,
            },
            "hard-english",
        )
    assert error.value.code == "ENGLISH_SUPPORT_NOT_ALLOWED"


def test_basket_is_server_priced_and_revisioned(voucher_service):
    session, _ = create_session(voucher_service)
    vendor = session["vendors"][0]
    reveal(voucher_service, session, vendor)
    solve_offer(
        voucher_service,
        session["session_id"],
        vendor["offer_instance_id"],
        "solve-basket",
    )
    offer = voucher_service.repository.fetch_one(
        "SELECT * FROM voucher_session_offers WHERE offer_instance_id = ?",
        (vendor["offer_instance_id"],),
    )
    basket, _ = voucher_service.update_basket(
        session["session_id"],
        {
            "client_revision": 1,
            "items": [
                {
                    "offer_instance_id": vendor["offer_instance_id"],
                    "quantity": offer["bundle_size"],
                    "spent_cents": 1,
                }
            ],
        },
        "basket-1",
    )
    assert basket["spent_cents"] == offer["bundle_price_cents"]
    assert basket["items"][0]["spent_cents"] == offer["bundle_price_cents"]

    with pytest.raises(VoucherAPIError) as quantity_error:
        voucher_service.update_basket(
            session["session_id"],
            {
                "client_revision": 2,
                "items": [
                    {
                        "offer_instance_id": vendor["offer_instance_id"],
                        "quantity": offer["bundle_size"] * 2,
                    }
                ],
            },
            "basket-multiple-bundles",
        )
    assert quantity_error.value.code == "INVALID_BUNDLE_QUANTITY"

    with pytest.raises(VoucherAPIError) as error:
        voucher_service.update_basket(
            session["session_id"],
            {"client_revision": 1, "items": []},
            "basket-stale",
        )
    assert error.value.code == "STALE_BASKET_REVISION"
    assert error.value.details["current_basket_revision"] == 1


def test_basket_limit_error_uses_current_voucher_value(voucher_service):
    session, _ = create_session(voucher_service, player="limit-message-player")
    vendor = session["vendors"][0]
    reveal(voucher_service, session, vendor, "limit-reveal")
    solve_offer(
        voucher_service,
        session["session_id"],
        vendor["offer_instance_id"],
        "limit-solve",
    )
    offer = voucher_service.repository.fetch_one(
        "SELECT * FROM voucher_session_offers WHERE offer_instance_id = ?",
        (vendor["offer_instance_id"],),
    )
    with voucher_service.repository.transaction() as transaction:
        transaction.execute(
            """UPDATE voucher_session_offers SET bundle_price_cents = 4100
               WHERE offer_instance_id = ?""",
            (vendor["offer_instance_id"],),
        )
    with pytest.raises(VoucherAPIError) as error:
        voucher_service.update_basket(
            session["session_id"],
            {
                "client_revision": 1,
                "items": [
                    {
                        "offer_instance_id": vendor["offer_instance_id"],
                        "quantity": offer["bundle_size"],
                    }
                ],
            },
            "limit-basket",
        )
    assert error.value.code == "VOUCHER_LIMIT_EXCEEDED"
    assert error.value.message == "Basket exceeds the $40 voucher"


def test_medium_offer_explorer_counts_distinct_vendors(voucher_service):
    session, _ = create_session(
        voucher_service,
        difficulty="medium",
        key="medium-create",
        player="medium-player",
    )
    for index, vendor in enumerate(session["vendors"]):
        reveal(voucher_service, session, vendor, f"medium-reveal-{index}")
        solve_offer(
            voucher_service,
            session["session_id"],
            vendor["offer_instance_id"],
            f"medium-solve-{index}",
        )
    offers = voucher_service.repository.fetch_all(
        """SELECT offer_instance_id, bundle_size, bundle_price_cents
           FROM voucher_session_offers WHERE session_id = ?
           ORDER BY bundle_price_cents LIMIT 2""",
        (session["session_id"],),
    )
    basket, _ = voucher_service.update_basket(
        session["session_id"],
        {
            "client_revision": 1,
            "items": [
                {
                    "offer_instance_id": offer["offer_instance_id"],
                    "quantity": offer["bundle_size"],
                }
                for offer in offers
            ],
        },
        "medium-basket",
    )
    assert basket["spent_cents"] <= 4000
    completed, _ = voucher_service.complete_session(
        session["session_id"],
        {"basket_revision": 1},
        "medium-complete",
    )
    assert completed["shopping"]["purchased_vendor_count"] == 2
    assert completed["shopping"]["vendor_target"] == 2
    assert completed["shopping"]["vendor_target_completed"] is True
    assert "exact_spend_completed" not in completed["shopping"]


def test_hard_timer_checkpoints_never_increase(voucher_service):
    session, _ = create_session(voucher_service, difficulty="hard")
    session_id = session["session_id"]
    start = datetime(2026, 10, 28, 18, 0, tzinfo=timezone.utc)
    voucher_service.record_event(
        session_id,
        {
            "event_id": "event-start",
            "event_type": "SESSION_STARTED",
            "occurred_at": start.isoformat(),
            "metadata": {"remaining_ms": 90000},
        },
        "event-key-start",
    )
    checkpoint, _ = voucher_service.record_event(
        session_id,
        {
            "event_id": "event-checkpoint",
            "event_type": "TIMER_CHECKPOINT",
            "occurred_at": (start + timedelta(seconds=15)).isoformat(),
            "metadata": {"remaining_ms": 75000},
        },
        "event-key-checkpoint",
    )
    assert checkpoint["timer"]["remaining_ms"] == 75000

    stale, _ = voucher_service.record_event(
        session_id,
        {
            "event_id": "event-stale",
            "event_type": "TIMER_CHECKPOINT",
            "occurred_at": (start + timedelta(seconds=5)).isoformat(),
            "metadata": {"remaining_ms": 89000},
        },
        "event-key-stale",
    )
    assert stale["timer"]["accepted"] is False
    restored, _ = voucher_service.get_session(session_id)
    assert restored["timer"]["remaining_ms"] == 75000


def test_complete_uses_authoritative_attempts_and_can_be_restored(voucher_service):
    session, _ = create_session(voucher_service)
    with pytest.raises(VoucherAPIError) as incomplete:
        voucher_service.complete_session(
            session["session_id"], {"basket_revision": 0}, "complete-early"
        )
    assert incomplete.value.code == "LEARNING_INCOMPLETE"

    for index, vendor in enumerate(session["vendors"]):
        reveal(voucher_service, session, vendor, f"reveal-{index}")
        solve_offer(
            voucher_service,
            session["session_id"],
            vendor["offer_instance_id"],
            f"solve-{index}",
        )
    completed, _ = voucher_service.complete_session(
        session["session_id"], {"basket_revision": 0}, "complete-final"
    )
    assert completed["session_status"] == "COMPLETED"
    assert completed["learning"]["rule_completed"] == 5
    assert completed["learning"]["price_completed"] == 5
    assert completed["shopping"]["vendor_target_completed"] is True
    assert "exact_spend_completed" not in completed["shopping"]
    restored, _ = voucher_service.get_session(session["session_id"])
    assert restored["session_status"] == "COMPLETED"
    assert restored["result"]["learning"] == completed["learning"]


def test_abandon_releases_active_session_constraint(voucher_service):
    first, _ = create_session(voucher_service)
    abandoned, _ = voucher_service.abandon_session(first["session_id"], {}, "abandon-1")
    assert abandoned["session_status"] == "ABANDONED"
    second, status = create_session(voucher_service, key="create-after-abandon")
    assert status == 201
    assert second["session_id"] != first["session_id"]


def test_session_dialogue_metadata_is_dynamic(voucher_service):
    session, _ = create_session(voucher_service)
    vendor = session["vendors"][0]
    offer = voucher_service.repository.fetch_one(
        "SELECT * FROM voucher_session_offers WHERE offer_instance_id = ?",
        (vendor["offer_instance_id"],),
    )
    base = {
        "dialogue": {
            "text": "static",
            "translation_HAN": "static",
            "translation_POJ": "static",
            "audio": "",
        },
        "options": [
            {
                "option_id": offer["confirm_option_id"],
                "events": [
                    {
                        "event_id": "static-event",
                        "event_type": "VOUCHER_OFFER_REVEALED",
                        "metadata": "{}",
                    }
                ],
            }
        ],
    }
    rendered = voucher_service.render_dialogue(
        session["session_id"], offer["dialogue_offer_node_id"], base
    )
    metadata = json.loads(rendered["options"][0]["events"][0]["metadata"])
    assert metadata == {
        "session_id": session["session_id"],
        "offer_instance_id": vendor["offer_instance_id"],
        "vendor_id": offer["vendor_id"],
        "offer_id": offer["offer_id"],
    }
    assert rendered["dialogue"]["audio"].startswith("/audio-clips/")

@pytest.mark.parametrize("difficulty,limit", [("easy", 3), ("medium", 2), ("hard", 1)])
def test_hint_levels_and_poj_are_independent_of_answers(voucher_service, difficulty, limit):
    service = voucher_service
    session, _ = create_session(service, difficulty)
    sid = session["session_id"]
    vendor = session["vendors"][0]
    offer, _ = reveal(service, session, vendor)
    first, second = [q["question_instance_id"] for q in offer["questions"][:2]]

    def event(key, kind, question=None, level=None):
        return service.record_event(sid, {
            "event_id": key, "event_type": kind, "offer_instance_id": offer["offer_instance_id"],
            "occurred_at": "2025-01-01T00:00:00Z",
            "metadata": {"question_instance_id": question, "hint_level": level},
        }, key)

    event("poj", "POJ_VIEWED")
    event("audio", "AUDIO_REPLAYED")
    with pytest.raises(VoucherAPIError):
        event("future", "HINT_REVEALED", second, 1)
    with pytest.raises(VoucherAPIError):
        event("skip", "HINT_REVEALED", first, 2)
    for level in range(1, limit + 1):
        key = f"hint-{level}"
        assert event(key, "HINT_REVEALED", first, level) == event(key, "HINT_REVEALED", first, level)
    assert event("duplicate", "HINT_REVEALED", first, limit)[0]["recorded"] is False
    with pytest.raises(VoucherAPIError):
        event("over-limit", "HINT_REVEALED", first, limit + 1)
    answer_current_question(service, sid, offer["offer_instance_id"], "first")
    event("next", "HINT_REVEALED", second, 1)
    usage = service.get_session(sid)[0]["help_usage"]
    assert usage["hint_levels"] == {first: limit, second: 1}
    assert usage["audio_replay_count"] == usage["poj_view_count"] == 1
    assert usage["english_support_vendor_count"] == 0
    assert session["supports_hint_events"] is True
    for index, stall in enumerate(session["vendors"]):
        if index:
            reveal(service, session, stall, key=f"open-{index}")
        solve_offer(service, sid, stall["offer_instance_id"], f"finish-{index}")
    result, _ = service.complete_session(sid, {"basket_revision": 0}, "done")
    assert result["learning"]["hint_vendor_count"] == 1
    assert result["learning"]["rule_first_try"] == 5


@pytest.mark.parametrize("opening,levels,target", [
    ("hard", ["hard", "hard", "medium", "easy", "easy"], 3),
    ("easy", ["easy", "hard", "medium", "hard", "medium"], 0),
])
def test_mixed_practice_preserves_offers_hints_basket_and_completion(voucher_service, opening, levels, target):
    svc = voucher_service
    session, _ = svc.create_session(dict(player_id="mixed", content_version="v1", difficulty=opening,
                                         practice_settings=True), "create")
    sid = session["session_id"]
    state = session["practice"]
    vendors = sorted(session["vendors"], key=lambda item: item["vendor_id"])
    before = svc.repository.fetch_all(
        "SELECT offer_instance_id, offer_id, price_variant, base_price_cents FROM voucher_session_offers ORDER BY offer_id"
    )
    core_ids = svc.repository.fetch_all(
        "SELECT question_instance_id FROM voucher_session_questions ORDER BY question_instance_id"
    )
    basket = None
    for i, (vendor, level) in enumerate(zip(vendors, levels)):
        oid = vendor["offer_instance_id"]
        if level != state["default_difficulty"]:
            body = {"difficulty": level, "expected_revision": state["revision"]}
            state, _ = svc.update_practice(sid, body, f"change-{i}")
            assert svc.update_practice(sid, body, f"change-{i}")[0] == state
            assert state["speed_bonus_eligible"] is False
        if i == 0:
            with pytest.raises(VoucherAPIError, match="Open this stall"):
                reveal(svc, session, vendor)
        body = {"expected_revision": state["revision"]}
        state, _ = svc.update_practice(sid, body, f"start-{i}", oid)
        assert svc.update_practice(sid, body, f"revisit-{i}", oid)[0] == state
        opened, _ = reveal(svc, session, vendor, f"reveal-{i}")
        assert len(opened["questions"]) == (3 if level == "hard" else 2)
        qid = opened["questions"][0]["question_instance_id"]
        cap = {"hard": 1, "medium": 2, "easy": 3}[level]
        for n in range(1, cap + 2):
            key = f"hint-{i}-{n}"
            event = {"event_id": key, "event_type": "HINT_REVEALED", "offer_instance_id": oid,
                     "occurred_at": "2025-01-01T00:00:00Z", "metadata": {"question_instance_id": qid, "hint_level": n}}
            if n <= cap:
                svc.record_event(sid, event, key)
            else:
                with pytest.raises(VoucherAPIError) as too_many:
                    svc.record_event(sid, event, key)
                assert too_many.value.code == "INVALID_HINT_LEVEL"
        if i == len(vendors) - 1:
            with pytest.raises(VoucherAPIError) as unfinished:
                svc.complete_session(sid, {"basket_revision": 1}, "incomplete")
            assert unfinished.value.code == "LEARNING_INCOMPLETE"
        solve_offer(svc, sid, oid, f"solve-{i}")
        if i == 0:
            basket, _ = svc.update_basket(sid, {"client_revision": 1, "items": [
                {"offer_instance_id": oid, "quantity": opened["bundle_size"]}]}, "basket")
        restored, _ = svc.get_session(sid)
        assert restored["basket"] == basket
        assert restored["help_usage"]["hint_levels"][qid] == cap
        assert restored["practice"]["revision"] == state["revision"]
        assert next(s for s in restored["practice"]["stalls"] if s["offer_instance_id"] == oid)["completed"]
    with pytest.raises(VoucherAPIError) as full:
        svc.update_practice(sid, {"difficulty": "hard", "expected_revision": state["revision"]}, "full")
    assert full.value.code == "ALL_STALLS_STARTED"
    assert svc.repository.fetch_all(
        "SELECT offer_instance_id, offer_id, price_variant, base_price_cents FROM voucher_session_offers ORDER BY offer_id"
    ) == before
    assert svc.repository.fetch_all(
        "SELECT question_instance_id FROM voucher_session_questions WHERE skill != 'TRANSFER' ORDER BY question_instance_id"
    ) == core_ids
    result, _ = svc.complete_session(sid, {"basket_revision": 1}, "finish")
    assert result["learning"]["transfer_completed"] == result["learning"]["transfer_required"] == 2
    assert result["learning"]["rule_completed"] == result["learning"]["price_completed"] == 5
    assert result["shopping"]["vendor_target"] == target
    assert not result["shopping"]["speed_bonus_completed"]


def test_practice_change_races_greeting_and_never_restarts_timer(voucher_service):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    svc = voucher_service
    session, _ = svc.create_session(dict(player_id="race", difficulty="hard", content_version="v1",
                                         practice_settings=True), "create")
    sid = session["session_id"]
    oid = session["vendors"][0]["offer_instance_id"]
    barrier = Barrier(2)

    def submit(opening):
        barrier.wait()
        try:
            return svc.update_practice(sid, {"expected_revision": 0, "difficulty": "medium"},
                                       "start" if opening else "switch", oid if opening else None)[0]
        except VoucherAPIError as error:
            assert error.code == "STALE_PRACTICE_REVISION"
            assert error.details["practice"]["revision"] == 1
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        start, switch = list(pool.map(submit, (True, False)))
    assert (start is None) != (switch is None)
    if start:
        svc.update_practice(sid, {"expected_revision": 1, "difficulty": "medium"}, "switch")
    else:
        svc.update_practice(sid, {"expected_revision": 1, "difficulty": "medium"}, "start", oid)
    state, _ = svc.update_practice(sid, {"expected_revision": 2, "difficulty": "hard"}, "switch-back")
    assert not state["speed_bonus_eligible"]
    assert next(s for s in state["stalls"] if s["offer_instance_id"] == oid)["locked_difficulty"] == (
        "hard" if start else "medium")
    svc.record_event(sid, {"event_id": "late", "event_type": "TIMER_CHECKPOINT",
                          "occurred_at": "2025-01-01T00:00:00Z", "metadata": {"remaining_ms": 90000}}, "late")
    assert svc.get_session(sid)[0]["timer"]["remaining_ms"] == 0


def test_preexisting_session_survives_practice_migration(tmp_path):
    from voucher_adventure.repository import SQLiteVoucherSessionRepository

    path = str(tmp_path / "migrated.db")
    migrations = create_voucher_repository(sqlite_path=str(tmp_path / "schema.db")).migrations
    old = SQLiteVoucherSessionRepository(path, migrations[:2])
    with old.transaction() as tx:
        tx.execute("""INSERT INTO voucher_sessions(session_id, player_id, content_version, difficulty, seed, status,
                      identity_mode, created_at, updated_at, expires_at, timer_state, basket_revision)
                      VALUES ('legacy','old','v1','hard',42,'ACTIVE','MVP','2025','2025','2099','RUNNING',3)""")
    updated = VoucherAdventureService(SQLiteVoucherSessionRepository(path, migrations))
    restored = updated.get_session("legacy")[0]
    assert "practice" not in restored and restored["difficulty"] == "hard"
    assert restored["basket"]["client_revision"] == 3
    with pytest.raises(VoucherAPIError) as fixed:
        updated.update_practice("legacy", {"expected_revision": 0, "difficulty": "easy"}, "switch")
    assert fixed.value.code == "FIXED_DIFFICULTY"

def test_unfinished_switch_preserves_history_and_unlocks_purchase(voucher_service):
    svc = voucher_service
    session, _ = svc.create_session(dict(player_id="unfinished", content_version="v1", difficulty="easy",
                                         practice_settings=True), "create")
    sid = session["session_id"]
    state = session["practice"]
    vendors = session["vendors"]

    def start(i):
        nonlocal state
        oid = vendors[i]["offer_instance_id"]
        state, _ = svc.update_practice(sid, {"expected_revision": state["revision"]}, f"start{i}", oid)
        return oid

    def change(target, count, key):
        nonlocal state
        body = {"scope": "unfinished", "difficulty": target, "expected_affected": count,
                "expected_revision": state["revision"]}
        state, _ = svc.update_practice(sid, body, key)
        assert svc.update_practice(sid, body, key)[0] == state

    def stall(i):
        return next(row for row in state["stalls"] if row["offer_instance_id"] == vendors[i]["offer_instance_id"])

    def hint(oid, qid, level):
        key = f"hint-{qid}-{level}"
        return svc.record_event(sid, dict(event_id=key, event_type="HINT_REVEALED", offer_instance_id=oid,
                                occurred_at="2026-01-01T00:00:00Z",
                                metadata=dict(question_instance_id=qid, hint_level=level)), key)

    done = start(0)
    reveal(svc, session, vendors[0], "first")
    solve_offer(svc, sid, done, "done")
    active = start(1)
    opened, _ = reveal(svc, session, vendors[1], "second")
    answer_current_question(svc, sid, active, "core-1")
    qid = opened["questions"][1]["question_instance_id"]
    for n in (1, 2, 3):
        hint(active, qid, n)
    for i in (2, 3, 4):
        start(i)  # All five greetings already opened.
    change("hard", 4, "up")
    assert stall(0)["completed"] and stall(0)["locked_difficulty"] == "easy"
    assert stall(2)["locked_difficulty"] == "hard" and "offer" not in stall(2)
    questions = stall(1)["offer"]["questions"]
    assert len(questions) == 3 and questions[0]["completed"] and questions[1]["question_instance_id"] == qid
    transfer = questions[2]["question_instance_id"]
    assert svc.get_session(sid)[0]["help_usage"]["hint_levels"][qid] == 3
    change("medium", 4, "down-before-transfer")
    assert len(stall(1)["offer"]["questions"]) == 2 and not stall(1)["completed"]
    change("hard", 4, "back-to-hard")
    assert stall(1)["offer"]["questions"][2]["question_instance_id"] == transfer
    answer_current_question(svc, sid, active, "core-2")
    answer = svc.repository.fetch_one("SELECT correct_answer FROM voucher_session_questions WHERE question_instance_id=?",
                                      (transfer,))["correct_answer"]
    wrong = dict(session_id=sid, question_instance_id=transfer, answer=answer+1,
                 answer_unit="MONEY_CENTS", attempt_number=1)
    svc.submit_attempt(wrong, "wrong-transfer")
    hint(active, transfer, 1)
    change("easy", 4, "skip")
    assert stall(1)["completed"] and stall(1)["offer"]["offer_resolved"]
    assert stall(1)["locked_difficulty"] == "easy" and len(stall(1)["offer"]["questions"]) == 2
    basket, _ = svc.update_basket(sid, {"client_revision": 1, "items": [
        {"offer_instance_id": active, "quantity": opened["bundle_size"]}]}, "buy")
    assert basket["spent_cents"] == stall(1)["offer"]["offer_resolved"]["bundle_price_cents"]
    with pytest.raises(VoucherAPIError):
        svc.submit_attempt(dict(wrong, answer=answer, attempt_number=2), "waived-transfer")
    for i in (2, 3, 4):
        offer, _ = reveal(svc, session, vendors[i], f"last-{i}")
        assert len(offer["questions"]) == 2
        for _ in range(2):
            answer_current_question(svc, sid, vendors[i]["offer_instance_id"], f"final-{i}")
    result, _ = svc.complete_session(sid, {"basket_revision": 1}, "finish")
    assert result["learning"]["transfer_required"] == result["learning"]["transfer_completed"] == 0
    assert result["learning"]["rule_completed"] == result["learning"]["price_completed"] == 5
    restored, _ = svc.get_session(sid)
    assert restored["help_usage"]["hint_levels"][transfer] == 1
    assert any(a["question_instance_id"] == transfer and not a["correct"] for a in restored["attempts"])
