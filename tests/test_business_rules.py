from datetime import timedelta

import psycopg
import pytest


def test_only_enrolled_trainees_with_clear_message(world):
    p = world.program()
    c1, c2 = world.cohort(p, "C1"), world.cohort(p, "C2")
    jane = world.trainer(c1)
    world.trainee(c1, "Paul")
    outsider = world.trainee(c2, "Mary")
    cls = world.klass(c1, jane)
    body = world.mark(cls, jane, [{"trainee_id": outsider, "status": "Present"}], expect=422)
    assert "Mary is not enrolled in this cohort" in body["error"]["details"][0]


def test_only_assigned_trainers(world):
    p = world.program()
    c1, c2 = world.cohort(p, "C1"), world.cohort(p, "C2")
    jane, other = world.trainer(c1, "Jane"), world.trainer(c2, "Omar")
    r = world.c.post(f"/cohorts/{c1}/classes", json={"class_date": str(world.today), "trainer_id": other})
    assert r.status_code == 422 and "not assigned" in r.get_json()["error"]["message"]
    paul = world.trainee(c1)
    cls = world.klass(c1, jane)
    r = world.c.put(f"/classes/{cls}/attendance",
                    json={"trainer_id": other, "records": [{"trainee_id": paul, "status": "Present"}]})
    assert r.status_code == 422


def test_resubmitting_updates_and_never_duplicates(world, db_url):
    p = world.program(); c = world.cohort(p)
    jane = world.trainer(c); paul = world.trainee(c); cls = world.klass(c, jane)
    world.mark(cls, jane, [{"trainee_id": paul, "status": "Present"}])
    out = world.mark(cls, jane, [{"trainee_id": paul, "status": "Late"}])
    assert out["result"]["updated"] == 1
    with psycopg.connect(db_url) as conn:
        assert conn.execute("SELECT count(*) FROM attendance").fetchone()[0] == 1


def test_status_must_be_one_of_four(world):
    p = world.program(); c = world.cohort(p)
    jane = world.trainer(c); paul = world.trainee(c); cls = world.klass(c, jane)
    body = world.mark(cls, jane, [{"trainee_id": paul, "status": "Maybe"}], expect=422)
    assert "Present, Absent, Late, Excused" in body["error"]["details"][0]


def test_dates_make_sense(world):
    p = world.program(); c = world.cohort(p); jane = world.trainer(c)
    r = world.c.post(f"/programs/{p}/cohorts",
                     json={"name": "Bad", "start_date": "2026-05-02", "end_date": "2026-05-01"})
    assert r.status_code == 422
    r = world.c.post(f"/cohorts/{c}/classes", json={"class_date": "1999-01-01", "trainer_id": jane})
    assert r.status_code == 422 and "outside the cohort dates" in r.get_json()["error"]["message"]
    paul = world.trainee(c)
    future = world.post(f"/cohorts/{c}/classes", {
        "class_date": str(world.today + timedelta(days=5)), "trainer_id": jane})["id"]
    body = world.mark(future, jane, [{"trainee_id": paul, "status": "Present"}], expect=422)
    assert "future" in body["error"]["message"]


def test_separate_histories_for_two_cohorts(world):
    p = world.program(); c1, c2 = world.cohort(p, "C1"), world.cohort(p, "C2")
    j1, j2 = world.trainer(c1, "Jane"), world.trainer(c2, "Omar")
    paul = world.trainee(c1, "Paul")
    world.post(f"/cohorts/{c2}/enrollments", {"trainee_id": paul})
    a, b = world.klass(c1, j1), world.klass(c2, j2)
    world.mark(a, j1, [{"trainee_id": paul, "status": "Absent"}])
    world.mark(b, j2, [{"trainee_id": paul, "status": "Present"}])
    r1 = world.c.get(f"/cohorts/{c1}/report").get_json()["trainees"][0]
    r2 = world.c.get(f"/cohorts/{c2}/report").get_json()["trainees"][0]
    assert (r1["attendance_rate"], r2["attendance_rate"]) == (0.0, 100.0)
    assert len(world.c.get(f"/cohorts/{c1}/trainees/{paul}/history").get_json()["classes"]) == 1


def test_cohort_isolation_of_rosters(world):
    p = world.program(); c1, c2 = world.cohort(p, "C1"), world.cohort(p, "C2")
    j1 = world.trainer(c1); world.trainee(c1, "Paul"); world.trainee(c2, "Mary")
    cls = world.klass(c1, j1)
    roster = world.c.get(f"/classes/{cls}/roster").get_json()["roster"]
    assert [r["name"] for r in roster] == ["Paul"]


def test_database_blocks_bypassing_the_api(world, db_url):
    p = world.program(); c1, c2 = world.cohort(p, "C1"), world.cohort(p, "C2")
    jane = world.trainer(c1); mary = world.trainee(c2, "Mary"); paul = world.trainee(c1)
    cls = world.klass(c1, jane)
    world.mark(cls, jane, [{"trainee_id": paul, "status": "Present"}])
    with psycopg.connect(db_url, autocommit=True) as conn:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):  # not enrolled
            conn.execute("INSERT INTO attendance (class_id, trainee_id, cohort_id, status, recorded_by)"
                         " VALUES (%s, %s, %s, 'Present', %s)", (cls, mary, c1, jane))
        with pytest.raises(psycopg.errors.RaiseException):  # history protected
            conn.execute("DELETE FROM attendance")
        with pytest.raises(psycopg.errors.RestrictViolation):  # trainee has history
            conn.execute("DELETE FROM trainees WHERE id = %s", (paul,))


def test_correction_is_logged(world):
    p = world.program(); c = world.cohort(p)
    jane, omar = world.trainer(c, "Jane"), world.trainer(c, "Omar")
    paul = world.trainee(c); cls = world.klass(c, jane)
    world.mark(cls, jane, [{"trainee_id": paul, "status": "Absent"}])
    r = world.c.patch(f"/classes/{cls}/attendance/{paul}", json={"trainer_id": omar, "status": "Excused"})
    assert r.status_code == 200 and r.get_json()["record"]["recorded_by_name"] == "Omar"
    log = world.c.get(f"/classes/{cls}/attendance/{paul}/history").get_json()["changes"]
    assert [(x["old_status"], x["new_status"], x["changed_by_name"]) for x in log] == [("Absent", "Excused", "Omar")]


def test_report_rate_and_flag(world):
    p = world.program(); c = world.cohort(p); jane = world.trainer(c)
    good, weak = world.trainee(c, "Good"), world.trainee(c, "Weak")
    for days_ago, w in [(10, "Absent"), (9, "Late"), (8, "Excused"), (7, "Present")]:
        cls = world.klass(c, jane, days_ago)
        world.mark(cls, jane, [{"trainee_id": good, "status": "Present"}, {"trainee_id": weak, "status": w}])
    rows = {r["name"]: r for r in world.c.get(f"/cohorts/{c}/report").get_json()["trainees"]}
    assert rows["Weak"]["attendance_rate"] == 66.7 and rows["Weak"]["flagged"] is True  # (1+1)/(3)
    assert rows["Good"]["flagged"] is False


def test_archived_cohort_is_read_only(world):
    p = world.program(); c = world.cohort(p); jane = world.trainer(c)
    world.c.post(f"/cohorts/{c}/archive")
    assert world.c.get(f"/programs/{p}/cohorts").get_json() == []
    r = world.c.post(f"/cohorts/{c}/classes", json={"class_date": str(world.today), "trainer_id": jane})
    assert r.status_code == 409
