# iSpark Tracker API

Demo video (4:38):https://drive.google.com/file/d/1RM0kS1_8dM4DWWKeXhTSoJd9WmSzhoAJ/view?usp=sharing

Flask + PostgreSQL JSON API for recording class attendance per cohort.
Driver: **psycopg 3** (`psycopg[binary]`), chosen over psycopg2 because it binds parameters on the
server (safer by design), has clean transaction/savepoint context managers, and is the maintained successor.
No ORM: every query is hand-written, parameterized SQL in `app/repos/`.

Interactive API docs (Swagger UI): **http://localhost:5000/docs** once the app is running.

---

## Part 1 — Create the project from scratch (folders and files)

```bash
mkdir tracker-api && cd tracker-api
mkdir -p app/repos app/routes db scripts tests
touch app/__init__.py app/config.py app/db.py app/errors.py app/validation.py app/services.py app/openapi.py
touch app/repos/__init__.py app/repos/catalog.py app/repos/classes.py app/repos/attendance.py app/repos/reports.py
touch app/routes/__init__.py app/routes/catalog.py app/routes/classes.py app/routes/attendance.py \
      app/routes/reports.py app/routes/docs.py
touch db/schema.sql db/seed.sql scripts/init_db.py tests/conftest.py tests/test_business_rules.py
touch wsgi.py requirements.txt pytest.ini .env.example .gitignore Dockerfile docker-compose.yml README.md DESIGN.md
```

