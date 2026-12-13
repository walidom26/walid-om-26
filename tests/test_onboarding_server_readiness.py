#!/usr/bin/env python3
"""Static regression gates for the first-run account/server onboarding flow.

These checks guard the contract only; Godot import and Android runtime tests
remain mandatory before release.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
ui = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit("FAIL: " + message)
    print("PASS: " + message)


require('var api_base_url := ""' in api, "API URL has no fake localhost production default")
require('func check_server_health() -> Error:' in api, "client exposes a server readiness probe")
require('_send("health_check", "/ready", HTTPClient.METHOD_GET, {}, false)' in api,
        "readiness probe checks the database-backed /ready endpoint")
require('if api_base_url.strip_edges().is_empty():' in api,
        "client refuses requests without a configured API URL")
require('@app.get("/ready")' in backend and '"status":"ready"' in backend,
        "backend exposes a database readiness endpoint")

require('عنوان API الآمن' in ui, "onboarding exposes the secure API URL field")
require('ApiClient.configure_server(_server.text)' in ui, "server URL is explicitly saved")
require('اختبار اتصال الخادم وقاعدة البيانات' in ui, "onboarding exposes a real connection test")
require('ApiClient.check_server_health()' in ui, "connection button invokes the readiness probe")
require('operation == "health_check"' in ui, "health-check responses have a dedicated UI handler")
require('str(payload.get("status", "")) == "ready"' in ui,
        "UI reports ready only when the backend database is ready")
require('ApiClient.fetch_profile()' in ui, "successful authentication fetches the player profile")
require('ApiClient.fetch_character_appearance()' in ui,
        "profile handoff fetches the persisted character appearance")
require('ApiClient.save_character_appearance(' in ui,
        "character creation persists appearance through the API")
require('func _show_first_entry_tutorial() -> void:' in ui,
        "new characters receive a guided first-entry orientation")
require('func fetch_onboarding_progress() -> Error:' in api and
        '"/onboarding/progress"' in api and 'func save_onboarding_progress(step: int' in api,
        "client reads and saves tutorial progress through the authenticated character API")
require('@app.get("/onboarding/progress")' in backend and
        '@app.put("/onboarding/progress")' in backend and
        'class CharacterOnboarding(Base):' in backend,
        "tutorial state is persisted server-side for each character slot")
require('ApiClient.fetch_onboarding_progress()' in ui and
        'ApiClient.save_onboarding_progress(next_step, next_step == step_count)' in ui,
        "tutorial progress is loaded and committed to the server before advancing")
require('user://wise_city_onboarding.cfg' in ui and 'completed' in ui,
        "local tutorial state is only a cache of the server-authoritative progress")
require('data.step > row.step + 1' in backend and
        'Orientation progress cannot move backwards' in backend,
        "backend prevents skipped or regressed tutorial steps")
require('elif bool(GameCore.profile.get("onboarding_completed", false)):' in
        (ROOT / "scripts/main.gd").read_text(encoding="utf-8") and
        'Vector3(0.0, 0.15, -1330.0)' in (ROOT / "scripts/main.gd").read_text(encoding="utf-8"),
        "first-time character enters at the central hospital after orientation")

print("Onboarding static regression gates passed; this is not a substitute for live HTTPS, Godot, or phone testing.")
