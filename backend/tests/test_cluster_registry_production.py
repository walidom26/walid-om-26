"""Production Redis presence must fail closed instead of using process-local state."""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from app.cluster_registry import ClusterRegistry


class BrokenRedis:
    def __init__(self) -> None:
        self.fail_ping = False

    def ping(self):
        if self.fail_ping:
            raise OSError("redis connection refused")
        return True

    def set(self, *args, **kwargs):
        raise OSError("redis connection refused")

    def eval(self, *args, **kwargs):
        raise OSError("redis connection refused")


class ClusterRegistryProductionTests(unittest.TestCase):
    def test_production_requires_redis_url(self):
        with patch.dict(os.environ, {"APP_ENV": "production"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "requires REDIS_URL"):
                ClusterRegistry()

    def test_production_redis_failure_never_falls_back_to_local(self):
        broken = BrokenRedis()
        with patch.dict(
            os.environ,
            {"APP_ENV": "production", "REDIS_URL": "redis://127.0.0.1:6379/0"},
            clear=True,
        ), patch("app.cluster_registry.redis.Redis.from_url", return_value=broken):
            registry = ClusterRegistry()
            with self.assertRaisesRegex(RuntimeError, "production presence is fail-closed"):
                registry.register(42, "main", "production-session-token-42")
            self.assertIs(registry._redis, broken)
            self.assertEqual(registry.mode, "redis")
            self.assertEqual(registry._local, {})

    def test_production_health_reports_redis_unavailable_without_downgrade(self):
        broken = BrokenRedis()
        with patch.dict(
            os.environ,
            {"APP_ENV": "production", "REDIS_URL": "redis://127.0.0.1:6379/0"},
            clear=True,
        ), patch("app.cluster_registry.redis.Redis.from_url", return_value=broken):
            registry = ClusterRegistry()
            broken.fail_ping = True
            result = registry.health()
            self.assertFalse(result["shared"])
            self.assertEqual(result["error"], "OSError")
            self.assertIs(registry._redis, broken)
            self.assertEqual(registry.mode, "redis")

    def test_development_can_use_process_local_fallback(self):
        with patch.dict(os.environ, {"APP_ENV": "development"}, clear=True):
            registry = ClusterRegistry()
            registry.register(7, "main", "development-session-token-7")
            self.assertEqual(registry.mode, "process_local")
            self.assertEqual(registry.online_count(), 1)


if __name__ == "__main__":
    unittest.main()
