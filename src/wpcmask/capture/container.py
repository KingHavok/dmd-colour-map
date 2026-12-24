"""``wpc-capture/0.1``: this project's own JSONL capture container (contract C3).

One JSON object per line, UTF-8, LF line endings, keys sorted, compact separators
(see :mod:`wpcmask.jsonio`). Lines, in order:

1. Header (exactly one, first)::

     {"type": "header", "schema": "wpc-capture/0.1", "capture_id": str,
      "representation": str,          # what the frames were captured as, e.g. "pinmame-dmd-txt/v1"
      "width": 128, "height": 32,
      "plane_encoding": "hex-lsb0-rows16",
      "planes": [{"id": str, "description": str}, ...],
      "timebase": {"unit": "us"|"ms"|"ns"|"opaque-tick"|"none", "note": str},
      "repeats_preserved": bool,      # false when the source drops unchanged fields
      "source": {...}, "provenance": {...},
      "conversions": [{"plane": str, "from": str, "rule": str}, ...],
      optional "title_id", "revision_id", "romset_id": str, "conditions": {str: str}}

   Every header field is type-checked as in ``schemas/capture-container.schema.json``; a
   failure is a fatal ``bad-header``. A ``revision_id`` must be a catalogue revision ID
   (``<title_id>@<release>``, with ``~<set>`` when two sets share a label) or a lowercase
   synthetic ID, as :func:`wpcmask.capture.identity.declare` requires. A ``capture_id`` of the form ``"sha256:<hex>"`` is a
   content-bound ID (see :mod:`wpcmask.capture.identity`) and must equal
   ``"sha256:" + source.sha256``. ``provenance.kind`` (``synthetic``, ``emulated`` or
   ``physical``) is the evidence kind. ``provenance.source_integrity``, written when an
   adapter capture is converted, records what the source reader excluded; windows listed
   there under ``windows_not_in_frames`` (for example a truncated final frame) are reported
   again as incomplete windows when the container is read.

2. Frames and declared gaps, in capture order::

     {"type": "frame", "seq": int, "t": int|null, "planes": {plane_id: hex|null}}
     {"type": "gap", "reason": str}

   ``seq`` must increase. A jump (``seq > previous + 1``) is a sequence gap; a ``gap`` line
   is a declared gap. Both become segment boundaries. Each plane is 1024 lowercase hex digits
   (512 bytes, interchange layout: 16 bytes per row, pixel (x, y) = bit x % 8 of byte
   16 * y + x // 8). ``null`` marks a plane unavailable for that field (an incomplete window).
   ``t`` is required unless the timebase unit is ``none`` and must never decrease.

3. End marker (exactly one, last)::

     {"type": "end", "frames": int, "gaps": int, "sha256": hex, "header_sha256": hex}

   ``sha256`` is SHA-256 of the UTF-8 bytes of every frame and gap line, each followed by
   ``\\n``, in file order. ``header_sha256`` is SHA-256 of the header line plus ``\\n``.

A capture missing its end marker, with a digest or count mismatch, malformed lines, bad plane
data, non-increasing ``seq`` or decreasing ``t`` is rejected.
"""
import hashlib
import json
import os
import re

from wpcmask import jsonio
from wpcmask import records as rec
from wpcmask.capture import identity
from wpcmask.capture.model import Capture, Frame, IntegrityReport

SCHEMA = "wpc-capture/0.1"
PLANE_ENCODING = "hex-lsb0-rows16"
TIME_UNITS = ("ms", "none", "ns", "opaque-tick", "us")
HEADER_REQUIRED = ("capture_id", "conversions", "height", "plane_encoding", "planes", "provenance",
                   "repeats_preserved", "representation", "schema", "source", "timebase", "type", "width")
HEADER_OPTIONAL = ("conditions", "revision_id", "romset_id", "title_id")
FRAME_KEYS = ("planes", "seq", "t", "type")
GAP_KEYS = ("reason", "type")
END_KEYS = ("frames", "gaps", "header_sha256", "sha256", "type")
HEX_RE = re.compile(r"^[0-9a-f]*\Z")
PLANE_BYTES = 512


