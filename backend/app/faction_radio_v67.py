from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text


FACTION_LABELS = {
    "police": "الشرطة",
    "ems": "الطب والإسعاف",
    "army": "الجيش",
    "republican_guard": "الحرس الجمهوري",
}


def register_v67_radio(
    app: FastAPI,
    current_account,
    db_dep,
    FactionMembership,
    livekit_access_token,
    configured_livekit_public_url,
    account_server_id,
) -> None:
    def _gang_membership(db, account_id: int):
        # Membership is valid only on the same selected server as its gang owner.
        # A player switching servers must not carry an old gang radio identity.
        server_id = account_server_id(account_id)
        if not server_id:
            return None
        return db.execute(text(
            "SELECT g.id AS gang_id, g.name AS gang_name, m.rank AS rank "
            "FROM v24_gang_members m "
            "JOIN v24_gangs g ON g.id=m.gang_id "
            "JOIN accounts member_account ON member_account.id=m.account_id "
            "JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id "
            "WHERE m.account_id=:aid AND m.active=TRUE "
            "AND member_account.server_id=gang_owner.server_id "
            "AND member_account.server_id=:server LIMIT 1"
        ), {"aid": account_id, "server": server_id}).mappings().first()

    def _available_channels(account, db) -> list[dict]:
        channels: list[dict] = []
        member = db.get(FactionMembership, account.id)
        if member and member.faction_id in FACTION_LABELS:
            # Membership is the unlock condition: joining a faction grants only
            # that faction's private radio, including while off duty.
            channels.append({
                "id": "faction:" + member.faction_id,
                "label": "لاسلكي " + FACTION_LABELS[member.faction_id],
                "kind": "faction",
                "on_duty": bool(member.on_duty),
                "available": True,
            })
        # A player has one radio identity at a time. If they are an accepted
        # member of one of the four factions, that faction radio takes priority
        # and no gang radio is exposed to the same account.
        if member and member.faction_id in FACTION_LABELS:
            return channels
        gang = _gang_membership(db, account.id)
        if gang:
            channels.append({
                "id": "gang:" + str(int(gang["gang_id"])),
                "label": "لاسلكي العصابة " + str(gang["gang_name"])[:40],
                "kind": "gang",
                "on_duty": True,
                "available": True,
            })
        # No cross-faction or cross-gang frequencies: each membership exposes
        # only its own isolated room.
        unique: dict[str, dict] = {item["id"]: item for item in channels}
        return list(unique.values())

    def _authorize_channel(account, db, channel_id: str) -> tuple[str, str]:
        member = db.get(FactionMembership, account.id)
        if channel_id.startswith("faction:"):
            faction_id = channel_id.split(":", 1)[1]
            if faction_id not in FACTION_LABELS or not member or member.faction_id != faction_id:
                raise HTTPException(403, "هذا التردد مخصص لأعضاء الفصيل فقط.")
            return "faction:" + faction_id, "faction"
        if channel_id.startswith("gang:"):
            if member and member.faction_id in FACTION_LABELS:
                raise HTTPException(403, "عضوية الفصيل تمنح لاسلكي الفصيل فقط.")
            try:
                gang_id = int(channel_id.split(":", 1)[1])
            except (TypeError, ValueError):
                raise HTTPException(400, "معرّف تردد العصابة غير صالح.")
            gang = _gang_membership(db, account.id)
            if not gang or int(gang["gang_id"]) != gang_id:
                raise HTTPException(403, "هذا التردد مخصص لأعضاء العصابة النشطين فقط.")
            return "gang:" + str(gang_id), "gang"
        raise HTTPException(400, "التردد اللاسلكي غير معروف.")

    @app.get("/v67/radio/channels")
    def radio_channels(account=Depends(current_account), db=Depends(db_dep)):
        channels = _available_channels(account, db)
        return {
            "channels": channels,
            "voice_ready": bool(configured_livekit_public_url()),
            "provider": "LiveKit WebRTC",
            "note": "الترددات خاصة بعضوية الخادم ولا يمكن اختيار قناة غير مصرح بها.",
        }

    @app.post("/v67/radio/token")
    def radio_token(data: dict, account=Depends(current_account), db=Depends(db_dep)):
        channel_id = str(data.get("channel_id", "")).strip()
        room_name, channel_kind = _authorize_channel(account, db, channel_id)
        public_url = configured_livekit_public_url()
        if not public_url:
            raise HTTPException(503, "خدمة اللاسلكي غير مهيأة حالياً على الخادم.")
        server_id = account_server_id(account.id)
        scope = "".join(ch for ch in str(server_id or "").lower()[:24] if ch.isalnum() or ch in "-_")
        if not scope:
            raise HTTPException(409, "لا يوجد خادم شخصية صالح لقناة اللاسلكي.")
        if channel_kind == "faction":
            room_name = f"wise-{scope}-faction-{room_name.split(chr(58), 1)[1]}"
        else:
            room_name = f"wise-{scope}-gang-{room_name.split(chr(58), 1)[1]}"
        token = livekit_access_token(account.id, room_name)
        return {
            "channel_id": channel_id,
            "room": room_name,
            "url": public_url,
            "token": token,
            "kind": channel_kind,
            "transport": "LiveKit WebRTC",
            "expires_in": 3600,
        }
