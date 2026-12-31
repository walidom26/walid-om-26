"""V73 gang HQ allocation, private routing, activities, store and daily reward tests."""
import os
import tempfile
import time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
from datetime import datetime, timezone, timedelta

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v73_gangs.db")
os.environ["JWT_SECRET"] = "test-only-v73-gang-hq-secret"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal
client = TestClient(app)


def register(email, name):
    r = client.post("/auth/register", json={"email": email, "password": "StrongPass!123", "display_name": name})
    assert r.status_code == 200, r.text
    return r.json()["account_id"], {"Authorization": "Bearer " + r.json()["access_token"]}


def create_gang(suffix):
    aid, headers = register(f"v73-{suffix}@test.invalid", "Gang leader")
    r = client.post("/v24/gangs", headers=headers, json={"name": f"V73 Gang {suffix}", "tag": ("G" + suffix.upper())[:8]})
    assert r.status_code == 200, r.text
    return aid, headers


def test_hq_single_door_routes_member_to_private_room_and_room_is_stable():
    _, headers = create_gang("one")
    first = client.post("/v73/gangs/hq/enter", headers=headers)
    assert first.status_code == 200, first.text
    dest = first.json()["destination"]
    assert 1 <= dest["hq_no"] <= 6 and 1 <= dest["room_no"] <= 6
    assert dest["entry"] == "single_door_auto_route" and dest["combat_enabled"] is False
    second = client.post("/v73/gangs/hq/enter", headers=headers)
    assert second.json()["destination"]["interior_scene"] == dest["interior_scene"]


