
"""V29 server-authoritative luxury document wallet and ownership card."""

import json
import time
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text, or_


FACTIONS = {"police", "army", "republican_guard"}
CAREER_FACTIONS = {"police", "army", "republican_guard", "ems", "private_security"}


def register_v29(app, engine, current_account, db_dep, Profile, FactionMembership,
                 FactionActionLog, FactionLeave, OwnedVehicle, OwnedProperty,
                 BusinessOwnership, PlayerLicense, PlayerState, FactionMemberUnit, faction_catalog=None):
    serial = "SERIAL" if engine.dialect.name == "postgresql" else "INTEGER"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v29_document_requests (
            id {serial} PRIMARY KEY,
            requester_id INTEGER NOT NULL REFERENCES accounts(id),
            target_id INTEGER NOT NULL REFERENCES accounts(id),
            document_type VARCHAR(32) NOT NULL,
            vehicle_id INTEGER NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'pending',
            created_at INTEGER NOT NULL,
            decided_at INTEGER NOT NULL DEFAULT 0
        )"""))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v29_doc_target_status ON v29_document_requests(target_id,status,created_at)"))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v29_document_audit (
            id {serial} PRIMARY KEY,
            actor_id INTEGER NOT NULL REFERENCES accounts(id),
            target_id INTEGER NOT NULL REFERENCES accounts(id),
            action VARCHAR(32) NOT NULL,
            document_type VARCHAR(32) NOT NULL,
            created_at INTEGER NOT NULL
        )"""))

    class RequestIn(BaseModel):
        target_account_id: int = Field(gt=0)
        document_type: str = Field(pattern="^(identity|driving_license|weapon_permit|vehicle_specs|work_record|property_ownership)$")
        vehicle_id: int | None = Field(default=None, gt=0)

    class DecisionIn(BaseModel):
        decision: str = Field(pattern="^(approve|reject)$")

    class PresentIn(BaseModel):
        document_type: str = Field(pattern="^(identity|driving_license|weapon_permit|vehicle_specs|work_record|property_ownership)$")
        vehicle_id: int | None = Field(default=None, gt=0)

    class ResignIn(BaseModel):
        reason: str = Field(min_length=5, max_length=300)

    def _profile(db, account_id):
        profile = db.get(Profile, account_id)
        if not profile:
            raise HTTPException(404, "Character profile not found")
        return profile

    def _member(db, account_id):
        return db.get(FactionMembership, account_id)

    def _is_authorized_officer(db, account_id):
        member = _member(db, account_id)
        if not member or member.faction_id not in FACTIONS or not member.on_duty or member.rank < 1:
            raise HTTPException(403, "On-duty Police, Army or Republican Guard rank 1+ required")
        return member

    def _has_fresh_world_position(state, now):
        updated_at = getattr(state, "updated_at", None)
        if not updated_at:
            return False
        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        age_seconds = (now - updated_at).total_seconds()
        return -5.0 <= age_seconds <= 15.0

    def _vehicle_rows(db, account_id):
        owner_profile = _profile(db, account_id)
        owner_name = owner_profile.display_name if owner_profile else "—"
        rows = db.query(OwnedVehicle).filter(
            OwnedVehicle.owner_account_id == account_id,
            or_(OwnedVehicle.extras_json.is_(None), OwnedVehicle.extras_json.not_like('%"driving_school"%')),
            or_(OwnedVehicle.extras_json.is_(None), OwnedVehicle.extras_json.not_like('%"job_fleet"%')),
            ~OwnedVehicle.model_id.in_(("city_bus", "cargo_truck")),
        ).order_by(OwnedVehicle.id.asc()).all()
        return [{
            "id": row.id, "vin": f"WC-{row.id:08d}", "model_id": row.model_id,
            "name": row.display_name, "owner_name": owner_name, "plate": row.plate, "color": row.color,
            "inspection_status": "not_recorded", "insurance_status": "active" if int(row.insurance_until or 0) > int(time.time()) else "expired",
            "modifications": {
                "engine": row.engine_level, "brakes": row.brakes_level,
                "suspension": row.suspension_level, "performance": row.performance_level,
                "wheels": row.wheel_style, "extras": json.loads(row.extras_json or "[]")
            }, "stored": bool(row.stored), "health": row.health
        } for row in rows]

    def _property_rows(db, account_id):
        rows = db.query(OwnedProperty).filter(OwnedProperty.owner_account_id == account_id).order_by(OwnedProperty.id.asc()).all()
        result = []
        for row in rows:
            key = str(row.property_key or "").lower()
            if any(word in key for word in ("villa", "palace", "mansion")):
                kind = "فيلا / قصر"
            elif any(word in key for word in ("apartment", "flat", "studio")):
                kind = "شقة سكنية"
            elif any(word in key for word in ("shop", "store", "market", "cafe")):
                kind = "محل تجاري"
            elif any(word in key for word in ("office", "company")):
                kind = "مكتب / شركة"
            elif any(word in key for word in ("warehouse", "workshop", "garage")):
                kind = "مستودع / ورشة"
            elif "land" in key or "plot" in key:
                kind = "أرض"
            else:
                kind = "عقار"
            result.append({"id": row.id, "property_key": row.property_key,
                           "name": row.display_name, "type": kind,
                           "furniture_count": len(json.loads(row.storage_json or "[]"))})
        return result

    def _ownership(db, account_id):
        vehicles = _vehicle_rows(db, account_id)
        properties = _property_rows(db, account_id)
        businesses = db.query(BusinessOwnership).filter(BusinessOwnership.owner_id == account_id).order_by(BusinessOwnership.id.asc()).all()
        property_type_counts = {}
        for item in properties:
            property_type_counts[item["type"]] = property_type_counts.get(item["type"], 0) + 1
        return {
            "vehicle_count": len(vehicles), "property_count": len(properties),
            "business_count": len(businesses),
            "land_count": sum(1 for item in properties if item["type"] == "أرض"),
            "stored_vehicle_count": sum(1 for item in vehicles if item["stored"]),
            "property_type_counts": property_type_counts,
            "rented_count": None, "impounded_vehicle_count": None,
            "vehicles": vehicles, "properties": properties,
            "businesses": [{"id": b.id, "name": b.name, "business_key": b.business_key,
                            "level": b.level, "balance": b.balance} for b in businesses],
            "first_purchase_at": None, "last_transfer_at": None,
            "estimated_total_value": None
        }

    def _work_record(db, account_id):
        """Permanent, episode-based career archive across all factions."""
        member = _member(db, account_id)
        logs = db.query(FactionActionLog).filter(
            FactionActionLog.faction_id.in_(CAREER_FACTIONS),
            or_(
                FactionActionLog.target_account_id == account_id,
                FactionActionLog.account_id == account_id
            )
        ).order_by(FactionActionLog.created_at.asc(), FactionActionLog.id.asc()).all()
        names = {"police": "الشرطة الوطنية", "army": "الجيش",
                 "republican_guard": "الحرس الجمهوري", "ems": "الإسعاف والطب",
                 "private_security": "الأمن الخاص"}
        careers = []
        active_by_faction = {}

        def new_career(fid, joined_at=None, initial_rank=None):
            item = {"faction_id": fid, "faction_name": names.get(fid, fid),
                    "join_at": joined_at, "initial_rank": initial_rank,
                    "highest_rank": int(initial_rank or 0), "current_rank": initial_rank,
                    "rank_history": [], "promotions": [], "penalties": [],
                    "exit": None, "events": [], "active": False}
            careers.append(item)
            return item

        for log in logs:
            fid = str(log.faction_id or "")
            if not fid:
                continue
            if log.account_id == account_id and log.target_account_id not in (None, account_id):
                continue
            action = str(log.action_key or "").lower()
            details = str(log.details or "")
            stamp = int(log.created_at.timestamp()) if hasattr(log.created_at, "timestamp") else int(log.created_at or 0)
            data = {}
            try:
                parsed = json.loads(details)
                if isinstance(parsed, dict):
                    data = parsed
            except (ValueError, TypeError):
                for part in details.split(";"):
                    if "=" in part:
                        key, value = part.split("=", 1)
                        data[key.strip()] = value.strip()

            if action in ("faction.member.add", "faction.member.join", "faction.member.rejoin"):
                initial = data.get("to", data.get("rank", 0))
                try:
                    initial = int(initial or 0)
                except (TypeError, ValueError):
                    initial = 0
                career = new_career(fid, stamp, initial)
                ranks = faction_catalog.get(fid, {}).get("ranks", []) if isinstance(faction_catalog, dict) else []
                career["initial_rank_name"] = ranks[initial] if 0 <= initial < len(ranks) else None
                career["highest_rank_name"] = career["initial_rank_name"]
                career["active"] = True
                career["events"].append({"type": "join", "date": stamp, "reason": data.get("reason", "")})
                active_by_faction[fid] = career
                continue

            career = active_by_faction.get(fid)
            if career is None:
                career = next((item for item in reversed(careers) if item["faction_id"] == fid), None)
            if career is None:
                career = new_career(fid)

            if any(token in action for token in ("promote", "demote", "appointment", "rank")):
                old_rank, new_rank = data.get("from", data.get("old_rank")), data.get("to", data.get("new_rank"))
                try:
                    old_rank = int(old_rank) if old_rank is not None else None
                    new_rank = int(new_rank) if new_rank is not None else None
                    if action == "command.appointment":
                        old_rank = max(0, old_rank - 1) if old_rank is not None else None
                        new_rank = max(0, new_rank - 1) if new_rank is not None else None
                except (TypeError, ValueError):
                    old_rank, new_rank = None, None
                entry = {"old_rank": old_rank, "new_rank": new_rank, "date": stamp,
                         "reason": data.get("reason", ""), "action": log.action_key}
                ranks = faction_catalog.get(fid, {}).get("ranks", []) if isinstance(faction_catalog, dict) else []
                entry["old_rank_name"] = ranks[old_rank] if old_rank is not None and 0 <= old_rank < len(ranks) else None
                entry["new_rank_name"] = ranks[new_rank] if new_rank is not None and 0 <= new_rank < len(ranks) else None
                career["rank_history"].append(entry)
                career["promotions"].append(entry)
                if new_rank is not None:
                    career["current_rank"] = new_rank
                    career["highest_rank"] = max(int(career["highest_rank"]), new_rank)
                    ranks = faction_catalog.get(fid, {}).get("ranks", []) if isinstance(faction_catalog, dict) else []
                    career["highest_rank_name"] = ranks[career["highest_rank"]] if 0 <= career["highest_rank"] < len(ranks) else None
            elif any(token in action for token in ("reprimand", "discipline", "punish", "fine", "suspend")):
                career["penalties"].append({"action": log.action_key, "details": details, "date": stamp})
            elif any(token in action for token in ("resign", "expel", "dismiss", "permanent_expel", "leave")):
                permanent = "permanent" in action or str(data.get("permanent", "")).lower() in ("1", "true", "yes")
                exit_type = "permanent_expel" if permanent else ("resignation" if "resign" in action else "expulsion")
                career["exit"] = {"type": exit_type, "date": stamp,
                                  "reason": data.get("reason", details),
                                  "decided_by": data.get("actor_name", data.get("actor")),
                                  "permanent": permanent}
                career["active"] = False
                active_by_faction.pop(fid, None)
            career["events"].append({"type": log.action_key, "date": stamp, "details": details})

        if member and str(member.faction_id) in CAREER_FACTIONS:
            fid = str(member.faction_id)
            career = active_by_faction.get(fid)
            if career is None:
                career = new_career(fid)
                career["events"].append({"type": "legacy_active_membership", "date": 0,
                                         "details": "تاريخ الانضمام السابق غير متوفر في السجلات القديمة"})
                active_by_faction[fid] = career
            current_rank = max(0, int(member.rank or 1) - 1)
            career["current_rank"] = current_rank
            career["highest_rank"] = max(int(career["highest_rank"]), current_rank)
            ranks = faction_catalog.get(fid, {}).get("ranks", []) if isinstance(faction_catalog, dict) else []
            career["current_rank_name"] = ranks[current_rank] if 0 <= current_rank < len(ranks) else None
            career["highest_rank_name"] = ranks[career["highest_rank"]] if 0 <= career["highest_rank"] < len(ranks) else None
            career["active"] = True

        careers.sort(key=lambda item: item.get("join_at") or 0)
        faction_ids = {item["faction_id"] for item in careers}
        current = next((item for item in careers if item.get("active")), None)
        if not careers:
            return None
        return {"current_faction": current["faction_id"] if current else None,
                "current_rank": current["current_rank"] if current else None,
                "careers": careers, "total_factions": len(faction_ids),
                "total_service_periods": len(careers), "active": bool(current)}

    def _wallet(db, account_id, server_id=None):
        profile = _profile(db, account_id)
        member = _member(db, account_id)
        now = int(time.time())
        # PlayerLicense predates per-server character licences. Keep only
        # non-weapon legacy records on the original main server; the active
        # weapon permit and all newer licences come from server-scoped tables.
        licenses = []
        if str(server_id or "") == "main":
            licenses = db.query(PlayerLicense).filter(
                PlayerLicense.account_id == account_id,
                PlayerLicense.license_type != "weapon",
            ).order_by(PlayerLicense.created_at.desc()).all()
        license_records = [{"id": x.id, "type": x.license_type, "status": x.status,
                            "issued_at": int(x.created_at.timestamp()) if x.created_at else 0,
                            "expires_at": 0} for x in licenses]
        v28_rows = db.execute(text("SELECT l.id,l.license_type,l.status,l.applied_at,l.expires_at FROM v28_license_applications AS l JOIN accounts AS a ON a.id=l.account_id WHERE l.account_id=:a AND a.server_id=:s ORDER BY l.id DESC"),
                              {"a": account_id, "s": str(server_id or "")}).mappings().all()
        license_records.extend([{"id": row["id"], "type": row["license_type"],
                                 "status": "expired" if int(row["expires_at"] or 0) > 0 and int(row["expires_at"] or 0) <= now else row["status"],
                                 "issued_at": row["applied_at"], "expires_at": row["expires_at"]}
                                for row in v28_rows])
        weapon_row = db.execute(text("""SELECT id,status,issued_at,expires_at FROM v104_weapon_permits
            WHERE account_id=:a AND server_id=:s ORDER BY id DESC LIMIT 1"""),
            {"a": account_id, "s": str(server_id or "")}).mappings().first()
        weapon_payload = dict(weapon_row) if weapon_row else {"status": "missing", "expires_at": 0}
        if weapon_row and (str(weapon_row["status"]) != "active" or int(weapon_row["expires_at"] or 0) <= now):
            weapon_payload["status"] = "expired"
        weapon_payload["active"] = bool(weapon_row and str(weapon_row["status"]) == "active" and int(weapon_row["expires_at"] or 0) > now)
        documents = {
            "identity": {"full_name": profile.display_name, "age": None,
                         "identity_number": f"ID-{account_id:08d}", "player_id": account_id,
                         "occupation_type": "faction" if member and member.faction_id not in ("", "civilian", "gang") else "civilian",
                         "faction_id": member.faction_id if member else None,
                         "gang_id": None, "violations": {"misdemeanors": None, "violations": None, "felonies": None}},
            "driving_license": license_records,
            "weapon_permit": weapon_payload,
            "permissions": {"can_request_documents": bool(member and member.faction_id in FACTIONS and member.on_duty and member.rank >= 1)},
            "ownership": _ownership(db, account_id)
        }
        work_record = _work_record(db, account_id)
        if work_record is not None:
            documents["work_record"] = work_record
        return documents

    def _requested_document(db, account_id, document_type, vehicle_id=None, server_id=None):
        if document_type == "vehicle_specs":
            if not vehicle_id:
                raise HTTPException(422, "vehicle_id is required for vehicle specifications")
        elif vehicle_id is not None:
            raise HTTPException(422, "vehicle_id is only valid for vehicle specifications")
        wallet = _wallet(db, account_id, server_id)
        if document_type == "identity":
            return {"identity": wallet["identity"]}
        if document_type == "driving_license":
            return {"driving_license": wallet["driving_license"]}
        if document_type == "weapon_permit":
            return {"weapon_permit": wallet["weapon_permit"]}
        if document_type == "work_record":
            if "work_record" not in wallet:
                raise HTTPException(404, "لا يوجد سجل خدمة فصائل لهذا اللاعب")
            return {"work_record": wallet["work_record"]}
        if document_type == "property_ownership":
            return {"property_ownership": wallet["ownership"]}
        if document_type == "vehicle_specs":
            vehicle = next((item for item in wallet["ownership"]["vehicles"]
                            if int(item["id"]) == int(vehicle_id)), None)
            if not vehicle:
                raise HTTPException(404, "Owned vehicle not found")
            return {"vehicle_specs": vehicle}
        raise HTTPException(422, "Unsupported document type")

    @app.get("/v29/documents/me")
    def v29_document_wallet(account=Depends(current_account), db=Depends(db_dep)):
        return {"success": True, "documents": _wallet(db, account.id, account.server_id)}

    @app.post("/v29/factions/resign")
    def v29_faction_resign(account=Depends(current_account), db=Depends(db_dep)):
        # Retain the old route for compatibility, but never allow it to bypass
        # V42's server-timed double confirmation, on-duty check and vehicle return gate.
        raise HTTPException(410, "Use the V42 double-confirmation resignation workflow")

    @app.post("/v29/documents/present")
    def v29_present_document(data: PresentIn, account=Depends(current_account), db=Depends(db_dep)):
        key = data.document_type
        snapshot = _requested_document(db, account.id, key, data.vehicle_id, account.server_id)
        db.execute(text("INSERT INTO v29_document_audit(actor_id,target_id,action,document_type,created_at) VALUES(:a,:t,'present',:d,:n)"),
                   {"a": account.id, "t": account.id, "d": key, "n": int(time.time())})
        db.commit()
        return {"success": True, "document_type": key, "document": snapshot,
                "presentation": {"valid_for_seconds": 30, "view_radius_m": 2.0, "server_verified": True}}

    @app.post("/v29/documents/request")
    def v29_request_document(data: RequestIn, account=Depends(current_account), db=Depends(db_dep)):
        _is_authorized_officer(db, account.id)
        if data.target_account_id == account.id:
            raise HTTPException(400, "Cannot request your own document")
        target_server = db.execute(text("SELECT server_id FROM accounts WHERE id=:a"),
                                   {"a": data.target_account_id}).scalar_one_or_none()
        if target_server is None or str(target_server) != str(account.server_id):
            raise HTTPException(404, "Target character not found on this server")
        if not db.get(Profile, data.target_account_id):
            raise HTTPException(404, "Target character not found")
        officer_state = db.get(PlayerState, account.id)
        target_state = db.get(PlayerState, data.target_account_id)
        if not officer_state or not target_state:
            raise HTTPException(409, "Both players must have an active world position")
        position_now = datetime.now(timezone.utc)
        if (not _has_fresh_world_position(officer_state, position_now)
                or not _has_fresh_world_position(target_state, position_now)):
            raise HTTPException(409, "Both players must have a fresh world position (maximum age 15 seconds)")
        distance = ((officer_state.x - target_state.x) ** 2 +
                    (officer_state.y - target_state.y) ** 2 +
                    (officer_state.z - target_state.z) ** 2) ** 0.5
        if distance > 2.0:
            raise HTTPException(403, "Target player must be within 2 metres")
        if data.document_type == "vehicle_specs":
            if not data.vehicle_id:
                raise HTTPException(422, "vehicle_id is required for vehicle specifications")
            if not db.query(OwnedVehicle).filter(
                OwnedVehicle.id == data.vehicle_id,
                OwnedVehicle.owner_account_id == data.target_account_id
            ).first():
                raise HTTPException(404, "Target vehicle not found")
        elif data.vehicle_id is not None:
            raise HTTPException(422, "vehicle_id is only valid for vehicle specifications")
        pending = db.execute(text("""SELECT id FROM v29_document_requests
            WHERE requester_id=:r AND target_id=:t AND document_type=:d AND status='pending' LIMIT 1"""),
            {"r": account.id, "t": data.target_account_id, "d": data.document_type}).first()
        if pending:
            raise HTTPException(409, "A matching document request is already pending")
        now = int(time.time())
        result = db.execute(text("""INSERT INTO v29_document_requests
            (requester_id,target_id,document_type,vehicle_id,status,created_at)
            VALUES(:r,:t,:d,:v,'pending',:n) RETURNING id"""),
            {"r": account.id, "t": data.target_account_id, "d": data.document_type,
             "v": data.vehicle_id, "n": now}).first()
        db.commit()
        return {"success": True, "request_id": int(result[0]), "status": "pending",
                "document_type": data.document_type}

    @app.get("/v29/documents/requests")
    def v29_document_requests(account=Depends(current_account), db=Depends(db_dep)):
        rows = db.execute(text("""SELECT id,requester_id,target_id,document_type,vehicle_id,status,created_at
            FROM v29_document_requests WHERE target_id=:a AND status='pending'
            ORDER BY created_at DESC LIMIT 30"""), {"a": account.id}).mappings().all()
        return {"success": True, "requests": [dict(row) for row in rows]}

    @app.get("/v29/documents/outgoing")
    def v29_outgoing_requests(account=Depends(current_account), db=Depends(db_dep)):
        rows = db.execute(text("""SELECT id,requester_id,target_id,document_type,vehicle_id,status,created_at,decided_at
            FROM v29_document_requests WHERE requester_id=:a
            ORDER BY created_at DESC LIMIT 30"""), {"a": account.id}).mappings().all()
        result = []
        for row in rows:
            item = dict(row)
            if row["status"] == "approved":
                item["document"] = _requested_document(
                    db, int(row["target_id"]), row["document_type"], row["vehicle_id"], account.server_id
                )
            result.append(item)
        return {"success": True, "requests": result}

    @app.post("/v29/documents/requests/{request_id}/decision")
    def v29_decide_document_request(request_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(db_dep)):
        row = db.execute(text("SELECT * FROM v29_document_requests WHERE id=:i"), {"i": request_id}).mappings().first()
        if not row or row["target_id"] != account.id:
            raise HTTPException(404, "Document request not found")
        if row["status"] != "pending":
            raise HTTPException(409, "Document request already decided")
        status = "approved" if data.decision == "approve" else "rejected"
        now = int(time.time())
        changed = db.execute(text("UPDATE v29_document_requests SET status=:s,decided_at=:n WHERE id=:i AND status='pending'"),
                             {"s": status, "n": now, "i": request_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Document request was already decided")
        db.execute(text("INSERT INTO v29_document_audit(actor_id,target_id,action,document_type,created_at) VALUES(:a,:t,:o,:d,:n)"),
                   {"a": account.id, "t": account.id, "o": status, "d": row["document_type"], "n": now})
        result = {"success": True, "status": status, "request_id": request_id}
        if status == "approved":
            result["document"] = _requested_document(
                db, account.id, row["document_type"], row["vehicle_id"], account.server_id
            )
        db.commit()
        return result