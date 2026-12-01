"""Accès MongoDB : métadonnées des uploads."""
from flask import current_app
from pymongo import DESCENDING, MongoClient

_client = None


def get_db():
    global _client
    cfg = current_app.config
    if _client is None:
        _client = MongoClient(
            host=cfg["MONGO_HOST"],
            port=cfg["MONGO_PORT"],
            username=cfg["MONGO_USER"],
            password=cfg["MONGO_PASSWORD"],
            authSource="admin",
            serverSelectionTimeoutMS=3000,
            tz_aware=True,
        )
    return _client[cfg["MONGO_DB_NAME"]]


def uploads():
    return get_db()["uploads"]


def ensure_indexes():
    uploads().create_index([("uploaded_at", DESCENDING)])
    uploads().create_index("status")