"""Shared Redis-backed account session and presence registry.

Production never silently falls back to process-local state. Session ownership
tokens ensure that a stale socket from an older connection cannot unregister a
newer connection on another worker or shard.
"""
from __future__ import annotations

import json
import os
import secrets
import time
from typing import Any

try:
    import redis
except ImportError:  # pragma: no cover - dependency is pinned in production
    redis = None


_REGISTER_LUA = """
local old = redis.call('GET', KEYS[1])
if old then
  local ok, decoded = pcall(cjson.decode, old)
  if ok and decoded.server_id and decoded.server_id ~= ARGV[2] then
    redis.call('ZREM', 'wise:presence:' .. decoded.server_id, ARGV[1])
  end
end
redis.call('SET', KEYS[1], ARGV[3], 'EX', ARGV[4])
redis.call('ZADD', KEYS[2], ARGV[5], ARGV[1])
return 1
"""

_REMOVE_LUA = """
local current = redis.call('GET', KEYS[1])
if not current then return 0 end
local ok, decoded = pcall(cjson.decode, current)
if not ok then return 0 end
if decoded.session_token ~= ARGV[2] or decoded.server_id ~= ARGV[3] then return 0 end
redis.call('DEL', KEYS[1])
redis.call('ZREM', KEYS[2], ARGV[1])
return 1
"""


_TOUCH_LUA = """
local current = redis.call('GET', KEYS[1])
if not current then return 0 end
local ok, decoded = pcall(cjson.decode, current)
if not ok then return 0 end
if decoded.session_token ~= ARGV[2] or decoded.server_id ~= ARGV[3] then return 0 end
decoded.last_seen = tonumber(ARGV[4])
decoded.room = ARGV[5]
redis.call('SET', KEYS[1], cjson.encode(decoded), 'EX', ARGV[6])
redis.call('ZADD', KEYS[2], ARGV[4], ARGV[1])
return 1
"""

class ClusterRegistry:
    def __init__(self) -> None:
        self.server_id = os.getenv("GAME_SERVER_ID", "main").strip() or "main"
        self.ttl_seconds = max(15, min(300, int(os.getenv("CLUSTER_SESSION_TTL_SECONDS", "45"))))
        self.production = os.getenv("APP_ENV", "development").strip().lower() == "production"
        self.redis_url = os.getenv("REDIS_URL", "").strip()
        self._redis = None
        self._local: dict[int, dict[str, Any]] = {}

        if self.production and not self.redis_url:
            raise RuntimeError("Production requires REDIS_URL; process-local presence is development-only")
        if self.production and redis is None:
            raise RuntimeError("Production requires the redis Python package")
        if self.redis_url and redis is not None:
            self._redis = redis.Redis.from_url(
                self.redis_url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
                health_check_interval=15,
            )
        if self.production:
            try:
                self._redis.ping()
            except Exception as exc:
                raise RuntimeError("Production Redis is unavailable; refusing split-brain presence") from exc

    @property
    def mode(self) -> str:
        return "redis" if self._redis is not None else "process_local"

    def _require_redis(self) -> None:
        if self.production and self._redis is None:
            raise RuntimeError("Shared Redis presence is unavailable in production")

    def _redis_failed(self, exc: Exception) -> None:
        if self.production:
            raise RuntimeError("Shared Redis operation failed; production presence is fail-closed") from exc
        self._redis = None

    def _session_key(self, account_id: int) -> str:
        return f"wise:session:{int(account_id)}"

    def _presence_key(self) -> str:
        return f"wise:presence:{self.server_id}"

    def register(self, account_id: int, room: str, session_token: str) -> None:
        if not session_token or len(session_token) < 16:
            raise ValueError("A per-connection session token is required")
        now = time.time()
        payload = {
            "account_id": int(account_id),
            "server_id": self.server_id,
            "room": room[:40],
            "last_seen": now,
            "session_token": session_token,
        }
        if self._redis is not None:
            try:
                self._redis.eval(
                    _REGISTER_LUA,
                    2,
                    self._session_key(account_id),
                    self._presence_key(),
                    str(int(account_id)),
                    self.server_id,
                    json.dumps(payload, separators=(",", ":")),
                    str(self.ttl_seconds),
                    str(now),
                )
                return
            except Exception as exc:
                self._redis_failed(exc)
        self._require_redis()
        previous = self._local.get(int(account_id))
        self._local[int(account_id)] = payload
        # The local registry represents this process only; ownership is still
        # checked before cleanup so stale connection callbacks are harmless.
        if previous and previous.get("session_token") == session_token:
            previous.update(payload)

    def touch(self, account_id: int, room: str, session_token: str) -> bool:
        if not session_token:
            return False
        now = time.time()
        if self._redis is not None:
            try:
                return bool(self._redis.eval(
                    _TOUCH_LUA,
                    2,
                    self._session_key(account_id),
                    self._presence_key(),
                    str(int(account_id)),
                    session_token,
                    self.server_id,
                    str(now),
                    room[:40],
                    str(self.ttl_seconds),
                ))
            except Exception as exc:
                self._redis_failed(exc)
        self._require_redis()
        current = self._local.get(int(account_id))
        if not current or current.get("session_token") != session_token:
            return False
        current["last_seen"] = now
        current["room"] = room[:40]
        return True

    def remove(self, account_id: int, session_token: str) -> bool:
        if not session_token:
            return False
        if self._redis is not None:
            try:
                removed = self._redis.eval(
                    _REMOVE_LUA,
                    2,
                    self._session_key(account_id),
                    self._presence_key(),
                    str(int(account_id)),
                    session_token,
                    self.server_id,
                )
                return bool(removed)
            except Exception as exc:
                self._redis_failed(exc)
        self._require_redis()
        current = self._local.get(int(account_id))
        if not current or current.get("session_token") != session_token:
            return False
        self._local.pop(int(account_id), None)
        return True

    def online_count(self) -> int:
        cutoff = time.time() - self.ttl_seconds
        if self._redis is not None:
            try:
                self._redis.zremrangebyscore(self._presence_key(), 0, cutoff)
                return int(self._redis.zcard(self._presence_key()))
            except Exception as exc:
                self._redis_failed(exc)
        self._require_redis()
        stale = [aid for aid, item in self._local.items() if float(item.get("last_seen", 0)) < cutoff]
        for aid in stale:
            self._local.pop(aid, None)
        return len(self._local)

    def health(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "mode": self.mode,
            "server_id": self.server_id,
            "ttl_seconds": self.ttl_seconds,
            "shared": False,
        }
        if self._redis is None:
            return result
        try:
            result["shared"] = bool(self._redis.ping())
            if result["shared"]:
                result["online"] = self.online_count()
        except Exception as exc:
            result["shared"] = False
            result["error"] = type(exc).__name__
        return result
