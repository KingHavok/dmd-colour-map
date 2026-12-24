"""Original synthetic test material, generated deterministically.

``interop`` builds the asymmetric interoperability recording from BRIEF section 6: individual
corner dots, byte-boundary dots (x = 7/8, 15/16, 119/120, 127) on included and excluded rows,
a changing counter drawn with this project's own 4x6 glyph set, independent changes of the
``bit0`` and ``bit1`` planes, one repeated field, and variants that change exactly one
included dot and exactly one excluded dot. It is written as ``wpc-capture/0.1`` and as
``pinmame-dmd-txt/v1`` (which drops the repeated field, as that format does), plus
``expected.json`` with keys for every field, plane and registered target under the
documented interop mask.

Display levels follow the text-dump convention: 0-3, ``lit`` = level > 0, ``bit0`` =
level & 1, ``bit1`` = (level >> 1) & 1. Timestamps are a declared synthetic clock in
milliseconds (``t = 1000 + 20 * seq``); the text dump stores the same numbers as ticks.

Nothing here is derived from any game, ROM, capture or third-party artwork.
"""
import hashlib
import os

from wpcmask import geometry as geo
from wpcmask import jsonio
from wpcmask import targets as tg
from wpcmask.capture import container, pinmame_txt

GLYPH_SET = "interop-glyphs-4x6-v1"
# Original 4x6 digit glyphs ('#' lit). The zero carries a diagonal so it cannot pass for O.
GLYPHS = {
    "0": (".##.", "#..#", "#.##", "##.#", "#..#", ".##."),
    "1": ("..#.", ".##.", "..#.", "..#.", "..#.", ".###"),
    "2": ("###.", "...#", "..#.", ".#..", "#...", "####"),
    "3": ("###.", "...#", ".##.", "...#", "...#", "###."),
    "4": ("#..#", "#..#", "####", "...#", "...#", "...#"),
    "5": ("####", "#...", "###.", "...#", "...#", "###."),
    "6": (".##.", "#...", "###.", "#..#", "#..#", ".##."),
    "7": ("####", "...#", "..#.", "..#.", ".#..", ".#.."),
    "8": (".##.", "#..#", ".##.", "#..#", "#..#", ".##."),
    "9": (".##.", "#..#", "#..#", ".###", "...#", ".##."),
}
GLYPH_W, GLYPH_H = 4, 6

BOUNDARY_X = (7, 8, 15, 16, 119, 120, 127)
CORNERS = (("tl", 0, 0), ("tr", 127, 0), ("bl", 0, 31), ("br", 127, 31))
MARKER = [(x, 2) for x in range(2, 8)] + [(2, 3), (2, 4), (3, 4), (4, 4), (5, 4), (2, 5), (2, 6), (2, 7)]
COUNTER_XY = (100, 12)
PATCH = [(x, y) for y in (20, 21) for x in range(40, 48)]
INCLUDED_DOT = (9, 8)
EXCLUDED_DOT = (64, 16)

# The documented interop mask: boundary and corner dots on the first and last rows, the
# orientation-marker box, and the plane patch. The counter area and rows 1..30 outside the
# marker box and patch are excluded.
_EDGE = [[0, 1], [7, 9], [15, 17], [119, 121], [127, 128]]
INTEROP_MASK = {
    "width": 128, "height": 32,
    "keep_spans": ([[0, a, b] for a, b in _EDGE]
                   + [[y, 2, 10] for y in range(2, 9)]
                   + [[y, 40, 48] for y in (20, 21)]
                   + [[31, a, b] for a, b in _EDGE]),
}
CAPTURE_NAME = "interop.capture.jsonl"
TEXT_NAME = "interop.dmd.txt"
EXPECTED_NAME = "expected.json"
CAPTURE_ID = "synthetic.interop.v1"


def blank_levels():
    return [bytearray(b"0" * 128) for _ in range(32)]


def put(levels, x, y, level):
    levels[y][x] = 48 + level


