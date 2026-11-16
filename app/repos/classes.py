"""SQL for classes (scheduled meetings of a cohort)."""


def create_class(conn, cohort_id, class_date, topic, trainer_id):
    return conn.execute(
        """INSERT INTO classes (cohort_id, class_date, topic, trainer_id)
           VALUES (%s, %s, %s, %s) RETURNING *""",
        (cohort_id, class_date, topic, trainer_id),
    ).fetchone()


def create_missing_classes(conn, cohort_id, dates, topic, trainer_id):
    """Insert one class per date, skipping dates the cohort already has. Returns created dates."""
    created = []
    for d in dates:
        row = conn.execute(
            """INSERT INTO classes (cohort_id, class_date, topic, trainer_id)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (cohort_id, class_date) DO NOTHING
               RETURNING class_date""",
            (cohort_id, d, topic, trainer_id),
        ).fetchone()
        if row:
            created.append(row["class_date"])
    return created


def list_classes(conn, cohort_id):
    return conn.execute(
        """SELECT cl.id, cl.class_date, cl.topic, cl.trainer_id, t.name AS trainer_name,
                  (SELECT count(*) FROM attendance a WHERE a.class_id = cl.id) AS marked,
                  (SELECT count(*) FROM enrollments e WHERE e.cohort_id = cl.cohort_id) AS enrolled
           FROM classes cl JOIN trainers t ON t.id = cl.trainer_id
           WHERE cl.cohort_id = %s
           ORDER BY cl.class_date, cl.id""",
        (cohort_id,),
    ).fetchall()


def get_class(conn, class_id):
    return conn.execute(
        """SELECT cl.*, co.name AS cohort_name, co.archived, co.start_date, co.end_date,
                  cl.class_date > current_date AS is_future
           FROM classes cl JOIN cohorts co ON co.id = cl.cohort_id
           WHERE cl.id = %s""",
        (class_id,),
    ).fetchone()
