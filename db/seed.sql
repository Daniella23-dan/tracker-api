-- Sample data. Run AFTER schema.sql:  psql "$DATABASE_URL" -f db/seed.sql
-- Contents: 2 programs, 3 cohorts, 3 trainers, 15 trainees (Paul Mbeki is in two cohorts),
-- 5 classes per cohort (one future class in Backend C3), attendance for every past class.
-- Class dates are fixed in 2026, so attendance stays valid ("not in the future") from then on.

BEGIN;

INSERT INTO programs (name, description) VALUES
    ('Backend Engineering',  'Python, SQL and API design for server-side developers.'),
    ('Frontend Engineering', 'HTML, CSS, JavaScript and modern UI development.');

INSERT INTO cohorts (program_id, name, start_date, end_date) VALUES
    (1, 'Cohort 2', '2026-06-01', '2026-09-30'),   -- id 1 (finished run, not archived)
    (1, 'Cohort 3', '2026-09-14', '2027-01-29'),   -- id 2
    (2, 'Cohort 1', '2026-09-21', '2027-02-26');   -- id 3

INSERT INTO trainers (name, email) VALUES
    ('Jane Nkemelu',  'jane@ispark.example'),      -- id 1: teaches Backend C3 and Frontend C1
    ('Marcus Tabi',   'marcus@ispark.example'),    -- id 2
    ('Amina Fofana',  'amina@ispark.example');     -- id 3

INSERT INTO cohort_trainers (cohort_id, trainer_id) VALUES
    (1, 2), (1, 3),
    (2, 1), (2, 2),
    (3, 1), (3, 3);

INSERT INTO trainees (name, email) VALUES
    ('Aisha Bello',      'aisha.bello@example.com'),     -- 1
    ('Brian Ekane',      'brian.ekane@example.com'),     -- 2
    ('Chloe Mvondo',     'chloe.mvondo@example.com'),    -- 3
    ('Daniel Fon',       'daniel.fon@example.com'),      -- 4
    ('Esther Ngu',       'esther.ngu@example.com'),      -- 5
    ('Felix Atanga',     'felix.atanga@example.com'),    -- 6
    ('Grace Tchoua',     'grace.tchoua@example.com'),    -- 7
    ('Hassan Njoya',     'hassan.njoya@example.com'),    -- 8
    ('Irene Kamga',      'irene.kamga@example.com'),     -- 9
    ('Joel Manga',       'joel.manga@example.com'),      -- 10
    ('Paul Mbeki',       'paul.mbeki@example.com'),      -- 11: enrolled in two cohorts
    ('Linda Ayuk',       'linda.ayuk@example.com'),      -- 12
    ('Moses Tamo',       'moses.tamo@example.com'),      -- 13
    ('Nadia Essomba',    'nadia.essomba@example.com'),   -- 14
    ('Oscar Fomba',      'oscar.fomba@example.com');     -- 15

INSERT INTO enrollments (cohort_id, trainee_id)
SELECT 1, g FROM generate_series(1, 5) g
UNION ALL SELECT 2, g FROM generate_series(6, 11) g      -- Backend C3 includes Paul (11)
UNION ALL SELECT 3, g FROM generate_series(11, 15) g;    -- Frontend C1 includes Paul (11)

INSERT INTO classes (cohort_id, class_date, topic, trainer_id) VALUES
    (1, '2026-06-01', 'Python refresher',        2),
    (1, '2026-06-03', 'HTTP and REST basics',    3),
    (1, '2026-06-08', 'Intro to SQL',            2),
    (1, '2026-06-10', 'Joins and indexes',       3),
    (1, '2026-06-15', 'Flask routing',           2),
    (2, '2026-09-14', 'Intro to SQL',            1),
    (2, '2026-09-16', 'Schema design',           2),
    (2, '2026-09-21', 'Constraints and keys',    1),
    (2, '2026-09-23', 'Transactions',            2),
    (2, '2026-12-01', 'Query performance',       1),  -- future class: no attendance yet
    (3, '2026-09-21', 'HTML fundamentals',       3),
    (3, '2026-09-23', 'CSS layout',              1),
    (3, '2026-09-28', 'JavaScript basics',       3),
    (3, '2026-09-30', 'DOM and events',          1),
    (3, '2026-10-05', 'Fetching data',           3);

-- Deterministic attendance mix for every class that has already happened.
-- Trainees 4, 9 and 13 attend poorly so the report has trainees flagged below 75%.
INSERT INTO attendance (class_id, trainee_id, cohort_id, status, recorded_by)
SELECT c.id, e.trainee_id, c.cohort_id,
       (CASE
            WHEN e.trainee_id IN (4, 9, 13) AND (e.trainee_id * 7 + c.id * 5) % 10 < 5 THEN 'Absent'
            WHEN (e.trainee_id * 7 + c.id * 5) % 10 = 0 THEN 'Absent'
            WHEN (e.trainee_id * 7 + c.id * 5) % 10 = 1 THEN 'Late'
            WHEN (e.trainee_id * 7 + c.id * 5) % 10 = 2 THEN 'Excused'
            ELSE 'Present'
        END)::attendance_status,
       c.trainer_id
FROM classes c
JOIN enrollments e ON e.cohort_id = c.cohort_id
WHERE c.class_date <= current_date;

-- One correction so the change history has an entry: Jane fixes a Backend C3 record.
UPDATE attendance
SET status = 'Excused', recorded_by = 1
WHERE class_id = 6 AND trainee_id = 7 AND status <> 'Excused';

COMMIT;
