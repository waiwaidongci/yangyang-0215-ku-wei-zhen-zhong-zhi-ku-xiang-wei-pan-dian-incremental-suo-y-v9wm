"""箱位检索与线上缺口 business behavior."""
from tests.support import ServiceCase, fill_millet


class LocateTests(ServiceCase):
    def test_accession_resolves_box_and_physical_position(self):
        response = self.call(
            'find-archive-box',
            {'accession': 'catalog-001', 'at': 103},
            'viewer',
        )
        self.subset(
            response,
            {'state': 'located',
             'generation': 1,
             'matches': [{'box': 'BX-301', 'slot': 'CA-A1'}]},
        )

    def test_dirty_scan_input_needs_label(self):
        response = self.call(
            'find-archive-box',
            {'query': {'wrong': 'shape'}, 'at': 103},
            'viewer',
        )
        self.subset(response, {'state': 'needs_label', 'matches': []})

    def test_same_box_not_found_in_wrong_room(self):
        response = self.call(
            'find-archive-box',
            {'accession': 'catalog-001', 'at': 103, 'room': 'east'},
            'viewer',
        )
        self.subset(response, {'state': 'no_match', 'matches': []})

    def test_sealed_slot_is_removed_from_live_results(self):
        self.call(
            'apply-slot-seal',
            {'slot': 'CA-A1',
             'expected': 0,
             'state': 'sealed',
             'at': 110,
             'reason': 'recount'},
        )
        response = self.call(
            'find-archive-box',
            {'accession': 'catalog-001', 'at': 111},
            'viewer',
        )
        self.subset(response, {'state': 'no_match', 'matches': []})

    def test_dirty_index_position_does_not_leak_after_move(self):
        self.call(
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CA-A1',
             'destination': 'CA-B3',
             'expected': 1,
             'at': 110,
             'waybill': 'X12'},
        )
        response = self.call(
            'find-archive-box',
            {'accession': 'catalog-001', 'at': 111},
            'viewer',
        )
        self.subset(
            response,
            {'state': 'waiting_for_index',
             'pending_index': True,
             'matches': []},
        )

    def test_new_generation_contains_only_new_location(self):
        self.call(
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CA-A1',
             'destination': 'CA-B3',
             'expected': 1,
             'at': 110,
             'waybill': 'X12'},
        )
        self.call('stage-archive-locations', {'expected': 1, 'at': 111})
        self.call(
            'publish-archive-locations',
            {'generation': 2, 'expected': 1, 'at': 113},
        )
        response = self.call(
            'find-archive-box',
            {'query': 'bx-301', 'at': 114},
            'viewer',
        )
        self.subset(
            response,
            {'state': 'located',
             'generation': 2,
             'matches': [{'box': 'BX-301',
                          'slot': 'CA-B3',
                          'box_version': 2}]},
        )

    def test_fresh_exact_box_label_not_normalized_into_wrong_record(self):
        response = self.call(
            'find-archive-box',
            {'accession': 'catalog-003', 'at': 103},
            'viewer',
        )
        self.subset(response, {'state': 'no_match', 'matches': []})

    def test_room_query_survives_hundred_same_tag_boxes_elsewhere(self):
        fill_millet(self)
        response = self.call(
            'find-archive-box',
            {'query': 'millet', 'room': 'west', 'at': 220},
            'viewer',
        )
        self.subset(response, {'state': 'located', 'generation': 3})
        self.assertEqual(
            {match['box'] for match in response['matches']},
            {'MX-01', 'MX-02', 'MX-03'},
        )

    def test_other_room_still_sees_its_own_boxes(self):
        fill_millet(self)
        response = self.call(
            'find-archive-box',
            {'query': 'millet', 'room': 'east', 'at': 220},
            'viewer',
        )
        self.subset(response, {'state': 'located', 'generation': 3})
        self.assertEqual(len(response['matches']), 8)
        self.assertTrue(all(match['room'] == 'east' for match in response['matches']))

