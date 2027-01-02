"""V79 treasury request approval, authorization, balance and audit regression tests."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v79_treasury.db")
os.environ["JWT_SECRET"] = "test-only-v79-gang-treasury-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal, _AUTH_HITS, _AUTH_LOCK

client = TestClient(app)
_case_number = 0


def register(email, name):
    r = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert r.status_code == 200, r.text
    return int(r.json()["account_id"]), {"Authorization": "Bearer " + r.json()["access_token"]}


def setup_gang():
    global _case_number
    # Isolate treasury tests from the shared per-IP authentication throttle.
    with _AUTH_LOCK:
        _AUTH_HITS.clear()
    _case_number += 1
    suffix = str(_case_number)
    leader_id, leader_headers = register(f"v79-leader-{suffix}@test.invalid", "V79 Leader")
    created = client.post("/v24/gangs", headers=leader_headers,
        json={"name": f"V79 Treasury Gang {suffix}", "tag": f"V79T{suffix}"[:8]})
    assert created.status_code == 200, created.text
    with SessionLocal() as db:
        gang_id = int(db.execute(text(
            "SELECT gang_id FROM v24_gang_members WHERE account_id=:a AND active=1"
        ), {"a": leader_id}).scalar_one())
    member_id, member_headers = register(f"v79-member-{suffix}@test.invalid", "V79 Member")
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v24_gang_members
            (gang_id,account_id,rank,active,joined_at)
            VALUES(:g,:a,'member',1,0)"""), {"g": gang_id, "a": member_id})
        db.execute(text("""INSERT INTO v73_gang_economy
            (gang_id,cash,diamonds,influence,room_level,store_level,vault_level,updated_at)
            VALUES(:g,250000,0,0,1,1,1,0)
            ON CONFLICT(gang_id) DO UPDATE SET cash=250000"""), {"g": gang_id})
        db.execute(text("UPDATE profiles SET cash=0 WHERE account_id=:a"), {"a": member_id})
        db.commit()
    return gang_id, leader_id, leader_headers, member_id, member_headers


def test_member_can_request_but_only_other_leadership_can_pay_once():
    gang_id, leader_id, leader_headers, member_id, member_headers = setup_gang()
    request = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 75000, "reason": "شراء معدات صيانة للمقر"})
    assert request.status_code == 200, request.text
    request_id = request.json()["request_id"]

    self_approval = client.post("/v79/gangs/treasury/approve", headers=member_headers,
        json={"request_id": request_id})
    assert self_approval.status_code == 403

    paid = client.post("/v79/gangs/treasury/approve", headers=leader_headers,
        json={"request_id": request_id})
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "approved"
    assert paid.json()["amount"] == 75000
    assert paid.json()["treasury_cash"] == 175000

    repeated = client.post("/v79/gangs/treasury/approve", headers=leader_headers,
        json={"request_id": request_id})
    assert repeated.status_code == 409

    with SessionLocal() as db:
        personal = db.execute(text("SELECT cash FROM profiles WHERE account_id=:a"),
                              {"a": member_id}).scalar_one()
        treasury = db.execute(text("SELECT cash FROM v73_gang_economy WHERE gang_id=:g"),
                              {"g": gang_id}).scalar_one()
        rows = db.execute(text("""SELECT reason,delta FROM v73_gang_ledger
            WHERE gang_id=:g ORDER BY id"""), {"g": gang_id}).mappings().all()
        wallet_rows = db.execute(text("""SELECT amount,kind,reason FROM wallet_transactions
            WHERE account_id=:a ORDER BY id"""), {"a": member_id}).mappings().all()
    assert int(personal) == 75000
    assert int(treasury) == 175000
    assert any(x["reason"] == "approved_treasury_withdrawal" and x["delta"] == -75000 for x in rows)
    assert len(wallet_rows) == 1
    assert int(wallet_rows[0]["amount"]) == 75000
    assert wallet_rows[0]["kind"] == "gang_treasury_withdrawal"
    assert "V79 gang treasury withdrawal request" in wallet_rows[0]["reason"]


