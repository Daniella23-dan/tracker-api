"""Business operations that combine several queries.

Each rule here is ALSO enforced by the database (see db/schema.sql). The checks in
this file exist to return clear messages ("Paul is not enrolled in this cohort"),
not to be the only line of defence.
"""
import csv
import io
from datetime import timedelta

import psycopg

from . import validation
from .errors import ApiError, db_error_to_api, not_found
from .repos import attendance as att_repo
from .repos import catalog, classes as class_repo

WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


# ---------------------------------------------------------------- lookups
def require(row, what, ident):
    if row is None:
        raise not_found(what, ident)
    return row


def require_cohort(conn, cohort_id, writable=False):
    cohort = require(catalog.get_cohort(conn, cohort_id), "Cohort", cohort_id)
    if writable and cohort["archived"]:
        raise ApiError("This cohort is archived and read-only. Unarchive it first.", 409, "archived")
    return cohort


def require_assigned_trainer(conn, cohort, trainer_id):
    trainer = require(catalog.get_trainer(conn, trainer_id), "Trainer", trainer_id)
    if not catalog.is_assigned(conn, cohort["id"], trainer_id):
        raise ApiError(
            f"{trainer['name']} is not assigned to {cohort['name']}.", 422, "trainer_not_assigned"
        )
    return trainer


# ---------------------------------------------------------------- classes
def check_date_in_cohort(cohort, class_date):
    if not cohort["start_date"] <= class_date <= cohort["end_date"]:
        raise ApiError(
            f"{class_date} is outside the cohort dates "
            f"({cohort['start_date']} to {cohort['end_date']}).", 422, "date_out_of_range"
        )


def schedule_class(conn, cohort_id, class_date, topic, trainer_id):
    cohort = require_cohort(conn, cohort_id, writable=True)
    require_assigned_trainer(conn, cohort, trainer_id)
    check_date_in_cohort(cohort, class_date)
    return class_repo.create_class(conn, cohort_id, class_date, topic, trainer_id)


def parse_weekdays(raw):
    if not isinstance(raw, list) or not raw:
        raise ApiError("'weekdays' must be a non-empty list such as [\"Mon\", \"Wed\"].", 422, "validation_error")
    result = set()
    for item in raw:
        if isinstance(item, int) and not isinstance(item, bool) and 0 <= item <= 6:
            result.add(item)
        elif isinstance(item, str) and item[:3].lower() in WEEKDAYS:
            result.add(WEEKDAYS[item[:3].lower()])
        else:
            raise ApiError(f"'{item}' is not a weekday. Use Mon-Sun or 0 (Mon) to 6 (Sun).", 422, "validation_error")
    return result


def recurring_dates(start, end, weekdays):
    day = start
    while day <= end:
        if day.weekday() in weekdays:
            yield day
        day += timedelta(days=1)


def schedule_recurring(conn, cohort_id, data):
    cohort = require_cohort(conn, cohort_id, writable=True)
    trainer_id = validation.required_int(data, "trainer_id")
    require_assigned_trainer(conn, cohort, trainer_id)
    weekdays = parse_weekdays(data.get("weekdays"))
    start = validation.iso_date(data["start_date"], "start_date") if data.get("start_date") else cohort["start_date"]
    end = validation.iso_date(data["end_date"], "end_date") if data.get("end_date") else cohort["end_date"]
    if end < start:
        raise ApiError("'end_date' cannot be before 'start_date'.", 422, "validation_error")
    check_date_in_cohort(cohort, start)
    check_date_in_cohort(cohort, end)
    wanted = list(recurring_dates(start, end, weekdays))
    if not wanted:
        raise ApiError("No dates match that pattern in the chosen range.", 422, "no_dates")
    topic = validation.text(data, "topic", required=False, default=None)
    created = class_repo.create_missing_classes(conn, cohort_id, wanted, topic, trainer_id)
    skipped = [d for d in wanted if d not in set(created)]
    return {"created": created, "skipped_existing": skipped}


