"""Adapter for ``pinmame-dmd-txt/v1``: text dumps from the previous lab's patched PinMAME.

Format (contract C3). Each frame is one line ``0x`` + 8 hex digits (a tick value; its unit is
not verified, so it is treated as an opaque monotonic counter), then 32 lines of exactly 128
decimal digits (display level per pixel, left to right; levels 0-3 observed), then one empty
line. Frames are written only when the display changes, so repeated fields are **not**
preserved, and the frames are brightness-composited.

Derived binary planes (lab-defined; not claimed equal to any device plane), packed in the
interchange layout: ``lit`` = level > 0, ``bit0`` = level & 1, ``bit1`` = (level >> 1) & 1.

Integrity checks: ASCII only, LF only, tick line form, row count, row length, row
characters, empty separator, non-decreasing ticks, truncated final frame. The format has no
sequence numbers, end marker or digest, so lost frames cannot be detected; those checks are
reported as ``not-applicable``. A truncated final frame is excluded and counted; any other
defect rejects the capture. Truncation means the file stops inside a frame whose lines so far
are valid, with an unterminated last line that is a prefix of a valid line (``0``, ``0x``,
``0x`` + up to 7 hex digits, or up to 128 level digits). Anything else after the last
complete frame is ``trailing-data`` and rejects the capture.

Identity. The capture ID defaults to ``"sha256:"`` + the SHA-256 of the file (see
:mod:`wpcmask.capture.identity`), and the evidence kind to the format default ``emulated``.
The format carries no title, revision or ROM set; those must be declared explicitly.
"""
import hashlib
import os
import re

from wpcmask.capture import identity
from wpcmask.capture.model import Capture, Frame, IntegrityReport

REPRESENTATION = "pinmame-dmd-txt/v1"
ROWS = 32
COLS = 128
TICK_RE = re.compile(rb"^0x[0-9a-fA-F]{8}\Z")
ROW_RE = re.compile(rb"^[0-9]{128}\Z")
# An unterminated final line counts as truncation only if it could be the start of a valid line.
TICK_PREFIX_RE = re.compile(rb"^0(x[0-9a-fA-F]{0,7})?\Z")
ROW_PREFIX_RE = re.compile(rb"^[0-9]{0,128}\Z")
PLANES = (
    ("lit", b"0111111111", "level > 0"),
    ("bit0", b"0101010101", "level & 1"),
    ("bit1", b"0011001100", "(level >> 1) & 1"),
)
_TABLES = [(pid, bytes.maketrans(b"0123456789", table)) for pid, table, _ in PLANES]