def test_training_and_activity_rewards_are_server_timed_and_single_claim():
    account_id, headers = create_gang("two")
    remote_start = client.post("/v73/gangs/training/start", headers=headers)
    assert remote_start.status_code == 403, remote_start.text
    entered = client.post("/v73/gangs/hq/enter", headers=headers)
    assert entered.status_code == 200, entered.text
    started = client.post("/v73/gangs/training/start", headers=headers)
    assert started.status_code == 200, started.text
    old_tid = started.json()["training_id"]
    too_early = client.post(f"/v73/gangs/training/{old_tid}/complete", headers=headers)
    assert too_early.status_code == 409

    # Re-entry creates a new server session; a training run cannot be carried
    # into the new visit and cannot block a fresh attempt.
    reentered = client.post("/v73/gangs/hq/enter", headers=headers)
    assert reentered.status_code == 200, reentered.text
    stale_completion = client.post(f"/v73/gangs/training/{old_tid}/complete", headers=headers)
    assert stale_completion.status_code == 409, stale_completion.text
    fresh = client.post("/v73/gangs/training/start", headers=headers)
    assert fresh.status_code == 200, fresh.text
    tid = fresh.json()["training_id"]
    assert tid != old_tid
    with SessionLocal() as db:
        old_run = db.execute(__import__("sqlalchemy").text(
            "SELECT completed_at,score,reward_claimed FROM v73_gang_training WHERE id=:i"
        ), {"i": old_tid}).mappings().one()
        assert old_run["completed_at"] is not None
        assert old_run["score"] == 0
        assert old_run["reward_claimed"] == 1
        backdated = int(time.time()) - 600
        db.execute(__import__("sqlalchemy").text("""UPDATE v73_gang_training
            SET started_at=:t WHERE id=:i"""), {"i": tid, "t": backdated})
        db.commit()
    done = client.post(f"/v73/gangs/training/{tid}/complete", headers=headers)
    assert done.status_code == 200 and done.json()["influence_earned"] == 10
    assert done.json()["score"] == 10 and done.json()["score_type"] == "attendance"
    assert done.json()["score_basis"] == "fixed_session_completion_pending_engine_verified_hits"
    with SessionLocal() as db:
        training_ledger = db.execute(__import__("sqlalchemy").text("""SELECT currency,delta,reason
            FROM v73_gang_ledger WHERE gang_id=(SELECT gang_id FROM v73_gang_training WHERE id=:i)
              AND account_id=:a AND reason=:r"""),
            {"i": tid, "a": account_id, "r": f"training_attendance:{tid}"}).mappings().all()
        assert [dict(row) for row in training_ledger] == [
            {"currency": "influence", "delta": 10, "reason": f"training_attendance:{tid}"}
        ]
    again = client.post(f"/v73/gangs/training/{tid}/complete", headers=headers)
    assert again.status_code == 409
    start = client.post("/v73/gangs/activities/start", headers=headers, json={"activity_key":"resources"})
    aid = start.json()["activity_id"]
    restored = client.get("/v73/gangs/activities/active", headers=headers)
    assert restored.status_code == 200 and restored.json()["active"] is True
    assert len(restored.json()["objectives"]) == 3
    early = client.post(f"/v73/gangs/activities/{aid}/complete", headers=headers)
    assert early.status_code == 409
    with SessionLocal() as db:
        db.execute(__import__("sqlalchemy").text("UPDATE v73_gang_activities SET started_at=started_at-70 WHERE id=:i"), {"i": aid})
        db.commit()
    blocked_without_objectives = client.post(f"/v73/gangs/activities/{aid}/complete", headers=headers)
    assert blocked_without_objectives.status_code == 409
    first_objective = start.json()["objectives"][0]
    with SessionLocal() as db:
        db.execute(__import__("sqlalchemy").text("""INSERT INTO player_states
            (account_id,x,y,z,heading,updated_at) VALUES(:a,0,0.15,0,0,:t)
            ON CONFLICT(account_id) DO UPDATE SET x=0,y=0.15,z=0,updated_at=:t"""),
            {"a": account_id, "t": datetime.now(timezone.utc)})
        db.commit()
    wrong_location = client.post(
        f"/v73/gangs/activities/{aid}/objectives/{first_objective['key']}/complete", headers=headers)
    assert wrong_location.status_code == 403

    # A stale position snapshot must never be accepted as proof of presence.
    with SessionLocal() as db:
        db.execute(__import__("sqlalchemy").text("""UPDATE player_states SET x=:x,z=:z,updated_at=:t
            WHERE account_id=:a"""), {"a": account_id, "x": first_objective["target_x"],
            "z": first_objective["target_z"], "t": datetime.now(timezone.utc) - timedelta(seconds=60)})
        db.commit()
    stale_position = client.post(
        f"/v73/gangs/activities/{aid}/objectives/{first_objective['key']}/complete", headers=headers)
    assert stale_position.status_code == 409

    for index, objective in enumerate(start.json()["objectives"]):
        with SessionLocal() as db:
            db.execute(__import__("sqlalchemy").text("""INSERT INTO player_states
                (account_id,x,y,z,heading,updated_at) VALUES(:a,:x,0.15,:z,0,:t)
                ON CONFLICT(account_id) DO UPDATE SET x=:x,y=0.15,z=:z,updated_at=:t"""),
                {"a": account_id, "x": objective["target_x"], "z": objective["target_z"], "t": datetime.now(timezone.utc)})
            if index > 0:
                # First try immediately after the prior objective: the server must rate-limit it.
                db.commit()
            else:
                db.commit()
        if index == 1:
            blocked_fast = client.post(
                f"/v73/gangs/activities/{aid}/objectives/{objective['key']}/complete", headers=headers)
            assert blocked_fast.status_code == 409
        if index > 0:
            with SessionLocal() as db:
                db.execute(__import__("sqlalchemy").text("""UPDATE v73_gang_activity_objectives
                    SET completed_at=:t WHERE activity_id=:a AND order_index=:o"""),
                    {"a": aid, "o": index, "t": int(__import__("time").time()) - 60})
                db.commit()
        verified = client.post(f"/v73/gangs/activities/{aid}/objectives/{objective['key']}/complete", headers=headers)
        assert verified.status_code == 200, verified.text
        assert verified.json()["position_max_age_seconds"] == 15
    with SessionLocal() as db:
        snapshots = db.execute(__import__("sqlalchemy").text("""SELECT COUNT(*) FROM v75_gang_objective_snapshots
            WHERE activity_id=:a AND account_id=:u"""), {"a": aid, "u": account_id}).scalar_one()
        assert snapshots == 3
    complete = client.post(f"/v73/gangs/activities/{aid}/complete", headers=headers)
    assert complete.status_code == 200 and complete.json()["rewards"]["diamonds"] == 1
    with SessionLocal() as db:
        activity_ledger = db.execute(__import__("sqlalchemy").text("""SELECT currency,delta,reason
            FROM v73_gang_ledger WHERE gang_id=(SELECT gang_id FROM v73_gang_activities WHERE id=:i)
              AND account_id=:a AND reason LIKE :prefix ORDER BY currency"""),
            {"i": aid, "a": account_id, "prefix": f"activity:%:{aid}"}).mappings().all()
        assert {row["currency"]: int(row["delta"]) for row in activity_ledger} == {
            "cash": 300, "diamonds": 1, "influence": 55
        }
    duplicate = client.post(f"/v73/gangs/activities/{aid}/complete", headers=headers)
    assert duplicate.status_code == 404


