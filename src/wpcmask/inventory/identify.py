"""``inventory identify``: identify a local ROM set by the content of its files.

The input is a ZIP file or a directory. Every member is hashed (size, CRC32, SHA-1) and the
digests are matched against the program chips of each catalogue ROM set, position by
position, in catalogue chip order. File names, ZIP names and directory names are never used
to decide anything; they only appear in the report to say which member satisfied which chip.

Statuses:

* ``full-match``: the input holds exactly one complete program image (every program chip
  present, in the catalogue's chip order), no program chip of any other program image, and
  exactly one ROM set with that image remains after narrowing by supporting chips.
* ``conflicting``: more than one distinct program image is complete; or one complete image
  plus program chips of another image; or several ROM sets share the complete image and
  supporting chips do not decide.
* ``partial``: no ROM set is fully matched, but some program chips match; or a program
  chip has no recorded digest (``unverifiable``).
* ``unknown``: no program chip of any catalogue ROM set matches.

Supporting chips (sound and others) only choose between ROM sets that share one program
image; they never choose between program images.

An input that cannot be read completely (a corrupt, encrypted or unsupported ZIP member, an
unreadable file) is refused with :class:`InputError` and nothing is identified, because an
unread member could be a program chip.

Nothing is read from or written to the catalogue. Nothing about the input is stored.
"""
import binascii
import hashlib
import os
import zipfile
import zlib

from . import jsonutil

STATUS_EXIT = {"full-match": 0, "conflicting": 3, "partial": 4, "unknown": 5}
CHUNK = 1 << 20
# Errors a ZIP archive or one of its members can raise while it is opened or read.
_READ_ERRORS = (zipfile.BadZipFile, zipfile.LargeZipFile, zlib.error, RuntimeError, EOFError,
                NotImplementedError, OSError, ValueError)


class InputError(ValueError):
    """The input cannot be read completely; nothing is identified."""


def _describe(exc):
    """Short description of a read error without local paths."""
    kind = type(exc).__name__
    if type(exc).__module__ not in ("builtins", "__builtin__"):
        kind = "%s.%s" % (type(exc).__module__, kind)
    if isinstance(exc, OSError):
        return "%s: %s" % (kind, exc.strerror) if getattr(exc, "strerror", None) else kind
    text = str(exc).splitlines()[0] if str(exc) else ""
    return "%s: %s" % (kind, text) if text else kind


def _digest_stream(stream):
    sha1 = hashlib.sha1()
    crc = 0
    size = 0
    while True:
        block = stream.read(CHUNK)
        if not block:
            break
        sha1.update(block)
        crc = binascii.crc32(block, crc)
        size += len(block)
    return {"size": size, "crc32": "%08x" % (crc & 0xFFFFFFFF), "sha1": sha1.hexdigest()}


def hash_members(path):
    """Return a list of {member, size, crc32, sha1} for a ZIP file or a directory, sorted by member.

    Raises :class:`InputError` when any member cannot be read in full.
    """
    members = []
    if os.path.isdir(path):
        for base, dirs, files in os.walk(path):
            dirs.sort()
            for name in sorted(files):
                full = os.path.join(base, name)
                if os.path.islink(full) or not os.path.isfile(full):
                    continue
                member = os.path.relpath(full, path).replace(os.sep, "/")
                try:
                    with open(full, "rb") as handle:
                        record = _digest_stream(handle)
                except OSError as exc:
                    raise InputError("file %r in the input directory cannot be read (%s); nothing was identified"
                                     % (member, _describe(exc)))
                record["member"] = member
                members.append(record)
    elif zipfile.is_zipfile(path):
        try:
            archive = zipfile.ZipFile(path)
        except _READ_ERRORS as exc:
            raise InputError("input is not a readable ZIP file (%s); nothing was identified" % _describe(exc))
        with archive:
            for info in archive.infolist():
                if info.filename.endswith("/"):
                    continue
                try:
                    with archive.open(info) as handle:
                        record = _digest_stream(handle)
                except _READ_ERRORS as exc:
                    raise InputError("ZIP member %r cannot be read (%s); nothing was identified"
                                     % (info.filename, _describe(exc)))
                record["member"] = info.filename
                members.append(record)
    else:
        raise InputError("input must be a ZIP file or a directory")
    members.sort(key=lambda m: m["member"])
    return members


