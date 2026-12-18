from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_capture_rewards_are_forwarded_only_from_dedicated_server():
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    capture = (ROOT / "scripts/systems/capture_control_service.gd").read_text(encoding="utf-8")
    assert "multiplayer.multiplayer_peer == null or not multiplayer.is_server()" in api
    assert "WISE_CITY_GAME_SERVER_TOKEN" in api
    assert "X-Wise-Game-Server-Token" in api
    assert "v65_server_capture_complete" in capture
    assert "MIN_CAPTURE_PARTICIPATION_SECONDS := 5.0" in capture


def test_capture_rewards_preserve_public_zones_and_gang_activity_separation():
    backend = (ROOT / "backend/app/v65_gang_rewards.py").read_text(encoding="utf-8")
    assert '"mountain"' in backend and '"city"' in backend and '"port"' in backend
    assert '"industrial_complex"' in backend
    assert '"smuggling_route"' in backend
    assert '"resource_yard"' in backend
    assert '"/internal/v65/capture/complete"' in backend
    assert '"/internal/v65/rewards/tick"' in backend
    assert '"/internal/v65/gangs/activity/complete"' in backend


def test_periodic_and_daily_reward_claims_are_database_idempotent():
    backend = (ROOT / "backend/app/v65_gang_rewards.py").read_text(encoding="utf-8")
    assert "UniqueConstraint(\"reference\"" in backend
    assert "UniqueConstraint(\"zone_id\", \"day_key\", \"surprise_type\"" in backend
    assert "periodic:{state.zone_id}:{cycle_key}:{account_id}" in backend
    assert 'f"surprise:{surprise.zone_id}:{day_key}:gold:{account_id}"' in backend
    assert "last_periodic_at" in backend
