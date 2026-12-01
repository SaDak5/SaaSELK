"""Routes d'upload et de suivi des fichiers de logs."""
import os
import uuid
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, jsonify, request

from ..services import mongo
from ..services.ingest import process_upload, refresh_status, serialize
from ..utils.validators import check_name_and_type, validate_file

bp = Blueprint("upload", __name__, url_prefix="/api")
SORTABLE = {"uploaded_at", "size_bytes", "original_filename", "status"}


def _get_inputs():
    f = request.files.get("file")
    file_type = (request.form.get("file_type") or "").lower().strip()
    if f is None or not f.filename:
        return None, None, (jsonify(error="Aucun fichier reçu (champ 'file' attendu)."), 400)
    return f, file_type, None


@bp.post("/upload/preview")
def preview():
    """Valide le fichier et montre les 10 premières lignes, sans l'injecter."""
    f, file_type, err = _get_inputs()
    if err:
        return err
    errors = check_name_and_type(f.filename, file_type)
    if errors:
        return jsonify(valid=False, errors=errors, warnings=[], preview=[]), 200
    tmp = os.path.join(current_app.config["PROCESSING_DIR"], f"preview_{uuid.uuid4().hex}.tmp")
    f.save(tmp)
    try:
        res = validate_file(tmp, file_type)
    finally:
        os.remove(tmp)
    return jsonify(valid=res["ok"], errors=res["errors"], warnings=res["warnings"],
                   preview=res["preview"], columns=res["columns"],
                   expected_logs=res["expected_logs"]), 200


@bp.post("/upload")
def upload():
    f, file_type, err = _get_inputs()
    if err:
        return err
    errors = check_name_and_type(f.filename, file_type)
    if errors:
        return jsonify(status="rejected", errors=errors), 422
    doc, res = process_upload(f, file_type, f.filename)
    body = serialize(doc)
    body["preview"] = res["preview"]
    return jsonify(body), (201 if res["ok"] else 422)


def _int_arg(name, default, lo, hi):
    try:
        value = int(request.args.get(name, default))
    except ValueError:
        raise ValueError(f"Paramètre '{name}' invalide.")
    return max(lo, min(value, hi))


def _date_arg(name):
    raw = request.args.get(name)
    if not raw:
        return None
    try:
        d = datetime.fromisoformat(raw)
    except ValueError:
        raise ValueError(f"Paramètre '{name}' invalide (format AAAA-MM-JJ).")
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


@bp.get("/uploads")
def list_uploads():
    try:
        page = _int_arg("page", 1, 1, 10**6)
        per_page = _int_arg("per_page", 10, 1, 100)
        d_from, d_to = _date_arg("date_from"), _date_arg("date_to")
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    query = {}
    if request.args.get("status"):
        query["status"] = request.args["status"]
    if d_from or d_to:
        query["uploaded_at"] = {}
        if d_from:
            query["uploaded_at"]["$gte"] = d_from
        if d_to:
            query["uploaded_at"]["$lt"] = d_to + timedelta(days=1)

    sort_by = request.args.get("sort_by", "uploaded_at")
    if sort_by not in SORTABLE:
        sort_by = "uploaded_at"
    direction = 1 if request.args.get("order") == "asc" else -1

    col = mongo.uploads()
    total = col.count_documents(query)
    cursor = col.find(query).sort(sort_by, direction).skip((page - 1) * per_page).limit(per_page)
    items = [serialize(refresh_status(d)) for d in cursor]
    return jsonify(total=total, page=page, per_page=per_page, items=items)


@bp.get("/uploads/<upload_id>")
def get_upload(upload_id):
    doc = mongo.uploads().find_one({"_id": upload_id})
    if not doc:
        return jsonify(error="Upload introuvable."), 404
    return jsonify(serialize(refresh_status(doc)))