"""Run real application commands in an isolated persistent SQLite database."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app import seed
from runtime import storage
from runtime.dispatch import invoke
from runtime.errors import BusinessError


class ServiceCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.addCleanup(storage.close_all)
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


def fill_millet(case):
    """Stock the story's 103 millet boxes: 3 west boxes across two cabinets, 100 east boxes."""
    case.call('register-archive-slot', {'slot': 'JA-1', 'cabinet': 'JA', 'room': 'west', 'capacity': 2})
    case.call('register-archive-slot', {'slot': 'YB-1', 'cabinet': 'YB', 'room': 'west', 'capacity': 1})
    west = (
        ('MX-01', 'acc-w1', '山地藏种', 'JA-1'),
        ('MX-02', 'acc-w2', '山地藏种', 'JA-1'),
        ('MX-03', 'acc-w3', '海岸藏种', 'YB-1'),
    )
    for offset, (box, accession, collection, slot) in enumerate(west):
        case.call(
            'accept-archive-box',
            {'box': box, 'accession': accession, 'collection': collection,
             'label': 'millet 小米', 'slot': slot, 'at': 101 + offset, 'waybill': f'wb-{box}'},
            'operator',
        )
    case.call('stage-archive-locations', {'expected': 1, 'at': 104}, 'operator')
    case.call('publish-archive-locations', {'generation': 2, 'expected': 1, 'at': 105})
    for index in range(4):
        case.call(
            'register-archive-slot',
            {'slot': f'EA-{index + 1:02}', 'cabinet': 'EA', 'room': 'east', 'capacity': 30},
        )
    for index in range(100):
        case.call(
            'accept-archive-box',
            {'box': f'EX-{index:03}', 'accession': f'acc-e{index:03}', 'collection': 'millet',
             'label': 'millet', 'slot': f'EA-{index // 30 + 1:02}', 'at': 110 + index,
             'waybill': f'wb-e{index:03}'},
            'operator',
        )
    case.call('stage-archive-locations', {'expected': 2, 'at': 210}, 'operator')
    case.call('publish-archive-locations', {'generation': 3, 'expected': 2, 'at': 211})
