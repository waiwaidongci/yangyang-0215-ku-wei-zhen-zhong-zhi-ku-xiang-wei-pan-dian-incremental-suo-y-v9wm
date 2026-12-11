CREATE TABLE archive_location_requests (
    trace INTEGER PRIMARY KEY,
    generation INTEGER REFERENCES archive_index_generations(generation),
    at_clock INTEGER NOT NULL,
    query_kind TEXT NOT NULL CHECK(query_kind IN ('fulltext','accession','dirty')),
    result_state TEXT NOT NULL CHECK(result_state IN ('located','no_match','needs_label','waiting_for_index')),
    matched INTEGER NOT NULL,
    stale INTEGER NOT NULL,
    withheld INTEGER NOT NULL
);
CREATE INDEX archive_location_timeline ON archive_location_requests(at_clock,generation);
CREATE VIEW archive_location_totals AS
    SELECT generation,query_kind,result_state,count(*) AS requests,sum(matched) AS found,
           sum(stale) AS stale,sum(withheld) AS withheld
    FROM archive_location_requests GROUP BY generation,query_kind,result_state;
