"""V28.5 civic identity, driver licensing and vehicle registration RP workflows.
Additive SQL tables only; all financial and authority checks are server-side.
"""
import time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text


def _upgrade_license_server_scope(engine):
    """Safely add and backfill the per-server licence owner key on legacy databases."""
    license_columns = {column["name"] for column in inspect(engine).get_columns("v28_license_applications")}
    if "server_id" not in license_columns:
        with engine.begin() as conn:
            conn.execute(text(
                "ALTER TABLE v28_license_applications "
                "ADD COLUMN server_id VARCHAR(40) NOT NULL DEFAULT 'main'"
            ))
    with engine.begin() as conn:
        # V28.5 introduced this column as VARCHAR(32) on some upgrade paths.
        conn.execute(text("""
            UPDATE v28_license_applications
            SET server_id = COALESCE(
                (SELECT accounts.server_id FROM accounts
                 WHERE accounts.id = v28_license_applications.account_id),
                server_id
            )
            WHERE server_id = 'main'
              AND EXISTS (
                  SELECT 1 FROM accounts
                  WHERE accounts.id = v28_license_applications.account_id
                    AND accounts.server_id <> 'main'
              )
        """))
        server_column = next(
            column for column in inspect(engine).get_columns("v28_license_applications")
            if column["name"] == "server_id"
        )
        if engine.dialect.name == "postgresql" and getattr(server_column["type"], "length", None) != 40:
            conn.execute(text(
                "ALTER TABLE v28_license_applications "
                "ALTER COLUMN server_id TYPE VARCHAR(40)"
            ))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_v28_license_server_owner
            ON v28_license_applications(account_id, server_id, license_type, id)
        """))


def register_v28(app, engine, current_account, db_dep, Profile, WalletTransaction, FactionMembership, OwnedVehicle):
    serial = "SERIAL" if engine.dialect.name == "postgresql" else "INTEGER"
    ddl = [
        f"""CREATE TABLE IF NOT EXISTS v28_license_applications (
            id {serial} PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), server_id VARCHAR(40) NOT NULL DEFAULT 'main', license_type VARCHAR(20) NOT NULL,
            status VARCHAR(24) NOT NULL, exam_attempts INTEGER NOT NULL DEFAULT 0, exam_score INTEGER NOT NULL DEFAULT 0,
            examiner_id INTEGER REFERENCES accounts(id), decision_reason VARCHAR(300) NOT NULL DEFAULT '',
            applied_at INTEGER NOT NULL, decided_at INTEGER NOT NULL DEFAULT 0, expires_at INTEGER NOT NULL DEFAULT 0)""",
        """CREATE INDEX IF NOT EXISTS ix_v28_license_owner ON v28_license_applications(account_id, license_type, id)""",
        f"""CREATE TABLE IF NOT EXISTS v28_vehicle_registrations (
            id {serial} PRIMARY KEY, vehicle_id INTEGER NOT NULL UNIQUE REFERENCES owned_vehicles(id), owner_id INTEGER NOT NULL REFERENCES accounts(id),
            plate VARCHAR(16) NOT NULL, status VARCHAR(16) NOT NULL, issued_at INTEGER NOT NULL, expires_at INTEGER NOT NULL)""",
        f"""CREATE TABLE IF NOT EXISTS v28_civic_audit (
            id {serial} PRIMARY KEY, actor_id INTEGER NOT NULL REFERENCES accounts(id), target_id INTEGER NOT NULL REFERENCES accounts(id),
            action VARCHAR(48) NOT NULL, details VARCHAR(500) NOT NULL DEFAULT '', created_at INTEGER NOT NULL)""",
    ]
    with engine.begin() as conn:
        for stmt in ddl:
            conn.execute(text(stmt))
    _upgrade_license_server_scope(engine)

    class LicenseApplyIn(BaseModel):
        license_type: str = Field(pattern="^(car|commercial)$")
    class LicenseExamIn(BaseModel):
        answers: list[int] = Field(min_length=5, max_length=5)

    exam_questions = [
        {"id": 1, "question": "ماذا تفعل عند إشارة المرور الحمراء؟", "options": ["تواصل السير", "تتوقف قبل خط الوقوف", "تطلق المنبه وتسرع", "تتجاوز المركبات"]},
        {"id": 2, "question": "كيف تتصرف عند اقتراب مشاة من ممر العبور؟", "options": ["تزيد السرعة", "تتجاوز من اليمين", "تخفف وتتوقف لإعطائهم الأولوية", "تستعمل المنبه فقط"]},
        {"id": 3, "question": "ماذا تفعل عند سماع صفارة مركبة إسعاف؟", "options": ["تفسح الطريق بأمان", "تلاحقها", "تغلق الطريق", "تتسابق معها"]},
        {"id": 4, "question": "متى يجب استعمال حزام الأمان؟", "options": ["في الطرق السريعة فقط", "ليلاً فقط", "عند وجود شرطي فقط", "في كل رحلة"]},
        {"id": 5, "question": "كيف تتعامل مع لوحة تحديد السرعة؟", "options": ["تتجاهلها", "تلتزم بالسرعة المحددة", "تضاعف السرعة", "تتبع أسرع مركبة"]},
    ]
    exam_correct = (1, 2, 0, 3, 1)
    class LicenseDecisionIn(BaseModel):
        decision: str = Field(pattern="^(approve|reject)$")
        reason: str = Field(min_length=5, max_length=300)

    def audit(db, actor, target, action, details=""):
        db.execute(text("INSERT INTO v28_civic_audit(actor_id,target_id,action,details,created_at) VALUES(:a,:t,:o,:d,:n)"),
                   {"a": actor, "t": target, "o": action, "d": details[:500], "n": int(time.time())})

    def gov_officer(db, account):
        m = db.get(FactionMembership, account.id)
        if not m or m.faction_id != "government" or m.rank < 2 or not m.on_duty:
            raise HTTPException(403, "On-duty government officer rank 2 or higher required")
        return m

    def payload(row):
        now = int(time.time())
        return {"id": row["id"], "license_type": row["license_type"], "status": row["status"],
                "exam_attempts": row["exam_attempts"], "exam_score": row["exam_score"],
                "expires_at": row["expires_at"], "expired": bool(row["expires_at"] and row["expires_at"] <= now)}

    @app.get("/rp/civic/identity")
    def civic_identity(account=Depends(current_account), db=Depends(db_dep)):
        p = db.get(Profile, account.id)
        if not p: raise HTTPException(404, "Citizen profile not found")
        licenses = db.execute(text("SELECT * FROM v28_license_applications WHERE account_id=:a AND server_id=:s ORDER BY id DESC"), {"a": account.id, "s": account.server_id}).mappings().all()
        regs = db.execute(text("SELECT * FROM v28_vehicle_registrations WHERE owner_id=:a ORDER BY id DESC"), {"a": account.id}).mappings().all()
        return {"citizen_id": f"WC-{account.id:08d}", "display_name": p.display_name, "level": p.level,
                "licenses": [payload(x) for x in licenses],
                "vehicle_registrations": [{"id": r["id"], "vehicle_id": r["vehicle_id"], "plate": r["plate"], "status": r["status"], "expires_at": r["expires_at"]} for r in regs]}

    @app.post("/rp/civic/licenses/apply")
    def civic_license_apply(data: LicenseApplyIn, account=Depends(current_account), db=Depends(db_dep)):
        p = db.get(Profile, account.id)
        if not p: raise HTTPException(404, "Citizen profile not found")
        latest = db.execute(text("SELECT * FROM v28_license_applications WHERE account_id=:a AND server_id=:s AND license_type=:t ORDER BY id DESC LIMIT 1"), {"a": account.id, "s": account.server_id, "t": data.license_type}).mappings().first()
        now = int(time.time())
        if latest and latest["status"] in ("applied", "written_passed", "active") and (not latest["expires_at"] or latest["expires_at"] > now):
            raise HTTPException(409, "An active or pending application already exists")
        fee = 500 if data.license_type == "car" else 1500
        if p.bank < fee: raise HTTPException(400, "Insufficient bank balance for application fee")
        p.bank -= fee
        db.add(WalletTransaction(account_id=account.id, amount=-fee, kind="license_fee", reason=f"driver_license:{data.license_type}"))
        res = db.execute(text("INSERT INTO v28_license_applications(account_id,server_id,license_type,status,applied_at) VALUES(:a,:s,:t,'applied',:n) RETURNING id"), {"a": account.id, "s": account.server_id, "t": data.license_type, "n": now}).first()
        audit(db, account.id, account.id, "license_applied", data.license_type)
        db.commit()
        return {"success": True, "application_id": res[0], "fee": fee, "bank": p.bank, "status": "applied"}

    @app.get("/rp/civic/licenses/exam/questions")
    def civic_license_questions(account=Depends(current_account)):
        return {"success": True, "questions": exam_questions, "passing_score": 4, "question_count": 5}

    @app.post("/rp/civic/licenses/{application_id}/written-exam")
    def civic_license_exam(application_id: int, data: LicenseExamIn, account=Depends(current_account), db=Depends(db_dep)):
        row = db.execute(text("SELECT * FROM v28_license_applications WHERE id=:i AND account_id=:a AND server_id=:s"), {"i": application_id, "a": account.id, "s": account.server_id}).mappings().first()
        if not row: raise HTTPException(404, "License application not found")
        if row["status"] not in ("applied", "written_failed") or row["exam_attempts"] >= 3:
            raise HTTPException(409, "Written exam is not available")
        if any(a not in (0, 1, 2, 3) for a in data.answers): raise HTTPException(422, "Invalid answer selection")
        score = sum(1 for a, c in zip(data.answers, exam_correct) if a == c)
        status = "written_passed" if score >= 4 else "written_failed"
        db.execute(text("UPDATE v28_license_applications SET exam_attempts=exam_attempts+1, exam_score=:s, status=:st WHERE id=:i AND server_id=:server"), {"s": score, "st": status, "i": application_id, "server": account.server_id})
        audit(db, account.id, account.id, "license_written_exam", f"application={application_id};score={score}/5")
        db.commit()
        return {"success": True, "score": score, "total": 5, "passed": score >= 4, "status": status,
                "attempts_remaining": max(0, 2 - row["exam_attempts"])}

    @app.post("/rp/civic/licenses/{application_id}/decision")
    def civic_license_decision(application_id: int, data: LicenseDecisionIn, account=Depends(current_account), db=Depends(db_dep)):
        gov_officer(db, account)
        row = db.execute(text("SELECT * FROM v28_license_applications WHERE id=:i AND server_id=:server"), {"i": application_id, "server": account.server_id}).mappings().first()
        if not row: raise HTTPException(404, "License application not found")
        if row["status"] != "written_passed": raise HTTPException(409, "Applicant must pass the written exam first")
        if row["license_type"] == "car":
            practical = db.execute(text("""
                SELECT id FROM v103_driving_school_sessions
                WHERE application_id=:application AND account_id=:account
                  AND server_id=:server AND status='completed'
                ORDER BY id DESC LIMIT 1
            """), {"application": application_id, "account": row["account_id"],
                    "server": account.server_id}).first()
            if not practical:
                raise HTTPException(409, "يجب اجتياز التدريب العملي في مدرسة تعليم السياقة قبل إصدار رخصة السيارة")
        now = int(time.time())
        status = "active" if data.decision == "approve" else "rejected"
        licence_days = 365 if row["license_type"] == "car" else 30
        expires = now + licence_days * 86400 if status == "active" else 0
        db.execute(text("UPDATE v28_license_applications SET status=:s, examiner_id=:e, decision_reason=:r, decided_at=:n, expires_at=:x WHERE id=:i AND server_id=:server"),
                   {"s": status, "e": account.id, "r": data.reason.strip(), "n": now, "x": expires, "i": application_id, "server": account.server_id})
        audit(db, account.id, row["account_id"], "license_decision", f"application={application_id};{status};{data.reason.strip()}")
        db.commit()
        return {"success": True, "application_id": application_id, "status": status, "expires_at": expires, "decision_reason": data.reason.strip()}

    @app.post("/rp/civic/vehicles/{vehicle_id}/register")
    def civic_vehicle_register(vehicle_id: int, account=Depends(current_account), db=Depends(db_dep)):
        vehicle = db.get(OwnedVehicle, vehicle_id)
        if not vehicle or vehicle.owner_account_id != account.id: raise HTTPException(404, "Owned vehicle not found")
        if (vehicle.model_id in {"city_bus", "cargo_truck"}
                or '"driving_school"' in (vehicle.extras_json or "")
                or '"job_fleet"' in (vehicle.extras_json or "")):
            raise HTTPException(403, "مركبات التدريب والنقل الحكومي لا تسجل باسم المواطن")
        now = int(time.time())
        old = db.execute(text("SELECT * FROM v28_vehicle_registrations WHERE vehicle_id=:v"), {"v": vehicle_id}).mappings().first()
        if old and old["expires_at"] > now: raise HTTPException(409, "Vehicle registration is still active")
        p = db.get(Profile, account.id)
        fee = 750
        if not p or p.bank < fee: raise HTTPException(400, "Insufficient bank balance")
        p.bank -= fee
        db.add(WalletTransaction(account_id=account.id, amount=-fee, kind="vehicle_registration", reason=f"vehicle:{vehicle_id}"))
        expires = now + 30 * 86400
        if old:
            db.execute(text("UPDATE v28_vehicle_registrations SET status='active',issued_at=:n,expires_at=:x WHERE vehicle_id=:v"), {"n": now, "x": expires, "v": vehicle_id})
            reg_id = old["id"]
        else:
            res = db.execute(text("INSERT INTO v28_vehicle_registrations(vehicle_id,owner_id,plate,status,issued_at,expires_at) VALUES(:v,:o,:p,'active',:n,:x) RETURNING id"),
                             {"v": vehicle_id, "o": account.id, "p": vehicle.plate, "n": now, "x": expires}).first()
            reg_id = res[0]
        audit(db, account.id, account.id, "vehicle_registered", f"vehicle={vehicle_id};plate={vehicle.plate}")
        db.commit()
        return {"success": True, "registration_id": reg_id, "vehicle_id": vehicle_id, "plate": vehicle.plate, "fee": fee, "expires_at": expires}

    @app.get("/rp/civic/vehicles/{vehicle_id}/road-check")
    def civic_road_check(vehicle_id: int, account=Depends(current_account), db=Depends(db_dep)):
        member = db.get(FactionMembership, account.id)
        if not member or member.faction_id != "police" or member.rank < 2 or not member.on_duty:
            raise HTTPException(403, "On-duty police officer rank 2 or higher required")
        vehicle = db.get(OwnedVehicle, vehicle_id)
        if not vehicle: raise HTTPException(404, "Vehicle not found")
        reg = db.execute(text("SELECT * FROM v28_vehicle_registrations WHERE vehicle_id=:v"), {"v": vehicle_id}).mappings().first()
        owner = db.get(Profile, vehicle.owner_account_id)
        lic = db.execute(text("SELECT * FROM v28_license_applications WHERE account_id=:a AND server_id=:s AND license_type='car' ORDER BY id DESC LIMIT 1"), {"a": vehicle.owner_account_id, "s": account.server_id}).mappings().first()
        now = int(time.time())
        result = {"vehicle_id": vehicle_id, "plate": vehicle.plate, "owner": owner.display_name if owner else "Unknown",
                  "registration": "unregistered" if not reg else ("active" if reg["expires_at"] > now else "expired"),
                  "driver_license": "missing" if not lic else ("active" if lic["status"] == "active" and lic["expires_at"] > now else lic["status"])}
        audit(db, account.id, vehicle.owner_account_id, "police_road_check", f"vehicle={vehicle_id};plate={vehicle.plate}")
        db.commit()
        return result
