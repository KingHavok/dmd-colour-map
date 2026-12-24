"""Trigger codes for a masked 128x32 picture, as two open-source colourising runtimes compute them.

Both are standard CRC-32 values. What goes in differs:

* **Serum** (libserum ``calc_crc32``): one byte per kept dot holding its level, row by row. Hidden dots
  are left out. In *shape mode* every lit dot counts as 1. A Serum comparison mask marks the dots to
  **ignore**, the inverse of the kept dots used here.
* **PIN2DMD style** ``.pal``/``.vni`` files (dmd-extensions ``FrameUtil.ChecksumWithMask``): one bit
  plane, eight dots to a byte with the leftmost dot in the lowest bit; hidden dots are zero. Plane 0
  is the low bit of the level and plane 1 the high bit. Its masks mark the dots to **keep**.

Read from libserum 37e43f13 and dmd-extensions ee10a3e5 (v3.0.0) on 2026-12-22. libserum 3.0.0 (244096ec) does the same. On 2026-12-24 the values
were compared with the released libserum 3.0.0 and with the PIN2DMD editor of June 2023, and none differed. They have not been compared
with a real display. A picture that comes out blank on a plane
(:data:`BLANK_PLANE`) must never be used as a trigger there.
"""
import zlib

from . import find

BLANK_PLANE = 0xB2AA7578


def levels(pic):
    raw = pic.to_bytes(find.FRAME_BYTES, "little")
    return [raw[i >> 2] >> 2 * (i & 3) & 3 for i in range(find.DOTS)]


def serum(pic, dots, shape=False):
    keep = dots.to_bytes(find.FRAME_BYTES, "little")
    chosen = bytes(v for i, v in enumerate(levels(pic)) if keep[i >> 2] >> 2 * (i & 3) & 1)
    return zlib.crc32(chosen.translate(bytes([0, 1, 1, 1]) + bytes(range(4, 256))) if shape else chosen) & 0xFFFFFFFF


def plane(pic, dots, number):
    masked = pic >> number & dots
    out = 0
    for i in range(0, find.DOTS):
        out |= (masked >> 2 * i & 1) << i
    return zlib.crc32(out.to_bytes(512, "little")) & 0xFFFFFFFF
