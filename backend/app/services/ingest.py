"""Traitement d'un upload : dossier temporaire, validation, déplacement vers le répertoire surveillé."""
import logging
import os
import uuid
from datetime import datetime, timezone

from flask import current_app
from werkzeug.utils import secure_filename

from ..utils.validators import validate_file
from . import es, mongo

log = logging.getLogger(__name__)


def process_upload(file, file_type, original_name):
    cfg = current_app.config
    upload_id = uuid.uuid4().hex
    safe = secure_filename(os.path.splitext(original_name)[0]) or "file"
    stored = f"{upload_id}__{safe}.{file_type}"

    raw_path = os.path.join(cfg["PROCESSING_DIR"], stored + ".upload")
    part_path = os.path.join(cfg["PROCESSING_DIR"], stored + ".part")
    final_path = os.path.join(cfg["INPUT_DIR"], stored)

    doc = {
        "_id": upload_id,
        "original_filename": original_name,
        "stored_filename": stored,
        "file_type": file_type,
        "uploaded_at": datetime.now(timezone.utc),
        "size_bytes": 0,
        "expected_logs": 0,
        "columns": None,
        "errors": [],
        "warnings": [],
        "status": "rejected",
    }

    file.save(raw_path)  # 1. écriture dans le dossier temporaire
    try:
        doc["size_bytes"] = os.path.getsize(raw_path)
        res = validate_file(raw_path, file_type, dst=part_path)  # 2. validation + normalisation
        doc.update(errors=res["errors"], warnings=res["warnings"],
                   expected_logs=res["expected_logs"], columns=res["columns"])
        if res["ok"]:
            os.replace(part_path, final_path)  # 3. déplacement une fois l'écriture terminée
            doc["status"] = "queued"
    finally:
        for p in (raw_path, part_path):
            if os.path.exists(p):
                os.remove(p)

    try:
        mongo.uploads().insert_one(doc)
        doc["metadata_saved"] = True
    except Exception:
        log.exception("Métadonnées de l'upload %s non enregistrées", upload_id)
        doc["metadata_saved"] = False
    return doc, res


def refresh_status(doc):
    """Met à jour le statut d'un upload en comparant avec le nombre de logs dans ES."""
    if doc["status"] not in ("queued", "indexing"):
        return doc
    counts = es.count_for_upload(doc["_id"])
    if counts is None:
        return doc
    indexed, failed = counts
    processed = indexed + failed
    if processed >= doc["expected_logs"]:
        status = "indexed"
    elif processed > 0:
        status = "indexing"
    else:
        status = "queued"
    doc.update(logs_count=indexed, parse_errors=failed)
    if status != doc["status"] or processed > 0:
        doc["status"] = status
        mongo.uploads().update_one(
            {"_id": doc["_id"]},
            {"$set": {"status": status, "logs_count": indexed, "parse_errors": failed}},
        )
    return doc


def serialize(doc):
    d = dict(doc)
    d["id"] = d.pop("_id")
    if hasattr(d.get("uploaded_at"), "isoformat"):
        d["uploaded_at"] = d["uploaded_at"].isoformat()
    return d