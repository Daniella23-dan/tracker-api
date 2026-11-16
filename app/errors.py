"""Turn every failure into a JSON error that says what went wrong."""
import logging

import psycopg
from flask import jsonify
from psycopg import errors as pg
from werkzeug.exceptions import HTTPException

log = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(self, message, status=400, code="bad_request", details=None):
        super().__init__(message)
        self.message, self.status, self.code, self.details = message, status, code, details


def not_found(what, ident):
    return ApiError(f"{what} {ident} was not found.", 404, "not_found")


# Friendly messages for named database constraints (see db/schema.sql).
CONSTRAINT_MESSAGES = {
    "uq_programs_name": (409, "A program with that name already exists."),
    "uq_cohorts_program_name": (409, "This program already has a cohort with that name."),
    "ck_cohort_dates": (422, "A cohort's end date must be after its start date."),
    "uq_trainers_email": (409, "A trainer with that email already exists."),
    "uq_trainees_email": (409, "A trainee with that email already exists. Enroll the existing trainee instead of creating a duplicate."),
    "enrollments_pkey": (409, "That trainee is already enrolled in this cohort."),
    "cohort_trainers_pkey": (409, "That trainer is already assigned to this cohort."),
    "uq_classes_cohort_date": (409, "This cohort already has a class on that date."),
    "fk_classes_trainer": (422, "That trainer is not assigned to this cohort."),
    "fk_attendance_enrollment": (422, "That trainee is not enrolled in this class's cohort."),
    "fk_attendance_recorder": (422, "That trainer is not assigned to this class's cohort."),
    "fk_attendance_class": (422, "That class does not belong to this cohort."),
}


def db_error_to_api(exc):
    """Map a psycopg exception to (status, code, message)."""
    diag = exc.diag
    if isinstance(exc, pg.RaiseException):  # our own trigger messages are already readable
        return 422, "rule_violation", diag.message_primary
    if isinstance(exc, (pg.ForeignKeyViolation, pg.RestrictViolation)) and (diag.message_primary or "").startswith("update or delete"):
        return 409, "protected", ("This record cannot be deleted or changed because classes, enrollments "
                                  "or attendance records still depend on it.")
    if isinstance(exc, (pg.IntegrityError,)) and diag.constraint_name in CONSTRAINT_MESSAGES:
        status, message = CONSTRAINT_MESSAGES[diag.constraint_name]
        return status, "conflict" if status == 409 else "rule_violation", message
    if isinstance(exc, pg.IntegrityError):
        return 422, "rule_violation", "The data breaks a database rule and was not saved."
    if isinstance(exc, pg.DataError):
        return 422, "invalid_value", "One of the values has an invalid format."
    return None


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def handle_api_error(e):
        body = {"error": {"code": e.code, "message": e.message}}
        if e.details:
            body["error"]["details"] = e.details
        return jsonify(body), e.status

    @app.errorhandler(psycopg.Error)
    def handle_db_error(e):
        mapped = db_error_to_api(e)
        if mapped is None:
            log.exception("Unexpected database error")
            return jsonify(error={"code": "database_error", "message": "A database error occurred. Please try again."}), 500
        status, code, message = mapped
        return jsonify(error={"code": code, "message": message}), status

    @app.errorhandler(HTTPException)
    def handle_http(e):
        return jsonify(error={"code": e.name.lower().replace(" ", "_"), "message": e.description}), e.code

    @app.errorhandler(Exception)
    def handle_unexpected(e):
        log.exception("Unhandled error")
        return jsonify(error={"code": "server_error", "message": "Something went wrong on the server."}), 500
