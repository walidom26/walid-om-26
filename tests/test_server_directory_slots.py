from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from backend.app.server_directory import configured_servers, public_directory


class ServerDirectorySlotsTests(unittest.TestCase):
    def test_four_branded_slots_share_one_world_and_only_main_is_playable(self) -> None:
        with patch.dict(os.environ, {"GAME_SERVER_WS_URL": "wss://world.example"}, clear=True):
            servers = configured_servers()

        self.assertEqual([item["server_id"] for item in servers], ["main", "elite", "royal", "prime"])
        self.assertEqual({item["world"] for item in servers}, {"wise-city"})
        self.assertEqual(len({item["logo_key"] for item in servers}), 4)
        self.assertEqual(len({item["brand_color"] for item in servers}), 4)
        self.assertEqual([item["server_id"] for item in servers if item["playable"]], ["main"])
        self.assertEqual([item["status"] for item in servers[1:]], ["configured"] * 3)

    def test_main_is_not_advertised_online_without_websocket_endpoint(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            servers = configured_servers()

        self.assertEqual(servers[0]["status"], "maintenance")
        self.assertFalse(servers[0]["playable"])
        self.assertFalse(any(item["playable"] for item in servers))

    def test_public_presence_is_local_to_the_main_server(self) -> None:
        with patch.dict(os.environ, {"GAME_SERVER_WS_URL": "wss://world.example"}, clear=True):
            directory = public_directory(local_online=7, local_server_id="main")

        by_id = {item["server_id"]: item for item in directory["servers"]}
        self.assertEqual(by_id["main"]["online"], 7)
        self.assertIsNone(by_id["elite"]["online"])
        self.assertIsNone(by_id["royal"]["online"])
        self.assertIsNone(by_id["prime"]["online"])


if __name__ == "__main__":
    unittest.main()
