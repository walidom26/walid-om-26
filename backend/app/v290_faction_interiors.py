"""V290: server-authoritative shared instances for official faction interiors."""
from __future__ import annotations

import copy
import math
import time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field


class InteriorEnterRequest(BaseModel):
    interior_id: str = Field(min_length=3, max_length=48)


class InteriorFloorRequest(BaseModel):
    faction_id: str = Field(min_length=3, max_length=32)
    room_id: str = Field(min_length=3, max_length=48)
    floor_index: int = Field(ge=0, le=3)


INTERIORS = {
    "police_hq": {
        "faction_id": "police",
        "room_id": "public_lobby",
        "spawn": {"x": 0.0, "y": -149.75, "z": 5.5, "heading": 0.0},
    },
    "army_hq": {
        "faction_id": "army",
        "room_id": "gate",
        "spawn": {"x": 0.0, "y": -299.75, "z": 5.5, "heading": 0.0},
    },
    "republican_guard_hq": {
        "faction_id": "republican_guard",
        "room_id": "reception",
        "spawn": {"x": 0.0, "y": -449.75, "z": 5.5, "heading": 0.0},
    },
    "ems_hospital": {
        "faction_id": "ems",
        "room_id": "reception",
        "spawn": {"x": 0.0, "y": -599.75, "z": 9.5, "heading": 0.0},
    },
}

FLOOR_LAYOUTS = {
    "police_hq": {
        "faction_id": "police",
        "room_ids": ["public_lobby", "traffic_office", "operations_command", "chief_office"],
        "position": lambda floor: (12.2, -149.7 + floor * 4.25, 3.0),
    },
    "army_hq": {
        "faction_id": "army",
        "room_ids": ["gate", "base_hall", "command_hall"],
        "position": lambda floor: (15.0, -299.7 + floor * 4.0, 0.0),
    },
    "republican_guard_hq": {
        "faction_id": "republican_guard",
        "room_ids": ["reception", "service_hall", "upper_hall"],
        "position": lambda floor: (15.0, -449.7 + floor * 4.2, 0.0),
    },
    "ems_hospital": {
        "faction_id": "ems",
        "room_ids": ["medical_supply_store", "reception", "patient_ward"],
        "position": lambda floor: (0.0, [-604.7, -599.7, -595.1][floor], 8.0),
    },
}


