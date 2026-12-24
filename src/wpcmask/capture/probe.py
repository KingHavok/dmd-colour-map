"""Adapter for ``wpc-lab-probe/v1`` (``probe.bin``) files from the previous lab's emulator probe.

Layout (contract C3), little-endian:

* header: 4 x uint32 ``n_shots, n_events, lost_shots, lost_events``;
* ``n_shots`` records of 1432 bytes: uint64 ``emulated_us``, uint64 ``host_ns``, uint32
  ``page``, uint32 ``rows``, uint8[512] ``image`` (page snapshot taken when row 0 is
  scanned), uint8[512] ``shadow`` (row-timed reconstruction; ``rows`` rows filled),
  uint8[384] ``ram`` (game-specific diagnostics, ignored and never copied);
* ``n_events`` records of 24 bytes: uint64 ``us``, uint32 ``kind``, ``value``, ``row``, ``pc``.

The file is valid only if its length is exactly ``16 + 1432 * n_shots + 24 * n_events``, both
lost counters are 0 and ``n_shots`` is within the probe's capacity. Otherwise it is rejected.
Capacity is a property of the capture build, not of the format: the previous lab's build holds
12000 shots (the default), and a build that holds more states its capacity in its run records,
which callers pass as ``capacity``. ``n_shots`` equal to the capacity is reported as a warning
(``at-capacity``): the run may have been cut short there. A shot whose shadow has fewer than 32 rows keeps its ``page`` plane but its
``shadow`` plane is unavailable (an incomplete window, counted).

Planes: ``page`` (from ``image``) and ``shadow``, 1 bit per pixel, copied byte for byte. The
adapter assumes the bytes already use the interchange layout (bit ``x % 8`` of byte
``16 * y + x // 8``); :func:`wpcmask.capture.compare.compare_packing` measures that assumption
against a text dump of the same run instead of taking it on trust.

Every shot is kept, so repeated fields are preserved. The format has no sequence numbers or
digest; lost-counter and exact-length checks stand in for them.

Identity. The capture ID defaults to ``"sha256:"`` + the SHA-256 of the file (every probe file
is called ``probe.bin``, so a file name identifies nothing), and the evidence kind to the
format default ``emulated``. Title, revision and ROM set must be declared explicitly.
"""
import hashlib
import os
import struct

from wpcmask.capture import identity
from wpcmask.capture.model import Capture, Frame, IntegrityReport

REPRESENTATION = "wpc-lab-probe/v1"
HEADER = struct.Struct("<4I")
SHOT = struct.Struct("<QQII512s512s384s")
EVENT = struct.Struct("<QIIII")
CAPACITY = 12000  # default: the previous lab's build
assert SHOT.size == 1432 and EVENT.size == 24


def header_for(capture_id, source_name, digest):
    return {
        "type": "header", "schema": "wpc-capture/0.1", "capture_id": capture_id,
        "representation": REPRESENTATION, "width": 128, "height": 32,
        "plane_encoding": "hex-lsb0-rows16",
        "planes": [
            {"id": "page", "description": "DMD page snapshot when row 0 is scanned"},
            {"id": "shadow", "description": "row-timed reconstruction; null unless all 32 rows filled"},
        ],
        "timebase": {"unit": "us", "note": "emulated_us field (emulated time)"},
        "repeats_preserved": True,
        "source": {"format": REPRESENTATION, "file": source_name, "sha256": digest},
        "provenance": identity.adapter_provenance("wpcmask.capture.probe"),
        "conversions": [
            {"plane": "page", "from": "image", "rule": "bytes copied unchanged; interchange packing assumed, see compare-packing"},
            {"plane": "shadow", "from": "shadow", "rule": "bytes copied unchanged; interchange packing assumed, see compare-packing"},
        ],
    }


def render(shots, events=(), lost_shots=0, lost_events=0, n_shots=None, n_events=None):
    """Build probe bytes (for synthetic tests). ``shots``: (us, host_ns, page, rows, image, shadow)."""
    shots = list(shots)
    events = list(events)
    out = [HEADER.pack(len(shots) if n_shots is None else n_shots,
                       len(events) if n_events is None else n_events, lost_shots, lost_events)]
    for us, host, page, rows, image, shadow in shots:
        out.append(SHOT.pack(us, host, page, rows, bytes(image), bytes(shadow), bytes(384)))
    for event in events:
        out.append(EVENT.pack(*event))
    return b"".join(out)