def draw_text(levels, text, x, y, level):
    for index, char in enumerate(text):
        glyph = GLYPHS[char]
        for gy, row in enumerate(glyph):
            for gx, cell in enumerate(row):
                if cell == "#":
                    put(levels, x + index * (GLYPH_W + 1) + gx, y + gy, level)


def _base(counter, patch_level=1):
    levels = blank_levels()
    for x, y in MARKER:
        put(levels, x, y, 3)
    draw_text(levels, "%03d" % counter, COUNTER_XY[0], COUNTER_XY[1], 1)
    for x, y in PATCH:
        put(levels, x, y, patch_level)
    return levels


def interop_fields():
    """Return ``[(label, levels, reference_label)]``; levels are 32 bytearrays of digits.

    ``reference_label`` names the field each variant is compared with (``None`` for base).
    """
    fields = [("base", _base(0), None)]
    for name, x, y in CORNERS:
        levels = _base(0)
        put(levels, x, y, 3)
        fields.append(("corner-%s" % name, levels, "base"))
    for row, label in ((0, "top-boundary"), (31, "last-row-boundary"), (1, "excluded-boundary")):
        for x in BOUNDARY_X:
            levels = _base(0)
            put(levels, x, row, 3)
            fields.append(("%s-x%d" % (label, x), levels, "base"))
    for counter in range(1, 13):
        fields.append(("counter-%03d" % counter, _base(counter), "base"))
    fields.append(("repeat-of-counter-012", _base(12), "counter-012"))
    reference = "repeat-of-counter-012"
    for level in (3, 2, 0, 1):
        label = "patch-level-%d" % level
        fields.append((label, _base(12, level), reference))
        reference = label
    levels = _base(12)
    put(levels, INCLUDED_DOT[0], INCLUDED_DOT[1], 3)
    fields.append(("included-dot", levels, "patch-level-1"))
    levels = _base(12)
    put(levels, EXCLUDED_DOT[0], EXCLUDED_DOT[1], 3)
    fields.append(("excluded-dot", levels, "patch-level-1"))
    return fields


def levels_to_planes(levels):
    return pinmame_txt.rows_to_planes([bytes(row) for row in levels])


def _changes(reference, current, mask_pixels):
    """Pixels whose level differs, split by mask membership, and per-plane changed pixels."""
    out = {"included_pixels": 0, "excluded_pixels": 0, "lit": 0, "bit0": 0, "bit1": 0}
    for y in range(32):
        for x in range(128):
            a, b = reference[y][x] - 48, current[y][x] - 48
            if a == b:
                continue
            out["included_pixels" if (x, y) in mask_pixels else "excluded_pixels"] += 1
            out["lit"] += (a > 0) != (b > 0)
            out["bit0"] += (a & 1) != (b & 1)
            out["bit1"] += (a >> 1 & 1) != (b >> 1 & 1)
    return out


