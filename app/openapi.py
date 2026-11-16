"""OpenAPI 3 description of the API, served at /openapi.json and rendered by Swagger UI at /docs."""

STATUS_ENUM = ["Present", "Absent", "Late", "Excused"]


def _obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required)}


S = {"type": "string"}
I = {"type": "integer"}
D = {"type": "string", "format": "date", "example": "2026-09-14"}
ST = {"type": "string", "enum": STATUS_ENUM}


def _op(summary, tag, body=None, path_params=(), query=(), responses=None, multipart=False):
    op = {"summary": summary, "tags": [tag], "parameters": [], "responses": responses or {"200": {"description": "OK"}}}
    for name in path_params:
        op["parameters"].append({"name": name, "in": "path", "required": True, "schema": I})
    for name, schema in query:
        op["parameters"].append({"name": name, "in": "query", "schema": schema})
    if body:
        op["requestBody"] = {"required": True, "content": {"application/json": {"schema": body}}}
    if multipart:
        op["requestBody"] = {"required": True, "content": {"multipart/form-data": {"schema": _obj(
            {"file": {"type": "string", "format": "binary"}}, ["file"])}}}
    op["responses"].setdefault("4XX", {"description": "Error: {\"error\": {\"code\", \"message\"}}"})
    return op


CREATED = {"201": {"description": "Created"}}


def build_spec():
    paths = {
        "/programs": {
            "get": _op("List programs", "Programs"),
            "post": _op("Create a program", "Programs", _obj({"name": S, "description": S}, ["name"]), responses=dict(CREATED)),
        },
        "/programs/{program_id}": {"get": _op("Get a program", "Programs", path_params=["program_id"])},
        "/programs/{program_id}/cohorts": {
            "get": _op("List a program's cohorts (archived hidden unless include_archived=true)", "Cohorts",
                       path_params=["program_id"], query=[("include_archived", {"type": "boolean"})]),
            "post": _op("Create a cohort", "Cohorts", _obj({"name": S, "start_date": D, "end_date": D},
                        ["name", "start_date", "end_date"]), ["program_id"], responses=dict(CREATED)),
        },
        "/cohorts/{cohort_id}": {
            "get": _op("View one cohort", "Cohorts", path_params=["cohort_id"]),
            "patch": _op("Edit a cohort's name or dates", "Cohorts",
                         _obj({"name": S, "start_date": D, "end_date": D}), ["cohort_id"]),
        },
        "/cohorts/{cohort_id}/archive": {"post": _op("Archive (make read-only, hide from lists)", "Cohorts", path_params=["cohort_id"])},
        "/cohorts/{cohort_id}/unarchive": {"post": _op("Unarchive", "Cohorts", path_params=["cohort_id"])},
        "/trainers": {
            "get": _op("List trainers", "Trainers"),
            "post": _op("Create a trainer", "Trainers", _obj({"name": S, "email": S}, ["name", "email"]), responses=dict(CREATED)),
        },
        "/cohorts/{cohort_id}/trainers": {
            "get": _op("List trainers assigned to a cohort", "Trainers", path_params=["cohort_id"]),
            "post": _op("Assign a trainer to a cohort", "Trainers", _obj({"trainer_id": I}, ["trainer_id"]),
                        ["cohort_id"], responses=dict(CREATED)),
        },
        "/cohorts/{cohort_id}/trainers/{trainer_id}": {
            "delete": _op("Unassign a trainer (blocked if they lead classes or recorded attendance)", "Trainers",
                          path_params=["cohort_id", "trainer_id"], responses={"204": {"description": "Removed"}}),
        },
        "/trainees": {
            "get": _op("Search trainees by name across cohorts (paged)", "Trainees",
                       query=[("q", S), ("page", I), ("per_page", I)]),
            "post": _op("Create a trainee", "Trainees", _obj({"name": S, "email": S}, ["name", "email"]), responses=dict(CREATED)),
        },
        "/cohorts/{cohort_id}/trainees": {"get": _op("List a cohort's trainees", "Trainees", path_params=["cohort_id"])},
        "/cohorts/{cohort_id}/enrollments": {
            "post": _op("Enroll an existing trainee in a cohort", "Trainees", _obj({"trainee_id": I}, ["trainee_id"]),
                        ["cohort_id"], responses=dict(CREATED)),
        },
        "/cohorts/{cohort_id}/enrollments/{trainee_id}": {
            "delete": _op("Remove an enrollment (blocked if attendance exists)", "Trainees",
                          path_params=["cohort_id", "trainee_id"], responses={"204": {"description": "Removed"}}),
        },
        "/cohorts/{cohort_id}/enrollments/import": {
            "post": _op("Enroll trainees from a CSV (columns name,email); reports failed rows", "Trainees",
                        path_params=["cohort_id"], multipart=True),
        },
        "/cohorts/{cohort_id}/classes": {
            "get": _op("List a cohort's classes by date", "Classes", path_params=["cohort_id"]),
            "post": _op("Schedule a class", "Classes", _obj({"class_date": D, "topic": S, "trainer_id": I},
                        ["class_date", "trainer_id"]), ["cohort_id"], responses=dict(CREATED)),
        },
        "/cohorts/{cohort_id}/classes/recurring": {
            "post": _op("Schedule repeating classes, e.g. every Mon and Wed", "Classes",
                        _obj({"trainer_id": I, "weekdays": {"type": "array", "items": S, "example": ["Mon", "Wed"]},
                              "start_date": D, "end_date": D, "topic": S}, ["trainer_id", "weekdays"]),
                        ["cohort_id"], responses=dict(CREATED)),
        },
        "/classes/{class_id}/roster": {"get": _op("Trainees to mark for a class, with current status", "Attendance", path_params=["class_id"])},
        "/classes/{class_id}/attendance": {
            "put": _op("Take attendance for many trainees in one submission (upserts)", "Attendance",
                       _obj({"trainer_id": I, "records": {"type": "array", "items": _obj(
                           {"trainee_id": I, "status": ST}, ["trainee_id", "status"])}}, ["trainer_id", "records"]),
                       ["class_id"]),
        },
        "/classes/{class_id}/attendance/{trainee_id}": {
            "patch": _op("Correct one trainee's status", "Attendance", _obj({"trainer_id": I, "status": ST},
                         ["trainer_id", "status"]), ["class_id", "trainee_id"]),
        },
        "/classes/{class_id}/attendance/{trainee_id}/history": {
            "get": _op("Change log of corrections to one record", "Attendance", path_params=["class_id", "trainee_id"]),
        },
        "/cohorts/{cohort_id}/report": {"get": _op("Cohort report: status counts, rate, flag below threshold", "Reports", path_params=["cohort_id"])},
        "/cohorts/{cohort_id}/report.csv": {"get": _op("Cohort report as CSV download", "Reports", path_params=["cohort_id"])},
        "/cohorts/{cohort_id}/trainees/{trainee_id}/history": {
            "get": _op("One trainee's status per class in one cohort, by date", "Reports", path_params=["cohort_id", "trainee_id"]),
        },
        "/classes/{class_id}/summary": {"get": _op("Counts per status and who is not marked yet", "Reports", path_params=["class_id"])},
    }
    return {
        "openapi": "3.0.3",
        "info": {"title": "iSpark Tracker API", "version": "1.0.0",
                 "description": "Attendance tracking per cohort. No login: pass trainer_id in attendance requests."},
        "paths": paths,
    }
