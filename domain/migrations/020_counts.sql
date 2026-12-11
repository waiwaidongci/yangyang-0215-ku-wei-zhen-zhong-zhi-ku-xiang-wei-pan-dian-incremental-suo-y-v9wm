CREATE TABLE rack_counts (
    count_id TEXT PRIMARY KEY,
    slot TEXT NOT NULL REFERENCES archive_slots(slot),
    started_at INTEGER NOT NULL,
    observed_sequence INTEGER NOT NULL,
    closed_at INTEGER,
    state TEXT NOT NULL CHECK(state IN ('scanning','verified','needs_review'))
);
CREATE UNIQUE INDEX rack_active_count ON rack_counts(slot) WHERE state='scanning';
CREATE TABLE expected_count_boxes (
    count_id TEXT NOT NULL REFERENCES rack_counts(count_id),
    box TEXT NOT NULL REFERENCES archive_boxes(box),
    version INTEGER NOT NULL,
    PRIMARY KEY(count_id,box)
);
CREATE TABLE rack_scan_lines (
    count_id TEXT NOT NULL REFERENCES rack_counts(count_id),
    box_label TEXT NOT NULL,
    received_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY(count_id,box_label)
);
CREATE TABLE rack_count_issues (
    count_id TEXT NOT NULL REFERENCES rack_counts(count_id),
    label TEXT NOT NULL,
    issue TEXT NOT NULL CHECK(issue IN ('missing','unexpected','moved_after_start')),
    PRIMARY KEY(count_id,label,issue)
);
CREATE INDEX rack_count_history ON rack_counts(slot,started_at DESC);
