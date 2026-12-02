"""Small input validators. They raise ApiError(422) with a message naming the field.

Python checks input FIRST so the user gets a clear message. The database re-checks the
important rules (see db/schema.sql), so nothing breaks if the API is bypassed.
Values are only trimmed here; they are not otherwise changed (no lowercasing).
"""
from datetime import date

from flask import request

from .errors import ApiError

# Must match the ENUM attendance_status in db/schema.sql.
STATUSES = ("Present", "Absent", "Late", "Excused")


def json_body():
    # silent=True: a broken body returns None instead of crashing, so we can answer 400.
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be a JSON object.", 400, "invalid_json")
    return data


def _missing(field):
    return ApiError(f"'{field}' is required.", 422, "validation_error")


def text(data, field, required=True, max_len=200, default=""):
    value = data.get(field)
    # Missing, null, or only spaces counts as "not provided".
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise _missing(field)
        return default
    if not isinstance(value, str):
        raise ApiError(f"'{field}' must be text.", 422, "validation_error")
    value = value.strip()  # only change made to the value: leading/trailing spaces removed
    if len(value) > max_len:
        raise ApiError(f"'{field}' must be at most {max_len} characters.", 422, "validation_error")
    return value


def email(data, field="email"):
    # Format check only (something@domain.tld, no spaces). The value is stored as typed.
    # Case-insensitive uniqueness is enforced by the database (unique index on lower(email)).
    value = text(data, field)
    local, _, domain = value.partition("@")
    if not local or "." not in domain or " " in value:
        raise ApiError(f"'{field}' must be a valid email address.", 422, "validation_error")
    return value


def integer(value, field):
    # bool is a subclass of int in Python, so True/False must be rejected explicitly.
    if isinstance(value, bool) or not isinstance(value, int):
        # Accept digit strings such as "5" (useful for form-style input).
        if isinstance(value, str) and value.strip().isdigit():
            return int(value)
        raise ApiError(f"'{field}' must be a whole number.", 422, "validation_error")
    return value


def required_int(data, field):
    if data.get(field) is None:
        raise _missing(field)
    return integer(data[field], field)


def iso_date(value, field):
    if value is None or value == "":
        raise _missing(field)
    try:
        return date.fromisoformat(str(value))  # strict YYYY-MM-DD
    except ValueError:
        raise ApiError(f"'{field}' must be a date in YYYY-MM-DD format.", 422, "validation_error")


def status(value, field="status"):
    # Exact match only: "present" or "PRESENT" is rejected, so stored data stays consistent.
    if value not in STATUSES:
        raise ApiError(f"'{field}' must be exactly one of: {', '.join(STATUSES)}.", 422, "validation_error")
    return value


def page_params():
    # Pagination: default page 1, 20 per page; per_page is capped at 100 to protect the server.
    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = min(100, max(1, int(request.args.get("per_page", 20))))
    except ValueError:
        raise ApiError("'page' and 'per_page' must be whole numbers.", 422, "validation_error")
    return page, per_page
