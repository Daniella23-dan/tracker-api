-- iSpark Classroom attendance tracker: schema.
-- Run on an empty database:  psql "$DATABASE_URL" -f db/schema.sql
-- Business rules are enforced here so they hold even if someone bypasses the API.

BEGIN;

CREATE TYPE attendance_status AS ENUM ('Present', 'Absent', 'Late', 'Excused');

CREATE TABLE programs (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        TEXT NOT NULL CONSTRAINT ck_programs_name CHECK (btrim(name) <> ''),
    description TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX uq_programs_name ON programs (lower(name));

CREATE TABLE cohorts (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    program_id BIGINT NOT NULL REFERENCES programs (id) ON DELETE RESTRICT,
    name       TEXT   NOT NULL CONSTRAINT ck_cohorts_name CHECK (btrim(name) <> ''),
    start_date DATE   NOT NULL,
    end_date   DATE   NOT NULL,
    archived   BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT ck_cohort_dates CHECK (end_date > start_date),
    CONSTRAINT uq_cohorts_program_name UNIQUE (program_id, name)
);

CREATE TABLE trainers (
    id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name  TEXT NOT NULL CONSTRAINT ck_trainers_name CHECK (btrim(name) <> ''),
    email TEXT NOT NULL CONSTRAINT ck_trainers_email CHECK (email LIKE '%_@_%')
);
CREATE UNIQUE INDEX uq_trainers_email ON trainers (lower(email));

CREATE TABLE trainees (
    id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name  TEXT NOT NULL CONSTRAINT ck_trainees_name CHECK (btrim(name) <> ''),
    email TEXT NOT NULL CONSTRAINT ck_trainees_email CHECK (email LIKE '%_@_%')
);
CREATE UNIQUE INDEX uq_trainees_email ON trainees (lower(email));
CREATE INDEX ix_trainees_name ON trainees (lower(name));

-- Trainer <-> cohort assignment (many-to-many).
CREATE TABLE cohort_trainers (
    cohort_id  BIGINT NOT NULL REFERENCES cohorts (id)  ON DELETE RESTRICT,
    trainer_id BIGINT NOT NULL REFERENCES trainers (id) ON DELETE RESTRICT,
    PRIMARY KEY (cohort_id, trainer_id)
);

-- Trainee <-> cohort membership (many-to-many).
CREATE TABLE enrollments (
    cohort_id  BIGINT NOT NULL REFERENCES cohorts (id)  ON DELETE RESTRICT,
    trainee_id BIGINT NOT NULL REFERENCES trainees (id) ON DELETE RESTRICT,
    enrolled_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (cohort_id, trainee_id)
);

-- One scheduled meeting of a cohort. The composite FK means the leading trainer
-- must be assigned to THIS cohort.
CREATE TABLE classes (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cohort_id  BIGINT NOT NULL REFERENCES cohorts (id) ON DELETE RESTRICT,
    class_date DATE   NOT NULL,
    topic      TEXT,
    trainer_id BIGINT NOT NULL,
    CONSTRAINT uq_classes_id_cohort UNIQUE (id, cohort_id),
    CONSTRAINT uq_classes_cohort_date UNIQUE (cohort_id, class_date),
    CONSTRAINT fk_classes_trainer FOREIGN KEY (cohort_id, trainer_id)
        REFERENCES cohort_trainers (cohort_id, trainer_id) ON DELETE RESTRICT
);

-- One row per trainee per class. cohort_id is stored redundantly on purpose:
-- three composite FKs use it to guarantee class, enrollment and recorder all
-- belong to the same cohort (cohort isolation).
CREATE TABLE attendance (
    class_id    BIGINT NOT NULL,
    trainee_id  BIGINT NOT NULL,
    cohort_id   BIGINT NOT NULL,
    status      attendance_status NOT NULL,
    recorded_by BIGINT NOT NULL,                 -- trainer who made the latest write
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),  -- first recorded
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),  -- last changed
    PRIMARY KEY (class_id, trainee_id),          -- one record per trainee per class
    CONSTRAINT fk_attendance_class FOREIGN KEY (class_id, cohort_id)
        REFERENCES classes (id, cohort_id) ON DELETE RESTRICT,
    CONSTRAINT fk_attendance_enrollment FOREIGN KEY (cohort_id, trainee_id)
        REFERENCES enrollments (cohort_id, trainee_id) ON DELETE RESTRICT,
    CONSTRAINT fk_attendance_recorder FOREIGN KEY (cohort_id, recorded_by)
        REFERENCES cohort_trainers (cohort_id, trainer_id) ON DELETE RESTRICT
);
CREATE INDEX ix_attendance_cohort_trainee ON attendance (cohort_id, trainee_id);

-- Append-only log of corrections (stretch goal).
CREATE TABLE attendance_history (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    class_id        BIGINT NOT NULL,
    trainee_id      BIGINT NOT NULL,
    old_status      attendance_status NOT NULL,
    new_status      attendance_status NOT NULL,
    old_recorded_by BIGINT NOT NULL REFERENCES trainers (id) ON DELETE RESTRICT,
    changed_by      BIGINT NOT NULL REFERENCES trainers (id) ON DELETE RESTRICT,
    changed_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (class_id, trainee_id) REFERENCES attendance (class_id, trainee_id) ON DELETE RESTRICT
);
CREATE INDEX ix_attendance_history_record ON attendance_history (class_id, trainee_id, changed_at);

