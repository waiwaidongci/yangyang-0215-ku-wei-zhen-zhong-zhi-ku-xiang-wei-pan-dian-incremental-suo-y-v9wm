"""Connect authenticated command names to the service's domain operations."""
from domain import racks, custody, counts, segments, locate

ALL = ("viewer", "operator", "admin")
TEAM = ("operator", "admin")
ADMIN = ("admin",)

OPERATIONS = {
    'register-archive-slot': (racks.register, ADMIN),
    'apply-slot-seal': (racks.seal, TEAM),
    'revise-slot-capacity': (racks.resize, ADMIN),
    'room-slot-directory': (racks.inventory, TEAM),
    'trace-slot-manifest': (racks.trace_changes, TEAM),
    'accept-archive-box': (custody.intake, TEAM),
    'move-box-custody': (custody.transfer, TEAM),
    'trace-box-waybills': (custody.trace, TEAM),
    'archive-room-flow': (custody.room_flow, TEAM),
    'custody-waybill-reconciliation': (custody.waybill, TEAM),
    'start-rack-count': (counts.open_count, TEAM),
    'scan-archive-label': (counts.scan, TEAM),
    'sign-archive-count': (counts.finalize, ADMIN),
    'inspect-rack-count': (counts.inspect, TEAM),
    'rack-count-scanner-health': (counts.scan_health, TEAM),
    'list-open-rack-counts': (counts.queue, TEAM),
    'stage-archive-locations': (segments.stage, TEAM),
    'publish-archive-locations': (segments.publish, ADMIN),
    'archive-index-backlog': (segments.pending, TEAM),
    'archive-index-release-log': (segments.release_log, TEAM),
    'find-archive-box': (locate.locate, ALL),
    'archive-locator-report': (locate.report, TEAM),
    'archive-locator-generation': (locate.by_generation, TEAM),
    'debug-box-location-version': (locate.compare_position, TEAM),
}

NO_REPLAY = frozenset(['apply-slot-seal',
 'revise-slot-capacity',
 'room-slot-directory',
 'trace-slot-manifest',
 'accept-archive-box',
 'move-box-custody',
 'trace-box-waybills',
 'archive-room-flow',
 'custody-waybill-reconciliation',
 'start-rack-count',
 'scan-archive-label',
 'sign-archive-count',
 'inspect-rack-count',
 'rack-count-scanner-health',
 'list-open-rack-counts',
 'stage-archive-locations',
 'publish-archive-locations',
 'archive-index-backlog',
 'archive-index-release-log',
 'find-archive-box',
 'archive-locator-report',
 'archive-locator-generation',
 'debug-box-location-version'])
