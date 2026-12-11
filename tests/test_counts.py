"""盘点扫描和差异复核 business behavior."""
from tests.support import ServiceCase


class CountsTests(ServiceCase):
    def test_count_keeps_initial_custody_sequence(self):
        self.call(
            'start-rack-count',
            {'count': 'c1', 'slot': 'CA-A1', 'at': 105},
        )
        response = self.call('inspect-rack-count', {'count': 'c1'})
        self.subset(
            response,
            {'state': 'scanning',
             'observed_sequence': 2,
             'issues': [{'box': 'BX-301', 'issue': 'missing'}]},
        )

    def test_dirty_scan_needs_rescan(self):
        self.call(
            'start-rack-count',
            {'count': 'c1', 'slot': 'CA-A1', 'at': 105},
        )
        response = self.call(
            'scan-archive-label',
            {'count': 'c1', 'box': 27, 'at': 106},
        )
        self.subset(
            response,
            {'state': 'needs_rescan', 'reason': 'unreadable_tag'},
        )

    def test_expected_scan_seals_without_discrepancy(self):
        self.call(
            'start-rack-count',
            {'count': 'c1', 'slot': 'CA-A1', 'at': 105},
        )
        self.call(
            'scan-archive-label',
            {'count': 'c1', 'box': 'bx-301', 'at': 106},
        )
        response = self.call('sign-archive-count', {'count': 'c1', 'at': 107})
        self.subset(response, {'state': 'verified', 'issues': []})

    def test_repeated_scan_does_not_multiply_box(self):
        self.call(
            'start-rack-count',
            {'count': 'c1', 'slot': 'CA-A1', 'at': 105},
        )
        self.call(
            'scan-archive-label',
            {'count': 'c1', 'box': 'BX-301', 'at': 106},
        )
        self.call(
            'scan-archive-label',
            {'count': 'c1', 'box': 'BX-301', 'at': 107},
        )
        response = self.call('rack-count-scanner-health', {'count': 'c1'})
        self.subset(response, {'accepted': 1, 'repeat_scans': 1})

    def test_simultaneous_move_becomes_review_issue(self):
        self.call(
            'start-rack-count',
            {'count': 'c1', 'slot': 'CA-A1', 'at': 105},
        )
        self.call(
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CA-A1',
             'destination': 'CA-B3',
             'expected': 1,
             'at': 110,
             'waybill': 'X12'},
        )
        response = self.call('sign-archive-count', {'count': 'c1', 'at': 111})
        self.subset(
            response,
            {'state': 'needs_review',
             'issues': [{'box': 'BX-301', 'issue': 'moved_after_start'}]},
        )

    def test_stranger_box_is_unexpected_not_currently_assigned(self):
        self.call(
            'start-rack-count',
            {'count': 'c1', 'slot': 'CA-B3', 'at': 105},
        )
        self.call(
            'scan-archive-label',
            {'count': 'c1', 'box': 'BX-999', 'at': 106},
        )
        response = self.call('sign-archive-count', {'count': 'c1', 'at': 107})
        self.subset(
            response,
            {'state': 'needs_review',
             'issues': [{'box': 'BX-999', 'issue': 'unexpected'}]},
        )

    def test_signed_sheet_rejects_another_scan(self):
        self.call(
            'start-rack-count',
            {'count': 'c1', 'slot': 'CA-B3', 'at': 105},
        )
        self.call('sign-archive-count', {'count': 'c1', 'at': 106})
        self.reject(
            'scan-archive-label',
            {'count': 'c1', 'box': 'BX-301', 'at': 107},
            409,
            'business_rule',
        )

    def test_rack_queue_age_is_relative_to_open_time(self):
        self.call(
            'start-rack-count',
            {'count': 'c1', 'slot': 'CA-A1', 'at': 105},
        )
        response = self.call(
            'list-open-rack-counts',
            {'room': 'west', 'at': 107},
        )
        self.subset(
            response,
            {'active': [{'count': 'c1', 'age': 2, 'issues_open': 1}]},
        )