class Catalogue(object):
    def __init__(self, romsets, supporting_sets):
        self.romsets = romsets
        self.supporting = dict((s["supporting_chip_set_id"], s["chips"]) for s in supporting_sets)

    def supporting_chips(self, romset):
        key = romset.get("supporting_chip_set")
        return self.supporting.get(key, []) if key else []


def load_catalogue(catalogue_dir):
    path = os.path.join(catalogue_dir, "romsets.json")
    if not os.path.isfile(path):
        raise ValueError("romsets.json not found in the catalogue directory")
    document = jsonutil.read_json(path)
    return Catalogue(document["items"], document.get("supporting_chip_sets", []))


def _has_digest(chip):
    return bool(chip.get("crc32")) and bool(chip.get("sha1"))


def _match_chip(chip, members, by_sha1, by_crc):
    """Return (state, satisfied_by, diagnostics) for one catalogue chip."""
    if not _has_digest(chip):
        return "unverifiable", [], [{"kind": "no-recorded-digest", "status": chip.get("status")}]
    diagnostics = []
    exact = []
    for member in by_sha1.get(chip["sha1"], []):
        if member["crc32"] == chip["crc32"] and member["size"] == chip["size"]:
            exact.append(member["member"])
        elif member["size"] != chip["size"]:
            diagnostics.append({"kind": "size-mismatch", "member": member["member"], "member_size": member["size"],
                                "catalogue_size": chip["size"]})
        else:
            diagnostics.append({"kind": "digest-conflict", "member": member["member"],
                                "detail": "SHA-1 matches but CRC32 differs"})
    for member in by_crc.get(chip["crc32"], []):
        if member["sha1"] == chip["sha1"]:
            continue
        if member["size"] == chip["size"]:
            diagnostics.append({"kind": "digest-conflict", "member": member["member"],
                                "detail": "size and CRC32 match but SHA-1 differs"})
        else:
            diagnostics.append({"kind": "size-mismatch", "member": member["member"], "member_size": member["size"],
                                "catalogue_size": chip["size"], "detail": "CRC32 matches, SHA-1 differs"})
    if exact:
        return "present", sorted(exact), diagnostics
    return "missing", [], diagnostics


def _evaluate(romset, chips, members, by_sha1, by_crc, kind):
    positions = []
    for index, chip in enumerate(chips):
        state, satisfied_by, diagnostics = _match_chip(chip, members, by_sha1, by_crc)
        entry = {"position": index, "kind": kind, "catalogue_name": chip.get("name"), "size": chip.get("size"),
                 "crc32": chip.get("crc32"), "sha1": chip.get("sha1"), "state": state, "satisfied_by": satisfied_by}
        if diagnostics:
            entry["diagnostics"] = diagnostics
        positions.append(entry)
    return positions