def test_store_spend_requires_funds_and_daily_reward_is_24_hour_limited():
    account_id, headers = create_gang("three")
    denied = client.post("/v81/gangs/store/purchase", headers=headers, json={"item_key":"gang_outfit"})
    assert denied.status_code == 409
    first = client.post("/v73/gangs/daily/claim", headers=headers)
    assert first.status_code == 200
    with SessionLocal() as db:
        daily_ledger = db.execute(__import__("sqlalchemy").text("""SELECT currency,delta
            FROM v73_gang_ledger WHERE gang_id=(SELECT gang_id FROM v24_gang_members
                WHERE account_id=:a AND active=1) AND reason='daily_gang_claim'"""),
            {"a": account_id}).mappings().all()
        assert {row["currency"]: int(row["delta"]) for row in daily_ledger} == {
            "cash": first.json()["rewards"]["cash"],
            "diamonds": first.json()["rewards"]["diamonds"],
            "influence": first.json()["rewards"]["influence"]
        }
    second = client.post("/v73/gangs/daily/claim", headers=headers)
    assert second.status_code == 409


def test_private_room_capacity_is_exactly_36():
    catalog = client.get("/v73/gangs/catalog")
    assert catalog.status_code == 200
    assert catalog.json()["headquarters_count"] == 6
    assert catalog.json()["rooms_per_headquarters"] == 6
    assert catalog.json()["total_private_rooms"] == 36
    integrity = catalog.json()["activity_integrity"]
    assert integrity["position_max_age_seconds"] == 15
    assert integrity["first_objective_min_seconds"] == 8
    assert integrity["max_travel_speed_mps"] == 9.0
    assert integrity["interaction_seconds"] == 4
    assert integrity["ordered_objectives"] is True


def test_six_rank_labels_keep_legacy_officer_permissions_compatible():
    leader_id, leader = create_gang("four")
    member_id, member = register("v73-member-four@test.invalid", "Gang member")
    invited = client.post("/v80/gangs/invites", headers=leader, json={"account_id": member_id})
    assert invited.status_code == 200, invited.text
    invite_id = client.get("/v80/gangs/invites", headers=member).json()["invites"][0]["id"]
    accepted = client.post("/v80/gangs/invites/accept", headers=member, json={"invite_id": invite_id})
    assert accepted.status_code == 200, accepted.text
    changed = client.post("/v80/gangs/members/rank", headers=leader,
                          json={"account_id": member_id, "rank": "coordinator"})
    assert changed.status_code == 200, changed.text
    state = client.get("/v73/gangs/hq", headers=member)
    assert state.status_code == 200 and state.json()["rank"] == "coordinator"
    assert next(m for m in state.json()["members"] if m["account_id"] == member_id)["rank"] == "coordinator"
    with SessionLocal() as db:
        rank = db.execute(__import__("sqlalchemy").text(
            "SELECT rank FROM v24_gang_members WHERE account_id=:a"), {"a": member_id}).scalar_one()
        assert rank == "officer"


def test_deputy_cannot_change_another_deputy_or_appoint_a_deputy():
    _, leader_headers = create_gang("rank-guard")
    member_data = []
    for suffix in ("rank-deputy-a", "rank-deputy-b", "rank-member"):
        member_id, member_headers = register(f"v73-{suffix}@test.invalid", suffix)
        invited = client.post("/v80/gangs/invites", headers=leader_headers,
            json={"account_id": member_id})
        assert invited.status_code == 200, invited.text
        invite_id = client.get("/v80/gangs/invites", headers=member_headers).json()["invites"][0]["id"]
        accepted = client.post("/v80/gangs/invites/accept", headers=member_headers,
            json={"invite_id": invite_id})
        assert accepted.status_code == 200, accepted.text
        member_data.append((member_id, member_headers))

    deputy_a, deputy_a_headers = member_data[0]
    deputy_b, _ = member_data[1]
    ordinary_member, _ = member_data[2]
    for account_id in (deputy_a, deputy_b):
        promoted = client.post("/v80/gangs/members/rank", headers=leader_headers,
            json={"account_id": account_id, "rank": "deputy"})
        assert promoted.status_code == 200, promoted.text

    demote_peer = client.post("/v80/gangs/members/rank", headers=deputy_a_headers,
        json={"account_id": deputy_b, "rank": "captain"})
    appoint_peer = client.post("/v80/gangs/members/rank", headers=deputy_a_headers,
        json={"account_id": ordinary_member, "rank": "deputy"})
    change_self = client.post("/v80/gangs/members/rank", headers=deputy_a_headers,
        json={"account_id": deputy_a, "rank": "captain"})
    assert demote_peer.status_code == 403
    assert appoint_peer.status_code == 403
    assert change_self.status_code == 403

    with SessionLocal() as db:
        ranks = db.execute(__import__("sqlalchemy").text("""SELECT account_id,rank_key
            FROM v73_gang_rank_assignments WHERE account_id IN (:a,:b,:m)"""),
            {"a": deputy_a, "b": deputy_b, "m": ordinary_member}).mappings().all()
    assert {int(row["account_id"]): row["rank_key"] for row in ranks} == {
        deputy_a: "deputy", deputy_b: "deputy"
    }


