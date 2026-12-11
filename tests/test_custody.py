"""入库转位和位置版本 business behavior."""
from tests.support import ServiceCase


class CustodyTests(ServiceCase):
    def test_slot_change_updates_box_and_event_version(self):
        response = self.call(
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CA-A1',
             'destination': 'CA-B3',
             'expected': 1,
             'at': 110,
             'waybill': 'X12'},
        )
        self.subset(response, {'slot': 'CA-B3', 'version': 2, 'sequence': 3})

    def test_stale_box_expected_version_refuses_move(self):
        self.reject(
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CA-A1',
             'destination': 'CA-B3',
             'expected': 2,
             'at': 110,
             'waybill': 'X12'},
            409,
            'business_rule',
        )

    def test_receipt_from_wrong_origin_is_rejected(self):
        self.reject(
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CB-C1',
             'destination': 'CA-B3',
             'expected': 1,
             'at': 110,
             'waybill': 'X12'},
            409,
            'business_rule',
        )

    def test_sealed_destination_cannot_accept_box(self):
        self.call(
            'apply-slot-seal',
            {'slot': 'CA-B3',
             'expected': 0,
             'state': 'sealed',
             'at': 110,
             'reason': 'pending inventory check'},
        )
        self.reject(
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CA-A1',
             'destination': 'CA-B3',
             'expected': 1,
             'at': 111,
             'waybill': 'X12'},
            409,
            'business_rule',
        )

    def test_operator_retirement_denied(self):
        self.reject(
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CA-A1',
             'expected': 1,
             'at': 110,
             'waybill': 'X12'},
            403,
            'forbidden',
            'operator',
        )

    def test_waybill_clock_must_advance(self):
        self.reject(
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CA-A1',
             'destination': 'CA-B3',
             'expected': 1,
             'at': 91,
             'waybill': 'X12'},
            409,
            'business_rule',
        )

    def test_inventory_flow_keeps_intake_and_internal_moves_separate(self):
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
            'archive-room-flow',
            {'room': 'west', 'from': 90, 'until': 111},
        )
        self.subset(
            response,
            {'changes': {'arrived': 2, 'departed': 0, 'moved_inside': 1}},
        )

    def test_waybill_keeps_original_intake_receipt(self):
        response = self.call(
            'custody-waybill-reconciliation',
            {'waybill': 'arrival-419'},
        )
        self.subset(
            response,
            {'manifest_boxes': 1, 'event_types': {'intake': 1}},
        )