# ---------------------------------------------------------------- attendance
def _class_for_write(conn, class_id, trainer_id):
    cls = require(class_repo.get_class(conn, class_id), "Class", class_id)
    cohort = require_cohort(conn, cls["cohort_id"], writable=True)
    trainer = require_assigned_trainer(conn, cohort, trainer_id)
    if cls["is_future"]:
        raise ApiError(
            f"Attendance cannot be recorded for a class in the future (class date is {cls['class_date']}).",
            422, "class_in_future",
        )
    return cls, trainer


def take_attendance(conn, class_id, trainer_id, records):
    """Record a status for several trainees in one submission (all-or-nothing)."""
    cls, _ = _class_for_write(conn, class_id, trainer_id)
    if not isinstance(records, list) or not records:
        raise ApiError("'records' must be a non-empty list of {trainee_id, status}.", 422, "validation_error")

    parsed, problems, seen = [], [], set()
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            problems.append(f"Record {i + 1}: must be an object with trainee_id and status.")
            continue
        try:
            trainee_id = validation.required_int(rec, "trainee_id")
            status = validation.status(rec.get("status"))
        except ApiError as e:
            problems.append(f"Record {i + 1}: {e.message}")
            continue
        if trainee_id in seen:
            problems.append(f"Trainee {trainee_id} appears more than once in this submission.")
            continue
        seen.add(trainee_id)
        parsed.append((trainee_id, status))

    enrolled = att_repo.enrolled_trainee_ids(conn, cls["cohort_id"])
    outsiders = [t for t, _ in parsed if t not in enrolled]
    if outsiders:
        names = att_repo.trainee_names(conn, outsiders)
        for t in outsiders:
            who = names.get(t)
            problems.append(
                f"{who} is not enrolled in this cohort ({cls['cohort_name']})." if who
                else f"Trainee {t} does not exist."
            )
    if problems:
        raise ApiError("Attendance was not saved. Fix the problems and submit again.", 422,
                       "invalid_attendance", details=problems)

    outcome = {"created": 0, "updated": 0, "unchanged": 0}
    for trainee_id, status in parsed:
        outcome[att_repo.upsert(conn, class_id, cls["cohort_id"], trainee_id, status, trainer_id)] += 1
    return outcome


def correct_attendance(conn, class_id, trainee_id, trainer_id, status):
    cls, _ = _class_for_write(conn, class_id, trainer_id)
    existing = att_repo.get_record(conn, class_id, trainee_id)
    if existing is None:
        name = (att_repo.trainee_names(conn, [trainee_id]).get(trainee_id)) or f"Trainee {trainee_id}"
        raise ApiError(
            f"No attendance has been recorded for {name} in this class yet. Record it first.",
            404, "not_recorded",
        )
    outcome = att_repo.upsert(conn, class_id, cls["cohort_id"], trainee_id, status, trainer_id)
    return outcome, att_repo.get_record(conn, class_id, trainee_id)


# ---------------------------------------------------------------- CSV import
def import_trainees(conn, cohort_id, upload):
    """Enroll trainees listed in a CSV (columns: name,email). Each row succeeds or fails alone."""
    require_cohort(conn, cohort_id, writable=True)
    try:
        text = upload.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ApiError("The file must be UTF-8 encoded CSV text.", 422, "bad_file")
    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    if "name" not in headers or "email" not in headers:
        raise ApiError("The CSV must have a header row with 'name' and 'email' columns.", 422, "bad_file")

    enrolled, failed = [], []
    for line_no, raw in enumerate(reader, start=2):  # line 1 is the header
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        try:
            with conn.transaction():  # savepoint: one bad row does not undo the others
                email = validation.email(row)
                trainee = catalog.find_trainee_by_email(conn, email)
                if trainee is None:
                    trainee = catalog.create_trainee(conn, validation.text(row, "name"), email)
                catalog.enroll(conn, cohort_id, trainee["id"])
                enrolled.append({"line": line_no, "trainee_id": trainee["id"], "name": trainee["name"]})
        except ApiError as e:
            failed.append({"line": line_no, "email": row.get("email", ""), "error": e.message})
        except psycopg.Error as e:
            mapped = db_error_to_api(e)
            failed.append({"line": line_no, "email": row.get("email", ""),
                           "error": mapped[2] if mapped else "Database error."})
    return {"enrolled": enrolled, "failed": failed}
