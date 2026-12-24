"""Check a file of masks that someone sent in, before it goes into ``contributed/``. Its README shows the format.

This checks only that the file is complete and makes sense, not that the masks work.
"""
import datetime
import json
import os
import re

FORMAT = "contributed-masks/1"
CODES = ("serum", "serum_shape", "plane0", "plane1", "plane2", "plane3")      # planes 2 and 3: games with 16 shades
TEXT = ("game", "maker", "by", "how")


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _fields(row, needed, more, where):
    """Problems with the names of the fields of ``row``."""
    if not isinstance(row, dict):
        return ["%s: should be a set of named fields" % where]
    return ["%s: %s is missing" % (where, k) for k in needed if k not in row] + ["%s: %s is not a field of this format" % (where, k) for k in sorted(set(row) - set(needed) - set(more))]


def check(data):
    """What is wrong with the file, in plain words; nothing if it can go in."""
    wrong = _fields(data, ("format", "display", "date", "agreed", "masks") + TEXT, (), "the file")
    if wrong:
        return wrong
    if data["format"] != FORMAT:
        wrong.append("format: should be %s" % FORMAT)
    wrong += ["%s: should say something" % k for k in TEXT if not _text(data[k])]
    if data["agreed"] is not True:
        wrong.append("agreed: must be true, see What you agree to in CONTRIBUTING.md")
    try:
        if datetime.datetime.strptime(data["date"], "%Y-%m-%d").strftime("%Y-%m-%d") != data["date"]:
            raise ValueError
    except (TypeError, ValueError):
        wrong.append("date: should be a day such as 2026-12-24")
    size = data["display"]
    if not (isinstance(size, list) and len(size) == 2 and all(_whole(n) and n > 0 for n in size)):
        return wrong + ["display: should be width and height in dots, such as [128, 32]"]
    if not (isinstance(data["masks"], list) and data["masks"]):
        return wrong + ["masks: there is none"]
    seen = set()
    for j, mask in enumerate(data["masks"], 1):
        where = "mask %s" % (mask["id"] if isinstance(mask, dict) and _text(mask.get("id")) else "number %d" % j)
        bad = _fields(mask, ("id", "keep", "screens"), (), where)
        if bad:
            wrong += bad
            continue
        if not _text(mask["id"]):
            wrong.append("%s: id should be a short name such as A1" % where)
        elif mask["id"] in seen:
            wrong.append("%s: this id is there twice" % where)
        else:
            seen.add(mask["id"])
        keep = mask["keep"] if isinstance(mask["keep"], list) else []
        if not keep:
            wrong.append("%s: keep has no rectangle" % where)
        for r in keep:
            if not (isinstance(r, list) and len(r) == 4 and all(_whole(n) for n in r) and 0 <= r[0] < r[2] <= size[0] and 0 <= r[1] < r[3] <= size[1]):
                wrong.append("%s: %s is no [left, top, right, bottom] on a display of %d x %d" % (where, json.dumps(r), size[0], size[1]))
        screens = mask["screens"] if isinstance(mask["screens"], list) else []
        if not screens:
            wrong.append("%s: no screen is named" % where)
        for screen in screens:
            bad = _fields(screen, ("name", "versions"), ("codes", "note"), where + ", a screen")
            if bad:
                wrong += bad
                continue
            if not _text(screen["name"]):
                wrong.append("%s: a screen has no name" % where)
            if not (isinstance(screen["versions"], list) and screen["versions"] and all(_text(v) for v in screen["versions"])):
                wrong.append("%s: versions should list the ROM versions, such as [\"1.03\"]" % where)
            if "note" in screen and not _text(screen["note"]):
                wrong.append("%s: an empty note can be left out" % where)
            codes = screen.get("codes", {})
            if not (isinstance(codes, dict) and all(k in CODES and isinstance(v, str) and re.match(r"[0-9A-F]{8}\Z", v) for k, v in codes.items())):
                wrong.append("%s: codes should be 8 characters, 0 to 9 and A to F, under %s" % (where, ", ".join(CODES)))
    return wrong


def _once(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("a field is there twice")
    return out


def check_file(path):
    """The same for a file, with its name."""
    wrong = [] if re.match(r"[a-z0-9]+(-[a-z0-9]+)*\.json\Z", os.path.basename(path)) else ["the file's name: only small letters, digits and hyphens, then .json"]
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if text.startswith("\ufeff"):
            raise ValueError("save it as plain UTF-8, without a BOM (byte order mark)")
        data = json.loads(text, object_pairs_hook=_once)
    except (OSError, ValueError, RecursionError) as problem:
        return wrong + ["the file cannot be read: %s" % problem]
    return wrong + check(data)
