"""SQL for programs, cohorts, trainers, trainees, assignments and enrollments."""


# ---------------------------------------------------------------- programs
def create_program(conn, name, description):
    return conn.execute(
        "INSERT INTO programs (name, description) VALUES (%s, %s) RETURNING *",
        (name, description),
    ).fetchone()


def list_programs(conn):
    return conn.execute(
        """SELECT p.*, count(c.id) AS cohort_count
           FROM programs p LEFT JOIN cohorts c ON c.program_id = p.id
           GROUP BY p.id ORDER BY lower(p.name)"""
    ).fetchall()


def get_program(conn, program_id):
    return conn.execute("SELECT * FROM programs WHERE id = %s", (program_id,)).fetchone()


# ---------------------------------------------------------------- cohorts
def create_cohort(conn, program_id, name, start_date, end_date):
    return conn.execute(
        """INSERT INTO cohorts (program_id, name, start_date, end_date)
           VALUES (%s, %s, %s, %s) RETURNING *""",
        (program_id, name, start_date, end_date),
    ).fetchone()


def list_cohorts(conn, program_id, include_archived):
    return conn.execute(
        """SELECT * FROM cohorts
           WHERE program_id = %(program_id)s AND (%(include_archived)s OR NOT archived)
           ORDER BY start_date, id""",
        {"program_id": program_id, "include_archived": include_archived},
    ).fetchall()


def get_cohort(conn, cohort_id):
    return conn.execute(
        """SELECT c.*, p.name AS program_name,
                  (SELECT count(*) FROM enrollments e WHERE e.cohort_id = c.id) AS trainee_count,
                  (SELECT count(*) FROM classes cl WHERE cl.cohort_id = c.id) AS class_count
           FROM cohorts c JOIN programs p ON p.id = c.program_id
           WHERE c.id = %s""",
        (cohort_id,),
    ).fetchone()


def update_cohort(conn, cohort_id, name, start_date, end_date):
    return conn.execute(
        """UPDATE cohorts SET name = %s, start_date = %s, end_date = %s
           WHERE id = %s RETURNING *""",
        (name, start_date, end_date, cohort_id),
    ).fetchone()


def set_archived(conn, cohort_id, archived):
    return conn.execute(
        "UPDATE cohorts SET archived = %s WHERE id = %s RETURNING *", (archived, cohort_id)
    ).fetchone()


# ---------------------------------------------------------------- trainers
def create_trainer(conn, name, email):
    return conn.execute(
        "INSERT INTO trainers (name, email) VALUES (%s, %s) RETURNING *", (name, email)
    ).fetchone()


def list_trainers(conn):
    return conn.execute("SELECT * FROM trainers ORDER BY lower(name), id").fetchall()


def get_trainer(conn, trainer_id):
    return conn.execute("SELECT * FROM trainers WHERE id = %s", (trainer_id,)).fetchone()


def assign_trainer(conn, cohort_id, trainer_id):
    return conn.execute(
        "INSERT INTO cohort_trainers (cohort_id, trainer_id) VALUES (%s, %s) RETURNING *",
        (cohort_id, trainer_id),
    ).fetchone()


def unassign_trainer(conn, cohort_id, trainer_id):
    return conn.execute(
        "DELETE FROM cohort_trainers WHERE cohort_id = %s AND trainer_id = %s RETURNING trainer_id",
        (cohort_id, trainer_id),
    ).fetchone()


def list_cohort_trainers(conn, cohort_id):
    return conn.execute(
        """SELECT t.id, t.name, t.email FROM cohort_trainers ct
           JOIN trainers t ON t.id = ct.trainer_id
           WHERE ct.cohort_id = %s ORDER BY lower(t.name)""",
        (cohort_id,),
    ).fetchall()


def is_assigned(conn, cohort_id, trainer_id):
    return conn.execute(
        "SELECT 1 FROM cohort_trainers WHERE cohort_id = %s AND trainer_id = %s",
        (cohort_id, trainer_id),
    ).fetchone() is not None


# ---------------------------------------------------------------- trainees
def create_trainee(conn, name, email):
    return conn.execute(
        "INSERT INTO trainees (name, email) VALUES (%s, %s) RETURNING *", (name, email)
    ).fetchone()


def get_trainee(conn, trainee_id):
    return conn.execute("SELECT * FROM trainees WHERE id = %s", (trainee_id,)).fetchone()


def find_trainee_by_email(conn, email):
    return conn.execute(
        "SELECT * FROM trainees WHERE lower(email) = lower(%s)", (email,)
    ).fetchone()


def count_trainees(conn, pattern):
    return conn.execute(
        "SELECT count(*) AS n FROM trainees WHERE name ILIKE %s", (pattern,)
    ).fetchone()["n"]


def search_trainees(conn, pattern, limit, offset):
    """Trainees matching the name pattern, each with every cohort they belong to."""
    return conn.execute(
        """SELECT t.id, t.name, t.email,
                  COALESCE(
                    json_agg(json_build_object('cohort_id', c.id, 'cohort_name', c.name,
                                               'program', p.name, 'archived', c.archived)
                             ORDER BY c.start_date) FILTER (WHERE c.id IS NOT NULL),
                    '[]'::json) AS cohorts
           FROM trainees t
           LEFT JOIN enrollments e ON e.trainee_id = t.id
           LEFT JOIN cohorts c ON c.id = e.cohort_id
           LEFT JOIN programs p ON p.id = c.program_id
           WHERE t.name ILIKE %(pattern)s
           GROUP BY t.id
           ORDER BY lower(t.name), t.id
           LIMIT %(limit)s OFFSET %(offset)s""",
        {"pattern": pattern, "limit": limit, "offset": offset},
    ).fetchall()


# ---------------------------------------------------------------- enrollments
def enroll(conn, cohort_id, trainee_id):
    return conn.execute(
        "INSERT INTO enrollments (cohort_id, trainee_id) VALUES (%s, %s) RETURNING *",
        (cohort_id, trainee_id),
    ).fetchone()


def unenroll(conn, cohort_id, trainee_id):
    return conn.execute(
        "DELETE FROM enrollments WHERE cohort_id = %s AND trainee_id = %s RETURNING trainee_id",
        (cohort_id, trainee_id),
    ).fetchone()


def list_cohort_trainees(conn, cohort_id):
    return conn.execute(
        """SELECT t.id, t.name, t.email, e.enrolled_at FROM enrollments e
           JOIN trainees t ON t.id = e.trainee_id
           WHERE e.cohort_id = %s ORDER BY lower(t.name), t.id""",
        (cohort_id,),
    ).fetchall()


def is_enrolled(conn, cohort_id, trainee_id):
    return conn.execute(
        "SELECT 1 FROM enrollments WHERE cohort_id = %s AND trainee_id = %s",
        (cohort_id, trainee_id),
    ).fetchone() is not None
