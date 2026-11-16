"""One PostgreSQL connection per request, one transaction per request.

psycopg 3 sends parameters separately from the SQL text, so every query that takes
user input is parameterized (%s / %(name)s placeholders, never string joining).
"""
import psycopg
from flask import current_app, g
from psycopg.rows import dict_row


def get_conn():
    if "conn" not in g:
        g.conn = psycopg.connect(current_app.config["DATABASE_URL"], row_factory=dict_row)
    return g.conn


def finish_request(response):
    """Commit on success, roll back on any error response, so failed requests save nothing."""
    conn = g.get("conn")
    if conn is not None:
        if response.status_code < 400:
            conn.commit()
        else:
            conn.rollback()
    return response


def close_conn(_exc=None):
    conn = g.pop("conn", None)
    if conn is not None:
        conn.close()  # also rolls back anything uncommitted
