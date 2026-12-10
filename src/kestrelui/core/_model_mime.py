"""Versioned Kestrel item data carried under Qt's item-model MIME name."""

import base64
import binascii
import json

from kestrelui.core._dispatch import _virtual

from .mimedata import QMimeData

ITEM_DATA = "application/x-qabstractitemmodeldatalist"


def _encode(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, bytes):
        return {"bytes": base64.b64encode(value).decode("ascii")}
    if isinstance(value, (list, tuple)):
        return {_sequence_name(value): [_encode(entry) for entry in value]}
    if isinstance(value, dict):
        return {"dict": [[_encode(key), _encode(entry)] for key, entry in value.items()]}
    raise TypeError


def _sequence_name(value):
    return "tuple" if isinstance(value, tuple) else "list"


def _decode(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if not isinstance(value, dict) or len(value) != 1:
        raise ValueError
    tag, payload = next(iter(value.items()))
    if tag == "bytes":
        return base64.b64decode(payload, validate=True)
    if tag in ("list", "tuple"):
        entries = [_decode(entry) for entry in payload]
        return tuple(entries) if tag == "tuple" else entries
    if tag == "dict":
        return {_decode(key): _decode(entry) for key, entry in payload}
    raise ValueError


def make_mime(model, indexes):
    from .abstractitemmodel import _path

    if ITEM_DATA not in _virtual(model, "mimeTypes")():
        return None
    indexes = sorted({index for index in indexes if index.isValid() and index.model() is model}, key=_path)
    if not indexes:
        return None
    rows = {}
    for index in indexes:
        rows.setdefault(_path(index.parent()) + ((index.row(), 0),), {})[index.column()] = _virtual(model, "itemData")(index)
    records = list(rows.values())
    wire = []
    for row in records:
        cells = {}
        for column, roles in row.items():
            encoded = {}
            for role, value in roles.items():
                try:
                    encoded[int(role)] = _encode(value)
                except (TypeError, RecursionError):
                    continue
            cells[column] = encoded
        wire.append(cells)
    mime = QMimeData()
    mime.setData(ITEM_DATA, json.dumps({"version": 1, "rows": wire}, separators=(",", ":")).encode())
    mime._kestrel_model_records = (bytes(mime.data(ITEM_DATA)), records)
    return mime


def read_mime(mime):
    if mime is None or not mime.hasFormat(ITEM_DATA):
        return None
    raw = bytes(mime.data(ITEM_DATA))
    local = getattr(mime, "_kestrel_model_records", None)
    if local is not None and raw == local[0]:
        return local[1]
    try:
        document = json.loads(raw)
        if not isinstance(document, dict) or document.get("version") != 1:
            return None
        rows = document["rows"]
        if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) and row for row in rows):
            return None
        records = [{int(column): {int(role): _decode(value) for role, value in roles.items()}
                    for column, roles in row.items()} for row in rows]
        if any(column < 0 for row in records for column in row):
            return None
        return records
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError, binascii.Error):
        return None
