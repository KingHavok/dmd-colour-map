"""Builders for original synthetic test data. Nothing here comes from a game, ROM or capture."""
import copy

from wpcmask import geometry as geo
from wpcmask import targets as tg
from wpcmask.capture import container

LSB0 = "reference-binary-lsb0-crc32-v1"
MSB0 = "reference-binary-msb0-crc32-v1"

FIXTURE = {
    "schema": "wpc-detection/0.1",
    "id": "fixture.two-dots.v1",
    "kind": "synthetic",
    "title_id": "fixture",
    "revision_ids": ["fixture-v1"],
    "conditions": ["synthetic-only"],
    "scene_id": "fixture.indicator",
    "layout_id": "two-dots",
    "geometry": {"width": 128, "height": 32, "keep_spans": [[0, 0, 1], [0, 7, 8]]},
    "target": LSB0,
    "plane": "binary",
    "keys_hex": ["f688171d"],
    "evidence": {"status": "synthetic-only", "report_id": "fixture-test-1"},
}

REAL = {
    "schema": "wpc-detection/0.1",
    "id": "example-title.score.v1",
    "kind": "candidate",
    "title_id": "example-title",
    "revision_ids": ["example-title@1.0"],
    "romset_ids": ["pinmame:example_10"],
    "conditions": ["pricing:coin", "language:english"],
    "excluded_conditions": ["pricing:free-play"],
    "scene_id": "example-title.live-score",
    "layout_id": "one-player",
    "geometry": {"width": 128, "height": 32, "keep_spans": [[30, 0, 128], [31, 0, 128]]},
    "target": LSB0,
    "plane": "binary",
    "keys_hex": ["0123abcd"],
    "capture_representation": "pinmame-dmd-txt/v1",
    "trigger_role": "scene-entry",
    "retrigger": "allowed",
    "target_build": "reference replay (this toolkit)",
    "adapter_version": "wpcmask 0.1.0.dev0",
    "plane_numbering": "lit plane of the text-dump adapter",
    "dependencies": [],
    "alternatives": [],
    "confusers": [{"scene_id": "example-title.bonus", "result": "untested"}],
    "review_status": "unreviewed",
    "record_version": 1,
    "supersedes": None,
    "provenance_id": "prov-example-1",
    "evidence": {"status": "experimental", "report_id": "report-example", "report_version": "1"},
}


def record(base=None, **changes):
    """Deep copy of ``base`` (default: the handover fixture) with top-level ``changes``."""
    out = copy.deepcopy(FIXTURE if base is None else base)
    for key, value in changes.items():
        if value is _DELETE:
            out.pop(key, None)
        else:
            out[key] = value
    return out


_DELETE = object()
DELETE = _DELETE


def plane(pixels=()):
    """512-byte interchange plane with the given ``(x, y)`` pixels lit."""
    return geo.pack_pixels(pixels)


def first_byte(value):
    return bytes([value]) + bytes(511)


def key(plane_bytes, geometry, target_id=LSB0):
    return tg.get(target_id).key_for_geometry(plane_bytes, geometry)


def detector(record_id, scene_id, geometry, keys, target_id=LSB0, plane_id="binary", **extra):
    out = record(id=record_id, scene_id=scene_id, geometry=geometry, keys_hex=list(keys),
                 target=target_id, plane=plane_id)
    out.update(extra)
    return out


def capture_text(fields, plane_ids=("binary",), unit="ms", step=100, gaps_before=(), seqs=None,
                 revision_id="fixture-v1", capture_id="synthetic.test", times=None, kind="synthetic",
                 representation="synthetic/binary", title_id=None, romset_id=None, repeats_preserved=True):
    """Container text. ``fields``: list of planes (one plane id) or dicts of plane id -> bytes.

    ``kind`` is the declared evidence kind (``None`` leaves it out). Even with another kind or
    representation the content is still original synthetic test data.
    """
    extra = {}
    for key, value in (("revision_id", revision_id), ("title_id", title_id), ("romset_id", romset_id)):
        if value:
            extra[key] = value
    header = container.make_header(
        capture_id, representation, [{"id": p, "description": "synthetic"} for p in plane_ids],
        unit, repeats_preserved, {"generator": "tests"}, {"kind": kind} if kind else {}, [],
        extra=extra or None)
    frames = []
    for position, field in enumerate(fields):
        planes = field if isinstance(field, dict) else {plane_ids[0]: field}
        seq = position if seqs is None else seqs[position]
        t = (times[position] if times is not None else 1000 + step * position) if unit != "none" else None
        frames.append((seq, t, planes))
    return container.render(header, frames, gaps_before)


def capture(fields, **kwargs):
    return container.read_text(capture_text(fields, **kwargs), "synthetic")