Resulting layout (paste each file's code from the repository into the matching path):

```
tracker-api/
├── app/
│   ├── __init__.py        app factory, JSON dates, registers routes
│   ├── config.py          reads DATABASE_URL etc. from environment
│   ├── db.py              one connection + one transaction per request
│   ├── errors.py          ApiError + readable messages for database errors
│   ├── validation.py      input checks
│   ├── services.py        business operations (attendance, recurring classes, CSV import)
│   ├── openapi.py         API description for Swagger UI
│   ├── repos/             ALL SQL lives here (catalog, classes, attendance, reports)
│   └── routes/            HTTP layer only (catalog, classes, attendance, reports, docs)
├── db/schema.sql          creates the database from scratch (tables, constraints, triggers)
├── db/seed.sql            sample data
├── scripts/init_db.py     applies schema/seed with Python (alternative to psql)
├── tests/                 pytest suite (runs against real PostgreSQL)
├── wsgi.py  requirements.txt  pytest.ini  Dockerfile  docker-compose.yml
├── .env.example  .gitignore  README.md  DESIGN.md
```

## Part 2 — Run it with Docker (fewest steps)

Needs Docker Desktop / Docker Engine with Compose.

```bash
cp .env.example .env          # then edit .env and set POSTGRES_PASSWORD
docker compose up --build
```

Schema **and seed data** load automatically the first time. Open http://localhost:5000/docs.
To start over with a clean database: `docker compose down -v` then `docker compose up --build`.

## Part 3 — Run it without Docker

Requirements: Python 3.10+, PostgreSQL 14+ (with `psql`).

**1. Create the database and a user** (replace the password):

```bash
sudo -u postgres psql -c "CREATE USER tracker_user WITH PASSWORD 'change_me';"
sudo -u postgres psql -c "CREATE DATABASE tracker OWNER tracker_user;"
sudo -u postgres psql -c "CREATE DATABASE tracker_test OWNER tracker_user;"   # for the tests
```
(macOS/Homebrew: drop `sudo -u postgres`. Windows: run the same SQL in pgAdmin or SQL Shell.)

**2. Python environment and dependencies**

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**3. Configuration (no secrets in the repo)**

```bash
export DATABASE_URL="postgresql://tracker_user:change_me@localhost:5432/tracker"
# Windows PowerShell: $env:DATABASE_URL="postgresql://tracker_user:change_me@localhost:5432/tracker"
```
`.env.example` lists every setting. `.env` (git-ignored) is only read by Docker Compose; the app itself reads real environment variables.

**4. Create the tables, then load the sample data**

```bash
python scripts/init_db.py --seed      # schema + seed
# or, with psql only:
# psql "$DATABASE_URL" -f db/schema.sql -f db/seed.sql
```
Use `python scripts/init_db.py --reset --seed` to wipe and rebuild (destructive).

**5. Start the app**

```bash
flask --app wsgi run
```
Open http://localhost:5000/docs (Swagger UI: try every endpoint from the browser).

**6. Run the tests** (they wipe the test database, so use the separate one):

```bash
export TEST_DATABASE_URL="postgresql://tracker_user:change_me@localhost:5432/tracker_test"
pytest
```

## Part 4 — Try each required feature (seed data loaded)

Seed ids: programs 1-2; cohorts 1 (Backend C2), 2 (Backend C3), 3 (Frontend C1);
trainers 1 Jane (cohorts 2 and 3), 2 Marcus, 3 Amina; Paul Mbeki is trainee 11 (cohorts 2 and 3).

```bash
B=http://localhost:5000
curl -s $B/programs                                               # list programs
curl -s -X POST $B/programs -H 'Content-Type: application/json' \
     -d '{"name":"Data Engineering","description":"Pipelines"}'   # create program
curl -s -X POST $B/programs/1/cohorts -H 'Content-Type: application/json' \
     -d '{"name":"Cohort 4","start_date":"2027-03-01","end_date":"2027-06-30"}'
curl -s $B/programs/1/cohorts                                     # list cohorts of a program
curl -s $B/cohorts/2                                              # view one cohort
curl -s -X POST $B/trainers -H 'Content-Type: application/json' \
     -d '{"name":"Sara Ndi","email":"sara@ispark.example"}'
curl -s -X POST $B/cohorts/2/trainers -H 'Content-Type: application/json' -d '{"trainer_id":4}'
curl -s -X POST $B/trainees -H 'Content-Type: application/json' \
     -d '{"name":"Zoe Biya","email":"zoe@example.com"}'
curl -s -X POST $B/cohorts/3/enrollments -H 'Content-Type: application/json' -d '{"trainee_id":6}'  # existing trainee, 2nd cohort
curl -s -X POST $B/cohorts/2/classes -H 'Content-Type: application/json' \
     -d '{"class_date":"2026-10-07","topic":"Indexes","trainer_id":1}'
curl -s $B/cohorts/2/classes                                      # classes by date
curl -s $B/classes/6/roster                                       # who to mark
curl -s -X PUT $B/classes/6/attendance -H 'Content-Type: application/json' \
     -d '{"trainer_id":1,"records":[{"trainee_id":6,"status":"Present"},{"trainee_id":7,"status":"Late"}]}'
curl -s -X PATCH $B/classes/6/attendance/7 -H 'Content-Type: application/json' \
     -d '{"trainer_id":1,"status":"Excused"}'                     # correction
curl -s $B/classes/6/attendance/7/history                         # change log
curl -s $B/cohorts/2/report                                       # counts, rate, flagged
curl -s -o report.csv $B/cohorts/2/report.csv                     # CSV export
curl -s $B/cohorts/2/trainees/11/history                          # Paul in cohort 2
curl -s $B/cohorts/3/trainees/11/history                          # Paul in cohort 3 (independent)
curl -s $B/classes/6/summary                                      # counts + not yet marked
curl -s -X POST $B/cohorts/2/classes/recurring -H 'Content-Type: application/json' \
     -d '{"trainer_id":1,"weekdays":["Mon","Wed"],"start_date":"2027-01-04","end_date":"2027-01-29"}'
curl -s -F file=@trainees.csv $B/cohorts/3/enrollments/import     # CSV: columns name,email
curl -s "$B/trainees?q=paul&page=1&per_page=10"                   # search + paging
curl -s -X POST $B/cohorts/1/archive                              # read-only, hidden from lists
```

Errors are JSON with a readable message, e.g. `{"error":{"code":"invalid_attendance","message":"Attendance was not saved...","details":["Aisha Bello is not enrolled in this cohort (Cohort 3)."]}}`.

## How Late and Excused count towards the attendance rate

`rate = (Present + Late) / (Present + Late + Absent) × 100`

* **Present and Late count as attended.** The trainee showed up; punctuality is a separate concern and
  is visible in the per-status counts (the report shows `late` separately).
* **Excused is left out of the rate** (neither credited nor penalised): the absence was agreed in advance,
  so it should not drag the rate down, but the trainee also did not attend, so it should not inflate it.
* **Absent counts against** the trainee.
* Classes with no record yet are *not* in the rate; they are shown as `unmarked` so gaps are visible.
* A trainee is **flagged when rate < 75%** (configurable via `ATTENDANCE_THRESHOLD`). The comparison uses
  exact integer maths, so 74.96% is never rounded up to 75. Trainees with nothing countable have a `null` rate and are not flagged.

## Notes

* No authentication: attendance requests carry `trainer_id` (the caller picks the acting trainer).
* Business-rule enforcement is described in `DESIGN.md`. Everything important is enforced in PostgreSQL
  itself, so it also holds if someone writes to the database directly.

## Troubleshooting: opening the app from another device

By default Flask only listens on this computer (`localhost`). To open it from a phone on the same Wi-Fi:

1. Start it with `flask --app wsgi run --host 0.0.0.0` and find the computer's address with `hostname -I`.
2. Open `http://<that-address>:5000/docs` on the phone (`http://`, not `https://`).
3. On Ubuntu the firewall may block it: `sudo ufw allow 5000/tcp` (remove it afterwards with `sudo ufw delete allow 5000/tcp`).
4. Some routers (and guest Wi-Fi) block devices from reaching each other ("client isolation"); then it cannot work on that network.


