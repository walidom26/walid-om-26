"""Viewer-scoped friend and gang relationship payload tests."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "social-nameplates.db")
os.environ["JWT_SECRET"] = "test-social-nameplates-secret-000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from app.main import app, SessionLocal, Account, Friendship, load_social_context, LiveWorld

client = TestClient(app)


def _register(email, name):
    response = client.post("/auth/register", json={
        "email": email,
        "password": "SocialPass!123",
        "display_name": name,
    })
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        return db.scalar(select(Account).where(Account.email == email)).id


def test_friendship_is_viewer_specific_and_requires_accepted_status():
    viewer = _register("viewer@social.test", "Viewer")
    friend = _register("friend@social.test", "Friend")
    pending = _register("pending@social.test", "Pending")
    with SessionLocal() as db:
        db.add(Friendship(requester_id=viewer, addressee_id=friend, status="accepted"))
        db.add(Friendship(requester_id=viewer, addressee_id=pending, status="pending"))
        db.commit()
        viewer_context = load_social_context(db, viewer)
        friend_context = load_social_context(db, friend)
        pending_context = load_social_context(db, pending)
    assert friend in viewer_context["friend_ids"]
    assert pending not in viewer_context["friend_ids"]
    assert viewer in friend_context["friend_ids"]
    assert viewer not in pending_context["friend_ids"]


def test_gang_relation_is_symmetric_and_neutral_by_default():
    leader_a = _register("gang-a@social.test", "GangA")
    leader_b = _register("gang-b@social.test", "GangB")
    with SessionLocal() as db:
        gang_a = db.execute(text(
            "INSERT INTO v24_gangs(name,tag,owner_account_id,headquarters_key,created_at) "
            "VALUES('Social Crew A','SCA',:aid,'safehouse_test',1) RETURNING id"
        ), {"aid": leader_a}).scalar_one()
        gang_b = db.execute(text(
            "INSERT INTO v24_gangs(name,tag,owner_account_id,headquarters_key,created_at) "
            "VALUES('Social Crew B','SCB',:aid,'safehouse_test',1) RETURNING id"
        ), {"aid": leader_b}).scalar_one()
        db.execute(text(
            "INSERT INTO v24_gang_members(gang_id,account_id,rank,joined_at,active) "
            "VALUES(:g,:a,'leader',1,1)"
        ), {"g": gang_a, "a": leader_a})
        db.execute(text(
            "INSERT INTO v24_gang_members(gang_id,account_id,rank,joined_at,active) "
            "VALUES(:g,:a,'leader',1,1)"
        ), {"g": gang_b, "a": leader_b})
        low, high = sorted((gang_a, gang_b))
        db.execute(text(
            "INSERT INTO v24_gang_relations(gang_low_id,gang_high_id,relation,updated_by,updated_at) "
            "VALUES(:lo,:hi,'enemy',:actor,1)"
        ), {"lo": low, "hi": high, "actor": leader_a})
        db.commit()
        context_a = load_social_context(db, leader_a)
        context_b = load_social_context(db, leader_b)
        context_neutral = {"friend_ids": set(), "gang_relations": {}}
    world = LiveWorld()
    avatar_a = {"gang_id": gang_a, "gang_name": "Social Crew A"}
    avatar_b = {"gang_id": gang_b, "gang_name": "Social Crew B"}
    assert world.personalize_avatar({"social": context_a}, leader_b, avatar_b)["gang_relation"] == "enemy"
    assert world.personalize_avatar({"social": context_b}, leader_a, avatar_a)["gang_relation"] == "enemy"
    assert world.personalize_avatar({"social": context_neutral}, leader_b, avatar_b)["gang_relation"] == "neutral"



def test_friend_block_table_is_directional_and_detects_either_direction():
    from app.main import friend_is_blocked, friend_is_accepted
    first = _register("block-a@social.test", "BlockA")
    second = _register("block-b@social.test", "BlockB")
    with SessionLocal() as db:
        db.add(Friendship(requester_id=first, addressee_id=second, status="accepted"))
        db.execute(text(
            "INSERT INTO v24_friend_blocks(blocker_id,blocked_id,created_at) VALUES(:a,:b,1)"
        ), {"a": first, "b": second})
        db.commit()
        assert friend_is_blocked(db, first, second)
        assert friend_is_blocked(db, second, first)
        assert not friend_is_blocked(db, first, first + 999)
        assert friend_is_accepted(db, first, second)
