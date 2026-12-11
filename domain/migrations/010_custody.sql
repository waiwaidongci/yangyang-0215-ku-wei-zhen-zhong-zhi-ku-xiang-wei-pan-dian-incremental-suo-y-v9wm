CREATE TABLE archive_boxes (
    box TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    accession_ref TEXT NOT NULL UNIQUE,
    collection TEXT NOT NULL,
    slot TEXT REFERENCES archive_slots(slot),
    version INTEGER NOT NULL CHECK(version>=1),
    state TEXT NOT NULL CHECK(state IN ('stored','retired')),
    CHECK((state='stored')=(slot IS NOT NULL))
);
CREATE INDEX archive_boxes_by_slot ON archive_boxes(slot,state,box);
CREATE TABLE box_custody_events (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    box TEXT NOT NULL REFERENCES archive_boxes(box),
    box_version INTEGER NOT NULL,
    prior_slot TEXT REFERENCES archive_slots(slot),
    destination TEXT REFERENCES archive_slots(slot),
    event TEXT NOT NULL CHECK(event IN ('intake','move','retire')),
    at_clock INTEGER NOT NULL,
    waybill TEXT NOT NULL,
    UNIQUE(box,box_version)
);
CREATE INDEX box_clock_history ON box_custody_events(box,at_clock DESC);
CREATE VIEW stored_box_directory AS
    SELECT b.box,b.version,b.slot,b.collection,b.label,b.accession_ref,s.room,s.cabinet
    FROM archive_boxes b JOIN archive_slots s USING(slot) WHERE b.state='stored';
