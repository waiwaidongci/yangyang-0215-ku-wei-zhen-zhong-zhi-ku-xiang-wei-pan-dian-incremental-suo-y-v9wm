"""Locate currently valid physical box positions with strict ghost filtering."""
from collections import Counter

from domain.custody import event_head
from domain.fields import integer, text
from domain.racks import blocked
from domain.segments import head,tokens


def query_options(body):
    raw=body.get("query")
    if not isinstance(raw,str) or len(raw)>150:
        return "dirty",[]
    query=sorted(set(tokens(raw)))
    return ("fulltext" if query else "dirty"),query[:16]


def candidates(conn,version,query):
    placeholders=",".join("?" for _ in query)
    # Never cap here: room, staleness and seal filters run on the candidates below,
    # so an early limit can discard every box the caller is actually allowed to see.
    sql=(
        "SELECT box,sum(weight) AS score,count(*) AS terms FROM archive_postings "
        f"WHERE generation=? AND token IN ({placeholders}) GROUP BY box HAVING count(*)=? "
        "ORDER BY score DESC,box"
    )
    return conn.execute(sql,(version,*query,len(query))).fetchall()


def locate(conn,body,role=None):
    current=head(conn)
    at=integer(body,"at",minimum=1)
    limit=integer(body,"limit",minimum=1,maximum=20,default=8)
    room=body.get("room")
    room=room.strip() if isinstance(room,str) and 0<len(room.strip())<=30 else None
    kind,query=query_options(body)
    accession=body.get("accession")
    if isinstance(accession,str) and 1<=len(accession.strip())<=40:
        kind,query="accession",tokens(accession)
    matches=[]
    excluded=Counter()
    generation=current["generation"] if current else None
    watermark=current["watermark"] if current else 0
    ledger_head=event_head(conn)
    if query and current:
        hits=candidates(conn,generation,query)
        for hit in hits:
            row=conn.execute(
                "SELECT snap.slot,snap.box_version,live.box,live.label,live.collection,live.slot live_slot,"
                "live.version live_version,live.accession_ref,s.room "
                "FROM archive_locations_index snap JOIN archive_boxes live USING(box) JOIN archive_slots s ON snap.slot=s.slot "
                "WHERE snap.generation=? AND snap.box=?",(generation,hit["box"]),
            ).fetchone()
            if kind=="accession" and row["accession_ref"].casefold()!=accession.strip().casefold():
                continue
            if row["slot"]!=row["live_slot"] or row["box_version"]!=row["live_version"]:
                excluded["stale"]+=1
                continue
            if room and room!=row["room"]:
                continue
            if blocked(conn,row["slot"]):
                excluded["withheld"]+=1
                continue
            matches.append({
                "box":row["box"],"label":row["label"],"collection":row["collection"],
                "slot":row["slot"],"room":row["room"],"box_version":row["box_version"],"score":hit["score"],
            })
            if len(matches)>=limit:
                break
    if not query:
        state="needs_label"
    elif matches:
        state="located"
    elif not current or ledger_head>watermark:
        state="waiting_for_index"
    else:
        state="no_match"
    request=conn.execute(
        "INSERT INTO archive_location_requests(generation,at_clock,query_kind,result_state,matched,stale,withheld) VALUES(?,?,?,?,?,?,?)",
        (generation,at,kind,state,len(matches),excluded["stale"],excluded["withheld"]),
    )
    return {
        "state":state,"index_watermark":watermark,"generation":generation,"trace":request.lastrowid,
        "pending_index":ledger_head>watermark,"matches":matches,
    }


def report(conn,body,role=None):
    start=integer(body,"from",minimum=1)
    end=integer(body,"until",minimum=start)
    details=conn.execute(
        "SELECT generation,result_state,count(*) requests,sum(matched) located,sum(stale) ghosts,sum(withheld) sealed "
        "FROM archive_location_requests WHERE at_clock BETWEEN ? AND ? GROUP BY generation,result_state "
        "ORDER BY generation,result_state",(start,end),
    )
    groups=[dict(row) for row in details]
    return {"from":start,"until":end,"requests":sum(group["requests"] for group in groups),"groups":groups}


def by_generation(conn,body,role=None):
    edition=integer(body,"generation",minimum=1)
    results=conn.execute("SELECT query_kind,result_state,requests,found,stale,withheld FROM archive_location_totals WHERE generation=? ORDER BY query_kind,result_state",
                         (edition,)).fetchall()
    return {"generation":edition,"breakdown":[dict(item) for item in results]}


def compare_position(conn,body,role=None):
    box=text(body,"box",limit=30).upper()
    current=head(conn)
    row=conn.execute("SELECT version,slot,state FROM archive_boxes WHERE box=?",(box,)).fetchone()
    saved=conn.execute(
        "SELECT box_version,slot FROM archive_locations_index WHERE generation=? AND box=?",
        (current["generation"] if current else 0,box),
    ).fetchone()
    if row is None:
        return {"box":box,"state":"unknown"}
    agrees=bool(saved and row["slot"]==saved["slot"] and row["version"]==saved["box_version"])
    return {
        "box":box,"state":row["state"],"current":dict(row),"indexed":dict(saved) if saved else None,
        "same_version":agrees,"sealed":bool(agrees and blocked(conn,row["slot"])),
    }