def test_pending_treasury_request_survives_leadership_transfer():
    gang_id, old_leader_id, old_leader, new_leader_id, new_leader = setup_gang()
    with SessionLocal() as db:
        starting_cash = db.execute(text("SELECT cash FROM profiles WHERE account_id=:a"),
            {"a": old_leader_id}).scalar_one()
    request = client.post("/v79/gangs/treasury/requests", headers=old_leader,
        json={"amount": 40000, "reason": "شراء معدات اتصال للفريق"})
    assert request.status_code == 200, request.text

    transferred = client.post("/v80/gangs/leadership/transfer", headers=old_leader,
        json={"account_id": new_leader_id,
              "reason": "تسليم القيادة بعد اتفاق أعضاء العصابة"})
    assert transferred.status_code == 200, transferred.text

    # New leader can approve an outstanding request from the former leader.
    paid = client.post("/v79/gangs/treasury/approve", headers=new_leader,
        json={"request_id": request.json()["request_id"]})
    assert paid.status_code == 200, paid.text
    assert paid.json()["treasury_cash"] == 210000

    # The previous leader remains a deputy, but cannot approve their own request.
    self_approval = client.post("/v79/gangs/treasury/approve", headers=old_leader,
        json={"request_id": request.json()["request_id"]})
    assert self_approval.status_code == 403

    with SessionLocal() as db:
        owner = db.execute(text("SELECT owner_account_id FROM v24_gangs WHERE id=:g"),
            {"g": gang_id}).scalar_one()
        former_leader_cash = db.execute(text("SELECT cash FROM profiles WHERE account_id=:a"),
            {"a": old_leader_id}).scalar_one()
        treasury = db.execute(text("SELECT cash FROM v73_gang_economy WHERE gang_id=:g"),
            {"g": gang_id}).scalar_one()
    assert owner == new_leader_id
    assert former_leader_cash == starting_cash + 40000
    assert treasury == 210000


def test_unauthorized_approval_insufficient_funds_and_cancel():
    _, _, leader_headers, member_id, member_headers = setup_gang()
    request = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 300000, "reason": "شراء مركبة خدمة للمقر"})
    request_id = request.json()["request_id"]

    poor_funds = client.post("/v79/gangs/treasury/approve", headers=leader_headers,
        json={"request_id": request_id})
    assert poor_funds.status_code == 409

    # A failed payout must roll back the temporary processing claim and preserve the treasury.
    still_pending = client.get("/v79/gangs/treasury/requests", headers=leader_headers)
    assert still_pending.status_code == 200
    failed_item = next(x for x in still_pending.json()["requests"] if x["id"] == request_id)
    assert failed_item["status"] == "pending"
    assert still_pending.json()["treasury_cash"] == 250000
    with SessionLocal() as db:
        unchanged_cash = db.execute(text(
            "SELECT cash FROM profiles WHERE account_id=:a"
        ), {"a": member_id}).scalar_one()
        failed_wallet_entries = db.execute(text(
            "SELECT COUNT(*) FROM wallet_transactions WHERE account_id=:a"
        ), {"a": member_id}).scalar_one()
    assert int(unchanged_cash) == 0
    assert int(failed_wallet_entries) == 0

    cancelled = client.post("/v79/gangs/treasury/cancel", headers=member_headers,
        json={"request_id": request_id})
    assert cancelled.status_code == 200
    again = client.post("/v79/gangs/treasury/approve", headers=leader_headers,
        json={"request_id": request_id})
    assert again.status_code == 409

    second = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 10000, "reason": "تجهيز غرفة الاجتماعات"})
    second_id = second.json()["request_id"]
    self_reject = client.post("/v79/gangs/treasury/reject", headers=member_headers,
        json={"request_id": second_id})
    assert self_reject.status_code == 403
    rejected = client.post("/v79/gangs/treasury/reject", headers=leader_headers,
        json={"request_id": second_id})
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    rejected_approval = client.post("/v79/gangs/treasury/approve", headers=leader_headers,
        json={"request_id": second_id})
    assert rejected_approval.status_code == 409

    listing = client.get("/v79/gangs/treasury/requests", headers=leader_headers)
    assert listing.status_code == 200
    found = next(x for x in listing.json()["requests"] if x["id"] == request_id)
    assert found["status"] == "cancelled"


