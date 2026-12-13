from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.main import Account, Base, LiveWorld, _validated_account_server


class PerServerAccountTests(unittest.TestCase):
    def test_same_email_can_have_one_account_on_each_server(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            db.add(Account(email="player@example.com", server_id="main", password_hash="hash"))
            db.add(Account(email="player@example.com", server_id="elite", password_hash="hash"))
            db.commit()
            self.assertEqual(len(db.scalars(select(Account).where(Account.email == "player@example.com")).all()), 2)
            db.add(Account(email="player@example.com", server_id="main", password_hash="other"))
            with self.assertRaises(IntegrityError):
                db.commit()
        engine.dispose()

    def test_future_servers_reject_registration_until_opened(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(_validated_account_server("main"), "main")
            with self.assertRaises(HTTPException) as error:
                _validated_account_server("elite")
            self.assertEqual(error.exception.status_code, 403)

    def test_server_capacity_is_capped_at_one_thousand(self) -> None:
        self.assertEqual(LiveWorld.MAX_CONNECTIONS, 1000)
        self.assertEqual(LiveWorld.MAX_ROOM, 1000)
        world = LiveWorld()
        world.by_account = {account_id: ("main", None) for account_id in range(999)}
        self.assertTrue(world.can_join("main", 1000))
        # A second simultaneous handshake cannot reserve the same final slot.
        self.assertFalse(world.can_join("main", 1001))
        world.release_admission(1000)
        self.assertTrue(world.can_join("main", 1001))


if __name__ == "__main__":
    unittest.main()