def plane_to_hex(plane):
    if plane is None:
        return None
    if len(plane) != PLANE_BYTES:
        raise ValueError("plane must be %d bytes" % PLANE_BYTES)
    return bytes(plane).hex()


def make_header(capture_id, representation, planes, timebase_unit, repeats_preserved, source,
                provenance, conversions, timebase_note="", extra=None):
    header = {
        "type": "header", "schema": SCHEMA, "capture_id": capture_id,
        "representation": representation, "width": 128, "height": 32,
        "plane_encoding": PLANE_ENCODING, "planes": planes,
        "timebase": {"unit": timebase_unit, "note": timebase_note},
        "repeats_preserved": repeats_preserved, "source": source, "provenance": provenance,
        "conversions": conversions,
    }
    for key, value in sorted((extra or {}).items()):
        if key not in HEADER_OPTIONAL:
            raise ValueError("unknown optional header key %r" % key)
        header[key] = value
    return header


def render(header, frames, gaps_before=()):
    """Return container text. ``frames``: iterable of (seq, t, {plane_id: bytes|None}).

    ``gaps_before``: positions before which a declared gap line is written.
    """
    gaps_before = set(gaps_before)
    header_line = jsonio.dumps_line(header)
    body = []
    count = 0
    gap_lines = 0
    for position, (seq, t, planes) in enumerate(frames):
        if position in gaps_before:
            body.append(jsonio.dumps_line({"type": "gap", "reason": "declared"}))
            gap_lines += 1
        body.append(jsonio.dumps_line({"type": "frame", "seq": seq, "t": t,
                                       "planes": {k: plane_to_hex(v) for k, v in planes.items()}}))
        count += 1
    digest = hashlib.sha256("".join(line + "\n" for line in body).encode("utf-8")).hexdigest()
    end = {"type": "end", "frames": count, "gaps": gap_lines,
           "sha256": digest,
           "header_sha256": hashlib.sha256((header_line + "\n").encode("utf-8")).hexdigest()}
    return header_line + "\n" + "".join(line + "\n" for line in body) + jsonio.dumps_line(end) + "\n"


def write(path, header, frames, gaps_before=()):
    jsonio.write_text(path, render(header, frames, gaps_before))


def source_integrity(integrity):
    """What a source reader excluded, in a form a container header can carry.

    Windows whose ``plane`` is ``None`` (whole fields, e.g. a truncated final frame) cannot be
    represented by frame lines, so they are listed under ``windows_not_in_frames``; per-plane
    windows survive as ``null`` planes and are found again by the reader.
    """
    return {
        "reader": integrity["reader_format"],
        "status": integrity["status"],
        "frames": integrity["frames"],
        "excluded": integrity["counts"]["excluded"],
        "warning": integrity["counts"]["warning"],
        "issues_by_code": dict(integrity["counts"]["issues_by_code"]),
        "windows_not_in_frames": [{"kind": w["kind"], "position": w["position"], "note": w.get("note")}
                                  for w in integrity["incomplete_windows"] if w.get("plane") is None],
    }


def capture_to_text(capture):
    """Serialise a :class:`Capture` (e.g. from an adapter) as a container, keeping its gaps.

    For a capture read by an adapter, the source reader's integrity summary is copied into
    ``provenance.source_integrity`` so that excluded windows are not silently lost.
    """
    gaps = [g["before_position"] for g in capture.integrity["gaps"] if g["kind"] == "declared-gap"]
    header = capture.header
    if capture.integrity.get("reader_format") != SCHEMA:
        header = dict(header)
        provenance = dict(header.get("provenance") or {})
        provenance["source_integrity"] = source_integrity(capture.integrity)
        header["provenance"] = provenance
    return render(header, ((f.seq, f.t, f.planes) for f in capture.frames), gaps)


def _nonempty(value):
    return isinstance(value, str) and value != ""


