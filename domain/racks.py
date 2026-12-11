"""Describe physical inventory slots and keep real-time seals separate from indexing."""
import re

from domain.fields import integer, label, lookup, text
from runtime.errors import BusinessError

SLOT_ID=re.compile(r"[A-Z][A-Z0-9]{1,9}-[A-Z0-9]{1,10}$")


def slot_key(body,field="slot"):
    key=text(body,field,limit=21).upper()
    if not SLOT_ID.fullmatch(key):
        raise BusinessError("Slot requires a cabinet and position label",400,code="invalid_input")
    return key


def get(conn,key):
    return lookup(conn,"SELECT * FROM archive_slots WHERE slot=?",(key,),missing="Storage slot is not registered")


def register(conn,body,role=None):
    key=slot_key(body)
    cabinet=text(body,"cabinet",limit=10).upper()
    room=text(body,"room",limit=30)
    if key.split("-",1)[0]!=cabinet:
        raise BusinessError("Slot label does not match its cabinet")
    capacity=integer(body,"capacity",minimum=1,maximum=30)
    conn.execute("INSERT INTO archive_slots(slot,cabinet,room,capacity) VALUES(?,?,?,?)",
                 (key,cabinet,room,capacity))
    return {"slot":key,"room":room,"capacity":capacity,"manifest_revision":1}


def last_seal(conn,key):
    return conn.execute("SELECT * FROM sealed_slot_latest WHERE slot=?",(key,)).fetchone()


def blocked(conn,key):
    latest=last_seal(conn,key)
    return bool(latest and latest["state"]=="sealed")


def occupied(conn,key):
    return conn.execute(
        "SELECT count(*) FROM archive_boxes WHERE slot=? AND state='stored'",(key,),
    ).fetchone()[0]


def seal(conn,body,role=None):
    key=get(conn,slot_key(body))["slot"]
    prior=last_seal(conn,key)
    revision=prior["revision"] if prior else 0
    state=label(body,"state",("open","sealed"))
    clock=integer(body,"at",minimum=1)
    reason=text(body,"reason",limit=100)
    sent=integer(body,"expected")
    if sent!=revision:
        raise BusinessError("Slot seal revision has changed")
    if prior is None and state=="open" or prior and (state==prior["state"] or prior["at_clock"]>=clock):
        raise BusinessError("Seal change must advance both state and clock")
    if state=="open" and role!="admin":
        raise BusinessError("Only the inventory supervisor removes seals",403,code="forbidden")
    conn.execute("INSERT INTO slot_seals VALUES(?,?,?,?,?)",(key,revision+1,clock,state,reason))
    return {"slot":key,"state":state,"seal_revision":revision+1}


def resize(conn,body,role=None):
    entry=get(conn,slot_key(body))
    value=integer(body,"capacity",minimum=1,maximum=30)
    why=text(body,"reason",limit=100)
    expected=integer(body,"expected",minimum=1)
    count=occupied(conn,entry["slot"])
    if expected!=entry["manifest_revision"]:
        raise BusinessError("Capacity adjustment used a stale manifest")
    if value<count or value==entry["capacity"]:
        raise BusinessError("Capacity must change without discarding occupied positions")
    conn.execute("UPDATE archive_slots SET capacity=?,manifest_revision=? WHERE slot=?",
                 (value,expected+1,entry["slot"]))
    conn.execute("INSERT INTO archive_slot_capacity_history VALUES(?,?,?,?,?)",
                 (entry["slot"],expected+1,entry["capacity"],value,why))
    return {"slot":entry["slot"],"capacity":value,"occupied":count,"manifest_revision":expected+1}


def inventory(conn,body,role=None):
    room=text(body,"room",limit=30)
    limit=integer(body,"limit",minimum=1,maximum=100,default=30)
    rows=conn.execute(
        "SELECT r.slot,r.cabinet,r.capacity,r.manifest_revision,s.state "
        "FROM archive_slots r LEFT JOIN sealed_slot_latest s USING(slot) "
        "WHERE r.room=? ORDER BY r.cabinet,r.slot LIMIT ?",(room,limit),
    )
    directory=[]
    for row in rows:
        count=occupied(conn,row["slot"])
        directory.append({
            "slot":row["slot"],"cabinet":row["cabinet"],"version":row["manifest_revision"],
            "capacity":row["capacity"],"occupied":count,"free":row["capacity"]-count,
            "state":row["state"] or "open",
        })
    return {"room":room,"slots":directory}


def trace_changes(conn,body,role=None):
    entry=get(conn,slot_key(body))
    key=entry["slot"]
    capacities=conn.execute(
        "SELECT manifest_revision,prior_capacity,next_capacity,reason FROM archive_slot_capacity_history "
        "WHERE slot=? ORDER BY manifest_revision DESC",(key,),
    )
    seals=conn.execute("SELECT revision,at_clock,state,reason FROM slot_seals WHERE slot=? ORDER BY revision DESC",(key,))
    return {
        "slot":key,"current_capacity":entry["capacity"],
        "changes":[dict(row) for row in capacities],"seals":[dict(row) for row in seals],
    }
