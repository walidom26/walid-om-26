from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import production_preflight


class ProductionPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.public_key_path = Path(self.temp.name) / "content-signing-public.pem"
        self.public_key_path.write_text("test public key placeholder", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _environment(self) -> dict[str, str]:
        return {
            "APP_ENV": "production",
            "DATABASE_URL": "postgresql+psycopg://wiseadmin:pw@db/wisecity",
            "REDIS_URL": "redis://:pw@redis:6379/0",
            "JWT_SECRET": "j" * 64,
            "WISE_CITY_GAME_SERVER_TOKEN": "w" * 64,
            "POSTGRES_PASSWORD": "a" * 64,
            "REDIS_PASSWORD": "b" * 64,
            "MINIO_ROOT_PASSWORD": "c" * 64,
            "DOMAIN": "example.com",
            "CONTENT_MANIFEST_URL": "https://cdn.example.com/manifest.json",
            "CONTENT_MANIFEST_PUBLIC_KEY_FILE": str(self.public_key_path),
        }

    def test_development_mode_is_rejected(self) -> None:
        with patch.dict(os.environ, {"APP_ENV": "development"}, clear=True):
            with self.assertRaises(SystemExit):
                production_preflight.main([])

    def test_placeholder_jwt_is_rejected(self) -> None:
        env = self._environment()
        env["JWT_SECRET"] = "CHANGE_THIS_" + "x" * 40
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(SystemExit):
                production_preflight.main([])

    def test_missing_game_server_token_is_rejected(self) -> None:
        env = self._environment()
        env.pop("WISE_CITY_GAME_SERVER_TOKEN")
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(SystemExit):
                production_preflight.main([])

    def test_missing_pinned_public_key_is_rejected(self) -> None:
        env = self._environment()
        env["CONTENT_MANIFEST_PUBLIC_KEY_FILE"] = str(Path(self.temp.name) / "missing.pem")
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(SystemExit):
                production_preflight.main([])

    def test_valid_configuration_passes_static_checks(self) -> None:
        with patch.dict(os.environ, self._environment(), clear=True):
            self.assertEqual(production_preflight.main([]), 0)


if __name__ == "__main__":
    unittest.main()
