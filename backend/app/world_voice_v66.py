from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException


def world_voice_room(server_id: str) -> str:
    """Keep proximity voice isolated to the account selected game server."""
    scope = "".join(ch for ch in str(server_id).lower()[:24] if ch.isalnum() or ch in "-_")
    if not scope:
        raise HTTPException(409, "لا يوجد خادم شخصية صالح لقناة الصوت.")
    return "wise-city-world-" + scope


def register_v66_voice(
    app: FastAPI,
    current_account,
    livekit_access_token,
    configured_livekit_public_url,
    account_server_id,
) -> None:
    @app.post("/v66/voice/world-token")
    def world_voice_token(account=Depends(current_account)):
        public_url = configured_livekit_public_url()
        if not public_url:
            raise HTTPException(503, "خدمة صوت المدينة غير مهيأة حالياً.")
        server_id = account_server_id(account.id)
        if not server_id:
            raise HTTPException(409, "لا يوجد خادم شخصية صالح لقناة الصوت.")
        room = world_voice_room(server_id)
        token = livekit_access_token(account.id, room)
        return {
            "room": room,
            "url": public_url,
            "token": token,
            "mode": "world_push_to_talk",
        }
