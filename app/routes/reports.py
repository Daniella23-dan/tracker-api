import csv
import io

from flask import Blueprint, Response, current_app, jsonify

from .. import services
from ..db import get_conn
from ..errors import ApiError
from ..repos import catalog, classes as class_repo, reports

bp = Blueprint("reports", __name__)

REPORT_COLUMNS = ["trainee_id", "name", "email", "present", "late", "excused", "absent",
                  "unmarked", "attendance_rate", "flagged"]


@bp.get("/cohorts/<int:cohort_id>/report")
def cohort_report(cohort_id):
    conn = get_conn()
    cohort = services.require_cohort(conn, cohort_id)
    threshold = current_app.config["ATTENDANCE_THRESHOLD"]
    rows = reports.cohort_report(conn, cohort_id, threshold)
    return jsonify({
        "cohort": {k: cohort[k] for k in ("id", "name", "program_name", "start_date", "end_date")},
        "threshold_percent": threshold,
        "flagged_count": sum(1 for r in rows if r["flagged"]),
        "trainees": rows,
    })


def _safe_cell(value):
    """Stop spreadsheet formula injection: a name like '=cmd()' is exported as plain text."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


@bp.get("/cohorts/<int:cohort_id>/report.csv")
def cohort_report_csv(cohort_id):
    conn = get_conn()
    cohort = services.require_cohort(conn, cohort_id)
    rows = reports.cohort_report(conn, cohort_id, current_app.config["ATTENDANCE_THRESHOLD"])
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(REPORT_COLUMNS)
    for r in rows:
        writer.writerow([_safe_cell(r[c]) for c in REPORT_COLUMNS])
    filename = f"cohort-{cohort['id']}-report.csv"
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@bp.get("/cohorts/<int:cohort_id>/trainees/<int:trainee_id>/history")
def trainee_history(cohort_id, trainee_id):
    conn = get_conn()
    cohort = services.require_cohort(conn, cohort_id)
    trainee = services.require(catalog.get_trainee(conn, trainee_id), "Trainee", trainee_id)
    if not catalog.is_enrolled(conn, cohort_id, trainee_id):
        raise ApiError(f"{trainee['name']} is not enrolled in this cohort ({cohort['name']}).", 404, "not_enrolled")
    return jsonify({"trainee": trainee, "cohort": {"id": cohort["id"], "name": cohort["name"]},
                    "classes": reports.trainee_history(conn, cohort_id, trainee_id)})


@bp.get("/classes/<int:class_id>/summary")
def class_summary(class_id):
    conn = get_conn()
    cls = services.require(class_repo.get_class(conn, class_id), "Class", class_id)
    counts = reports.class_status_counts(conn, class_id)
    unmarked = reports.class_unmarked(conn, class_id, cls["cohort_id"])
    return jsonify({
        "class": {k: cls[k] for k in ("id", "cohort_id", "cohort_name", "class_date", "topic", "is_future")},
        "counts": counts,
        "marked": sum(counts.values()),
        "unmarked_count": len(unmarked),
        "unmarked": unmarked,
    })
