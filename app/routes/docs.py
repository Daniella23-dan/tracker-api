from flask import Blueprint, jsonify

from ..openapi import build_spec

bp = Blueprint("docs", __name__)

SWAGGER_PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>iSpark Tracker API</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css"></head>
<body><div id="ui"></div>
<script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
<script>SwaggerUIBundle({url: "/openapi.json", dom_id: "#ui"});</script></body></html>"""


@bp.get("/")
def index():
    return jsonify({"name": "iSpark Tracker API", "docs": "/docs", "openapi": "/openapi.json"})


@bp.get("/docs")
def swagger_ui():
    return SWAGGER_PAGE


@bp.get("/openapi.json")
def openapi():
    return jsonify(build_spec())
