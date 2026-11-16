"""Read-only reporting queries.

Attendance rate = (Present + Late) / (Present + Late + Absent), as a percentage.
Excused records are left out of the rate; classes with no record are shown as 'unmarked'.
"""

COHORT_REPORT_SQL = """
WITH held AS (
    SELECT count(*) AS n FROM classes
    WHERE cohort_id = %(cohort_id)s AND class_date <= current_date
), counts AS (
    SELECT e.trainee_id,
           count(*) FILTER (WHERE a.status = 'Present') AS present,
           count(*) FILTER (WHERE a.status = 'Absent')  AS absent,
           count(*) FILTER (WHERE a.status = 'Late')    AS late,
           count(*) FILTER (WHERE a.status = 'Excused') AS excused
    FROM enrollments e
    LEFT JOIN attendance a ON a.cohort_id = e.cohort_id AND a.trainee_id = e.trainee_id
    WHERE e.cohort_id = %(cohort_id)s
    GROUP BY e.trainee_id
)
SELECT t.id AS trainee_id, t.name, t.email,
       c.present, c.absent, c.late, c.excused,
       held.n - (c.present + c.absent + c.late + c.excused) AS unmarked,
       CASE WHEN c.present + c.late + c.absent = 0 THEN NULL
            ELSE round(100.0 * (c.present + c.late) / (c.present + c.late + c.absent), 1)
       END AS attendance_rate,
       -- integer arithmetic so 74.96 is never rounded up past the threshold
       (c.present + c.late + c.absent > 0
        AND (c.present + c.late) * 100 < %(threshold)s * (c.present + c.late + c.absent)) AS flagged
FROM counts c
JOIN trainees t ON t.id = c.trainee_id
CROSS JOIN held
ORDER BY lower(t.name), t.id
"""


def cohort_report(conn, cohort_id, threshold):
    return conn.execute(COHORT_REPORT_SQL, {"cohort_id": cohort_id, "threshold": threshold}).fetchall()


def trainee_history(conn, cohort_id, trainee_id):
    """One row per class already held in this cohort; status is null if never marked."""
    return conn.execute(
        """SELECT cl.id AS class_id, cl.class_date, cl.topic, a.status,
                  a.recorded_by, tr.name AS recorded_by_name, a.recorded_at, a.updated_at
           FROM classes cl
           LEFT JOIN attendance a ON a.class_id = cl.id AND a.trainee_id = %(trainee_id)s
           LEFT JOIN trainers tr ON tr.id = a.recorded_by
           WHERE cl.cohort_id = %(cohort_id)s AND cl.class_date <= current_date
           ORDER BY cl.class_date, cl.id""",
        {"cohort_id": cohort_id, "trainee_id": trainee_id},
    ).fetchall()


def class_status_counts(conn, class_id):
    rows = conn.execute(
        """SELECT s.status::text AS status, count(a.trainee_id) AS n
           FROM unnest(enum_range(NULL::attendance_status)) AS s(status)
           LEFT JOIN attendance a ON a.status = s.status AND a.class_id = %s
           GROUP BY s.status""",
        (class_id,),
    ).fetchall()
    return {r["status"]: r["n"] for r in rows}


def class_unmarked(conn, class_id, cohort_id):
    return conn.execute(
        """SELECT t.id AS trainee_id, t.name
           FROM enrollments e JOIN trainees t ON t.id = e.trainee_id
           WHERE e.cohort_id = %(cohort_id)s
             AND NOT EXISTS (SELECT 1 FROM attendance a
                             WHERE a.class_id = %(class_id)s AND a.trainee_id = e.trainee_id)
           ORDER BY lower(t.name), t.id""",
        {"class_id": class_id, "cohort_id": cohort_id},
    ).fetchall()
