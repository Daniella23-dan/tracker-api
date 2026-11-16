from datetime import date
from decimal import Decimal

from flask import Flask
from flask.json.provider import DefaultJSONProvider

from . import db
from .config import load_config
from .errors import register_error_handlers


def _encode(obj):
    if isinstance(obj, date):  # also covers datetime
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    return DefaultJSONProvider.default(obj)


class JsonProvider(DefaultJSONProvider):
    default = staticmethod(_encode)
    sort_keys = False


def create_app(overrides=None):
    app = Flask(__name__)
    app.json = JsonProvider(app)
    app.config.update(load_config() if not (overrides and "DATABASE_URL" in overrides) else {
        "ATTENDANCE_THRESHOLD": 75, "MAX_CONTENT_LENGTH": 1024 * 1024})
    app.config.update(overrides or {})

    app.after_request(db.finish_request)
    app.teardown_appcontext(db.close_conn)
    register_error_handlers(app)

    from .routes import attendance, catalog, classes, docs, reports
    for module in (catalog, classes, attendance, reports, docs):
        app.register_blueprint(module.bp)
    return app
