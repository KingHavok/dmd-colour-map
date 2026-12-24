"""Validator for ``wpc-labels/0.1`` label files (contract C4).

Field indices are 0-based positions in the capture's field sequence (positions of the frames
actually present, so a sequence gap lies between two positions). Entry and start indices are
inclusive, exit and end indices exclusive. The trigger window is
``[first_safe_field, last_acceptable_start_field]`` inclusive, and an episode must satisfy::

    0 <= entry_field <= first_safe_field <= last_acceptable_start_field < exit_field

Negative and unknown intervals need ``0 <= start_field < end_field``. Episode IDs are unique
across episodes and negatives. When ``field_count`` is given every index must fit inside it.

Binding (:func:`check_binding`). A label file applies to exactly one capture: its
``capture_id`` must equal the capture header's ``capture_id`` and its ``representation`` must
equal the header's ``representation`` (what the frames were captured as, e.g.
``pinmame-dmd-txt/v1``; not the container format). Adapter captures have content-bound IDs
(``"sha256:"`` + file digest, see :mod:`wpcmask.capture.identity`), so labels written for one
run can never be scored against another run with the same file name.
"""
SCHEMA = "wpc-labels/0.1"
REQUIRED = ("capture_id", "episodes", "labeller", "negatives", "representation", "reviewed_by",
            "schema", "unknown")
EPISODE_REQUIRED = ("confidence", "eligible", "entry_field", "episode_id", "exit_field",
                    "first_safe_field", "last_acceptable_start_field", "layout_id", "scene_id",
                    "variation")
NEGATIVE_REQUIRED = ("actual_scene_id", "confusable_with", "end_field", "episode_id", "start_field")
UNKNOWN_REQUIRED = ("end_field", "note", "start_field")
CONFIDENCE = ("high", "low", "medium")


def _int(value):
    return type(value) is int


def _str(value):
    return isinstance(value, str) and value != ""


def check_labels(labels, field_count=None):
    """Return ``{"valid": bool, "errors": [...]}`` for a label document."""
    errors = []

    def err(path, message):
        errors.append({"path": path, "message": message})

    if not isinstance(labels, dict):
        err("", "labels must be a JSON object")
        return {"valid": False, "errors": errors}
    if labels.get("schema") != SCHEMA:
        err("schema", "unknown schema %r" % (labels.get("schema"),))
        return {"valid": False, "errors": errors}
    for key in sorted(labels):
        if key not in REQUIRED:
            err(key, "unknown key")
    for key in REQUIRED:
        if key not in labels:
            err(key, "missing")
    if errors:
        return {"valid": False, "errors": errors}
    for key in ("capture_id", "representation", "labeller"):
        if not _str(labels[key]):
            err(key, "must be a non-empty string")
    if labels["reviewed_by"] is not None and not _str(labels["reviewed_by"]):
        err("reviewed_by", "must be null or a non-empty string")
    ids = set()

    def check_bound(path, value):
        if field_count is not None and value > field_count:
            err(path, "index %d beyond capture length %d" % (value, field_count))

    for group, required in (("episodes", EPISODE_REQUIRED), ("negatives", NEGATIVE_REQUIRED),
                            ("unknown", UNKNOWN_REQUIRED)):
        items = labels[group]
        if not isinstance(items, list):
            err(group, "must be a list")
            continue
        for index, item in enumerate(items):
            path = "%s[%d]" % (group, index)
            if not isinstance(item, dict):
                err(path, "must be an object")
                continue
            if sorted(item) != sorted(required):
                err(path, "keys must be exactly %s" % ", ".join(required))
                continue
            ints = [k for k in required if k.endswith("_field")]
            if not all(_int(item[k]) and item[k] >= 0 for k in ints):
                err(path, "field indices must be non-negative integers")
                continue
            if "episode_id" in item:
                if not _str(item["episode_id"]):
                    err(path, "episode_id must be a non-empty string")
                elif item["episode_id"] in ids:
                    err(path, "duplicate episode_id %r" % item["episode_id"])
                ids.add(item["episode_id"])
            if group == "episodes":
                if not (item["entry_field"] <= item["first_safe_field"] <= item["last_acceptable_start_field"]
                        < item["exit_field"]):
                    err(path, "need entry <= first_safe <= last_acceptable_start < exit")
                if not _str(item["scene_id"]):
                    err(path, "scene_id must be a non-empty string")
                if item["layout_id"] is not None and not _str(item["layout_id"]):
                    err(path, "layout_id must be null or a non-empty string")
                if item["confidence"] not in CONFIDENCE:
                    err(path, "confidence must be high, medium or low")
                if type(item["eligible"]) is not bool:
                    err(path, "eligible must be true or false")
                if not isinstance(item["variation"], dict):
                    err(path, "variation must be an object")
                check_bound(path, item["exit_field"])
            else:
                if not item["start_field"] < item["end_field"]:
                    err(path, "need start_field < end_field")
                check_bound(path, item["end_field"])
                if group == "negatives":
                    if not _str(item["actual_scene_id"]):
                        err(path, "actual_scene_id must be a non-empty string")
                    confusable = item["confusable_with"]
                    if not isinstance(confusable, list) or not all(_str(s) for s in confusable):
                        err(path, "confusable_with must be a list of scene IDs")
                elif not isinstance(item["note"], str):
                    err(path, "note must be a string")
    return {"valid": not errors, "errors": errors}


def check_binding(labels, header):
    """Return binding errors (``[{"path", "message"}]``) between a label file and a capture header."""
    errors = []
    header = header if isinstance(header, dict) else {}
    if not isinstance(labels, dict):
        return [{"path": "", "message": "labels must be a JSON object"}]
    if labels.get("capture_id") != header.get("capture_id"):
        errors.append({"path": "capture_id", "message": "labels name capture %r, capture is %r"
                       % (labels.get("capture_id"), header.get("capture_id"))})
    if labels.get("representation") != header.get("representation"):
        errors.append({"path": "representation", "message": "labels are for representation %r, capture is %r"
                       % (labels.get("representation"), header.get("representation"))})
    return errors
