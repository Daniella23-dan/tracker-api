"""SQL for attendance records and their correction log."""


def roster(conn, class_id, cohort_id):
    """Every trainee enrolled in the class's cohort, with their current status (null = not marked)."""
    return conn.execute(
        """SELECT t.id AS trainee_id, t.name, a.status, a.recorded_by,
                  tr.name AS recorded_by_name, a.recorded_at, a.updated_at
           FROM enrollments e
           JOIN trainees t ON t.id = e.trainee_id
           LEFT JOIN attendance a ON a.class_id = %(class_id)s AND a.trainee_id = e.trainee_id
           LEFT JOIN trainers tr ON tr.id = a.recorded_by
           WHERE e.cohort_id = %(cohort_id)s
           ORDER BY lower(t.name), t.id""",
        {"class_id": class_id, "cohort_id": cohort_id},
    ).fetchall()


def enrolled_trainee_ids(conn, cohort_id):
    rows = conn.execute(
        "SELECT trainee_id FROM enrollments WHERE cohort_id = %s", (cohort_id,)
    ).fetchall()
    return {r["trainee_id"] for r in rows}


def trainee_names(conn, ids):
    rows = conn.execute(
        "SELECT id, name FROM trainees WHERE id = ANY(%s)", (list(ids),)
    ).fetchall()
    return {r["id"]: r["name"] for r in rows}


def upsert(conn, class_id, cohort_id, trainee_id, status, trainer_id):
    """Insert, or update the existing record for this trainee and class (never a duplicate).

    A re-submission with the same status changes nothing, so it does not touch
    updated_at or the recorder. Returns 'created', 'updated' or 'unchanged'.
    """
    row = conn.execute(
        """INSERT INTO attendance (class_id, trainee_id, cohort_id, status, recorded_by)
           VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT (class_id, trainee_id) DO UPDATE
               SET status = EXCLUDED.status, recorded_by = EXCLUDED.recorded_by
               WHERE attendance.status IS DISTINCT FROM EXCLUDED.status
           RETURNING (xmax = 0) AS inserted""",
        (class_id, trainee_id, cohort_id, status, trainer_id),
    ).fetchone()
    if row is None:
        return "unchanged"
    return "created" if row["inserted"] else "updated"


def get_record(conn, class_id, trainee_id):
    return conn.execute(
        """SELECT a.class_id, a.trainee_id, t.name AS trainee_name, a.status, a.recorded_by,
                  tr.name AS recorded_by_name, a.recorded_at, a.updated_at
           FROM attendance a
           JOIN trainees t ON t.id = a.trainee_id
           JOIN trainers tr ON tr.id = a.recorded_by
           WHERE a.class_id = %s AND a.trainee_id = %s""",
        (class_id, trainee_id),
    ).fetchone()


def change_history(conn, class_id, trainee_id):
    return conn.execute(
        """SELECT h.id, h.old_status, h.new_status,
                  h.old_recorded_by, o.name AS old_recorded_by_name,
                  h.changed_by, c.name AS changed_by_name, h.changed_at
           FROM attendance_history h
           JOIN trainers o ON o.id = h.old_recorded_by
           JOIN trainers c ON c.id = h.changed_by
           WHERE h.class_id = %s AND h.trainee_id = %s
           ORDER BY h.changed_at, h.id""",
        (class_id, trainee_id),
    ).fetchall()
