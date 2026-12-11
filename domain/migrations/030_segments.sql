CREATE TABLE archive_index_generations (
    generation INTEGER PRIMARY KEY,
    parent INTEGER REFERENCES archive_index_generations(generation),
    watermark INTEGER NOT NULL CHECK(watermark>=0),
    created_at INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('staged','published','history'))
);
CREATE UNIQUE INDEX one_archive_published ON archive_index_generations(state) WHERE state='published';
CREATE TABLE archive_locations_index (
    generation INTEGER NOT NULL REFERENCES archive_index_generations(generation),
    box TEXT NOT NULL REFERENCES archive_boxes(box),
    box_version INTEGER NOT NULL CHECK(box_version>=1),
    slot TEXT NOT NULL REFERENCES archive_slots(slot),
    event_sequence INTEGER NOT NULL REFERENCES box_custody_events(sequence),
    PRIMARY KEY(generation,box)
);
CREATE TABLE archive_postings (
    generation INTEGER NOT NULL,
    token TEXT NOT NULL,
    box TEXT NOT NULL,
    weight INTEGER NOT NULL CHECK(weight>=1),
    PRIMARY KEY(generation,token,box),
    FOREIGN KEY(generation,box) REFERENCES archive_locations_index(generation,box) ON DELETE CASCADE
);
CREATE INDEX archive_current_box ON archive_postings(generation,box,token);
CREATE TABLE archive_index_releases (
    generation INTEGER PRIMARY KEY REFERENCES archive_index_generations(generation),
    previous INTEGER REFERENCES archive_index_generations(generation),
    published_at INTEGER NOT NULL,
    postings_count INTEGER NOT NULL,
    affected_boxes INTEGER NOT NULL
);
