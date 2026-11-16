from flask import Blueprint, jsonify

from .. import services, validation
from ..db import get_conn
from ..repos import attendance as att_repo
from ..repos import classes as class_repo

bp = Blueprint("attendance", __name__)


@bp.get("/classes/<int:class_id>/roster")
def roster(class_id):
    """The trainees to mark for this class, with any status already recorded."""
    conn = get_conn()
    cls = services.require(class_repo.get_class(conn, class_id), "Class", class_id)
    return jsonify({"class": cls, "roster": att_repo.roster(conn, class_id, cls["cohort_id"])})


@bp.put("/classes/<int:class_id>/attendance")
def take_attendance(class_id):
    """Record (or re-submit) attendance for many trainees in one request."""
    conn, data = get_conn(), validation.json_body()
    trainer_id = validation.required_int(data, "trainer_id")
    outcome = services.take_attendance(conn, class_id, trainer_id, data.get("records"))
    cls = class_repo.get_class(conn, class_id)
    return jsonify({"result": outcome, "roster": att_repo.roster(conn, class_id, cls["cohort_id"])})


@bp.patch("/classes/<int:class_id>/attendance/<int:trainee_id>")
def correct_attendance(class_id, trainee_id):
    """Change one trainee's status after it was first recorded."""
    conn, data = get_conn(), validation.json_body()
    outcome, record = services.correct_attendance(
        conn, class_id, trainee_id,
        validation.required_int(data, "trainer_id"),
        validation.status(data.get("status")),
    )
    return jsonify({"result": outcome, "record": record})


@bp.get("/classes/<int:class_id>/attendance/<int:trainee_id>/history")
def change_history(class_id, trainee_id):
    conn = get_conn()
    services.require(class_repo.get_class(conn, class_id), "Class", class_id)
    record = services.require(att_repo.get_record(conn, class_id, trainee_id), "Attendance record", trainee_id)
    return jsonify({"record": record, "changes": att_repo.change_history(conn, class_id, trainee_id)})