def _header_type_errors(header):
    """Type problems in header fields (mirrors the schema's header definition)."""
    errors = []
    for key in ("capture_id", "representation"):
        if not _nonempty(header[key]):
            errors.append("%s must be a non-empty string" % key)
    for key in HEADER_OPTIONAL:
        if key == "conditions" or key not in header:
            continue
        if not _nonempty(header[key]):
            errors.append("%s must be a non-empty string" % key)
    revision = header.get("revision_id")
    if _nonempty(revision) and not (rec.REVISION_RE.match(revision) or rec.ID_RE.match(revision)):
        errors.append("revision_id must be a catalogue revision ID ('<title_id>@<release>', optionally "
                      "'~<set>') or a lowercase synthetic ID")
    if "conditions" in header:
        conditions = header["conditions"]
        if not isinstance(conditions, dict) or not all(isinstance(v, str) for v in conditions.values()):
            errors.append("conditions must be an object of strings")
    for key in ("source", "provenance"):
        if not isinstance(header[key], dict):
            errors.append("%s must be an object" % key)
    conversions = header["conversions"]
    if not isinstance(conversions, list) or not all(isinstance(c, dict) for c in conversions):
        errors.append("conversions must be a list of objects")
    timebase = header["timebase"]
    if isinstance(timebase, dict) and "note" in timebase and not isinstance(timebase["note"], str):
        errors.append("timebase.note must be a string")
    planes = header["planes"]
    if isinstance(planes, list):
        for plane in planes:
            if isinstance(plane, dict) and "description" in plane and not isinstance(plane["description"], str):
                errors.append("plane descriptions must be strings")
                break
    capture_id = header["capture_id"]
    if isinstance(capture_id, str) and capture_id.startswith(identity.DIGEST_PREFIX):
        source = header["source"] if isinstance(header["source"], dict) else {}
        if capture_id != identity.content_id(str(source.get("sha256"))):
            errors.append("content-bound capture_id must equal 'sha256:' + source.sha256")
    provenance = header["provenance"] if isinstance(header["provenance"], dict) else {}
    if "kind" in provenance and provenance["kind"] not in identity.KINDS:
        errors.append("provenance.kind must be one of %s" % ", ".join(identity.KINDS))
    if "source_integrity" in provenance and _source_windows(provenance) is None:
        errors.append("provenance.source_integrity.windows_not_in_frames must list {kind, position, note}")
    return errors


def _source_windows(provenance):
    """Windows a source reader excluded before conversion, or ``None`` when malformed."""
    info = provenance.get("source_integrity")
    if not isinstance(info, dict):
        return None
    windows = info.get("windows_not_in_frames", [])
    if not isinstance(windows, list):
        return None
    for window in windows:
        if not (isinstance(window, dict) and set(window) == {"kind", "position", "note"}
                and _nonempty(window["kind"]) and type(window["position"]) is int and window["position"] >= 0
                and (window["note"] is None or isinstance(window["note"], str))):
            return None
    return windows