def parse(data, source_name=None, capture_id=None, capacity=CAPACITY):
    report = IntegrityReport(REPRESENTATION, source_name)
    report.check("sequence-numbers", "not-applicable")
    report.check("end-marker", "not-applicable")
    report.check("digest", "not-applicable")
    digest = hashlib.sha256(data).hexdigest()
    frames = []
    header = header_for(capture_id or identity.content_id(digest), source_name, digest)
    report.facts["file_bytes"] = len(data)
    report.facts["sha256"] = digest
    if len(data) < HEADER.size:
        report.issue("truncated-header", "fatal", "byte 0", "file shorter than the 16-byte header")
        report.check("exact-length", "failed")
        return Capture(header, frames, report.render(0))
    n_shots, n_events, lost_shots, lost_events = HEADER.unpack_from(data, 0)
    report.facts.update({"n_shots": n_shots, "n_events": n_events,
                         "lost_shots": lost_shots, "lost_events": lost_events})
    expected = HEADER.size + SHOT.size * n_shots + EVENT.size * n_events
    report.facts["expected_bytes"] = expected
    if len(data) != expected:
        report.issue("length-mismatch", "fatal", "file",
                     "file has %d bytes, header implies %d" % (len(data), expected))
        report.check("exact-length", "failed")
    else:
        report.check("exact-length", "passed")
    if lost_shots or lost_events:
        report.issue("lost-records", "fatal", "header",
                     "probe lost %d shots and %d events" % (lost_shots, lost_events))
        report.check("lost-counters", "failed")
    else:
        report.check("lost-counters", "passed")
    if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
        raise ValueError("probe capacity must be a positive integer, got %r" % (capacity,))
    report.facts["capacity"] = capacity
    if n_shots > capacity:
        report.issue("over-capacity", "fatal", "header", "n_shots %d exceeds capacity %d" % (n_shots, capacity))
    elif n_shots == capacity:
        report.issue("at-capacity", "warning", "header",
                     "n_shots equals capacity %d: the run may have been cut short there" % capacity)
    available = min(n_shots, (len(data) - HEADER.size) // SHOT.size)
    previous_us = previous_host = None
    repeated_us = host_backwards = partial = 0
    for index in range(available):
        us, host, page, rows, image, shadow, _ram = SHOT.unpack_from(data, HEADER.size + SHOT.size * index)
        where = "shot %d" % index
        if page > 15:
            report.issue("bad-page", "fatal", where, "page %d outside 0..15" % page)
        if rows > 32:
            report.issue("bad-rows", "fatal", where, "rows %d outside 0..32" % rows)
        if previous_us is not None:
            if us < previous_us:
                report.issue("timestamp-backwards", "fatal", where, "emulated_us %d after %d" % (us, previous_us))
            elif us == previous_us:
                repeated_us += 1
        if previous_host is not None and host < previous_host:
            host_backwards += 1
        previous_us, previous_host = us, host
        planes = {"page": image, "shadow": shadow if rows == 32 else None}
        if rows != 32:
            partial += 1
            report.incomplete_window("incomplete-shadow", index, "shadow", "shadow has %d of 32 rows" % rows)
        frames.append(Frame(index, us, planes))
    if available < n_shots:
        report.issue("truncated-shots", "fatal", "file", "only %d of %d shots present" % (available, n_shots))
    if repeated_us:
        report.issue("repeated-timestamp", "warning", "file", "%d shots repeat their predecessor's emulated_us" % repeated_us)
    if host_backwards:
        report.issue("host-clock-backwards", "warning", "file", "host_ns decreased %d times" % host_backwards)
    events_offset = HEADER.size + SHOT.size * n_shots
    kinds = {}
    previous_event = None
    event_backwards = 0
    if len(data) == expected:
        for index in range(n_events):
            us, kind, _value, _row, _pc = EVENT.unpack_from(data, events_offset + EVENT.size * index)
            kinds[str(kind)] = kinds.get(str(kind), 0) + 1
            if previous_event is not None and us < previous_event:
                event_backwards += 1
            previous_event = us
    if event_backwards:
        report.issue("event-time-backwards", "warning", "events", "event time decreased %d times" % event_backwards)
    report.check("timestamps-monotonic", "failed" if report.by_code.get("timestamp-backwards") else "passed")
    report.facts["event_kinds"] = dict(sorted(kinds.items()))
    report.facts["shots_with_partial_shadow"] = partial
    if frames:
        report.facts["first_us"] = frames[0].t
        report.facts["last_us"] = frames[-1].t
    return Capture(header, frames, report.render(len(frames)))


def read(path, capture_id=None, capacity=CAPACITY):
    with open(path, "rb") as handle:
        data = handle.read()
    return parse(data, os.path.basename(path), capture_id, capacity)
