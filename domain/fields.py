"""Validate bounded values at the service boundary."""
from runtime.errors import BusinessError


def text(body, field, *, limit=100, default=None):
    value = body.get(field, default)
    if not isinstance(value, str) or not (value := value.strip()) or len(value) > limit:
        raise BusinessError(f"{field} must contain 1–{limit} characters", 400, code="invalid_input")
    return value


def integer(body, field, *, minimum=0, maximum=2147483647, default=None):
    value = body.get(field, default)
    if type(value) is not int or not minimum <= value <= maximum:
        raise BusinessError(f"{field} must be an integer in {minimum}–{maximum}", 400, code="invalid_input")
    return value


def label(body, field, allowed, *, default=None):
    value = text(body, field, default=default)
    if value not in allowed:
        raise BusinessError(f"Unknown value for {field}", 400, code="invalid_input")
    return value


def lookup(conn, query, params, *, missing):
    row = conn.execute(query, params).fetchone()
    if row is None:
        raise BusinessError(missing, 404, code="not_found")
    return row
