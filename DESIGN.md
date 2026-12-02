# DESIGN.md

## 1. Terms and how they relate
* **Program** – a track (name, description), no dates. **Cohort** – one run of a program (name, start, end); belongs to exactly one program.
* **Trainer** – staff member; **cohort_trainers** is a many-to-many link (a trainer can teach many cohorts, a cohort has many trainers).
* **Trainee** – one row per person system-wide (identified by email). **Enrollment** – many-to-many link trainee ↔ cohort, so the same person can be in several cohorts.
* **Class** – one meeting of one cohort on one date, led by one of *that cohort's* trainers. **Attendance record** – one status per (class, trainee), plus recorder and timestamps.

```mermaid
erDiagram
    programs ||--o{ cohorts : has
    cohorts ||--o{ cohort_trainers : "taught by"
    trainers ||--o{ cohort_trainers : teaches
    cohorts ||--o{ enrollments : enrolls
    trainees ||--o{ enrollments : "joins"
    cohorts ||--o{ classes : schedules
    cohort_trainers ||--o{ classes : "leads (cohort_id, trainer_id)"
    classes ||--o{ attendance : "(class_id, cohort_id)"
    enrollments ||--o{ attendance : "(cohort_id, trainee_id)"
    cohort_trainers ||--o{ attendance : "recorded_by (cohort_id, trainer_id)"
    attendance ||--o{ attendance_history : "logs corrections"
```

## 2. Where each rule is enforced, and why
Principle: **the database is the last line of defence** (so direct SQL or another client cannot break a rule); the Python layer pre-checks only to give friendly messages ("Paul is not enrolled in this cohort").

| Rule | Enforced by |
|---|---|
| Cohort isolation | `attendance` stores `cohort_id` and has composite FKs to `classes(id, cohort_id)`, `enrollments(cohort_id, trainee_id)`, `cohort_trainers(cohort_id, trainer_id)`; every query filters by cohort. |
| Only enrolled trainees | composite FK `fk_attendance_enrollment` (DB) + named error in the service. |
| Only assigned trainers | composite FKs `fk_classes_trainer` (leader) and `fk_attendance_recorder` (recorder) (DB) + service message. |
| One record per trainee per class | PK `(class_id, trainee_id)`; writes use `INSERT … ON CONFLICT DO UPDATE`. |
| Fixed statuses | Postgres `ENUM attendance_status`; API validates first. |
| Dates make sense | `CHECK (end_date > start_date)`; triggers: class within cohort dates, cohort date edits cannot strand classes, attendance not for future classes. Triggers (not CHECK) because they must read another table. |
| Separate histories | attendance keyed by class + trainee; each class belongs to one cohort; reports group by cohort. |
| History protected | every FK is `ON DELETE RESTRICT`; trigger forbids `DELETE`/`TRUNCATE` on `attendance` and any change to `attendance_history`. |
| Who and when | `recorded_by` (latest writer), `recorded_at` (first), `updated_at` (trigger-stamped); `attendance_history` logs old/new status and who changed it. |
| Archived = read-only | `block_archived` trigger on classes, enrollments, cohort_trainers, attendance. |

### Validation: Python and the database
* **Python** (`app/validation.py`) checks input first and returns a clear 422 that names the field: required text (trimmed, max 200 characters), email shape (`something@domain.tld`, no spaces), whole numbers, dates as `YYYY-MM-DD`, and exactly one of the four statuses. It only trims spaces; it changes nothing else.
* **Email normalization:** emails are stored as typed. Case-insensitive uniqueness is enforced **in the database** by unique indexes on `lower(email)`, so `Mary@x.com` and `mary@x.com` are the same person. A CHECK also rejects values without `@`.
* **Why both:** Python gives friendly messages and stops bad input early; the database stays the final guard if the API is bypassed.

## 3. Assumptions
1. Trainees and trainers are identified by **unique email** (case-insensitive); names are not unique. This is how "the same person" is recognised when enrolling in a second cohort.
2. **One class per cohort per date** (unique constraint). Two sessions in a day would need a start time.
3. Attendance rate = (Present + Late) / (Present + Late + Absent); Excused excluded; unmarked classes excluded from the rate but reported (see README). No record for a past class ≠ Absent.
4. "Future" is judged by the database's `current_date` (server time zone). Classes may be *scheduled* in the future; only *attendance* is blocked.
5. `recorded_by` is the trainer who made the most recent write; earlier recorders are kept in `attendance_history.old_recorded_by`. Re-submitting an identical status changes nothing (no new timestamp, no log row).
6. The acting trainer is supplied in the request body (`trainer_id`), as there is no login.
7. A trainer cannot be unassigned, and a trainee cannot be unenrolled, once classes/attendance depend on them (blocked, not cascaded).
8. Bulk attendance is all-or-nothing: one invalid row rejects the whole submission with a list of problems. CSV import is the opposite (per-row), as the brief asks for failed rows to be reported.
9. Archiving is reversible (`/unarchive`). JSON API only (no Jinja UI).

## 4. With more time
Authentication and per-trainer permissions; class start/end times and multiple sessions per day; per-cohort configurable thresholds and rate policy; a migration tool (Alembic-style versioned SQL) instead of one schema file; a Jinja/mobile front end; per-trainee enrollment dates so late joiners are not counted against earlier classes; CI running the test suite against a Postgres service container.
