"""库格台账和封条状态 business behavior."""
from tests.support import ServiceCase


class RacksTests(ServiceCase):
    def test_slot_directory_tracks_actual_occupancy(self):
        response = self.call('room-slot-directory', {'room': 'west'})
        self.subset(
            response,
            {'slots': [{'slot': 'CA-A1', 'occupied': 1},
                       {'slot': 'CA-B3', 'occupied': 0},
                       {'slot': 'CB-C1', 'occupied': 1}]},
        )

    def test_slot_label_must_match_physical_cabinet(self):
        self.reject(
            'register-archive-slot',
            {'slot': 'CX-A1',
             'cabinet': 'CA',
             'room': 'west',
             'capacity': 2},
            409,
            'business_rule',
        )

    def test_stale_seal_request_is_refused(self):
        self.reject(
            'apply-slot-seal',
            {'slot': 'CA-A1',
             'expected': 1,
             'state': 'sealed',
             'at': 120,
             'reason': 'count'},
            409,
            'business_rule',
        )

    def test_operator_cannot_clear_a_seal(self):
        self.call(
            'apply-slot-seal',
            {'slot': 'CA-A1',
             'expected': 0,
             'state': 'sealed',
             'at': 120,
             'reason': 'count'},
        )
        self.reject(
            'apply-slot-seal',
            {'slot': 'CA-A1',
             'expected': 1,
             'state': 'open',
             'at': 121,
             'reason': 'finished'},
            403,
            'forbidden',
            'operator',
        )

    def test_slot_revision_from_actual_capacity_change(self):
        response = self.call(
            'revise-slot-capacity',
            {'slot': 'CA-A1',
             'expected': 1,
             'capacity': 1,
             'reason': 'replacement shelf'},
        )
        self.subset(
            response,
            {'capacity': 1, 'occupied': 1, 'manifest_revision': 2},
        )

    def test_unchanged_capacity_cannot_create_new_manifest(self):
        self.reject(
            'revise-slot-capacity',
            {'slot': 'CA-A1',
             'expected': 1,
             'capacity': 2,
             'reason': 'cosmetic change'},
            409,
            'business_rule',
        )

    def test_room_directory_displays_active_seal(self):
        self.call(
            'apply-slot-seal',
            {'slot': 'CA-A1',
             'expected': 0,
             'state': 'sealed',
             'at': 120,
             'reason': 'count'},
        )
        response = self.call('room-slot-directory', {'room': 'west'})
        self.subset(
            response,
            {'slots': [{'slot': 'CA-A1', 'state': 'sealed'},
                       {'slot': 'CA-B3', 'state': 'open'},
                       {'slot': 'CB-C1', 'state': 'open'}]},
        )

    def test_slot_manifest_retains_previous_physical_capacity(self):
        self.call(
            'revise-slot-capacity',
            {'slot': 'CA-A1',
             'expected': 1,
             'capacity': 1,
             'reason': 'replacement shelf'},
        )
        response = self.call('trace-slot-manifest', {'slot': 'CA-A1'})
        self.subset(
            response,
            {'current_capacity': 1,
             'changes': [{'prior_capacity': 2,
                          'next_capacity': 1,
                          'manifest_revision': 2}]},
        )

