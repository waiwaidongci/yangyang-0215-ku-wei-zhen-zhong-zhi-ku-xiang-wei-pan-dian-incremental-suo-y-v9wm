CREATE TABLE archive_slots (
    slot TEXT PRIMARY KEY,
    cabinet TEXT NOT NULL,
    room TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity BETWEEN 1 AND 30),
    manifest_revision INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX archive_cabinets ON archive_slots(room,cabinet,slot);
CREATE TABLE slot_seals (
    slot TEXT NOT NULL REFERENCES archive_slots(slot),
    revision INTEGER NOT NULL CHECK(revision>=1),
    at_clock INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('sealed','open')),
    reason TEXT NOT NULL,
    PRIMARY KEY(slot,revision),
    UNIQUE(slot,at_clock)
);
CREATE INDEX slot_seal_clock ON slot_seals(slot,at_clock DESC);
CREATE VIEW sealed_slot_latest AS
    SELECT s.* FROM slot_seals s
    WHERE NOT EXISTS(
        SELECT 1 FROM slot_seals n WHERE n.slot=s.slot AND n.revision>s.revision
    );
CREATE TABLE archive_slot_capacity_history (
    slot TEXT NOT NULL REFERENCES archive_slots(slot),
    manifest_revision INTEGER NOT NULL,
    prior_capacity INTEGER NOT NULL,
    next_capacity INTEGER NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY(slot,manifest_revision)
);