def _check_header(report, header):
    if not isinstance(header, dict) or header.get("type") != "header":
        report.issue("missing-header", "fatal", "line 1", "first line must be the header")
        return None
    if header.get("schema") != SCHEMA:
        report.issue("unknown-schema", "fatal", "line 1", "schema must be %r" % SCHEMA)
        return None
    ok = True
    for key in HEADER_REQUIRED:
        if key not in header:
            report.issue("header-missing-key", "fatal", "line 1", "header needs %r" % key)
            ok = False
    for key in sorted(header):
        if key not in HEADER_REQUIRED and key not in HEADER_OPTIONAL:
            report.issue("header-unknown-key", "fatal", "line 1", "unknown header key %r" % key)
            ok = False
    if not ok:
        return None
    if header["width"] != 128 or header["height"] != 32:
        report.issue("bad-dimensions", "fatal", "line 1", "only 128x32 is supported")
        ok = False
    if header["plane_encoding"] != PLANE_ENCODING:
        report.issue("unknown-plane-encoding", "fatal", "line 1", "plane_encoding must be %r" % PLANE_ENCODING)
        ok = False
    planes = header["planes"]
    ids = [p.get("id") for p in planes if isinstance(p, dict)] if isinstance(planes, list) else []
    if not ids or len(ids) != len(planes) or len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids):
        report.issue("bad-planes", "fatal", "line 1", "planes must be a list of objects with unique ids")
        ok = False
    timebase = header["timebase"]
    if not isinstance(timebase, dict) or timebase.get("unit") not in TIME_UNITS:
        report.issue("bad-timebase", "fatal", "line 1", "timebase.unit must be one of %s" % ", ".join(TIME_UNITS))
        ok = False
    if type(header["repeats_preserved"]) is not bool:
        report.issue("bad-header", "fatal", "line 1", "repeats_preserved must be true or false")
        ok = False
    for problem in _header_type_errors(header):
        report.issue("bad-header", "fatal", "line 1", problem)
        ok = False
    return ids if ok else None


def _decode_plane(report, where, value):
    if value is None:
        return None, True
    if not isinstance(value, str) or len(value) != 2 * PLANE_BYTES:
        report.issue("bad-plane-length", "fatal", where, "plane must be %d hex digits" % (2 * PLANE_BYTES))
        return None, False
    if not HEX_RE.match(value):
        report.issue("bad-plane-chars", "fatal", where, "plane must be lowercase hex")
        return None, False
    return bytes.fromhex(value), True