def identify(catalogue, members):
    by_sha1 = {}
    by_crc = {}
    for member in members:
        by_sha1.setdefault(member["sha1"], []).append(member)
        by_crc.setdefault(member["crc32"], []).append(member)
    candidates = []
    for romset in catalogue.romsets:
        program = _evaluate(romset, romset["program_chips"], members, by_sha1, by_crc, "program")
        touched = [p for p in program if p["state"] == "present" or p.get("diagnostics") and
                   any(d["kind"] != "no-recorded-digest" for d in p["diagnostics"])]
        if not touched:
            continue
        present = sum(1 for p in program if p["state"] == "present")
        unverifiable = sum(1 for p in program if p["state"] == "unverifiable")
        supporting = _evaluate(romset, catalogue.supporting_chips(romset), members, by_sha1, by_crc, "supporting")
        candidates.append({
            "romset_id": romset["romset_id"],
            "revision_id": romset.get("revision_id"),
            "title_id": romset.get("title_id"),
            "program_image_id": romset.get("program_image_id"),
            "program_chips": program,
            "program_present": present,
            "program_total": len(program),
            "program_unverifiable": unverifiable,
            "supporting_chips": supporting,
            "supporting_present": sum(1 for p in supporting if p["state"] == "present"),
            "supporting_total": len(supporting),
            "complete": present == len(program) and len(program) > 0,
        })
    candidates.sort(key=lambda c: (-c["program_present"], c["romset_id"]))
    result = {"status": "unknown", "match": None, "candidates": candidates, "notes": [], "complete_images": []}
    _decide(result, candidates)
    used = set()
    for candidate in candidates:
        for position in candidate["program_chips"] + candidate["supporting_chips"]:
            used.update(position["satisfied_by"])
    result["unmatched_members"] = [m for m in members if m["member"] not in used]
    result["members"] = members
    return result


def _image_key(candidate):
    """Program image identity of a candidate, from its ordered program chip digests."""
    return tuple((p["size"], p["crc32"], p["sha1"]) for p in candidate["program_chips"])


def _program_members(candidate):
    used = set()
    for position in candidate["program_chips"]:
        used.update(position["satisfied_by"])
    return used


def _decide(result, candidates):
    full = [c for c in candidates if c["complete"]]
    if not full:
        if candidates:
            result["status"] = "partial"
        return
    images = {}
    for candidate in full:
        images.setdefault(_image_key(candidate), []).append(candidate)
    ordered = sorted(images.values(), key=lambda group: sorted(c["romset_id"] for c in group))
    result["complete_images"] = [
        {"program_image_id": group[0]["program_image_id"], "romsets": sorted(c["romset_id"] for c in group)}
        for group in ordered]
    if len(images) > 1:
        result["status"] = "conflicting"
        result["notes"].append("%d distinct program images are complete in the input (%s); identification does "
                               "not choose between program images" % (
                                   len(images), ", ".join(str(i["program_image_id"]) for i in result["complete_images"])))
        return
    group = ordered[0]
    image_members = set()
    for candidate in group:
        image_members.update(_program_members(candidate))
    foreign = set()
    foreign_sets = set()
    for candidate in candidates:
        if _image_key(candidate) == _image_key(group[0]):
            continue
        extra = _program_members(candidate) - image_members
        if extra:
            foreign.update(extra)
            foreign_sets.add(candidate["romset_id"])
    if foreign:
        result["status"] = "conflicting"
        result["notes"].append("one program image is complete, but the input also holds program chips of other "
                               "program images (%s, matching %s); identification does not choose" % (
                                   ", ".join(sorted(foreign)), ", ".join(sorted(foreign_sets))))
        return
    if len(group) == 1:
        result["status"] = "full-match"
        result["match"] = group[0]["romset_id"]
        return
    complete_support = [c for c in group if c["supporting_total"] and c["supporting_present"] == c["supporting_total"]]
    if len(complete_support) == 1:
        result["status"] = "full-match"
        result["match"] = complete_support[0]["romset_id"]
        result["notes"].append("%d ROM sets share this program image (%s); only %s also has every supporting chip "
                               "present" % (len(group), group[0]["program_image_id"], complete_support[0]["romset_id"]))
    else:
        result["status"] = "conflicting"
        result["notes"].append("%d ROM sets share this program image (%s); supporting chips do not decide" % (
            len(group), group[0]["program_image_id"]))


def identify_path(catalogue_dir, path):
    catalogue = load_catalogue(catalogue_dir)
    members = hash_members(path)
    result = identify(catalogue, members)
    result["input_kind"] = "directory" if os.path.isdir(path) else "zip"
    result["rule"] = "content digests only; file and archive names are not used to decide"
    return result
