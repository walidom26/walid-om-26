from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException


WORLD_VOICE_ROOM = "wise-city-world-main"


def register_v66_voice(
    app: FastAPI,
    current_account,
    livekit_access_token,
    configured_livekit_public_url,
) -> None:
    @app.post("/v66/voice/world-token")
    def world_voice_token(account=Depends(current_account)):
        public_url = configured_livekit_public_url()
        if not public_url:
            raise HTTPException(503, "خدمة صوت المدينة غير مهيأة حالياً.")
        room = WORLD_VOICE_ROOM
        token = livekit_access_token(account.id, room)
        return {
            "room": room,
            "url": public_url,
            "token": token,
            "mode": "world_push_to_talk",
        }
