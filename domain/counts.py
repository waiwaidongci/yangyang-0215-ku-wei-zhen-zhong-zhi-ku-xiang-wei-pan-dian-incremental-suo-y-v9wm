"""Reconcile a physical count against a pinned custody snapshot."""
from domain.custody import BOX_TAG, event_head
from domain.fields import integer, lookup, text
from domain.racks import get as slot_record, slot_key
from runtime.errors import BusinessError

def get(conn,key):
    return lookup(conn,"SELECT * FROM rack_counts WHERE count_id=?",(key,),missing="Inventory count is unknown")


def open_count(conn,body,role=None):
    key=text(body,"count",limit=40)
    slot=slot_record(conn,slot_key(body))["slot"]
    at=integer(body,"at",minimum=1)
    head=event_head(conn)
    conn.execute("INSERT INTO rack_counts(count_id,slot,started_at,observed_sequence,state) VALUES(?,?,?,?,'scanning')",
                 (key,slot,at,head))
    conn.execute(
        "INSERT INTO expected_count_boxes SELECT ?,box,version FROM archive_boxes WHERE slot=? AND state='stored'",
        (key,slot),
    )
    return {"count":key,"slot":slot,"state":"scanning","custody_sequence":head}


def scan(conn,body,role=None):
    item=get(conn,text(body,"count"))
    if item["state"]!="scanning":
        raise BusinessError("Count has already been reviewed")
    at=integer(body,"at",minimum=item["started_at"])
    raw=body.get("box")
    if not isinstance(raw,str) or not BOX_TAG.fullmatch(raw.strip().upper()):
        return {"count":item["count_id"],"state":"needs_rescan","reason":"unreadable_tag"}
    tag=raw.strip().upper()
    conn.execute(
        "INSERT INTO rack_scan_lines VALUES(?,?,?,1) ON CONFLICT(count_id,box_label) DO UPDATE "
        "SET attempts=rack_scan_lines.attempts+1,received_at=max(rack_scan_lines.received_at,excluded.received_at)",
        (item["count_id"],tag,at),
    )
    retries=conn.execute(
        "SELECT attempts FROM rack_scan_lines WHERE count_id=? AND box_label=?",(item["count_id"],tag),
    ).fetchone()[0]
    return {"count":item["count_id"],"box":tag,"state":"scanned","repeat":retries>1}


def compare(conn,item):
    expected=conn.execute("SELECT box,version FROM expected_count_boxes WHERE count_id=?",(item["count_id"],))
    baseline={row["box"]:row["version"] for row in expected}
    scanned={row["box_label"] for row in conn.execute("SELECT box_label FROM rack_scan_lines WHERE count_id=?",(item["count_id"],))}
    effects=conn.execute(
        "SELECT DISTINCT box FROM box_custody_events WHERE sequence>? AND (prior_slot=? OR destination=?)",
        (item["observed_sequence"],item["slot"],item["slot"]),
    )
    moved={row["box"] for row in effects}
    issues=[(tag,"missing") for tag in sorted(baseline.keys()-scanned-moved)]
    issues.extend((tag,"unexpected") for tag in sorted(scanned-baseline.keys()-moved))
    issues.extend((tag,"moved_after_start") for tag in sorted(moved))
    return sorted(issues)


def finalize(conn,body,role=None):
    item=get(conn,text(body,"count"))
    if item["state"]!="scanning":
        raise BusinessError("Count cannot be signed twice")
    latest=conn.execute("SELECT max(received_at) FROM rack_scan_lines WHERE count_id=?",(item["count_id"],)).fetchone()[0]
    at=integer(body,"at",minimum=max(item["started_at"],latest or 0))
    issues=compare(conn,item)
    state="needs_review" if issues else "verified"
    conn.execute("UPDATE rack_counts SET state=?,closed_at=? WHERE count_id=?",(state,at,item["count_id"]))
    conn.executemany("INSERT INTO rack_count_issues VALUES(?,?,?)",
                     ((item["count_id"],box,issue) for box,issue in issues))
    return {"count":item["count_id"],"state":state,"issues":[{"box":box,"issue":issue} for box,issue in issues]}


def inspect(conn,body,role=None):
    item=get(conn,text(body,"count"))
    if item["state"]=="scanning":
        issues=compare(conn,item)
    else:
        rows=conn.execute("SELECT label,issue FROM rack_count_issues WHERE count_id=? ORDER BY label,issue",(item["count_id"],))
        issues=[(row["label"],row["issue"]) for row in rows]
    return {"count":item["count_id"],"slot":item["slot"],"state":item["state"],
            "observed_sequence":item["observed_sequence"],"issues":[{"box":tag,"issue":issue} for tag,issue in issues]}


def scan_health(conn,body,role=None):
    item=get(conn,text(body,"count"))
    rows=conn.execute(
        "SELECT box_label,attempts,received_at FROM rack_scan_lines WHERE count_id=? ORDER BY received_at,box_label",
        (item["count_id"],),
    ).fetchall()
    return {"count":item["count_id"],"state":item["state"],"accepted":len(rows),
            "repeat_scans":sum(row["attempts"]-1 for row in rows),"lines":[dict(row) for row in rows]}


def queue(conn,body,role=None):
    clock=integer(body,"at",minimum=1)
    room=text(body,"room",limit=30)
    rows=conn.execute(
        "SELECT c.* FROM rack_counts c JOIN archive_slots s USING(slot) "
        "WHERE c.state='scanning' AND c.started_at<=? AND s.room=? ORDER BY started_at,count_id",(clock,room),
    ).fetchall()
    active=[]
    for row in rows:
        active.append({"count":row["count_id"],"slot":row["slot"],"age":clock-row["started_at"],
                       "issues_open":len(compare(conn,row))})
    return {"room":room,"at":clock,"active":active,
            "issue_total":sum(item["issues_open"] for item in active)}
