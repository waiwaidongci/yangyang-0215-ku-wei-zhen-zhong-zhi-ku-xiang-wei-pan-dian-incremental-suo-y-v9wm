"""Initialize the sample workspace and replay a complete operational shift."""
import json
from pathlib import Path

from domain.commands import OPERATIONS
from runtime.errors import BusinessError

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SEED_KEY = "demo:opening_records"


def load(name):
    with (FIXTURES / name).open(encoding="utf-8") as data:
        return json.load(data)


def seed(conn):
    opening = load("opening.json")
    installed = conn.execute("SELECT value FROM service_metadata WHERE name=?", (SEED_KEY,)).fetchone()
    if installed is None:
        for record in opening:
            handler, _ = OPERATIONS[record["command"]]
            handler(conn, record["body"], "admin")
        conn.execute("INSERT INTO service_metadata VALUES (?, 'installed')", (SEED_KEY,))
    return {"opening_actions": len(opening)}


def demo(conn):
    results = []
    for step in load("shift.json"):
        role = step.get("role", "admin")
        operation = step["command"]
        handler, allowed = OPERATIONS[operation]
        try:
            if role not in allowed:
                raise BusinessError("Role cannot perform this command", 403, code="forbidden")
            result = handler(conn, step["body"], role)
        except BusinessError as error:
            if step.get("status", 200) != error.status:
                raise
            output = {"command": operation, "status": error.status, "result": error.payload()}
        else:
            if step.get("status", 200) != 200:
                raise RuntimeError(f"{operation} unexpectedly succeeded")
            output = {"command": operation, "status": 200, "result": result}
        results.append(output)
    return {"steps": results}
