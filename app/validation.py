"""Small input validators. They raise ApiError(422) with a message naming the field."""
from datetime import date

from flask import request

from .errors import ApiError

STATUSES = ("Present", "Absent", "Late", "Excused")


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be a JSON object.", 400, "invalid_json")
    return data


def _missing(field):
    return ApiError(f"'{field}' is required.", 422, "validation_error")


def text(data, field, required=True, max_len=200, default=""):
    value = data.get(field)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise _missing(field)
        return default
    if not isinstance(value, str):
        raise ApiError(f"'{field}' must be text.", 422, "validation_error")
    value = value.strip()
    if len(value) > max_len:
        raise ApiError(f"'{field}' must be at most {max_len} characters.", 422, "validation_error")
    return value


def email(data, field="email"):
    value = text(data, field)
    local, _, domain = value.partition("@")
    if not local or "." not in domain or " " in value:
        raise ApiError(f"'{field}' must be a valid email address.", 422, "validation_error")
    return value


def integer(value, field):
    if isinstance(value, bool) or not isinstance(value, int):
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
        return date.fromisoformat(str(value))
    except ValueError:
        raise ApiError(f"'{field}' must be a date in YYYY-MM-DD format.", 422, "validation_error")


def status(value, field="status"):
    if value not in STATUSES:
        raise ApiError(f"'{field}' must be exactly one of: {', '.join(STATUSES)}.", 422, "validation_error")
    return value


def page_params():
    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = min(100, max(1, int(request.args.get("per_page", 20))))
    except ValueError:
        raise ApiError("'page' and 'per_page' must be whole numbers.", 422, "validation_error")
    return page, per_page
