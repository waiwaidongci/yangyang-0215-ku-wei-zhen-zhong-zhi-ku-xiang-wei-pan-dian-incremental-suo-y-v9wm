"""箱位增量索引与发布世代 business behavior."""
from tests.support import ServiceCase


class SegmentsTests(ServiceCase):
    def test_fresh_index_has_no_custody_backlog(self):
        response = self.call('archive-index-backlog', {})
        self.subset(
            response,
            {'generation': 1,
             'watermark': 2,
             'current': 2,
             'queued_boxes': []},
        )

    def test_no_new_events_cannot_stage_generation(self):
        self.reject(
            'stage-archive-locations',
            {'expected': 1, 'at': 110},
            409,
            'business_rule',
        )

    def test_stale_index_parent_is_refused(self):
        self.reject(
            'stage-archive-locations',
            {'expected': 0, 'at': 110},
            409,
            'business_rule',
        )

    def test_movement_enqueues_only_changed_box(self):
        self.call(
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CA-A1',
             'destination': 'CA-B3',
             'expected': 1,
             'at': 110,
             'waybill': 'X12'},
        )
        response = self.call('archive-index-backlog', {})
        self.subset(
            response,
            {'generation': 1,
             'watermark': 2,
             'current': 3,
             'queued_boxes': [{'box': 'BX-301', 'version': 2}]},
        )

    def test_publish_refuses_candidate_after_new_movement(self):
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
            'move-box-custody',
            {'box': 'BX-301',
             'origin': 'CA-B3',
             'destination': 'CA-A1',
             'expected': 2,
             'at': 112,
             'waybill': 'X13'},
        )
        self.reject(
            'publish-archive-locations',
            {'generation': 2, 'expected': 1, 'at': 113},
            409,
            'business_rule',
        )

    def test_published_generation_pins_new_cursor(self):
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
        response = self.call(
            'publish-archive-locations',
            {'generation': 2, 'expected': 1, 'at': 113},
        )
        self.subset(
            response,
            {'generation': 2,
             'watermark': 3,
             'state': 'published',
             'changed_boxes': 1},
        )

    def test_release_log_retains_first_generation(self):
        response = self.call('archive-index-release-log', {})
        self.subset(
            response,
            {'current_generation': 1,
             'releases': [{'watermark': 2, 'affected_boxes': 2}]},
        )

