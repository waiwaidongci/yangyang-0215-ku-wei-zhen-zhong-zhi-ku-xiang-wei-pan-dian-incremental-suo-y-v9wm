"""Run real application commands in an isolated persistent SQLite database."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app import seed
from runtime.dispatch import invoke
from runtime.errors import BusinessError


class ServiceCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.db = Path(directory) / "service.sqlite3"
        seed(self.db)

    def call(self, command, data=None, role="admin", key=None):
        return invoke(command, {} if data is None else data, role, self.db, key)

    def subset(self, value, expected):
        if isinstance(expected, dict):
            self.assertIsInstance(value, dict)
            for key, child in expected.items():
                self.assertIn(key, value)
                self.subset(value[key], child)
        elif isinstance(expected, list):
            self.assertEqual(len(value), len(expected))
            for actual_item, expected_item in zip(value, expected):
                self.subset(actual_item, expected_item)
        else:
            self.assertEqual(value, expected)

    def reject(self, command, body, status, code, role="admin"):
        with self.assertRaises(BusinessError) as failure:
            self.call(command, body, role)
        self.assertEqual(failure.exception.status, status)
        self.assertEqual(failure.exception.code, code)
