"""Deterministic JSON and JSONL serialisation.

Every JSON document this project writes uses ``sort_keys=True``, two-space indentation,
UTF-8, LF line endings and one trailing newline. JSONL lines use sorted keys and compact
separators (``","`` and ``":"``) so that a line has exactly one byte encoding; the capture
digest in :mod:`wpcmask.capture.container` depends on that.
"""
import json


def dumps(obj):
    """Return the canonical pretty JSON text for ``obj`` (with trailing newline)."""
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def dumps_line(obj):
    """Return one canonical JSONL line for ``obj`` (no trailing newline)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def write_json(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(dumps(obj))


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
