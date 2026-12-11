"""Record container custody and location transitions as one SQLite transaction."""
import re

from domain.fields import integer, lookup, text
from domain.racks import blocked, get as slot_record, occupied, slot_key
from runtime.errors import BusinessError


BOX_TAG=re.compile(r"[A-Z0-9][A-Z0-9-]{3,27}$")


def box_row(conn,key):
    return lookup(conn,"SELECT * FROM archive_boxes WHERE box=?",(key,),missing="Box label is unknown")


def event_head(conn):
    return conn.execute("SELECT coalesce(max(sequence),0) FROM box_custody_events").fetchone()[0]


def valid_destination(conn,key):
    slot=slot_record(conn,key)
    if blocked(conn,key):
        raise BusinessError("Destination is physically sealed")
    if occupied(conn,key)>=slot["capacity"]:
        raise BusinessError("Destination has no free positions")
    return slot


def intake(conn,body,role=None):
    box=text(body,"box",limit=28).upper()
    if not BOX_TAG.fullmatch(box):
        raise BusinessError("Invalid warehouse box label",400,code="invalid_input")
    destination=valid_destination(conn,slot_key(body))
    accession=text(body,"accession",limit=40)
    collection=text(body,"collection",limit=40)
    name=text(body,"label",limit=120)
    clock=integer(body,"at",minimum=1)
    waybill=text(body,"waybill",limit=70)
    conn.execute("INSERT INTO archive_boxes VALUES(?,?,?,?,?,1,'stored')",
                 (box,name,accession,collection,destination["slot"]))
    event=conn.execute(
        "INSERT INTO box_custody_events(box,box_version,destination,event,at_clock,waybill) VALUES(?,1,?,'intake',?,?)",
        (box,destination["slot"],clock,waybill),
    )
    return {"box":box,"slot":destination["slot"],"version":1,"sequence":event.lastrowid}


def transfer(conn,body,role=None):
    name=text(body,"box",limit=30).upper()
    item=box_row(conn,name)
    clock=integer(body,"at",minimum=1)
    expected=integer(body,"expected",minimum=1)
    waybill=text(body,"waybill",limit=70)
    if item["version"]!=expected or item["state"]!="stored":
        raise BusinessError("Container is retired or its recorded position changed")
    origin=slot_key(body,"origin")
    if origin!=item["slot"] or blocked(conn,origin):
        raise BusinessError("Recorded origin differs or is still sealed")
    prior=conn.execute("SELECT at_clock FROM box_custody_events WHERE box=? AND box_version=?",(name,expected)).fetchone()
    if clock<=prior["at_clock"]:
        raise BusinessError("Custody events must move forward in time")
    if body.get("destination") is None:
        if role!="admin":
            raise BusinessError("Only the supervisor retires inventory",403,code="forbidden")
        destination,action,state=None,"retire","retired"
    else:
        destination=slot_key(body,"destination")
        if destination==origin:
            raise BusinessError("Transfer destination must differ from origin")
        valid_destination(conn,destination)
        action,state="move","stored"
    conn.execute("UPDATE archive_boxes SET slot=?,version=?,state=? WHERE box=?",
                 (destination,expected+1,state,name))
    cursor=conn.execute(
        "INSERT INTO box_custody_events(box,box_version,prior_slot,destination,event,at_clock,waybill) VALUES(?,?,?,?,?,?,?)",
        (name,expected+1,origin,destination,action,clock,waybill),
    )
    return {"box":name,"slot":destination,"state":state,"version":expected+1,"sequence":cursor.lastrowid}


def trace(conn,body,role=None):
    item=box_row(conn,text(body,"box").upper())
    from_version=integer(body,"from_version",minimum=1,default=1)
    ledger=conn.execute(
        "SELECT sequence,box_version,prior_slot,destination,event,at_clock,waybill FROM box_custody_events "
        "WHERE box=? AND box_version>=? ORDER BY box_version",
        (item["box"],from_version),
    ).fetchall()
    return {"box":item["box"],"accession":item["accession_ref"],"slot":item["slot"],"version":item["version"],
            "events":[dict(row) for row in ledger]}


def room_flow(conn,body,role=None):
    room=text(body,"room",limit=30)
    start=integer(body,"from",minimum=1)
    until=integer(body,"until",minimum=start)
    rows=conn.execute(
        "SELECT e.*,prior.room AS old_room,next.room AS new_room FROM box_custody_events e "
        "LEFT JOIN archive_slots prior ON e.prior_slot=prior.slot LEFT JOIN archive_slots next ON e.destination=next.slot "
        "WHERE at_clock BETWEEN ? AND ? AND (prior.room=? OR next.room=?) ORDER BY sequence",(start,until,room,room),
    )
    changes={"arrived":0,"departed":0,"moved_inside":0}
    for row in rows:
        key="moved_inside" if row["old_room"]==row["new_room"] else ("arrived" if row["new_room"]==room else "departed")
        changes[key]+=1
    return {"room":room,"window":[start,until],"changes":changes}


def waybill(conn,body,role=None):
    key=text(body,"waybill",limit=70)
    rows=conn.execute(
        "SELECT sequence,box,box_version,prior_slot,destination,event,at_clock "
        "FROM box_custody_events WHERE waybill=? ORDER BY sequence",(key,),
    ).fetchall()
    shape={}
    for row in rows:
        shape[row["event"]]=shape.get(row["event"],0)+1
    return {
        "waybill":key,"events":[dict(row) for row in rows],"event_types":shape,
        "manifest_boxes":len({row["box"] for row in rows}),
    }
