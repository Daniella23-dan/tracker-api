from flask import Blueprint, jsonify

from .. import services, validation
from ..db import get_conn
from ..repos import classes as class_repo

bp = Blueprint("classes", __name__)


@bp.post("/cohorts/<int:cohort_id>/classes")
def schedule_class(cohort_id):
    data = validation.json_body()
    row = services.schedule_class(
        get_conn(), cohort_id,
        validation.iso_date(data.get("class_date"), "class_date"),
        validation.text(data, "topic", required=False, default=None),
        validation.required_int(data, "trainer_id"),
    )
    return jsonify(row), 201


@bp.post("/cohorts/<int:cohort_id>/classes/recurring")
def schedule_recurring(cohort_id):
    return jsonify(services.schedule_recurring(get_conn(), cohort_id, validation.json_body())), 201


@bp.get("/cohorts/<int:cohort_id>/classes")
def list_classes(cohort_id):
    conn = get_conn()
    services.require_cohort(conn, cohort_id)
    return jsonify(class_repo.list_classes(conn, cohort_id))
