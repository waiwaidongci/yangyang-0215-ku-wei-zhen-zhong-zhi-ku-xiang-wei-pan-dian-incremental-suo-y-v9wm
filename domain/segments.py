"""Build incremental position snapshots and immutable term postings."""
from collections import Counter
import re
from unicodedata import normalize

from domain.custody import box_row, event_head
from domain.fields import integer, lookup
from runtime.errors import BusinessError

WORDS=re.compile(r"[^\W_]+",re.UNICODE)


def tokens(value):
    return WORDS.findall(normalize("NFKC",value).casefold())


def head(conn):
    return conn.execute("SELECT * FROM archive_index_generations WHERE state='published'").fetchone()


def generation(conn,number):
    return lookup(conn,"SELECT * FROM archive_index_generations WHERE generation=?",
                  (number,),missing="Index generation does not exist")


def current_id(conn):
    parent=head(conn)
    return parent["generation"] if parent else 0


def replay(conn,gen,parent,to):
    first=parent["watermark"] if parent else 0
    if parent:
        previous=parent["generation"]
        conn.execute("INSERT INTO archive_locations_index SELECT ?,box,box_version,slot,event_sequence FROM archive_locations_index WHERE generation=?",
                     (gen,previous))
        conn.execute("INSERT INTO archive_postings SELECT ?,token,box,weight FROM archive_postings WHERE generation=?",(gen,previous))
    updates=conn.execute(
        "SELECT * FROM box_custody_events WHERE sequence>? AND sequence<=? ORDER BY sequence",(first,to),
    ).fetchall()
    for event in updates:
        key=event["box"]
        conn.execute("DELETE FROM archive_locations_index WHERE generation=? AND box=?",(gen,key))
        if event["destination"] is None:
            continue
        item=box_row(conn,key)
        conn.execute("INSERT INTO archive_locations_index VALUES(?,?,?,?,?)",
                     (gen,key,event["box_version"],event["destination"],event["sequence"]))
        weights=Counter()
        for content,weight in ((key,8),(item["accession_ref"],6),(item["label"],2),
                               (item["collection"],3),(event["destination"],2)):
            weights.update({token:weight for token in set(tokens(content))})
        conn.executemany("INSERT INTO archive_postings VALUES(?,?,?,?)",
                         ((gen,token,key,weight) for token,weight in sorted(weights.items())))
    return len({event["box"] for event in updates})


def stage(conn,body,role=None):
    prev=head(conn)
    expected=integer(body,"expected",default=0)
    if expected!=(prev["generation"] if prev else 0):
        raise BusinessError("Use the active generation as the index parent")
    first=prev["watermark"] if prev else 0
    latest=event_head(conn)
    target=integer(body,"through",minimum=first,maximum=latest,default=latest)
    if target==first:
        raise BusinessError("No new custody events to index")
    now=integer(body,"at",minimum=1)
    cursor=conn.execute("INSERT INTO archive_index_generations(parent,watermark,created_at,state) VALUES(?,?,?,'staged')",
                        (prev["generation"] if prev else None,target,now))
    affected=replay(conn,cursor.lastrowid,prev,target)
    return {"generation":cursor.lastrowid,"watermark":target,"affected_boxes":affected,"state":"staged"}


def publish(conn,body,role=None):
    expected=integer(body,"expected",default=0)
    item=generation(conn,integer(body,"generation",minimum=1))
    if item["state"]!="staged" or (item["parent"] or 0)!=expected or current_id(conn)!=expected:
        raise BusinessError("Index promotion requires the current parent generation")
    now=integer(body,"at",minimum=item["created_at"])
    if item["watermark"] != event_head(conn):
        raise BusinessError("New custody events arrived; stage the index again")
    count=conn.execute("SELECT count(*) FROM archive_postings WHERE generation=?",(item["generation"],)).fetchone()[0]
    parent_head=generation(conn,expected)["watermark"] if expected else 0
    touched=conn.execute(
        "SELECT count(DISTINCT box) FROM box_custody_events WHERE sequence>? AND sequence<=?",
        (parent_head,item["watermark"]),
    ).fetchone()[0]
    conn.execute("UPDATE archive_index_generations SET state='history' WHERE state='published'")
    conn.execute("UPDATE archive_index_generations SET state='published' WHERE generation=?",(item["generation"],))
    conn.execute("INSERT INTO archive_index_releases VALUES(?,?,?,?,?)",
                 (item["generation"],item["parent"],now,count,touched))
    return {"generation":item["generation"],"watermark":item["watermark"],"state":"published","changed_boxes":touched}


def pending(conn,body,role=None):
    active=head(conn)
    latest=event_head(conn)
    cutoff=active["watermark"] if active else 0
    changed=conn.execute(
        "SELECT box,max(box_version) version,max(sequence) sequence FROM box_custody_events "
        "WHERE sequence>? GROUP BY box ORDER BY sequence",(cutoff,),
    ).fetchall()
    return {"generation":active["generation"] if active else None,"watermark":cutoff,"current":latest,
            "queued_boxes":[dict(item) for item in changed]}


def release_log(conn,body,role=None):
    limit=integer(body,"limit",minimum=1,maximum=40,default=10)
    rows=conn.execute(
        "SELECT h.generation,h.previous,h.published_at,h.postings_count,h.affected_boxes,g.watermark "
        "FROM archive_index_releases h JOIN archive_index_generations g USING(generation) ORDER BY h.generation DESC LIMIT ?",
        (limit,),
    )
    return {"current_generation":current_id(conn),"releases":[dict(row) for row in rows]}