def row_to_bytes(row_bits):
    """``row_bits``: 128 ASCII '0'/'1' (x = 0 first). Returns 16 bytes, interchange layout."""
    return int(row_bits[::-1], 2).to_bytes(COLS // 8, "little")


def rows_to_planes(rows):
    """Convert 32 rows of ASCII level digits into ``{plane_id: 512 bytes}``."""
    planes = {}
    for pid, table in _TABLES:
        planes[pid] = b"".join(row_to_bytes(row.translate(table)) for row in rows)
    return planes


def planes_to_levels(bit0, bit1):
    """Inverse helper for writers: two interchange planes to 32 strings of level digits."""
    rows = []
    for y in range(ROWS):
        chars = []
        for x in range(COLS):
            index, mask = 16 * y + x // 8, 1 << (x % 8)
            chars.append(str((1 if bit0[index] & mask else 0) + (2 if bit1[index] & mask else 0)))
        rows.append("".join(chars))
    return rows


def render(frames):
    """Text for ``frames``: iterable of ``(tick, rows)`` with rows = 32 strings of 128 digits."""
    out = []
    for tick, rows in frames:
        if not 0 <= tick <= 0xFFFFFFFF or len(rows) != ROWS or any(len(r) != COLS for r in rows):
            raise ValueError("bad frame for %s" % REPRESENTATION)
        out.append("0x%08x\n" % tick)
        out.extend(r + "\n" for r in rows)
        out.append("\n")
    return "".join(out)


def header_for(capture_id, source_name, digest):
    return {
        "type": "header", "schema": "wpc-capture/0.1", "capture_id": capture_id,
        "representation": REPRESENTATION, "width": COLS, "height": ROWS,
        "plane_encoding": "hex-lsb0-rows16",
        "planes": [{"id": pid, "description": "derived: %s" % rule} for pid, _, rule in PLANES],
        "timebase": {"unit": "opaque-tick", "note": "tick unit not verified; treated as a monotonic counter"},
        "repeats_preserved": False,
        "source": {"format": REPRESENTATION, "file": source_name, "sha256": digest},
        "provenance": identity.adapter_provenance("wpcmask.capture.pinmame_txt"),
        "conversions": [{"plane": pid, "from": "decimal display level", "rule": rule}
                        for pid, _, rule in PLANES],
    }


def parse(data, source_name=None, capture_id=None):
    """Parse dump bytes into a :class:`Capture`."""
    report = IntegrityReport(REPRESENTATION, source_name)
    for name in ("sequence-numbers", "end-marker", "digest"):
        report.check(name, "not-applicable")
    digest = hashlib.sha256(data).hexdigest()
    frames = []
    levels = {}
    if b"\r" in data:
        report.issue("carriage-return", "fatal", "file", "lines must end with LF only")
    try:
        data.decode("ascii")
    except UnicodeDecodeError:
        report.issue("non-ascii", "fatal", "file", "file must be ASCII")
    if not data:
        report.issue("empty", "fatal", "file", "no content")
    complete = data.endswith(b"\n")
    lines = data.split(b"\n")
    if complete:
        lines.pop()
    n = len(lines) if data else 0
    i = 0
    previous_tick = None
    previous_rows = None
    repeated_ticks = unchanged = 0
    while i < n:
        where = "line %d" % (i + 1)
        if not TICK_RE.match(lines[i]):
            if i == n - 1 and not complete:
                if TICK_PREFIX_RE.match(lines[i]):
                    report.incomplete_window("truncated-last-frame", len(frames), None, "final tick line is incomplete")
                else:
                    report.issue("trailing-data", "fatal", where, "unterminated final line is not part of a frame")
                break
            report.issue("bad-tick-line", "fatal", where, "expected 0x + 8 hex digits")
            i += 1
            while i < n and not TICK_RE.match(lines[i]):
                i += 1
            continue
        tick = int(lines[i][2:], 16)
        rows = []
        j = i + 1
        while j < n and len(rows) < ROWS and lines[j] != b"" and not TICK_RE.match(lines[j]):
            rows.append(lines[j])
            j += 1
        position = len(frames)
        unterminated = j == n and not complete
        if len(rows) < ROWS or unterminated:
            if j == n:
                if _valid_partial(report, rows, i, unterminated):
                    report.incomplete_window("truncated-last-frame", position, None,
                                             "final frame has %d of %d rows%s" % (
                                                 len(rows), ROWS, ", last line unterminated" if unterminated else ""))
                break
            report.issue("short-frame", "fatal", where, "frame has %d of %d rows" % (len(rows), ROWS))
            i = j
            while i < n and not TICK_RE.match(lines[i]):
                i += 1
            continue
        bad = False
        for k, row in enumerate(rows):
            if len(row) != COLS:
                report.issue("bad-row-length", "fatal", "line %d" % (i + 2 + k), "row has %d characters" % len(row))
                bad = True
            elif not ROW_RE.match(row):
                report.issue("bad-row-chars", "fatal", "line %d" % (i + 2 + k), "row has non-digit characters")
                bad = True
        if j == n:
            report.issue("missing-final-separator", "warning", "end", "final frame lacks its empty line")
            i = j
        elif lines[j] == b"":
            i = j + 1
        else:
            report.issue("missing-separator", "fatal", "line %d" % (j + 1), "expected an empty line after 32 rows")
            bad = True
            i = j
            while i < n and not TICK_RE.match(lines[i]):
                i += 1
        if bad:
            continue
        if previous_tick is not None:
            if tick < previous_tick:
                report.issue("timestamp-backwards", "fatal", where, "tick 0x%08x after 0x%08x" % (tick, previous_tick))
            elif tick == previous_tick:
                repeated_ticks += 1
        if previous_rows == rows:
            unchanged += 1
        previous_tick, previous_rows = tick, rows
        for row in rows:
            for digit in set(row):
                levels[digit - 48] = True
        frames.append(Frame(position, tick, rows_to_planes(rows)))
    if repeated_ticks:
        report.issue("repeated-tick", "warning", "file", "%d frames share their predecessor's tick" % repeated_ticks)
    if unchanged:
        report.issue("unchanged-frame", "warning", "file",
                     "%d frames repeat their predecessor although the format writes changes only" % unchanged)
    unexpected = sorted(level for level in levels if level > 3)
    if unexpected:
        report.issue("unexpected-level", "warning", "file", "levels above 3 seen: %s" % unexpected)
    report.check("timestamps-monotonic", "failed" if report.by_code.get("timestamp-backwards") else "passed")
    report.facts["levels_seen"] = sorted(levels)
    report.facts["sha256"] = digest
    if frames:
        report.facts["first_tick"] = frames[0].t
        report.facts["last_tick"] = frames[-1].t
    header = header_for(capture_id or identity.content_id(digest), source_name, digest)
    return Capture(header, frames, report.render(len(frames)))


def _valid_partial(report, rows, tick_index, unterminated):
    """Check the rows of a truncated final frame. Complete rows must be valid; an unterminated
    last row must be a prefix of a valid row. Problems are fatal; returns True if none."""
    ok = True
    for k, row in enumerate(rows):
        where = "line %d" % (tick_index + 2 + k)
        if unterminated and k == len(rows) - 1:
            if not ROW_PREFIX_RE.match(row):
                report.issue("trailing-data", "fatal", where, "unterminated final line is not part of a row")
                ok = False
        elif len(row) != COLS:
            report.issue("bad-row-length", "fatal", where, "row has %d characters" % len(row))
            ok = False
        elif not ROW_RE.match(row):
            report.issue("bad-row-chars", "fatal", where, "row has non-digit characters")
            ok = False
    return ok


def read(path, capture_id=None):
    with open(path, "rb") as handle:
        data = handle.read()
    return parse(data, os.path.basename(path), capture_id)