def test_thirty_seventh_gang_cannot_be_assigned_a_private_room():
    account_id, headers = create_gang("capacity")
    with SessionLocal() as db:
        now = 1_800_000_000
        server_id = db.execute(__import__("sqlalchemy").text(
            "SELECT server_id FROM accounts WHERE id=:a"
        ), {"a": account_id}).scalar_one()
        occupied_rows = db.execute(__import__("sqlalchemy").text(
            "SELECT hq_no,room_no FROM v73_gang_hq_slots_v2 WHERE server_id=:server"
        ), {"server": server_id}).all()
        occupied = {(int(row[0]), int(row[1])) for row in occupied_rows}
        available = [(hq, room) for hq in range(1, 7) for room in range(1, 7)
                     if (hq, room) not in occupied]
        assert len(available) >= 36 - len(occupied)
        db.execute(__import__("sqlalchemy").text(
            "INSERT INTO v73_gang_hq_slots_v2(gang_id,server_id,hq_no,room_no,assigned_at) VALUES(:g,:server,:h,:r,:t)"
        ), [{"g": 90000 + i, "server": server_id, "h": slot[0], "r": slot[1], "t": now}
            for i, slot in enumerate(available[:36 - len(occupied)])])
        db.commit()
    denied = client.post("/v73/gangs/hq/enter", headers=headers)
    assert denied.status_code == 409
    # Release synthetic capacity rows so later tests can exercise real HQ entry.
    with SessionLocal() as db:
        db.execute(__import__("sqlalchemy").text(
            "DELETE FROM v73_gang_hq_slots_v2 WHERE gang_id>=90000"
        ))
        db.commit()


def test_vault_deposit_store_purchase_and_direct_withdrawal_is_disabled():
    _, headers = create_gang("wallet")
    deposit = client.post("/v73/gangs/vault/deposit", headers=headers, json={"amount": 2000})
    assert deposit.status_code == 200, deposit.text
    assert deposit.json()["personal_cash"] == 500
    purchase = client.post("/v81/gangs/store/purchase", headers=headers,
                           json={"item_key": "gang_outfit", "quantity": 1})
    assert purchase.status_code == 200, purchase.text
    assert purchase.json()["charged"]["cash"] == 1200
    withdraw = client.post("/v73/gangs/vault/withdraw", headers=headers, json={"amount": 500})
    assert withdraw.status_code == 410, withdraw.text
    assert "V79 treasury request" in withdraw.json()["detail"]


def test_gang_training_ui_does_not_claim_unverified_aim_scoring():
    dashboard = (ROOT / "scripts/systems/gang_hq_dashboard.gd").read_text(encoding="utf-8")
    assert "إنهاء الجلسة (نقاط حضور)" in dashboard
    assert "ليست تقييماً لدقة التصويب" in dashboard
    assert "تقييم التصويب الفعلي يحتاج ربط أحداث إصابة موثوقة" in dashboard

def test_vault_deposit_retries_are_idempotent_and_cannot_reuse_key_with_new_amount():
    account_id, headers = create_gang("idempotent-vault")
    request_id = "a" * 32
    first = client.post("/v73/gangs/vault/deposit", headers=headers,
                        json={"amount": 1200, "request_id": request_id})
    assert first.status_code == 200, first.text
    assert first.json()["duplicate"] is False
    retry = client.post("/v73/gangs/vault/deposit", headers=headers,
                        json={"amount": 1200, "request_id": request_id})
    assert retry.status_code == 200, retry.text
    assert retry.json()["duplicate"] is True
    assert retry.json()["personal_cash"] == first.json()["personal_cash"]
    assert retry.json()["gang_cash"] == first.json()["gang_cash"]
    mismatch = client.post("/v73/gangs/vault/deposit", headers=headers,
                           json={"amount": 1100, "request_id": request_id})
    assert mismatch.status_code == 409
    with SessionLocal() as db:
        ledger_count = db.execute(__import__("sqlalchemy").text("""SELECT COUNT(*) FROM v73_gang_ledger
            WHERE account_id=:a AND reason='vault_deposit'"""), {"a": account_id}).scalar_one()
        request_count = db.execute(__import__("sqlalchemy").text("""SELECT COUNT(*) FROM v73_gang_vault_deposit_requests
            WHERE account_id=:a AND request_id=:r"""), {"a": account_id, "r": request_id}).scalar_one()
    assert ledger_count == 1
    assert request_count == 1
