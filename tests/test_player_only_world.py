#!/usr/bin/env python3
"""Static guard: the city has no ambient pedestrians/NPC population."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")

for forbidden in (
    "_build_pedestrians",
    "CityPedestrian_",
    "PEDESTRIAN_SCRIPT",
    "CROWD_NPC_VISUAL_SCRIPT",
):
    assert forbidden not in main, f"Runtime still creates city NPCs: {forbidden}"

assert "func _on_live_player_update" in main
assert "func _on_live_player_avatar" in main
assert "live_player_update.emit" in api
assert "live_player_avatar.emit" in api
assert '@app.websocket("/ws/world/{room}")' in backend
assert '"player_joined"' in backend
assert '"player_left"' in backend

# Only remote accounts received by the authenticated world socket can create
# RemotePlayer_* visuals; no local ambient population is spawned at boot.
assert 'remote.name = "RemotePlayer_" + str(account_id)' in main
assert "remote_players[account_id] = remote" in main
print("PASS: no ambient NPC/pedestrian spawning; remote characters are created from live multiplayer events only.")