def build_interop():
    """Return ``(capture_text, dump_text, expected)``; all deterministic."""
    fields = interop_fields()
    mask_pixels = geo.unpack_pixels(geo.pack_geometry(INTEROP_MASK))
    header = container.make_header(
        CAPTURE_ID, "synthetic/levels-0-3",
        [{"id": pid, "description": "derived: %s" % rule} for pid, _, rule in pinmame_txt.PLANES],
        "ms", True, {"generator": "wpcmask synth interop", "glyph_set": GLYPH_SET},
        {"kind": "synthetic", "note": "original generated content; no game, ROM or capture data"},
        [{"plane": pid, "from": "synthetic display level", "rule": rule} for pid, _, rule in pinmame_txt.PLANES],
        timebase_note="synthetic clock, t = 1000 + 20 * seq",
        extra={"title_id": "fixture", "revision_id": "fixture-v1"})
    frames = []
    dump_frames = []
    expected_fields = []
    masks = {tid: tg.REGISTRY[tid].mask_bytes(INTEROP_MASK) for tid in tg.ids()}
    previous_rows = None
    text_index = 0
    by_label = {}
    for seq, (label, levels, reference) in enumerate(fields):
        by_label[label] = levels
        t = 1000 + 20 * seq
        planes = levels_to_planes(levels)
        frames.append((seq, t, planes))
        rows = [bytes(row).decode("ascii") for row in levels]
        written = previous_rows is None or rows != previous_rows
        if written:
            dump_frames.append((t, rows))
        keys = {}
        for tid in tg.ids():
            target = tg.REGISTRY[tid]
            keys[tid] = {pid: target.key(planes[pid], masks[tid]) for pid in sorted(planes)}
        expected_fields.append({
            "seq": seq, "t": t, "label": label, "reference": reference,
            "text_dump_frame": text_index if written else None,
            "changes_from_reference": (_changes(by_label[reference], levels, mask_pixels)
                                       if reference else None),
            "keys": keys,
        })
        if written:
            text_index += 1
        previous_rows = rows
    base_keys = expected_fields[0]["keys"]
    for item in expected_fields:
        item["same_key_as_base"] = {tid: {pid: item["keys"][tid][pid] == base_keys[tid][pid]
                                          for pid in sorted(item["keys"][tid])} for tid in tg.ids()}
    capture_text = container.render(header, frames)
    dump_text = pinmame_txt.render(dump_frames)
    expected = {
        "schema": "wpc-synth-interop/1",
        "capture_id": CAPTURE_ID,
        "glyph_set": GLYPH_SET,
        "mask": {"geometry": INTEROP_MASK, "mask_id": geo.mask_id(INTEROP_MASK),
                 "description": "corner and byte-boundary dots on rows 0 and 31, marker box "
                                "x 2..9 y 2..8, plane patch x 40..47 y 20..21; counter excluded"},
        "files": {
            CAPTURE_NAME: hashlib.sha256(capture_text.encode("utf-8")).hexdigest(),
            TEXT_NAME: hashlib.sha256(dump_text.encode("ascii")).hexdigest(),
        },
        "fields": expected_fields,
        "text_dump_frames": len(dump_frames),
        "notes": [
            "Invented reference targets only; no claim about PIN2DMD, ColorPrism or any device.",
            "The text dump omits the repeated field because that format writes changes only.",
        ],
    }
    return capture_text, dump_text, expected


def write_interop(out_dir):
    if os.path.exists(out_dir) and not os.path.isdir(out_dir):
        raise ValueError("%s exists and is not a directory" % out_dir)
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    capture_text, dump_text, expected = build_interop()
    paths = {name: os.path.join(out_dir, name) for name in (CAPTURE_NAME, TEXT_NAME, EXPECTED_NAME)}
    jsonio.write_text(paths[CAPTURE_NAME], capture_text)
    with open(paths[TEXT_NAME], "w", encoding="ascii", newline="\n") as handle:
        handle.write(dump_text)
    jsonio.write_json(paths[EXPECTED_NAME], expected)
    return paths


def crc_collision(plane, geometry, target_id):
    """Return a plane that differs from ``plane`` only inside the mask yet has the same key.

    CRC-32 over fixed-length input is affine, so toggling a set of selected bits whose
    single-bit CRC contributions XOR to zero leaves the key unchanged. Needs >= 33 mask pixels.
    """
    target = tg.get(target_id)
    mask = target.mask_bytes(geometry)
    pixels = sorted(geo.unpack_pixels(geo.pack_geometry(geometry)), key=lambda p: (p[1], p[0]))
    zero = target.key_of_selected(bytes(target.nbytes))
    basis = {}
    for index, (x, y) in enumerate(pixels):
        single = geo.pack_pixels([(x, y)])
        vector = int(target.key(single, mask), 16) ^ int(zero, 16)
        combo = 1 << index
        for bit in range(31, -1, -1):
            if not vector >> bit & 1:
                continue
            if bit in basis:
                vector ^= basis[bit][0]
                combo ^= basis[bit][1]
            else:
                basis[bit] = (vector, combo)
                break
        if vector == 0:
            toggled = [pixels[i] for i in range(index + 1) if combo >> i & 1]
            delta = geo.pack_pixels(toggled)
            return bytes(a ^ b for a, b in zip(plane, delta))
    raise ValueError("mask too small to construct a collision")