-- ---------------------------------------------------------------- triggers

-- Rule: archived cohorts are read-only.
CREATE FUNCTION trg_block_archived() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE cid BIGINT; is_archived BOOLEAN;
BEGIN
    IF TG_OP = 'DELETE' THEN cid := OLD.cohort_id; ELSE cid := NEW.cohort_id; END IF;
    SELECT archived INTO is_archived FROM cohorts WHERE id = cid;
    IF is_archived THEN
        RAISE EXCEPTION 'This cohort is archived and read-only. Unarchive it before making changes.';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER block_archived BEFORE INSERT OR UPDATE OR DELETE ON classes
    FOR EACH ROW EXECUTE FUNCTION trg_block_archived();
CREATE TRIGGER block_archived BEFORE INSERT OR UPDATE OR DELETE ON enrollments
    FOR EACH ROW EXECUTE FUNCTION trg_block_archived();
CREATE TRIGGER block_archived BEFORE INSERT OR UPDATE OR DELETE ON cohort_trainers
    FOR EACH ROW EXECUTE FUNCTION trg_block_archived();
CREATE TRIGGER block_archived BEFORE INSERT OR UPDATE OR DELETE ON attendance
    FOR EACH ROW EXECUTE FUNCTION trg_block_archived();

-- Rule: a class must fall within its cohort's dates.
CREATE FUNCTION trg_class_within_cohort() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE s DATE; e DATE;
BEGIN
    SELECT start_date, end_date INTO s, e FROM cohorts WHERE id = NEW.cohort_id;
    IF NEW.class_date < s OR NEW.class_date > e THEN
        RAISE EXCEPTION 'Class date % is outside the cohort dates (% to %).', NEW.class_date, s, e;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER class_within_cohort BEFORE INSERT OR UPDATE OF class_date, cohort_id ON classes
    FOR EACH ROW EXECUTE FUNCTION trg_class_within_cohort();

-- Rule: editing cohort dates must not strand existing classes outside the range.
CREATE FUNCTION trg_cohort_covers_classes() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM classes
               WHERE cohort_id = NEW.id
                 AND (class_date < NEW.start_date OR class_date > NEW.end_date)) THEN
        RAISE EXCEPTION 'Cannot change cohort dates: existing classes would fall outside the new range.';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER cohort_covers_classes BEFORE UPDATE OF start_date, end_date ON cohorts
    FOR EACH ROW EXECUTE FUNCTION trg_cohort_covers_classes();

-- Rule: attendance cannot be recorded for a class in the future.
CREATE FUNCTION trg_attendance_not_future() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d DATE;
BEGIN
    SELECT class_date INTO d FROM classes WHERE id = NEW.class_id;
    IF d > current_date THEN
        RAISE EXCEPTION 'Cannot record attendance for a class in the future (class date is %).', d;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER attendance_not_future BEFORE INSERT OR UPDATE ON attendance
    FOR EACH ROW EXECUTE FUNCTION trg_attendance_not_future();

-- Rule: who and when. Keep identity columns fixed, stamp updated_at, log corrections.
CREATE FUNCTION trg_attendance_before_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.class_id <> OLD.class_id OR NEW.trainee_id <> OLD.trainee_id OR NEW.cohort_id <> OLD.cohort_id THEN
        RAISE EXCEPTION 'An attendance record cannot be moved to another class or trainee.';
    END IF;
    NEW.recorded_at := OLD.recorded_at;
    NEW.updated_at := now();
    RETURN NEW;
END $$;
CREATE TRIGGER attendance_before_update BEFORE UPDATE ON attendance
    FOR EACH ROW EXECUTE FUNCTION trg_attendance_before_update();

CREATE FUNCTION trg_attendance_log() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO attendance_history (class_id, trainee_id, old_status, new_status, old_recorded_by, changed_by)
        VALUES (NEW.class_id, NEW.trainee_id, OLD.status, NEW.status, OLD.recorded_by, NEW.recorded_by);
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER attendance_log AFTER UPDATE ON attendance
    FOR EACH ROW EXECUTE FUNCTION trg_attendance_log();

-- Rule: history is protected. Attendance rows are never deleted; the log is append-only.
CREATE FUNCTION trg_forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Attendance history is protected: % on % is not allowed.', TG_OP, TG_TABLE_NAME;
END $$;
CREATE TRIGGER no_delete BEFORE DELETE OR TRUNCATE ON attendance
    FOR EACH STATEMENT EXECUTE FUNCTION trg_forbid_change();
CREATE TRIGGER no_change BEFORE UPDATE OR DELETE OR TRUNCATE ON attendance_history
    FOR EACH STATEMENT EXECUTE FUNCTION trg_forbid_change();

COMMIT;
