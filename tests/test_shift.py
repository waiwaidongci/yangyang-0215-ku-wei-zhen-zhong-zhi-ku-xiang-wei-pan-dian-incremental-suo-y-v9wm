"""The recorded opening shift drives the same code as a live request."""
from app import demo, seed
from domain.seed import load
from runtime.storage import connect
from contextlib import closing
from tests.support import ServiceCase


class ShiftTests(ServiceCase):
    def test_all_shift_decisions(self):
        responses = demo()["steps"]
        for request, response in zip(load("shift.json"), responses, strict=True):
            with self.subTest(command=request["command"]):
                self.assertEqual(response["status"], request.get("status", 200))
                self.subset(response["result"], request["expect"])

    def test_openings_are_an_idempotent_transaction(self):
        with closing(connect(self.db)) as conn:
            before = tuple(conn.iterdump())
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        self.assertEqual(seed(self.db), seed(self.db))
        with closing(connect(self.db)) as conn:
            self.assertEqual(tuple(conn.iterdump()), before)
