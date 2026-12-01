import os

import redis
from elasticsearch import Elasticsearch
from flask import Flask, jsonify
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from .config import Config
from .routes.upload import bp as upload_bp
from .services import mongo


def check_elasticsearch(cfg):
    try:
        info = Elasticsearch(cfg.ES_HOST, request_timeout=3).info()
        return {"ok": True, "version": info["version"]["number"]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def check_mongodb(cfg):
    try:
        client = MongoClient(
            host=cfg.MONGO_HOST,
            port=cfg.MONGO_PORT,
            username=cfg.MONGO_USER,
            password=cfg.MONGO_PASSWORD,
            authSource="admin",
            serverSelectionTimeoutMS=3000,
        )
        client.admin.command("ping")
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def check_redis(cfg):
    try:
        r = redis.Redis(
            host=cfg.REDIS_HOST,
            port=cfg.REDIS_PORT,
            password=cfg.REDIS_PASSWORD,
            socket_connect_timeout=3,
        )
        r.ping()
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    os.makedirs(Config.PROCESSING_DIR, exist_ok=True)
    os.makedirs(Config.INPUT_DIR, exist_ok=True)
    app.register_blueprint(upload_bp)

    @app.errorhandler(413)
    def too_large(_exc):
        return jsonify(error=f"Fichier trop volumineux (maximum {Config.UPLOAD_MAX_MB} MB)."), 413

    @app.errorhandler(PyMongoError)
    def mongo_error(_exc):
        return jsonify(error="MongoDB indisponible."), 503

    @app.get("/health")
    def health():
        services = {
            "elasticsearch": check_elasticsearch(Config),
            "mongodb": check_mongodb(Config),
            "redis": check_redis(Config),
        }
        all_ok = all(s["ok"] for s in services.values())
        return jsonify({"status": "ok" if all_ok else "degraded",
                        "services": services}), (200 if all_ok else 503)

    # Test de connectivité MongoDB au démarrage
    status = check_mongodb(Config)
    if status["ok"]:
        with app.app_context():
            try:
                mongo.ensure_indexes()
            except PyMongoError as exc:
                app.logger.warning("Index MongoDB non créés : %s", exc)
    else:
        app.logger.warning("MongoDB injoignable au démarrage : %s", status["error"])

    return app