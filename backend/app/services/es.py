"""Accès Elasticsearch : suivi de l'indexation d'un upload."""
from elasticsearch import Elasticsearch
from flask import current_app

_es = None


def get_es():
    global _es
    if _es is None:
        _es = Elasticsearch(current_app.config["ES_HOST"], request_timeout=5)
    return _es


def count_for_upload(upload_id):
    """Retourne (logs indexés, logs en erreur de parsing) ou None si ES est injoignable."""
    try:
        es = get_es()
        query = {"term": {"upload_id": upload_id}}
        indexed = es.count(index="logs-*", query=query)["count"]
        failed = es.count(index="parse-errors-*", query=query)["count"]
        return indexed, failed
    except Exception:
        return None