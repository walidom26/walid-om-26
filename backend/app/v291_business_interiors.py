"""V291: server-authoritative shared instances for player-owned storefronts."""
from __future__ import annotations

import math
import time

from fastapi import Depends, HTTPException

from app.v53_player_businesses import BUSINESS_LOCATIONS


def register_v291_business_interiors(app, current_account, db_dep, ns):
    """Register shared customer and staff areas for V53 player-owned businesses."""
    from sqlalchemy import select

    models = getattr(app.state, "v53_business_models", None)
    if not isinstance(models, dict):
        raise RuntimeError("V53 business models must be registered before V291")
    PlayerBusiness = models["PlayerBusiness"]
    BusinessEmployee = models["BusinessEmployee"]
    Account = ns["Account"]
    world = ns["live_world"]

    def active_session(account):
        session = world.by_account.get(account.id)
        if not session:
            raise HTTPException(409, "يلزم اتصال عالم نشط لزيارة المتجر")
        room, ws = session
        server_id = str(getattr(account, "server_id", "main") or "main")
        if str(room).split(":", 1)[0] != server_id:
            raise HTTPException(403, "جلسة العالم لا تطابق خادم الشخصية")
        entry = world.rooms.get(room, {}).get(account.id)
        if not entry or entry.get("ws") is not ws:
            raise HTTPException(409, "جلسة العالم انتهت أو تم استبدالها")
        if not isinstance(entry.get("state"), dict):
            raise HTTPException(409, "لم تصل حالة حركة موثوقة من خادم العالم")
        return room, ws, entry

    def find_business(db, business_id, account):
        return db.scalar(
            select(PlayerBusiness).where(
                PlayerBusiness.id == business_id,
                PlayerBusiness.server_id == account.server_id,
            )
        )

    def is_active_staff(db, business, account_id):
        if business.owner_account_id == account_id:
            return True
        return db.scalar(
            select(BusinessEmployee.id)
            .join(Account, Account.id == BusinessEmployee.employee_account_id)
            .where(
                BusinessEmployee.business_id == business.id,
                BusinessEmployee.employee_account_id == account_id,
                BusinessEmployee.status == "active",
                Account.server_id == business.server_id,
            )
        ) is not None

    def ensure_not_restrained(account_id, entry):
        # Socket refreshes are throttled for movement updates. Door, floor and
        # exit requests are security decisions, so never reuse a stale custody
        # or restraint snapshot from a prior request.
        custody_check = ns.get("refresh_socket_custody")
        restraint_check = ns.get("refresh_socket_restraint")
        if not callable(custody_check) or not callable(restraint_check):
            raise HTTPException(503, "تعذر التحقق من حالة السجن والتقييد حالياً")
        entry["custody_checked_at"] = 0.0
        if int(custody_check(account_id, entry)) > int(time.time()):
            raise HTTPException(403, "لا يمكن استخدام المتجر أثناء تنفيذ عقوبة السجن")
        entry["restraint_checked_at"] = 0.0
        if restraint_check(account_id, entry):
            raise HTTPException(403, "لا يمكن استخدام المتجر أثناء التقييد")

    def finite_position(state):
        try:
            x = float(state.get("x"))
            y = float(state.get("y"))
            z = float(state.get("z"))
        except (TypeError, ValueError, OverflowError):
            return None
        if not all(math.isfinite(value) for value in (x, y, z)):
            return None
        return {"x": x, "y": y, "z": z, "heading": float(state.get("heading", 0.0))}

    def interior_spawn(business_id, floor_index):
        # Each registered business has a deterministic, non-overlapping vertical
        # instance. The world server, not the client, chooses this transform.
        base_y = -900.0 - float(business_id) * 24.0
        return {
            "x": 0.0 if floor_index == 0 else 8.0,
            "y": base_y + (4.0 if floor_index == 1 else 0.0),
            "z": 0.0,
            "heading": 0.0,
        }

    async def send_existing_peers(room, account, ws, entry):
        source = entry.get("state") or {}
        interior_id = str(entry.get("interior_id") or "")
        floor_index = int(entry.get("interior_floor", 0))
        radius_sq = world.POSE_INTEREST_RADIUS * world.POSE_INTEREST_RADIUS
        for other_id, other in list(world.rooms.get(room, {}).items()):
            if other_id == account.id:
                continue
            if str(other.get("interior_id") or "") != interior_id:
                continue
            if int(other.get("interior_floor", 0)) != floor_index:
                continue
            target = other.get("state")
            if not target:
                continue
            dx = float(source.get("x", 0.0)) - float(target.get("x", 0.0))
            dz = float(source.get("z", 0.0)) - float(target.get("z", 0.0))
            if dx * dx + dz * dz > radius_sq:
                continue
            world._set_visible(room, account.id, other_id, True)
            world._set_visible(room, other_id, account.id, True)
            await world.send(ws, {
                "type": "player_position",
                "account_id": other_id,
                **target,
                "interior_id": interior_id,
                "interior_floor": floor_index,
                "avatar": world.personalize_avatar(entry, other_id, other.get("avatar", {})),
                "seq": other.get("last_seq", 0),
                "server_time_ms": int(time.time() * 1000),
            })

    def payload_for(business, location, interior_id, floor_index, spawn):
        return {
            "success": True,
            "business_id": business.id,
            "business_key": business.business_key,
            "name_ar": business.name_ar,
            "location_key": business.location_key,
            "location_name": location["name_ar"],
            "interior_id": interior_id,
            "interior_floor": floor_index,
            "position": spawn,
            "staff_area": floor_index == 1,
        }

    @app.post("/v291/businesses/{business_id}/enter")
    async def v291_business_enter(
        business_id: int,
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        room, ws, entry = active_session(account)
        ensure_not_restrained(account.id, entry)
        if entry.get("interior_id"):
            raise HTTPException(409, "اخرج من المبنى الحالي قبل زيارة متجر آخر")
        business = find_business(db, business_id, account)
        if not business:
            raise HTTPException(404, "المتجر غير موجود في خادمك")
        location = BUSINESS_LOCATIONS.get(str(business.location_key or ""))
        if not location or location["business_key"] != business.business_key:
            raise HTTPException(409, "موقع واجهة المتجر غير صالح أو غير مسجل")
        pose = finite_position(entry["state"])
        if pose is None:
            raise HTTPException(409, "موضع اللاعب غير صالح")
        distance_sq = (pose["x"] - float(location["x"])) ** 2 + (pose["z"] - float(location["z"])) ** 2
        if distance_sq > 15.0 ** 2:
            raise HTTPException(403, "اقترب من مدخل المتجر قبل الدخول")
        return_pose = pose
        interior_id = f"business:{business.id}"
        spawn = interior_spawn(business.id, 0)
        await world.broadcast_leave(room, account.id)
        entry["interior_return_pose"] = dict(return_pose)
        entry["interior_id"] = interior_id
        entry["interior_floor"] = 0
        entry["business_id"] = business.id
        result = world.set_authoritative_pose(
            account.id, spawn["x"], spawn["y"], spawn["z"], spawn["heading"]
        )
        if result is None:
            entry["interior_id"] = ""
            entry["interior_floor"] = 0
            entry.pop("business_id", None)
            entry.pop("interior_return_pose", None)
            raise HTTPException(409, "تعذر إنشاء نسخة المتجر المشتركة")
        _, pose_message = result
        pose_message["interior_id"] = interior_id
        pose_message["interior_floor"] = 0
        pose_message["avatar"] = entry.get("avatar", {})
        await world.send(ws, {
            "type": "interior_transition",
            "action": "business_enter",
            "business_id": business.id,
            "interior_id": interior_id,
            "interior_floor": 0,
            "position": spawn,
            "server_time_ms": int(time.time() * 1000),
        })
        await send_existing_peers(room, account, ws, entry)
        await world.broadcast_pose(room, account.id, pose_message)
        return payload_for(business, location, interior_id, 0, spawn)

    @app.post("/v291/businesses/{business_id}/staff-area")
    async def v291_business_staff_area(
        business_id: int,
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        room, ws, entry = active_session(account)
        ensure_not_restrained(account.id, entry)
        expected_interior = f"business:{business_id}"
        if str(entry.get("interior_id") or "") != expected_interior:
            raise HTTPException(409, "يجب أن تكون داخل متجر العمل نفسه")
        business = find_business(db, business_id, account)
        if not business:
            raise HTTPException(404, "المتجر غير موجود في خادمك")
        if not is_active_staff(db, business, account.id):
            raise HTTPException(403, "منطقة الموظفين مخصصة للمالك والموظفين النشطين")
        location = BUSINESS_LOCATIONS.get(str(business.location_key or ""))
        if not location:
            raise HTTPException(409, "موقع المتجر غير صالح")
        spawn = interior_spawn(business.id, 1)
        previous_floor = int(entry.get("interior_floor", 0))
        entry["interior_floor"] = 1
        result = world.set_authoritative_pose(
            account.id, spawn["x"], spawn["y"], spawn["z"], spawn["heading"]
        )
        if result is None:
            entry["interior_floor"] = previous_floor
            raise HTTPException(409, "تعذر تثبيت منطقة الموظفين")
        _, pose_message = result
        pose_message["interior_id"] = expected_interior
        pose_message["interior_floor"] = 1
        pose_message["avatar"] = entry.get("avatar", {})
        await world.send(ws, {
            "type": "interior_transition",
            "action": "business_staff_area",
            "business_id": business.id,
            "interior_id": expected_interior,
            "interior_floor": 1,
            "position": spawn,
            "server_time_ms": int(time.time() * 1000),
        })
        await send_existing_peers(room, account, ws, entry)
        await world.broadcast_pose(room, account.id, pose_message)
        return payload_for(business, location, expected_interior, 1, spawn)

    @app.post("/v291/businesses/{business_id}/customer-area")
    async def v291_business_customer_area(
        business_id: int,
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        room, ws, entry = active_session(account)
        ensure_not_restrained(account.id, entry)
        expected_interior = f"business:{business_id}"
        if str(entry.get("interior_id") or "") != expected_interior:
            raise HTTPException(409, "يجب أن تكون داخل متجر العمل نفسه")
        business = find_business(db, business_id, account)
        if not business:
            raise HTTPException(404, "المتجر غير موجود في خادمك")
        location = BUSINESS_LOCATIONS.get(str(business.location_key or ""))
        if not location or location["business_key"] != business.business_key:
            raise HTTPException(409, "موقع واجهة المتجر غير صالح أو غير مسجل")
        if not is_active_staff(db, business, account.id):
            raise HTTPException(403, "الانتقال بين مناطق المتجر مخصص للمالك والموظفين النشطين")
        previous_floor = int(entry.get("interior_floor", 0))
        spawn = interior_spawn(business.id, 0)
        entry["interior_floor"] = 0
        result = world.set_authoritative_pose(
            account.id, spawn["x"], spawn["y"], spawn["z"], spawn["heading"]
        )
        if result is None:
            entry["interior_floor"] = previous_floor
            raise HTTPException(409, "تعذر تثبيت العودة إلى صالة الزبائن")
        _, pose_message = result
        pose_message["interior_id"] = expected_interior
        pose_message["interior_floor"] = 0
        pose_message["avatar"] = entry.get("avatar", {})
        await world.send(ws, {
            "type": "interior_transition",
            "action": "business_customer_area",
            "business_id": business.id,
            "interior_id": expected_interior,
            "interior_floor": 0,
            "position": spawn,
            "server_time_ms": int(time.time() * 1000),
        })
        await send_existing_peers(room, account, ws, entry)
        await world.broadcast_pose(room, account.id, pose_message)
        return payload_for(business, location, expected_interior, 0, spawn)

    @app.post("/v291/businesses/exit")
    async def v291_business_exit(
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        room, ws, entry = active_session(account)
        ensure_not_restrained(account.id, entry)
        interior_id = str(entry.get("interior_id") or "")
        business_id = int(entry.get("business_id", 0))
        if business_id <= 0 or interior_id != f"business:{business_id}":
            raise HTTPException(409, "أنت لست داخل متجر مشترك")
        return_pose = entry.get("interior_return_pose")
        if not isinstance(return_pose, dict):
            raise HTTPException(409, "موضع العودة غير متاح")
        previous_floor = int(entry.get("interior_floor", 0))
        await world.broadcast_leave(room, account.id)
        entry["interior_id"] = ""
        entry["interior_floor"] = 0
        entry.pop("business_id", None)
        entry.pop("interior_return_pose", None)
        result = world.set_authoritative_pose(
            account.id,
            float(return_pose["x"]),
            float(return_pose["y"]),
            float(return_pose["z"]),
            float(return_pose.get("heading", 0.0)),
        )
        if result is None:
            entry["interior_id"] = interior_id
            entry["interior_floor"] = previous_floor
            entry["business_id"] = business_id
            entry["interior_return_pose"] = dict(return_pose)
            raise HTTPException(409, "تعذر تثبيت موضع الخروج؛ أعد المحاولة")
        _, pose_message = result
        pose_message["interior_id"] = ""
        pose_message["interior_floor"] = 0
        pose_message["avatar"] = entry.get("avatar", {})
        await world.send(ws, {
            "type": "interior_transition",
            "action": "business_exit",
            "business_id": business_id,
            "interior_id": "",
            "interior_floor": 0,
            "position": return_pose,
            "server_time_ms": int(time.time() * 1000),
        })
        await send_existing_peers(room, account, ws, entry)
        await world.broadcast_pose(room, account.id, pose_message)
        return {
            "success": True,
            "business_id": business_id,
            "position": return_pose,
            "interior_id": "",
        }