def test_treasury_request_creation_is_idempotent_across_retries():
    gang_id, _, _, member_id, member_headers = setup_gang()
    request_key = "b" * 32
    payload = {"amount": 12500, "reason": "شراء معدات صيانة للمقر", "request_key": request_key}
    first = client.post("/v79/gangs/treasury/requests", headers=member_headers, json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["duplicate"] is False
    retry = client.post("/v79/gangs/treasury/requests", headers=member_headers, json=payload)
    assert retry.status_code == 200, retry.text
    assert retry.json()["duplicate"] is True
    assert retry.json()["request_id"] == first.json()["request_id"]
    mismatch = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 13000, "reason": payload["reason"], "request_key": request_key})
    assert mismatch.status_code == 409
    with SessionLocal() as db:
        count = db.execute(text("""SELECT COUNT(*) FROM v79_gang_treasury_requests
            WHERE gang_id=:g AND requester_id=:a AND request_key=:k"""),
            {"g": gang_id, "a": member_id, "k": request_key}).scalar_one()
    assert int(count) == 1


def test_request_reason_and_amount_are_validated():
    _, _, _, _, member_headers = setup_gang()
    bad_amount = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 0, "reason": "سبب صالح للمراجعة"})
    bad_reason = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 1000, "reason": "قصير"})
    whitespace_reason = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 1000, "reason": "        "})
    assert bad_amount.status_code == 422
    assert bad_reason.status_code == 422
    assert whitespace_reason.status_code == 422


def test_leader_cannot_approve_own_treasury_request():
    _, _, leader_headers, _, _ = setup_gang()
    request = client.post("/v79/gangs/treasury/requests", headers=leader_headers,
        json={"amount": 5000, "reason": "شراء مستلزمات للمقر"})
    assert request.status_code == 200, request.text
    denied = client.post("/v79/gangs/treasury/approve", headers=leader_headers,
        json={"request_id": request.json()["request_id"]})
    assert denied.status_code == 403
    listing = client.get("/v79/gangs/treasury/requests", headers=leader_headers)
    item = next(x for x in listing.json()["requests"] if x["id"] == request.json()["request_id"])
    assert item["status"] == "pending"


def test_treasury_membership_is_rejected_when_account_moves_to_another_server():
    _, _, _, member_id, member_headers = setup_gang()
    with SessionLocal() as db:
        account = db.get(__import__("app.main", fromlist=["Account"]).Account, member_id)
        account.server_id = "server-2"
        db.commit()

    listing = client.get("/v79/gangs/treasury/requests", headers=member_headers)
    request = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 10000, "reason": "تجهيز غرفة الاجتماعات"})
    assert listing.status_code == 403
    assert request.status_code == 403


def test_removed_requester_cannot_receive_a_later_treasury_approval():
    gang_id, _, leader_headers, member_id, member_headers = setup_gang()
    request = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 40000, "reason": "شراء معدات للمقر الرئيسي"})
    assert request.status_code == 200, request.text
    request_id = request.json()["request_id"]

    with SessionLocal() as db:
        db.execute(text("""UPDATE v24_gang_members SET active=0
            WHERE gang_id=:gang AND account_id=:member"""),
            {"gang": gang_id, "member": member_id})
        db.commit()

    denied = client.post("/v79/gangs/treasury/approve", headers=leader_headers,
        json={"request_id": request_id})
    assert denied.status_code == 409
    with SessionLocal() as db:
        treasury = db.execute(text("SELECT cash FROM v73_gang_economy WHERE gang_id=:g"),
            {"g": gang_id}).scalar_one()
        personal = db.execute(text("SELECT cash FROM profiles WHERE account_id=:a"),
            {"a": member_id}).scalar_one()
        state = db.execute(text("SELECT status FROM v79_gang_treasury_requests WHERE id=:id"),
            {"id": request_id}).scalar_one()
    assert int(treasury) == 250000
    assert int(personal) == 0
    assert state == "pending"