def register_v290_faction_interiors(app, current_account, db_dep, ns):
    """Register authenticated, proximity-checked entry/exit routes."""

    world = ns["live_world"]
    room_authority = ns["v27_room_access_authority"]
    actor_near = ns["v27_actor_near_faction_hq"]

    def ensure_not_restrained(account, entry, action_label: str) -> None:
        """Re-read custody/restraint before every sensitive interior transition.

        The world socket refresh helpers are intentionally throttled for the
        high-frequency movement loop. A door/elevator request is security
        sensitive, so invalidate those per-session snapshots before checking;
        otherwise a newly applied jail/cuff could be bypassed during the
        one-second movement-cache window.
        """
        custody_refresh = ns.get("refresh_socket_custody")
        restraint_refresh = ns.get("refresh_socket_restraint")
        if not callable(custody_refresh) or not callable(restraint_refresh):
            raise HTTPException(503, "تعذر التحقق من حالة السجن والتقييد حالياً")
        entry["custody_checked_at"] = 0.0
        jailed_until = int(custody_refresh(account.id, entry))
        if jailed_until > int(time.time()):
            raise HTTPException(403, f"لا يمكن {action_label} أثناء تنفيذ عقوبة السجن")
        entry["restraint_checked_at"] = 0.0
        if restraint_refresh(account.id, entry):
            raise HTTPException(403, f"لا يمكن {action_label} أثناء التقييد")

    def active_session(account):
        session = world.by_account.get(account.id)
        if not session:
            raise HTTPException(409, "يلزم اتصال عالم نشط لتنفيذ انتقال المبنى")
        room, ws = session
        account_server = str(getattr(account, "server_id", "main") or "main")
        if room.split(":", 1)[0] != account_server:
            raise HTTPException(403, "جلسة العالم لا تطابق خادم الشخصية")
        entry = world.rooms.get(room, {}).get(account.id)
        if not entry or entry.get("ws") is not ws:
            raise HTTPException(409, "جلسة اللاعب انتهت أو تم استبدالها")
        return room, ws, entry

    def public_pose(state):
        return {
            "x": float(state["x"]),
            "y": float(state["y"]),
            "z": float(state["z"]),
            "heading": float(state.get("heading", 0.0)),
        }

    async def send_existing_peers(room, account, ws, entry):
        source = entry.get("state") or {}
        interior_id = str(entry.get("interior_id") or "")
        radius_sq = world.POSE_INTEREST_RADIUS * world.POSE_INTEREST_RADIUS
        for other_id, other in list(world.rooms.get(room, {}).items()):
            if other_id == account.id:
                continue
            if str(other.get("interior_id") or "") != interior_id:
                continue
            if int(other.get("interior_floor", 0)) != int(entry.get("interior_floor", 0)):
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
            avatar = world.personalize_avatar(entry, other_id, other.get("avatar", {}))
            await world.send(ws, {
                "type": "player_position",
                "account_id": other_id,
                **target,
                "avatar": avatar,
                "seq": other.get("last_seq", 0),
                "interior_id": interior_id,
                "interior_floor": int(other.get("interior_floor", 0)),
                "server_time_ms": int(time.time() * 1000),
            })

    @app.post("/v290/interiors/enter")
    async def v290_interior_enter(
        data: InteriorEnterRequest,
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        spec = INTERIORS.get(data.interior_id)
        if spec is None:
            raise HTTPException(404, "المبنى غير موجود في سجل الانتقالات المشتركة")
        room, ws, entry = active_session(account)
        if entry.get("interior_id"):
            raise HTTPException(409, "أنت داخل مبنى بالفعل؛ اخرج أولاً")
        if not isinstance(entry.get("state"), dict):
            raise HTTPException(409, "لم تصل حالة حركة موثوقة من خادم العالم")
        ensure_not_restrained(account, entry, "دخول المبنى")

        authorized = room_authority(
            account, spec["faction_id"], spec["room_id"], db
        )
        if not isinstance(authorized, dict) or not authorized.get("allowed", False):
            reason = authorized.get("reason", "denied") if isinstance(authorized, dict) else "denied"
            raise HTTPException(403, f"رفضت صلاحية المبنى: {reason}")
        # Public reception doors still require physical presence at the medical
        # or civic building; public means no faction membership, not teleport.
        if not actor_near(account, spec["faction_id"]):
            raise HTTPException(403, "يجب الاقتراب من مدخل المبنى قبل الدخول")

        return_pose = public_pose(entry["state"])
        await world.broadcast_leave(room, account.id)
        entry["interior_return_pose"] = copy.deepcopy(return_pose)
        entry["interior_id"] = data.interior_id
        entry["interior_floor"] = 0
        target = dict(spec["spawn"])
        update_result = world.set_authoritative_pose(
            account.id, target["x"], target["y"], target["z"], target["heading"]
        )
        if update_result is None:
            entry["interior_id"] = ""
            entry.pop("interior_return_pose", None)
            raise HTTPException(409, "تعذر تثبيت موضع الدخول في خادم العالم")
        _, pose_message = update_result
        pose_message["interior_id"] = data.interior_id
        pose_message["interior_floor"] = 0
        pose_message["avatar"] = entry.get("avatar", {})
        await world.send(ws, {
            "type": "interior_transition",
            "action": "enter",
            "interior_id": data.interior_id,
            "interior_floor": 0,
            "position": target,
            "server_time_ms": int(time.time() * 1000),
        })
        await send_existing_peers(room, account, ws, entry)
        await world.broadcast_pose(room, account.id, pose_message)
        return {
            "success": True,
            "interior_id": data.interior_id,
            "position": target,
            "instance_scope": "server_and_faction_interior",
        }

    @app.post("/v290/interiors/floor")
    async def v290_interior_floor(
        data: InteriorFloorRequest,
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        room, ws, entry = active_session(account)
        ensure_not_restrained(account, entry, "استخدام المصعد")
        interior_id = str(entry.get("interior_id") or "")
        layout = FLOOR_LAYOUTS.get(interior_id)
        if layout is None:
            raise HTTPException(409, "انت لست داخل مقر يدعم المصاعد المشتركة")
        if data.faction_id != layout["faction_id"]:
            raise HTTPException(403, "الفصيل المطلوب لا يطابق المبنى الحالي")
        if data.floor_index >= len(layout["room_ids"]):
            raise HTTPException(400, "رقم الطابق غير متاح لهذا المبنى")
        expected_room = layout["room_ids"][data.floor_index]
        if data.room_id != expected_room:
            raise HTTPException(403, "معرّف الغرفة لا يطابق الطابق المطلوب")
        authorized = room_authority(account, data.faction_id, data.room_id, db)
        if not isinstance(authorized, dict) or not authorized.get("allowed", False):
            reason = authorized.get("reason", "denied") if isinstance(authorized, dict) else "denied"
            raise HTTPException(403, f"رفضت صلاحية الطابق: {reason}")
        x, y, z = layout["position"](data.floor_index)
        update_result = world.set_authoritative_pose(account.id, x, y, z)
        if update_result is None:
            raise HTTPException(409, "تعذر تثبيت الطابق في خادم العالم")
        entry["interior_floor"] = data.floor_index
        _, pose_message = update_result
        pose_message["interior_id"] = interior_id
        pose_message["interior_floor"] = data.floor_index
        pose_message["avatar"] = entry.get("avatar", {})
        position = public_pose(entry["state"])
        await world.send(ws, {
            "type": "interior_transition",
            "action": "floor",
            "interior_id": interior_id,
            "floor_index": data.floor_index,
            "interior_floor": data.floor_index,
            "position": position,
            "server_time_ms": int(time.time() * 1000),
        })
        await send_existing_peers(room, account, ws, entry)
        await world.broadcast_pose(room, account.id, pose_message)
        return {
            "success": True,
            "interior_id": interior_id,
            "floor_index": data.floor_index,
            "position": position,
        }

    @app.post("/v290/interiors/exit")
    async def v290_interior_exit(
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        room, ws, entry = active_session(account)
        ensure_not_restrained(account, entry, "مغادرة المبنى")
        interior_id = str(entry.get("interior_id") or "")
        if interior_id not in INTERIORS:
            raise HTTPException(409, "لا توجد جلسة مبنى مشتركة للخروج منها")
        return_pose = entry.get("interior_return_pose")
        if not isinstance(return_pose, dict):
            raise HTTPException(409, "موضع العودة غير متاح؛ اخرج من خلال باب المبنى مجدداً")
        previous_floor = int(entry.get("interior_floor", 0))

        await world.broadcast_leave(room, account.id)
        entry["interior_id"] = ""
        entry["interior_floor"] = 0
        entry.pop("interior_return_pose", None)
        update_result = world.set_authoritative_pose(
            account.id,
            return_pose["x"],
            return_pose["y"],
            return_pose["z"],
            return_pose.get("heading", 0.0),
        )
        if update_result is None:
            # Restore enough session metadata for a safe retry rather than leave
            # the player in an untracked dimension.
            entry["interior_id"] = interior_id
            entry["interior_floor"] = previous_floor
            entry["interior_return_pose"] = copy.deepcopy(return_pose)
            raise HTTPException(409, "تعذر تثبيت موضع الخروج؛ أعد المحاولة")
        _, pose_message = update_result
        pose_message["interior_id"] = ""
        pose_message["avatar"] = entry.get("avatar", {})
        await world.send(ws, {
            "type": "interior_transition",
            "action": "exit",
            "interior_id": "",
            "interior_floor": 0,
            "position": return_pose,
            "server_time_ms": int(time.time() * 1000),
        })
        await send_existing_peers(room, account, ws, entry)
        await world.broadcast_pose(room, account.id, pose_message)
        return {
            "success": True,
            "interior_id": "",
            "position": return_pose,
            "exited_from": interior_id,
        }
