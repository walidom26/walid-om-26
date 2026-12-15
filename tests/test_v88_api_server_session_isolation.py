"""V88 source contract for safe API endpoint changes and session isolation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_CLIENT = ROOT / "scripts" / "systems" / "api_client.gd"


def test_public_api_endpoints_require_https():
    source = API_CLIENT.read_text(encoding="utf-8")
    assert "func _is_valid_server_url(url: String) -> bool:" in source
    assert 'scheme == "http://" and host not in ["localhost", "127.0.0.1"]' in source
    assert "authority.contains(\"@\")" in source
    assert 'clean.contains("?")' in source and 'clean.contains("#")' in source


def test_changing_server_clears_old_session_and_world_connection():
    source = API_CLIENT.read_text(encoding="utf-8")
    configure = source.split("func configure_server(url: String) -> bool:", 1)[1].split(
        "\nfunc ", 1
    )[0]
    assert "stop_world_session()" in configure
    assert 'access_token = ""' in configure
    assert "selected_server_ws_url = \"\"" in configure
    assert "_save_config()" in configure


def test_saved_server_url_is_validated_before_session_is_loaded():
    source = API_CLIENT.read_text(encoding="utf-8")
    load = source.split("func _load_config() -> void:", 1)[1].split(
        "\nfunc ", 1
    )[0]
    assert "_is_valid_server_url(saved_url)" in load
    assert 'access_token = str(cfg.get_value("session", "character_token", cfg.get_value("session", "token", "")))' in load
    assert 'global_access_token = str(cfg.get_value("session", "global_token", ""))' in load
    assert 'access_token = ""' in load

def test_remote_websocket_endpoint_is_not_persisted_with_bearer_session():
    source = API_CLIENT.read_text(encoding="utf-8")
    save = source.split("func _save_config() -> void:", 1)[1].split(
        "\nfunc ", 1
    )[0]
    load = source.split("func _load_config() -> void:", 1)[1].split(
        "\nfunc ", 1
    )[0]
    assert 'cfg.set_value("server", "ws_url"' not in save
    assert 'cfg.get_value("server", "ws_url"' not in load
    assert "selected_server_ws_url = str(" not in load

def test_server_change_is_blocked_while_old_host_request_is_in_flight():
    source = API_CLIENT.read_text(encoding="utf-8")
    configure = source.split("func configure_server(url: String) -> bool:", 1)[1].split(
        "\nfunc ", 1
    )[0]
    assert "_http.get_http_client_status() != HTTPClient.STATUS_DISCONNECTED" in configure
    assert "Do not let an in-flight response from the old host" in configure