def test_treasury_request_key_cannot_replay_after_membership_generation_changes():
    gang_id, _, _, member_id, member_headers = setup_gang()
    request_key = "d" * 32
    payload = {"amount": 9000, "reason": "تجهيز مخزن العصابة", "request_key": request_key}
    first = client.post("/v79/gangs/treasury/requests", headers=member_headers, json=payload)
    assert first.status_code == 200, first.text
    with SessionLocal() as db:
        db.execute(text("""UPDATE v24_gang_members SET membership_generation=membership_generation+1
            WHERE gang_id=:gang AND account_id=:member"""),
            {"gang":gang_id,"member":member_id})
        db.commit()
    replay = client.post("/v79/gangs/treasury/requests", headers=member_headers, json=payload)
    assert replay.status_code == 409


def test_treasury_writes_lock_current_membership_and_rank_on_postgresql():
    source = (Path(__file__).resolve().parents[1] / "app/v79_gang_treasury.py").read_text(encoding="utf-8")
    assert 'lock_clause = " FOR UPDATE OF m,g" if lock and engine.dialect.name == "postgresql" else ""' in source
    assert 'FOR UPDATE" if lock and engine.dialect.name == "postgresql" else ""' in source
    for endpoint in ["v79_create_treasury_request", "v79_approve_treasury_request",
                     "v79_reject_treasury_request", "v79_cancel_treasury_request"]:
        start = source.index("def " + endpoint)
        assert "member(db, account.id, lock=True)" in source[start:start + 700]


def test_treasury_approval_rejects_requester_moved_to_another_server():
    gang_id, _, leader_headers, member_id, member_headers = setup_gang()
    request = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 40000, "reason": "شراء معدات اتصال للمقر"})
    assert request.status_code == 200, request.text
    request_id = request.json()["request_id"]

    # A requester cannot receive gang funds after their account leaves the
    # gang owner's server, even if the historical request remains pending.
    with SessionLocal() as db:
        account = db.get(__import__("app.main", fromlist=["Account"]).Account, member_id)
        account.server_id = "server-2"
        db.commit()

    denied = client.post("/v79/gangs/treasury/approve", headers=leader_headers,
        json={"request_id": request_id})
    assert denied.status_code == 409, denied.text
    with SessionLocal() as db:
        treasury = db.execute(text(
            "SELECT cash FROM v73_gang_economy WHERE gang_id=:g"
        ), {"g": gang_id}).scalar_one()
        personal = db.execute(text(
            "SELECT cash FROM profiles WHERE account_id=:a"
        ), {"a": member_id}).scalar_one()
        state = db.execute(text(
            "SELECT status FROM v79_gang_treasury_requests WHERE id=:id"
        ), {"id": request_id}).scalar_one()
        wallet_rows = db.execute(text(
            "SELECT COUNT(*) FROM wallet_transactions WHERE account_id=:a"
        ), {"a": member_id}).scalar_one()
    assert int(treasury) == 250000
    assert int(personal) == 0
    assert int(wallet_rows) == 0
    assert state == "pending"

def test_gang_treasury_cannot_pay_or_expose_requests_across_servers():
    gang_id, leader_id, leader_headers, member_id, member_headers = setup_gang()
    request = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 45000, "reason": "معدات ورشة العصابة"})
    assert request.status_code == 200, request.text
    request_id = request.json()["request_id"]

    with SessionLocal() as db:
        db.get(__import__("app.main", fromlist=["Account"]).Account, member_id).server_id = "elite"
        db.commit()

    listing = client.get("/v79/gangs/treasury/requests", headers=leader_headers)
    assert listing.status_code == 200, listing.text
    assert all(row["id"] != request_id for row in listing.json()["requests"])

    approved = client.post("/v79/gangs/treasury/approve", headers=leader_headers,
        json={"request_id": request_id})
    assert approved.status_code == 404, approved.text
    with SessionLocal() as db:
        balance = db.execute(text("SELECT cash FROM v73_gang_economy WHERE gang_id=:g"),
            {"g": gang_id}).scalar_one()
        cash = db.execute(text("SELECT cash FROM profiles WHERE account_id=:a"),
            {"a": member_id}).scalar_one()
        wallet_count = db.execute(text("SELECT COUNT(*) FROM wallet_transactions WHERE account_id=:a"),
            {"a": member_id}).scalar_one()
    assert int(balance) == 250000
    assert int(cash) == 0
    assert int(wallet_count) == 0


