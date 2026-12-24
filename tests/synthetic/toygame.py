"""A small made-up game: recordings with screen numbers, for testing the mask finder without any real game.

Every caption is a patch of random dots, so nothing here resembles a real display.
"""
import os
import random
import struct

from wpcmask import find as F

CONF = {"common": {"not_screens": [0, 170, 255], "nobody": [0, 170, 255], "sequences": [4]},
        "games": {"toy": {"title": "Toy", "alike": [[2, 3]], "weights": {"31": 2},
                          "versions": [{"set": "toy", "revision_id": "toy@1", "revision": "1"}]},
                  "toy_b": {"title": "Toy", "alike": [[2, 3]], "weights": {"33": 2},
                            "versions": [{"set": "toy_b", "revision_id": "toy@2", "revision": "2"}]},
                  # both versions; the second has the award numbers two higher
                  "toys": {"title": "Toy", "alike": [[2, 3]], "weights": {"31": 2},
                           "versions": [{"set": "toy", "revision_id": "toy@1", "revision": "1"},
                                        {"set": "toy_b", "revision_id": "toy@2", "revision": "2",
                                         "numbers": [[1, 9, 1], [12, 23, 10], [33, 33, 31], [40, 49, 40]]}]}}}
NAMES = {"2": {"name": "Score", "kind": "score"}, "3": {"name": "Score, second", "kind": "score"}, "10": {"name": "Award", "kind": "award", "note": "A value below"}}


def patch(seed, x, y, w, h, level=3):
    """A fixed block of random dots."""
    rng, out = random.Random(seed), 0
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            if rng.random() < 0.6:
                out |= level << 2 * (yy * F.WIDTH + xx)
    return out


def number(rng, x, y, digits=5):
    """A changing value: digits drawn from ten fixed blocks."""
    return sum(patch(1000 + rng.randrange(10), 0, 0, 5, 7) << 2 * (y * F.WIDTH + x + 6 * d) for d in range(digits))


BORDER = patch(7, 0, 0, 128, 2, 1)
BUSY = range(40, 50)


def picture(rng, screen, scene=0, version=0):
    if screen in (2, 3):
        return number(rng, 40, 6) | patch(20, 4, 25, 24, 6) | number(rng, 90, 25, 1)
    if screen == 10:
        return patch(100, 20, 3, 60, 9) | number(rng, 40, 20)
    if screen == 11:
        return BORDER | patch(110, 20, 5, 50, 9) | number(rng, 40, 20)
    if screen == 12:     # the same border as 11, another caption
        return BORDER | patch(120, 60, 5, 50, 9) | number(rng, 40, 20)
    if screen in (13, 14):     # a large picture in common, a small word apart
        return patch(130, 4, 3, 80, 14, 1) | patch(131 + screen, 96, 6, 12, 7) | number(rng, 40, 22, 3)
    if screen == 4:      # the attract sequence: a title, or the page of 15
        return patch(40, 30, 8, 60, 14) if scene else picture(rng, 15)
    if screen == 15:
        return patch(150, 8, 2, 100, 7) | number(rng, 60, 14)
    if screen == 17:     # drawn over the score, which stays up for some of the time
        return picture(rng, 2) if rng.random() < 0.25 else patch(170, 30, 4, 60, 14)
    if screen == 20:     # not one lit dot is the same in both versions
        return (patch(200, 10, 4, 60, 12) ^ F.full(F.rect(10, 4, 70, 16)) * version) | number(rng, 80, 4 if version else 20)
    if screen == 21:     # and here a large title each, but a small line in common
        return patch(210 + version, 10, 2, 90, 14) | patch(212, 4, 22, 40, 7) | number(rng, 80, 20)
    noise = rng.getrandbits(2 * F.DOTS)
    if screen in (18, 19):   # the same word at another brightness, so a single bit plane cannot tell them apart; 18 has a second word at times
        return patch(180, 4, 3, 60, 10, 1 if screen == 18 else 3) | (patch(181, 70, 3, 40, 10) if screen == 18 and scene else noise & F.full(F.rect(70, 3, 110, 13)))
    if screen == 16:     # nothing of its own: a border that others have, and a moving picture
        return BORDER | noise & ~F.full(F.rect(0, 0, 128, 2))
    if screen >= 40:     # a small word in a busy picture: each of these needs a mask to itself
        x, y = 4 + 24 * (screen % 5), 3 + 14 * (screen % 2)
        return noise & ~F.full(F.rect(x, y, x + 16, y + 10)) | patch(screen, x, y, 16, 10)
    return patch(310 + scene, 10 + 30 * scene, 4, 50, 10, 2) | number(rng, 60, 22, 3)    # 31: two scenes


def recording(seed, shift=0):
    """About a minute of play. The number changes up to 0.3 s before the picture does. ``shift`` moves the award numbers, as in
    the second version, which also has other captions on 20 and 21."""
    rng, tick, out = random.Random(seed), 1000, []
    old, before, up = 0, 255, 0
    order = [2, 10, 3, 11, 2, 12, 3, 31, 2, 31, 255, 2] + [13, 14, 15, 4, 4, 16, 17, 17, 18, 18, 19, 20, 21] + list(BUSY)
    rng.shuffle(order)
    for screen in order:
        shown = screen + shift if 10 <= screen < 40 else screen
        start, scene = tick, rng.randrange(2)
        out.append((tick, old, shown, before, 0))
        tick += rng.choice((50, 150, 300))
        for _ in range(rng.randrange(3, 7)):
            up = old if screen == 255 else picture(rng, screen, scene, int(shift > 0))
            out.append((tick, up, shown, before, min(65535, tick - start)))
            tick += rng.randrange(200, 500)
        old, before = up, shown
    return b"".join(struct.pack("<I1024sBBH", t, p.to_bytes(F.FRAME_BYTES, "little"), n, b, a) for t, p, n, b, a in out)


def write(folder, seeds, shift=0):
    os.makedirs(folder, exist_ok=True)
    for s in seeds:
        with open(os.path.join(folder, "play-%04d.bin" % s), "wb") as f:
            f.write(recording(s, shift))
    return folder


def text_dump(records):
    """The same pictures as a PinMAME text dump."""
    out = []
    for tick, raw, _, _, _ in records:
        out.append("0x%08x" % tick)
        for y in range(F.HEIGHT):
            row = raw[32 * y:32 * y + 32]
            out.append("".join(str(b >> 2 * k & 3) for b in row for k in range(4)))
        out.append("")
    return "\n".join(out) + "\n"
