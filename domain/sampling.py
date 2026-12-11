"""Issue two-box sampling orders with an immutable position snapshot."""
import json

from domain.fields import integer, lookup, text
from domain.segments import head, tokens
from runtime.errors import BusinessError

SHORT_NOTE = "凑不成一对"


def tag_tokens(body):
    raw = text(body, "query", limit=150)
    found = sorted(set(tokens(raw)))
    if not 1 <= len(found) <= 16:
        raise BusinessError("query must carry 1-16 readable tag tokens", 400, code="invalid_input")
    return raw, found


def available(conn, generation, room, query):
    """Boxes the sampler can retrieve now: indexed, position-fresh and unsealed."""
    placeholders = ",".join("?" for _ in query)
    rows = conn.execute(
        "SELECT live.box,live.label,live.collection,live.slot,live.version AS box_version,s.cabinet "
        "FROM archive_postings p "
        "JOIN archive_locations_index snap ON snap.generation=p.generation AND snap.box=p.box "
        "JOIN archive_boxes live ON live.box=p.box "
        "JOIN archive_slots s ON s.slot=snap.slot "
        f"WHERE p.generation=? AND p.token IN ({placeholders}) AND s.room=? "
        "AND live.state='stored' AND live.slot=snap.slot AND live.version=snap.box_version "
        "AND NOT EXISTS(SELECT 1 FROM sealed_slot_latest seal "
        "              WHERE seal.slot=snap.slot AND seal.state='sealed') "
        "GROUP BY live.box HAVING count(DISTINCT p.token)=? ORDER BY live.box",
        (generation, *query, room, len(query)),
    ).fetchall()
    return [dict(row) for row in rows]


def choose(lines):
    """Circle the cost-effective pair: more collections first, fewer cabinets second.

    A pair that opens one cabinet fewer for the same collections, or gains one
    collection without opening another cabinet, always wins. When no pair gets
    either wish for free, the collection count decides before the cabinet count;
    box labels keep the choice deterministic.
    """
    best = None
    for first in range(len(lines)):
        for second in range(first + 1, len(lines)):
            a, b = lines[first], lines[second]
            score = (
                -len({a["collection"], b["collection"]}),
                len({a["cabinet"], b["cabinet"]}),
                a["box"], b["box"],
            )
            if best is None or score < best[0]:
                best = (score, (a, b))
    return best[1] if best else ()


def present(order, lines, created=None):
    picked = [line for line in lines if line["picked"]]
    result = {
        "order": order["order_id"],
        "state": order["state"],
        "query": order["query"],
        "tokens": json.loads(order["tokens"]),
        "room": order["room"],
        "generation": order["generation"],
        "at": order["at_clock"],
        "available": [
            {"box": line["box"], "label": line["label"], "collection": line["collection"],
             "slot": line["slot"], "cabinet": line["cabinet"], "box_version": line["box_version"]}
            for line in lines
        ],
        "picked": [
            {"box": line["box"], "collection": line["collection"],
             "slot": line["slot"], "cabinet": line["cabinet"]}
            for line in picked
        ],
        "cabinets": sorted({line["cabinet"] for line in picked}),
        "collections": sorted({line["collection"] for line in picked}),
        "note": SHORT_NOTE if order["state"] == "short" else None,
    }
    if created is not None:
        result["created"] = created
    return result


def lines_of(conn, key):
    return conn.execute(
        "SELECT * FROM sampling_order_lines WHERE order_id=? ORDER BY box", (key,),
    ).fetchall()


def open_order(conn, body, role=None):
    key = text(body, "order", limit=40)
    room = text(body, "room", limit=30)
    raw, query = tag_tokens(body)
    at = integer(body, "at", minimum=1)
    existing = conn.execute("SELECT * FROM sampling_orders WHERE order_id=?", (key,)).fetchone()
    if existing:
        if existing["room"] != room or json.loads(existing["tokens"]) != query:
            raise BusinessError("Sampling order number was already used for a different request")
        return present(existing, lines_of(conn, key), created=False)
    current = head(conn)
    generation = current["generation"] if current else None
    lines = available(conn, generation, room, query) if current else []
    picked = choose(lines)
    state = "ready" if len(picked) == 2 else "short"
    order = {
        "order_id": key, "query": raw, "tokens": json.dumps(query, ensure_ascii=False),
        "room": room, "generation": generation, "at_clock": at, "state": state,
    }
    conn.execute(
        "INSERT INTO sampling_orders VALUES(?,?,?,?,?,?,?)",
        (key, order["query"], order["tokens"], room, generation, at, state),
    )
    chosen = {line["box"] for line in picked}
    saved = [dict(line, picked=int(line["box"] in chosen)) for line in lines]
    conn.executemany(
        "INSERT INTO sampling_order_lines VALUES(?,?,?,?,?,?,?,?)",
        [(key, line["box"], line["label"], line["collection"], line["slot"],
          line["cabinet"], line["box_version"], line["picked"]) for line in saved],
    )
    return present(order, saved, created=True)


def inspect(conn, body, role=None):
    order = lookup(conn, "SELECT * FROM sampling_orders WHERE order_id=?",
                   (text(body, "order", limit=40),), missing="Sampling order is unknown")
    return present(order, lines_of(conn, order["order_id"]))