def read_text(text, source_name=None):
    """Parse container text into a :class:`Capture` with a full integrity report."""
    report = IntegrityReport(SCHEMA, source_name)
    report.check("end-marker", "failed")
    report.check("digest", "failed")
    report.check("frame-count", "failed")
    frames = []
    header = {}
    complete_final_line = text.endswith("\n")
    lines = text.split("\n")
    if complete_final_line:
        lines.pop()
    if "\r" in text:
        report.issue("carriage-return", "fatal", "file", "lines must end with LF only")
    if not lines or lines == [""]:
        report.issue("empty", "fatal", "file", "no content")
        return Capture(header, frames, report.render(0))
    parsed = []
    for number, line in enumerate(lines, 1):
        try:
            obj = json.loads(line)
        except ValueError:
            last = number == len(lines)
            code = "truncated-last-line" if last and not complete_final_line else "bad-json"
            report.issue(code, "fatal", "line %d" % number, "line is not valid JSON")
            obj = None
        if obj is not None and not isinstance(obj, dict):
            report.issue("bad-line", "fatal", "line %d" % number, "line must be a JSON object")
            obj = None
        parsed.append((number, line, obj))
    if parsed and not complete_final_line:
        report.issue("missing-final-newline", "fatal", "line %d" % len(lines), "file does not end with LF")
    header_obj = parsed[0][2]
    plane_ids = _check_header(report, header_obj)
    if plane_ids is not None:
        header = header_obj
    time_unit = header.get("timebase", {}).get("unit") if header else None
    body = []
    end = None
    previous_seq = None
    previous_t = None
    pending_gap = False
    for number, line, obj in parsed[1:]:
        where = "line %d" % number
        if end is not None:
            report.issue("content-after-end", "fatal", where, "content after the end marker")
            continue
        if obj is None:
            continue
        kind = obj.get("type")
        if kind == "end":
            end = (number, obj)
            continue
        if kind == "gap":
            body.append(line)
            if sorted(obj) != sorted(GAP_KEYS) or not isinstance(obj.get("reason"), str):
                report.issue("bad-gap", "fatal", where, "gap line needs exactly type and reason")
            report.gap(len(frames), "declared-gap", None, obj.get("reason"))
            pending_gap = True
            continue
        if kind != "frame":
            report.issue("unknown-line-type", "fatal", where, "unknown line type %r" % (kind,))
            continue
        body.append(line)
        if sorted(obj) != sorted(FRAME_KEYS):
            report.issue("bad-frame", "fatal", where, "frame needs exactly %s" % ", ".join(FRAME_KEYS))
            continue
        seq, t, planes = obj["seq"], obj["t"], obj["planes"]
        if type(seq) is not int or seq < 0:
            report.issue("bad-seq", "fatal", where, "seq must be a non-negative integer")
            continue
        if previous_seq is not None:
            if seq <= previous_seq:
                report.issue("seq-not-increasing", "fatal", where, "seq %d after %d" % (seq, previous_seq))
            elif seq > previous_seq + 1:
                report.gap(len(frames), "seq-gap", seq - previous_seq - 1, None)
        previous_seq = seq
        if t is None:
            if time_unit not in (None, "none"):
                report.issue("missing-timestamp", "fatal", where, "t is required for this timebase")
        elif type(t) is not int:
            report.issue("bad-timestamp", "fatal", where, "t must be an integer or null")
            t = None
        elif previous_t is not None and t < previous_t:
            report.issue("timestamp-backwards", "fatal", where, "t %d after %d" % (t, previous_t))
        if type(t) is int:
            previous_t = t
        if plane_ids is None or not isinstance(planes, dict) or sorted(planes) != sorted(plane_ids):
            report.issue("bad-frame-planes", "fatal", where, "frame planes must match the header planes")
            continue
        decoded = {}
        position = len(frames)
        for pid in plane_ids:
            data, ok = _decode_plane(report, "%s plane %s" % (where, pid), planes[pid])
            if ok and data is None:
                report.incomplete_window("plane-unavailable", position, pid, "plane recorded as null")
            decoded[pid] = data
        frames.append(Frame(seq, t, decoded))
        pending_gap = False
    if pending_gap:
        report.issue("trailing-gap", "warning", "end", "declared gap after the last frame")
    if header:
        for window in _source_windows(header["provenance"]) or []:
            report.incomplete_window(window["kind"], window["position"], None,
                                     "excluded by the source reader before conversion"
                                     + (": %s" % window["note"] if window["note"] else ""))
    if end is None:
        report.issue("missing-end-marker", "fatal", "end", "no end marker: capture may be truncated")
    else:
        number, obj = end
        report.check("end-marker", "passed" if sorted(obj) == sorted(END_KEYS) else "failed")
        if sorted(obj) != sorted(END_KEYS):
            report.issue("bad-end-marker", "fatal", "line %d" % number, "end marker needs %s" % ", ".join(END_KEYS))
        digest = hashlib.sha256("".join(line + "\n" for line in body).encode("utf-8")).hexdigest()
        if obj.get("sha256") == digest:
            report.check("digest", "passed")
        else:
            report.issue("digest-mismatch", "fatal", "line %d" % number, "frame-line SHA-256 does not match")
        header_digest = hashlib.sha256((parsed[0][1] + "\n").encode("utf-8")).hexdigest()
        if obj.get("header_sha256") != header_digest:
            report.issue("header-digest-mismatch", "fatal", "line %d" % number, "header SHA-256 does not match")
        declared = sum(1 for g in report.gaps if g["kind"] == "declared-gap")
        if obj.get("gaps") != declared:
            report.issue("gap-count-mismatch", "fatal", "line %d" % number,
                         "end marker says %r gaps, found %d" % (obj.get("gaps"), declared))
        if obj.get("frames") == len(frames):
            report.check("frame-count", "passed")
        else:
            report.issue("frame-count-mismatch", "fatal", "line %d" % number,
                         "end marker says %r frames, found %d" % (obj.get("frames"), len(frames)))
    report.facts["frames_read"] = len(frames)
    return Capture(header, frames, report.render(len(frames)))


def read(path):
    with open(path, "rb") as handle:
        raw = handle.read()
    name = os.path.basename(path)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        report = IntegrityReport(SCHEMA, name)
        report.issue("not-utf8", "fatal", "file", "file is not UTF-8")
        return Capture({}, [], report.render(0))
    return read_text(text, name)
