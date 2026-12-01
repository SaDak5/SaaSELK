"""Validation et normalisation des fichiers de logs (CSV, JSON, TXT)."""
import csv
import io
import json
import os
import re

ALLOWED_TYPES = {"csv": ".csv", "json": ".json", "txt": ".txt"}
PREVIEW_LINES = 10
MAX_ERRORS = 5
JSON_ARRAY_MAX_BYTES = 50 * 1024 * 1024
TIME_COLUMNS = {"timestamp", "@timestamp", "time", "date", "datetime"}
TXT_LINE_RE = re.compile(
    r"^\S+\s+(DEBUG|INFO|WARN|WARNING|ERROR|CRITICAL|FATAL)\b", re.IGNORECASE
)


def check_name_and_type(filename, file_type):
    """Vérifie l'extension et sa cohérence avec le type choisi."""
    errors = []
    if file_type not in ALLOWED_TYPES:
        errors.append(f"Type '{file_type}' invalide : choisir csv, json ou txt.")
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED_TYPES.values():
        errors.append(f"Extension '{ext or 'aucune'}' non acceptée : .csv, .json ou .txt uniquement.")
    elif file_type in ALLOWED_TYPES and ext != ALLOWED_TYPES[file_type]:
        errors.append(f"L'extension {ext} ne correspond pas au type choisi ({file_type}).")
    return errors


def _error(res, message):
    res["ok"] = False
    if len(res["errors"]) < MAX_ERRORS:
        res["errors"].append(message)


def _too_many(res):
    return len(res["errors"]) >= MAX_ERRORS


def _emit(res, out, line, count=True):
    if count:
        res["expected_logs"] += 1
    if len(res["preview"]) < PREVIEW_LINES:
        res["preview"].append(line[:300])
    if out is not None:
        out.write(line + "\n")


def _validate_csv(fin, out, res):
    header = None
    for n, raw in enumerate(fin, 1):
        line = raw.rstrip("\n")
        if not line.strip():
            continue
        try:
            row = next(csv.reader([line]))
        except csv.Error as exc:
            _error(res, f"Ligne {n} : CSV invalide ({exc}).")
            if _too_many(res):
                break
            continue

        if header is None:
            header = [c.strip() for c in row]
            res["columns"] = header
            if len(header) < 2:
                _error(res, "En-tête sur une seule colonne : le séparateur attendu est la virgule (,).")
                return
            if any(not c for c in header):
                _error(res, "L'en-tête contient un nom de colonne vide.")
            lowered = [c.lower() for c in header]
            if len(set(lowered)) != len(lowered):
                _error(res, "L'en-tête contient des noms de colonnes en double.")
            if not TIME_COLUMNS & set(lowered):
                res["warnings"].append(
                    "Aucune colonne de date reconnue (timestamp, time, date...) : la date d'ingestion sera utilisée."
                )
            buf = io.StringIO()
            csv.writer(buf, lineterminator="").writerow(header)
            _emit(res, out, buf.getvalue(), count=False)
            continue

        if len(row) != len(header):
            _error(res, f"Ligne {n} : {len(row)} colonnes au lieu de {len(header)}.")
            if _too_many(res):
                break
            continue
        _emit(res, out, line)


def _validate_json(fin, out, res):
    # Détecter un tableau JSON [ ... ] ou du JSON Lines (un objet par ligne)
    first = ""
    while True:
        ch = fin.read(1)
        if not ch or not ch.isspace():
            first = ch
            break
    fin.seek(0)

    if first == "[":
        if os.path.getsize(fin.name) > JSON_ARRAY_MAX_BYTES:
            _error(res, "Tableau JSON trop volumineux (> 50 MB) : utiliser le JSON Lines (un objet par ligne).")
            return
        try:
            data = json.load(fin)
        except json.JSONDecodeError as exc:
            _error(res, f"JSON invalide : ligne {exc.lineno}, colonne {exc.colno} ({exc.msg}).")
            return
        for i, item in enumerate(data, 1):
            if not isinstance(item, dict):
                _error(res, f"Élément {i} du tableau : un objet JSON est attendu.")
                if _too_many(res):
                    break
                continue
            _emit(res, out, json.dumps(item, ensure_ascii=False))
        return

    for n, raw in enumerate(fin, 1):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            _error(res, f"Ligne {n} : JSON invalide ({exc.msg}, colonne {exc.colno}).")
            if _too_many(res):
                break
            continue
        if not isinstance(obj, dict):
            _error(res, f"Ligne {n} : un objet JSON {{...}} est attendu.")
            if _too_many(res):
                break
            continue
        _emit(res, out, line)

    if not res["ok"] and first == "{":
        res["warnings"].append(
            "Un objet JSON sur plusieurs lignes n'est pas accepté : un objet par ligne, ou un tableau [ ... ]."
        )


def _validate_txt(fin, out, res):
    unmatched = 0
    for raw in fin:
        line = raw.rstrip("\n")
        if not line.strip():
            continue
        if "\x00" in line:
            _error(res, "Le fichier contient des octets nuls : ce n'est pas un fichier texte.")
            return
        if not TXT_LINE_RE.match(line):
            unmatched += 1
        _emit(res, out, line)
    if unmatched and res["ok"]:
        res["warnings"].append(
            f"{unmatched} ligne(s) ne suivent pas le format '<date> <NIVEAU> <service> <message>' : "
            "elles seront indexées avec le message brut."
        )


def validate_file(src, file_type, dst=None):
    """Valide `src`. Si `dst` est fourni, écrit la version normalisée.

    Retourne un dict : ok, errors, warnings, preview, expected_logs, columns.
    """
    res = {"ok": True, "errors": [], "warnings": [], "preview": [],
           "expected_logs": 0, "columns": None}
    handlers = {"csv": _validate_csv, "json": _validate_json, "txt": _validate_txt}
    if file_type not in handlers:
        _error(res, f"Type '{file_type}' invalide.")
        return res
    if os.path.getsize(src) == 0:
        _error(res, "Le fichier est vide.")
        return res

    out = open(dst, "w", encoding="utf-8", newline="\n") if dst else None
    try:
        with open(src, "r", encoding="utf-8-sig") as fin:
            handlers[file_type](fin, out, res)
    except UnicodeDecodeError:
        _error(res, "Le fichier n'est pas encodé en UTF-8.")
    finally:
        if out is not None:
            out.close()

    if res["ok"] and res["expected_logs"] == 0:
        _error(res, "Aucun log exploitable trouvé dans le fichier.")
    if not res["ok"] and dst and os.path.exists(dst):
        os.remove(dst)
    return res