"""Configuration-driven directory for WISE CITY RP game shards.

Only the main shard is enabled by default. Additional entries are visible as
planned servers, but are not advertised as playable until an operator supplies
a live WebSocket endpoint and changes their status to online.
"""
from __future__ import annotations

import json
import os
from typing import Any

_ALLOWED_STATUS = {"online", "draining", "maintenance", "offline", "configured"}


def _clean(value: Any, default: str = "", limit: int = 96) -> str:
    text = str(value if value is not None else default).strip()
    return text[:limit]


def _server(raw: dict[str, Any]) -> dict[str, Any]:
    server_id = _clean(raw.get("server_id"), "main", 40)
    if not server_id or any(
        ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
        for ch in server_id
    ):
        raise ValueError("invalid server_id")
    status = _clean(raw.get("status"), "configured", 20).lower()
    if status not in _ALLOWED_STATUS:
        status = "configured"
    capacity = max(1, min(100000, int(raw.get("capacity", 1000))))
    ws_url = _clean(raw.get("ws_url"), "", 512)
    if ws_url and not ws_url.startswith(("wss://", "ws://")):
        raise ValueError("ws_url must use ws:// or wss://")
    if status == "online" and not ws_url:
        status = "maintenance"
    return {
        "server_id": server_id,
        "name": _clean(raw.get("name"), server_id, 80),
        "logo_key": _clean(raw.get("logo_key"), server_id, 40),
        "brand_color": _clean(raw.get("brand_color"), "#C9A45C", 16),
        "playable": status == "online" and bool(ws_url),
        "region": "WISE CITY",
        "world": _clean(raw.get("world"), "wise-city", 48),
        "protocol": max(1, int(raw.get("protocol", 22))),
        "capacity": capacity,
        "status": status,
        "ws_url": ws_url or None,
        "measured_capacity": bool(raw.get("measured_capacity", False)),
    }


def _default_servers() -> list[dict[str, Any]]:
    """Return four branded slots for the same WISE CITY map; only main is playable."""
    main_ws = os.getenv("GAME_SERVER_WS_URL", "").strip()
    if not main_ws.startswith(("wss://", "ws://")):
        main_ws = ""
    return [
        _server({
            "server_id": os.getenv("GAME_SERVER_ID", "main"),
            "name": os.getenv("GAME_SERVER_NAME", "WISE CITY | LEGACY"),
            "region": "WISE CITY",
            "world": "wise-city",
            "protocol": os.getenv("GAME_PROTOCOL", "22"),
            "capacity": os.getenv("GAME_SERVER_CAPACITY", "1000"),
            "status": os.getenv("GAME_SERVER_STATUS", "online" if main_ws else "maintenance"),
            "logo_key": "legacy_crest",
            "brand_color": "#C9A45C",
            "ws_url": main_ws,
            "measured_capacity": os.getenv("GAME_SERVER_MEASURED_CAPACITY", "false").lower() == "true",
        }),
        _server({
            "server_id": "elite",
            "name": "WISE CITY | ELITE",
            "region": "WISE CITY",
            "world": "wise-city",
            "capacity": 1000,
            "status": "configured",
            "logo_key": "elite_mark",
            "brand_color": "#55B7E8",
        }),
        _server({
            "server_id": "royal",
            "name": "WISE CITY | ROYAL",
            "region": "WISE CITY",
            "world": "wise-city",
            "capacity": 1000,
            "status": "configured",
            "logo_key": "royal_mark",
            "brand_color": "#B58AE8",
        }),
        _server({
            "server_id": "prime",
            "name": "WISE CITY | PRIME",
            "region": "WISE CITY",
            "world": "wise-city",
            "capacity": 1000,
            "status": "configured",
            "logo_key": "prime_mark",
            "brand_color": "#69C69B",
        }),
    ]


def configured_servers() -> list[dict[str, Any]]:
    raw_json = os.getenv("GAME_SERVERS_JSON", "").strip()
    if raw_json:
        try:
            raw_list = json.loads(raw_json)
            if not isinstance(raw_list, list):
                raise ValueError("GAME_SERVERS_JSON must be a list")
            servers = [_server(item) for item in raw_list if isinstance(item, dict)]
        except (ValueError, TypeError, json.JSONDecodeError):
            servers = []
    else:
        servers = []
    if not servers:
        servers = _default_servers()

    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for item in servers:
        if item["server_id"] not in seen:
            seen.add(item["server_id"])
            result.append(item)
    return result


def public_directory(local_online: int = 0, local_server_id: str = "main") -> dict[str, Any]:
    servers = configured_servers()
    for item in servers:
        if item["server_id"] == local_server_id:
            item["online"] = max(0, int(local_online))
        else:
            item["online"] = None
    return {
        "protocol": max(item["protocol"] for item in servers),
        "servers": servers,
        "scope": "configured_directory_local_presence",
        "notes": [
            "capacity is an operator-configured limit, not a universal performance guarantee",
            "online is local-process presence until shared presence/Redis is enabled",
            "all server slots use the same WISE CITY map and game content",
            "configured servers are planned slots and are not playable until deployed",
        ],
    }
