"""Session ownership prevents stale WebSocket cleanup from deleting a new session."""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from app.cluster_registry import ClusterRegistry


class ClusterRegistryOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"APP_ENV": "development", "GAME_SERVER_ID": "test-node"}, clear=False)
        self.env.start()
        os.environ.pop("REDIS_URL", None)
        self.registry = ClusterRegistry()

    def tearDown(self):
        self.env.stop()

    def test_stale_disconnect_cannot_remove_replacement_session(self):
        self.registry.register(42, "main", "old-session-token-0001")
        self.registry.register(42, "main", "new-session-token-0002")
        self.assertFalse(self.registry.remove(42, "old-session-token-0001"))
        self.assertEqual(self.registry.online_count(), 1)
        self.assertTrue(self.registry.remove(42, "new-session-token-0002"))
        self.assertEqual(self.registry.online_count(), 0)

    def test_heartbeat_from_stale_socket_does_not_steal_ownership(self):
        self.registry.register(7, "main", "current-session-token")
        self.registry.touch(7, "other-room", "stale-session-token")
        self.assertFalse(self.registry.remove(7, "stale-session-token"))
        self.assertTrue(self.registry.remove(7, "current-session-token"))

    def test_session_token_is_mandatory(self):
        with self.assertRaises(ValueError):
            self.registry.register(1, "main", "")


if __name__ == "__main__":
    unittest.main()
