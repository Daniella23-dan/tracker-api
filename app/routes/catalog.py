from flask import Blueprint, jsonify, request

from .. import services, validation
from ..db import get_conn
from ..errors import ApiError
from ..repos import catalog

bp = Blueprint("catalog", __name__)


# ---- programs
@bp.post("/programs")
def create_program():
    data = validation.json_body()
    row = catalog.create_program(
        get_conn(), validation.text(data, "name"),
        validation.text(data, "description", required=False, max_len=1000),
    )
    return jsonify(row), 201


@bp.get("/programs")
def list_programs():
    return jsonify(catalog.list_programs(get_conn()))


@bp.get("/programs/<int:program_id>")
def get_program(program_id):
    return jsonify(services.require(catalog.get_program(get_conn(), program_id), "Program", program_id))


# ---- cohorts
@bp.post("/programs/<int:program_id>/cohorts")
def create_cohort(program_id):
    conn, data = get_conn(), validation.json_body()
    services.require(catalog.get_program(conn, program_id), "Program", program_id)
    start = validation.iso_date(data.get("start_date"), "start_date")
    end = validation.iso_date(data.get("end_date"), "end_date")
    if end <= start:
        raise ApiError("A cohort's end date must be after its start date.", 422, "date_order")
    row = catalog.create_cohort(conn, program_id, validation.text(data, "name"), start, end)
    return jsonify(row), 201


@bp.get("/programs/<int:program_id>/cohorts")
def list_cohorts(program_id):
    conn = get_conn()
    services.require(catalog.get_program(conn, program_id), "Program", program_id)
    include = request.args.get("include_archived", "false").lower() in ("1", "true", "yes")
    return jsonify(catalog.list_cohorts(conn, program_id, include))


@bp.get("/cohorts/<int:cohort_id>")
def get_cohort(cohort_id):
    conn = get_conn()
    cohort = services.require_cohort(conn, cohort_id)
    cohort["trainers"] = catalog.list_cohort_trainers(conn, cohort_id)
    return jsonify(cohort)


@bp.patch("/cohorts/<int:cohort_id>")
def update_cohort(cohort_id):
    conn, data = get_conn(), validation.json_body()
    cohort = services.require_cohort(conn, cohort_id, writable=True)
    name = validation.text(data, "name") if "name" in data else cohort["name"]
    start = validation.iso_date(data["start_date"], "start_date") if "start_date" in data else cohort["start_date"]
    end = validation.iso_date(data["end_date"], "end_date") if "end_date" in data else cohort["end_date"]
    if end <= start:
        raise ApiError("A cohort's end date must be after its start date.", 422, "date_order")
    return jsonify(catalog.update_cohort(conn, cohort_id, name, start, end))


@bp.post("/cohorts/<int:cohort_id>/archive")
def archive_cohort(cohort_id):
    conn = get_conn()
    services.require_cohort(conn, cohort_id)
    return jsonify(catalog.set_archived(conn, cohort_id, True))


@bp.post("/cohorts/<int:cohort_id>/unarchive")
def unarchive_cohort(cohort_id):
    conn = get_conn()
    services.require_cohort(conn, cohort_id)
    return jsonify(catalog.set_archived(conn, cohort_id, False))


# ---- trainers
@bp.post("/trainers")
def create_trainer():
    data = validation.json_body()
    row = catalog.create_trainer(get_conn(), validation.text(data, "name"), validation.email(data))
    return jsonify(row), 201


@bp.get("/trainers")
def list_trainers():
    return jsonify(catalog.list_trainers(get_conn()))


@bp.get("/cohorts/<int:cohort_id>/trainers")
def list_cohort_trainers(cohort_id):
    conn = get_conn()
    services.require_cohort(conn, cohort_id)
    return jsonify(catalog.list_cohort_trainers(conn, cohort_id))


@bp.post("/cohorts/<int:cohort_id>/trainers")
def assign_trainer(cohort_id):
    conn, data = get_conn(), validation.json_body()
    services.require_cohort(conn, cohort_id, writable=True)
    trainer_id = validation.required_int(data, "trainer_id")
    services.require(catalog.get_trainer(conn, trainer_id), "Trainer", trainer_id)
    return jsonify(catalog.assign_trainer(conn, cohort_id, trainer_id)), 201


@bp.delete("/cohorts/<int:cohort_id>/trainers/<int:trainer_id>")
def unassign_trainer(cohort_id, trainer_id):
    conn = get_conn()
    services.require_cohort(conn, cohort_id, writable=True)
    services.require(catalog.unassign_trainer(conn, cohort_id, trainer_id), "Assignment of trainer", trainer_id)
    return "", 204


# ---- trainees and enrollments
@bp.post("/trainees")
def create_trainee():
    conn, data = get_conn(), validation.json_body()
    email = validation.email(data)
    existing = catalog.find_trainee_by_email(conn, email)
    if existing:
        raise ApiError(
            f"{existing['name']} already exists (trainee id {existing['id']}). "
            "Enroll that trainee in the cohort instead of creating them again.", 409, "duplicate_trainee")
    return jsonify(catalog.create_trainee(conn, validation.text(data, "name"), email)), 201


@bp.get("/trainees")
def search_trainees():
    """List or search trainees by name, across all cohorts, with paging."""
    conn = get_conn()
    page, per_page = validation.page_params()
    q = request.args.get("q", "").strip()
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    total = catalog.count_trainees(conn, pattern)
    items = catalog.search_trainees(conn, pattern, per_page, (page - 1) * per_page)
    return jsonify({"items": items, "page": page, "per_page": per_page, "total": total,
                    "pages": max(1, -(-total // per_page))})


@bp.post("/cohorts/<int:cohort_id>/enrollments")
def enroll_trainee(cohort_id):
    """Enroll an EXISTING trainee (by id) in this cohort."""
    conn, data = get_conn(), validation.json_body()
    services.require_cohort(conn, cohort_id, writable=True)
    trainee_id = validation.required_int(data, "trainee_id")
    services.require(catalog.get_trainee(conn, trainee_id), "Trainee", trainee_id)
    return jsonify(catalog.enroll(conn, cohort_id, trainee_id)), 201


@bp.delete("/cohorts/<int:cohort_id>/enrollments/<int:trainee_id>")
def unenroll_trainee(cohort_id, trainee_id):
    conn = get_conn()
    services.require_cohort(conn, cohort_id, writable=True)
    services.require(catalog.unenroll(conn, cohort_id, trainee_id), "Enrollment of trainee", trainee_id)
    return "", 204


@bp.get("/cohorts/<int:cohort_id>/trainees")
def list_cohort_trainees(cohort_id):
    conn = get_conn()
    services.require_cohort(conn, cohort_id)
    return jsonify(catalog.list_cohort_trainees(conn, cohort_id))


@bp.post("/cohorts/<int:cohort_id>/enrollments/import")
def import_enrollments(cohort_id):
    upload = request.files.get("file")
    if upload is None:
        raise ApiError("Upload a CSV file in the 'file' form field.", 400, "missing_file")
    return jsonify(services.import_trainees(get_conn(), cohort_id, upload))
