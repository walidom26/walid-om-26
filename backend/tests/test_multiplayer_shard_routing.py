"""Production WebSocket requests must land on the character's owning shard."""
from __future__ import annotations

import os
import unittest
from unittest.mock import AsyncMock, patch

from app import main


class FakeWebSocket:
    headers = {"authorization": "Bearer valid-test-token"}
    query_params: dict[str, str] = {}

    def __init__(self) -> None:
        self.accept = AsyncMock()
        self.close = AsyncMock()


class ProductionShardRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_character_is_rejected_by_non_owner_shard(self):
        websocket = FakeWebSocket()
        with (
            patch.object(main, "APP_ENV", "production"),
            patch.dict(os.environ, {"GAME_SERVER_ID": "main"}, clear=False),
            patch.object(main, "account_from_token", return_value=42),
            patch.object(main, "account_server_id", return_value="elite"),
            patch.object(main.live_world, "send", new=AsyncMock()) as send,
            patch.object(main.live_world, "reserve_join") as reserve_join,
        ):
            await main.world_socket(websocket, "main")

        websocket.accept.assert_awaited_once()
        send.assert_awaited_once_with(websocket, {"type": "fatal", "code": "wrong_server"})
        websocket.close.assert_awaited_once_with(code=4403, reason="wrong_server")
        reserve_join.assert_not_called()


if __name__ == "__main__":
    unittest.main()
