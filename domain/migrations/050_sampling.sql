CREATE TABLE sampling_orders (
    order_id TEXT PRIMARY KEY,
    query TEXT NOT NULL,
    tokens TEXT NOT NULL,
    room TEXT NOT NULL,
    generation INTEGER REFERENCES archive_index_generations(generation),
    at_clock INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('ready','short'))
);
CREATE INDEX sampling_order_rooms ON sampling_orders(room,at_clock);
CREATE TABLE sampling_order_lines (
    order_id TEXT NOT NULL REFERENCES sampling_orders(order_id),
    box TEXT NOT NULL REFERENCES archive_boxes(box),
    label TEXT NOT NULL,
    collection TEXT NOT NULL,
    slot TEXT NOT NULL,
    cabinet TEXT NOT NULL,
    box_version INTEGER NOT NULL CHECK(box_version>=1),
    picked INTEGER NOT NULL CHECK(picked IN (0,1)),
    PRIMARY KEY(order_id,box)
);
