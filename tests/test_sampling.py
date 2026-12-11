"""双箱取样单 business behavior."""
import threading
import time
import unittest

from domain.sampling import choose
from runtime import storage
from tests.support import ServiceCase, fill_millet


class SamplingTests(ServiceCase):
    def setUp(self):
        super().setUp()
        fill_millet(self)

    def open_order(self, order, room='west', at=220, query='millet', role='operator'):
        return self.call(
            'open-sampling-order',
            {'order': order, 'query': query, 'room': room, 'at': at},
            role,
        )

    def order_rows(self, order):
        with storage.transaction(self.db, write=False) as conn:
            return conn.execute(
                "SELECT count(*) FROM sampling_orders WHERE order_id=?", (order,),
            ).fetchone()[0]

    def test_order_lists_all_available_and_circles_cost_effective_pair(self):
        response = self.open_order('S-1')
        self.subset(
            response,
            {'state': 'ready',
             'created': True,
             'generation': 3,
             'room': 'west',
             'cabinets': ['JA', 'YB'],
             'collections': ['山地藏种', '海岸藏种'],
             'note': None},
        )
        self.assertEqual([line['box'] for line in response['available']], ['MX-01', 'MX-02', 'MX-03'])
        self.assertEqual(
            [(pick['box'], pick['slot'], pick['cabinet']) for pick in response['picked']],
            [('MX-01', 'JA-1', 'JA'), ('MX-03', 'YB-1', 'YB')],
        )

    def test_retry_after_disconnect_adds_no_order_and_replays_snapshot(self):
        first = self.open_order('S-2')
        replay = self.open_order('S-2')
        self.assertFalse(replay['created'])
        self.assertEqual(replay['available'], first['available'])
        self.assertEqual(replay['picked'], first['picked'])
        self.assertEqual(self.order_rows('S-2'), 1)

    def test_order_number_reused_for_different_request_conflicts(self):
        self.open_order('S-3')
        self.reject(
            'open-sampling-order',
            {'order': 'S-3', 'query': 'millet', 'room': 'east', 'at': 221},
            409,
            'business_rule',
            role='operator',
        )

    def test_concurrent_submission_of_same_number_creates_one_order(self):
        results, errors = [], []

        def submit():
            try:
                results.append(self.open_order('S-4'))
            except Exception as error:  # noqa: BLE001 - collect anything the race produces
                errors.append(error)

        gate = threading.Barrier(3)
        threads = []
        for _ in range(2):
            thread = threading.Thread(target=lambda: (gate.wait(), submit()))
            thread.start()
            threads.append(thread)
        gate.wait()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2)
        self.assertEqual(sorted(result['created'] for result in results), [False, True])
        self.assertEqual(results[0]['picked'], results[1]['picked'])
        self.assertEqual(self.order_rows('S-4'), 1)

    def test_sealed_cabinet_shortens_new_order_but_keeps_old_snapshot(self):
        first = self.open_order('S-5')
        self.call(
            'apply-slot-seal',
            {'slot': 'JA-1', 'expected': 0, 'state': 'sealed', 'at': 230, 'reason': 'quarantine'},
            'operator',
        )
        shortened = self.open_order('S-6', at=231)
        self.subset(
            shortened,
            {'state': 'short',
             'created': True,
             'note': '凑不成一对',
             'picked': [],
             'cabinets': [],
             'collections': [],
             'available': [{'box': 'MX-03', 'slot': 'YB-1', 'cabinet': 'YB'}]},
        )
        remembered = self.call('inspect-sampling-order', {'order': 'S-5'}, 'viewer')
        self.assertEqual(remembered['available'], first['available'])
        self.assertEqual([pick['box'] for pick in remembered['picked']], ['MX-01', 'MX-03'])
        self.assertEqual(remembered['cabinets'], ['JA', 'YB'])

    def test_inspect_unknown_order_is_missing(self):
        self.reject('inspect-sampling-order', {'order': 'S-9'}, 404, 'not_found', role='viewer')

    def test_viewer_cannot_open_order(self):
        self.reject(
            'open-sampling-order',
            {'order': 'S-10', 'query': 'millet', 'room': 'west', 'at': 220},
            403,
            'forbidden',
            role='viewer',
        )

    def test_unreadable_tag_is_rejected(self):
        self.reject(
            'open-sampling-order',
            {'order': 'S-11', 'query': '???', 'room': 'west', 'at': 220},
            400,
            'invalid_input',
            role='operator',
        )

    def test_room_without_matching_boxes_notes_short_pair(self):
        response = self.open_order('S-12', query='quinoa')
        self.subset(response, {'state': 'short', 'note': '凑不成一对', 'available': [], 'picked': []})

    def test_hundred_consecutive_orders_meet_latency_budget(self):
        durations = []
        for index in range(100):
            started = time.perf_counter()
            response = self.open_order(f'P-{index:03}', at=300 + index)
            durations.append(time.perf_counter() - started)
            self.assertEqual(response['state'], 'ready')
        within = sum(duration <= 0.012 for duration in durations)
        self.assertGreaterEqual(
            within, 95,
            f'only {within}/100 orders within 12ms; slowest: {sorted(durations)[-5:]}',
        )


class ChooseRuleTests(unittest.TestCase):
    def line(self, box, cabinet, collection):
        return {'box': box, 'cabinet': cabinet, 'collection': collection}

    def test_fewer_cabinets_wins_at_same_collections(self):
        lines = [self.line('B-1', 'CA', 'x'), self.line('B-2', 'CA', 'y'), self.line('B-3', 'CB', 'y')]
        self.assertEqual([line['box'] for line in choose(lines)], ['B-1', 'B-2'])

    def test_more_collections_wins_at_same_cabinets(self):
        lines = [self.line('B-1', 'CA', 'x'), self.line('B-2', 'CB', 'x'), self.line('B-3', 'CB', 'y')]
        self.assertEqual([line['box'] for line in choose(lines)], ['B-2', 'B-3'])

    def test_genuine_tradeoff_prefers_collections(self):
        lines = [self.line('B-1', 'CA', 'x'), self.line('B-2', 'CA', 'x'), self.line('B-3', 'CB', 'y')]
        self.assertEqual([line['box'] for line in choose(lines)], ['B-1', 'B-3'])

    def test_single_line_cannot_form_a_pair(self):
        self.assertEqual(choose([self.line('B-1', 'CA', 'x')]), ())