def test_request_key_is_idempotent_and_rejects_different_payload_reuse():
    _, _, _, _, member_headers = setup_gang()
    request_key = "a" * 32
    payload = {
        "amount": 45000,
        "reason": "شراء تجهيزات مستودع العصابة",
        "request_key": request_key,
    }
    first = client.post("/v79/gangs/treasury/requests", headers=member_headers, json=payload)
    assert first.status_code == 200, first.text
    duplicate = client.post("/v79/gangs/treasury/requests", headers=member_headers, json=payload)
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["duplicate"] is True
    assert duplicate.json()["request_id"] == first.json()["request_id"]
    assert duplicate.json()["status"] == "pending"

    changed_payload = {**payload, "amount": 46000}
    reused_key = client.post("/v79/gangs/treasury/requests", headers=member_headers, json=changed_payload)
    assert reused_key.status_code == 409, reused_key.text

    listing = client.get("/v79/gangs/treasury/requests", headers=member_headers)
    assert listing.status_code == 200
    assert sum(row["id"] == first.json()["request_id"] for row in listing.json()["requests"]) == 1


def test_old_treasury_request_cannot_be_paid_after_requester_leaves_and_rejoins():
    gang_id, _, leader_headers, member_id, member_headers = setup_gang()
    request = client.post("/v79/gangs/treasury/requests", headers=member_headers,
        json={"amount": 45000, "reason": "معدات ورشة الصيانة"})
    assert request.status_code == 200, request.text
    request_id = request.json()["request_id"]

    with SessionLocal() as db:
        before = db.execute(text("SELECT membership_generation FROM v24_gang_members WHERE account_id=:a"),
            {"a": member_id}).scalar_one()
        removed = db.execute(text("UPDATE v24_gang_members SET active=0,membership_generation=membership_generation+1 WHERE gang_id=:g AND account_id=:a AND active=1"),
            {"g": gang_id, "a": member_id})
        assert removed.rowcount == 1
        rejoined = db.execute(text("UPDATE v24_gang_members SET active=1,membership_generation=membership_generation+1 WHERE gang_id=:g AND account_id=:a AND active=0"),
            {"g": gang_id, "a": member_id})
        assert rejoined.rowcount == 1
        after = db.execute(text("SELECT membership_generation FROM v24_gang_members WHERE account_id=:a"),
            {"a": member_id}).scalar_one()
        assert int(after) == int(before) + 2
        db.commit()

    denied = client.post("/v79/gangs/treasury/approve", headers=leader_headers,
        json={"request_id": request_id})
    assert denied.status_code == 409, denied.text
    with SessionLocal() as db:
        treasury = db.execute(text("SELECT cash FROM v73_gang_economy WHERE gang_id=:g"),
            {"g": gang_id}).scalar_one()
        personal = db.execute(text("SELECT cash FROM profiles WHERE account_id=:a"),
            {"a": member_id}).scalar_one()
        wallet_count = db.execute(text("SELECT COUNT(*) FROM wallet_transactions WHERE account_id=:a"),
            {"a": member_id}).scalar_one()
        request_status = db.execute(text("SELECT status FROM v79_gang_treasury_requests WHERE id=:r"),
            {"r": request_id}).scalar_one()
    assert int(treasury) == 250000
    assert int(personal) == 0
    assert int(wallet_count) == 0
    assert request_status == "pending"
