"""Find detection masks automatically from recordings of a 128x32, four-level display.

The question for every screen a game can show is: which part of the picture is always the same
while that screen is up, and never looks like that on any other screen? The steps are:

1. **Load** recordings and keep each distinct picture once, with how long it was shown, in which
   recordings, and (when the recording has it) the game's own number for the screen being shown.
2. **Layouts** (:func:`mine`). Within one screen number, look for rectangles whose content recurs
   across different recordings although scores, timers and animation change around it. A screen
   number can have several layouts.
3. **Stable area** (:meth:`Layout.settle`). Dots that never change while a layout is shown.
4. **Candidate masks** (:func:`candidates`). Rectangles inside the stable area, both the largest
   ones and ones drawn tightly around the lit dots.
5. **Exclusivity** (:class:`Search`). Look at every recorded picture through each candidate. A
   candidate is refused for a layout if any other screen looks the same through it.
6. **Shared bank** (:func:`choose_bank`). Pick few masks that together catch as many screens as possible.
7. **Triggers** (:func:`solve`). For each screen, the fewest masks and keys from the bank that catch it.
8. **Frame-by-frame masks** (:func:`hide_mask`). For each screen, what to hide so that frames repeat.

A picture is one Python integer: dot ``i = 128*y + x`` holds its level (0-3) in bits ``2i`` and
``2i+1``. A dot set is an integer with bit ``2i`` set for each dot. Standard library only.
"""
import array
import collections
import functools
import gzip
import hashlib
import ctypes
import heapq
import itertools
import math
import os
import random
import struct
import subprocess
import threading
import weakref
import zlib

WIDTH, HEIGHT = 128, 32
DOTS = WIDTH * HEIGHT
FRAME_BYTES = DOTS // 4
ROW_BITS = 2 * WIDTH
ALL = int.from_bytes(b"\x55" * FRAME_BYTES, "little")
_LEFT = sum(1 << (ROW_BITS * y) for y in range(HEIGHT))           # x == 0
_RIGHT = sum(1 << (ROW_BITS * y + ROW_BITS - 2) for y in range(HEIGHT))  # x == 127
_ROW = (1 << ROW_BITS) - 1
_DOWN = [sum(1 << (ROW_BITS * y) for y in range(h)) for h in range(HEIGHT + 1)]     # x == 0 in the first h rows
# Time on other screens that is put down to change-overs: 0.1 s, or 0.2% of the time the layout itself is shown.
STRAY_MS, STRAY_SHARE = 100, 0.002
PARTS, MOST_PARTS = 4, 240      # rectangles in one mask at most, and in one that serves versions which have only scattered dots in common
TAKES = 0.2     # but never so much of the time of any screen it is not for, however long the layout itself is shown
# shares allowed, in turn, on a screen that would otherwise have no mask for most of its time; with the last of them, for one that would have next
# to nothing, a short screen may even be taken over completely, because that adds up to so little
LAST_RESORT = (0.02, 0.1, 0.1001)
CALLED = 0.25    # what time counts in which a screen was called up on purpose, if it is also reached by playing
PLAYED_MS = 5000    # and that is when it was up for this long in play
GLIMPSE_MS = 50      # pictures of another screen shown for less are ignored when looking for the nearest look-alike
FIRST_MS = 1600      # a trigger should fire this soon after a screen appears
SHORTEST_MS = 400    # shorter appearances are not counted
EARLY_MS = 200       # a new screen can be drawn, or uncovered by a wipe, up to this long before the number changes to it
RECORD = struct.Struct("<I1024sBBH")   # tick ms, picture, screen number, previous number, ms since it changed

if hasattr(int, "bit_count"):
    def popcount(v):
        return v.bit_count()
else:
    def popcount(v):
        return bin(v).count("1")


# ---- pictures and dot sets ---------------------------------------------------------------------

def differ(a, b):
    """Dots whose level differs."""
    d = a ^ b
    return (d | d >> 1) & ALL


def lit(v):
    """Dots at any level above 0."""
    return (v | v >> 1) & ALL


def full(dots):
    """Dot set -> selector covering both level bits of each dot."""
    return dots | dots << 1


def grow(dots):
    """The dot set plus its eight-neighbour surround."""
    side = dots | (dots & ~_RIGHT) << 2 | (dots & ~_LEFT) >> 2
    return (side | side << ROW_BITS | side >> ROW_BITS) & ALL


def rect(x0, y0, x1, y1):
    """Dot set of a rectangle; the right and bottom edges are exclusive."""
    row = (((1 << 2 * (x1 - x0)) - 1) << 2 * x0) & (ALL & _ROW)
    return row * _DOWN[max(0, y1 - y0)] << ROW_BITS * y0


def rects(shape):
    out = 0
    for r in shape:
        out |= rect(*r)
    return out


def bounds(dots):
    """Bounding rectangle of a non-empty dot set."""
    x_or, ys = 0, []
    for y in range(HEIGHT):
        row = dots >> ROW_BITS * y & _ROW
        if row:
            x_or |= row
            ys.append(y)
    low = (x_or & -x_or).bit_length() - 1
    return low // 2, ys[0], (x_or.bit_length() + 1) // 2, ys[-1] + 1


def maximal_rects(area):
    """Every rectangle inside the dot set ``area`` that cannot be extended on any side."""
    rows = [area >> ROW_BITS * y & _ROW for y in range(HEIGHT)]
    out = []
    for y0 in range(HEIGHT):
        acc = rows[y0]
        for y1 in range(y0 + 1, HEIGHT + 1):
            if not acc:
                break
            rest = acc
            while rest:
                start = (rest & -rest).bit_length() - 1
                run = rest >> start
                gap = ~run & (ALL & _ROW)
                n = ((gap & -gap).bit_length() - 1) // 2 if gap else WIDTH
                n = min(n, WIDTH - start // 2)
                cells = (((1 << 2 * n) - 1) & (ALL & _ROW)) << start
                rest &= ~cells
                if (y0 == 0 or cells & ~rows[y0 - 1]) and (y1 == HEIGHT or cells & ~rows[y1]):
                    out.append((start // 2, y0, start // 2 + n, y1))
            if y1 < HEIGHT:
                acc &= rows[y1]
    return out


# ---- loading -----------------------------------------------------------------------------------

BLOCK = 256     # pictures in one block of memory, the same number as in find_accel.c


class Store(object):
    """Pictures, numbered from 0 as they come: ``store[i]`` is one as an integer.

    There can be ten million of them, a kilobyte each, so they are kept once, and ``find_accel.c`` reads them where they are. They lie in blocks of
    :data:`BLOCK`. A block has the first 64 bits of all its pictures, then the next 64, and so on: to compare many pictures in a few words, the rest of
    them need not be read.
    """

    def __init__(self):
        self.count, self.blocks = 0, []
        # Where each picture is: its check sum and, counted from 1, its number, together in 64 bits, at the first free place from the one that the sum
        # says. A dictionary would take ten times as much.
        self.sums = array.array("Q", [0]) * 4096

    def __len__(self):
        return self.count

    def __getitem__(self, i):
        if not 0 <= i < self.count:
            raise IndexError(i)
        return int.from_bytes(self.blocks[i // BLOCK][i % BLOCK::BLOCK].tobytes(), "little")

    def __iter__(self):
        return map(self.__getitem__, range(self.count))

    def _at(self, raw):
        """The place of a picture in ``sums``, or the free one for it, and its check sum."""
        key, last = zlib.crc32(raw), len(self.sums) - 1
        at = key & last
        while True:
            x = self.sums[at]
            if not x:
                return at, key
            if x >> 32 == key:
                i = (x & 0xffffffff) - 1
                if self.blocks[i // BLOCK][i % BLOCK::BLOCK].tobytes() == raw:
                    return at, key
            at = at + 1 & last

    def find(self, raw):
        """The number of a picture given as bytes, or None."""
        x = self.sums[self._at(raw)[0]]
        return (x & 0xffffffff) - 1 if x else None

    def add(self, raw):
        """Takes in a picture that is not there yet, and returns its number."""
        i, (at, key) = self.count, self._at(raw)
        if i % BLOCK == 0:
            self.blocks.append(array.array("Q", [0]) * (BLOCK * FRAME_BYTES // 8))       # made like this, no room is set aside for it to grow
        self.blocks[-1][i % BLOCK::BLOCK] = array.array("Q", raw)
        self.count += 1
        self.sums[at] = key << 32 | self.count
        if 3 * self.count > 2 * len(self.sums):
            old, last = self.sums, 2 * len(self.sums) - 1
            self.sums = array.array("Q", [0]) * (last + 1)
            for x in filter(None, old):
                at = x >> 32 & last
                while self.sums[at]:
                    at = at + 1 & last
                self.sums[at] = x
        return i


class Index(object):
    """The other way round: ``index[picture]`` is its number in a :class:`Store`."""

    def __init__(self, store):
        self.store = store

    def get(self, pic, other=None):
        i = self.store.find(pic.to_bytes(FRAME_BYTES, "little"))
        return other if i is None else i

    def __getitem__(self, pic):
        i = self.get(pic)
        if i is None:
            raise KeyError(pic)
        return i


class Some(object):
    """The pictures with these numbers in a :class:`Store`, seen through ``keep`` if given. Each is read when it is asked for: as integers, the millions
    that one screen can have would take gigabytes."""

    def __init__(self, store, ids, keep=None):
        self.store, self.ids, self.keep = store, ids, keep

    def __len__(self):
        return len(self.ids)

    def __getitem__(self, j):
        pic = self.store[self.ids[j]]
        return pic if self.keep is None else pic & self.keep


class Pictures(object):
    """Distinct pictures of one game, and where each was seen.

    ``seen[id]`` maps a place to ``[ms shown, ms while the number had just changed, set of recordings]``. A place is a
    screen number of one version of the game, ``number | version << 8`` with the versions counted from 0, so for
    a single version it is the screen number. Pictures shown less than ``lag`` ms after the number changed count as change-over.

    There can be millions of pictures, so equal sets and keys are kept once, and an empty ``long`` or ``held`` is one for all. Pictures with the same
    times in the same places share the tables of them: only :meth:`add` may change those, see :meth:`_own_tables`.
    """

    def __init__(self, lag=200, tail=1500, none=()):
        """``none``: numbers that mean no screen effect is running, so whatever is up belongs to nobody."""
        self.none = frozenset(none)
        self.lag, self.tail, self.pics, self.seen, self.runs = lag, tail, Store(), [], []
        self.index = Index(self.pics)
        self.version, self.versions = [], 1     # per recording: the version it is of; and how many there are
        self.shows = []    # per appearance of a screen: its place, the pictures of its first moments, which of them were up only briefly, and the recording
        self.before = []   # per picture: numbers before or after whose screen it may once have been showing, still or already
        self.under = []    # per picture: {(place, other numbers whose screen may have been up, still or already): ms}
        self.long = []     # the same for the part of that time more than `tail` ms after the change
        self.held = []     # per picture: {place: ms while the screen before was plainly still up}
        self.anew = []     # per picture: the places that drew it then, although it looks much like the last one of the screen before
        self.called = []   # per picture: {place: the rest of its time that is from recordings in which a screen was called up on purpose}
        self._reached = None
        self._once, self._nothing = {}, {}
        self._tables, self._loose = {}, set()       # the tables that pictures share; and the pictures of this recording, which have their own as long as it is read
        self._now = self._last = self._whose = None
        self._held = None  # the last picture before the number changed, while the old screen lingers
        self._from = frozenset()    # the numbers that screen was shown under

    def time(self, i, n):
        """How long picture ``i`` was up on screen ``n``, all versions together."""
        return sum(v[0] for place, v in self.seen[i].items() if place & 255 == n)

    def on(self, i):
        """The screen numbers picture ``i`` was seen under."""
        return {place & 255 for place in self.seen[i]}

    def played(self, i, place):
        """How long a picture was up at a place in play, not counting the last picture of the screen before that stays up."""
        return self.seen[i][place][0] - self.held[i].get(place, 0) - self.called[i].get(place, 0)

    def reached(self):
        """The places that were up for :data:`PLAYED_MS` or more in play."""
        if self._reached is None or self._reached[0] != len(self.runs):
            total = collections.Counter()
            for i, s in enumerate(self.seen):
                for place in s:
                    total[place] += self.played(i, place)
            self._reached = len(self.runs), frozenset(place for place, ms in total.items() if ms >= PLAYED_MS)
        return self._reached[1]

    def weigh(self, i, place):
        """How much a picture counts for a screen: its time there, but :data:`CALLED` of it where the screen was called up although it is
        reached by playing. A game can then show what it never shows in play."""
        called = self.called[i].get(place, 0)
        return self.seen[i][place][0] - (1 - CALLED) * (called if called and place in self.reached() else 0)

    def add(self, name, records, version=0, shared=0, called=False):
        """Take in a recording. The first ``shared`` of its records are the same, and up for as long, as in one taken in before: every game
        starts alike. They say that it shows these pictures too, but their time and the screens that come up in them count once.
        ``called``: whether a screen was called up on purpose in it."""
        run = len(self.runs)
        self.runs.append(name)
        self.version.append(version)
        self.versions = max(self.versions, version + 1)
        records = list(records)
        coming, change = [None] * len(records), None      # per record: when the number changes next, and to what
        for j in range(len(records) - 2, -1, -1):
            if records[j + 1][2] != records[j][2]:
                change = records[j + 1][0], records[j + 1][2]
            coming[j] = change
        last, show, self._held, self._now, self._last, self._from = None, None, None, None, None, frozenset()
        for j, rec in enumerate(records):
            if last is not None:
                self._put(run, last, rec[0] - last[0], coming[j - 1], j <= shared, called)
            if show is None or show[0] != rec[2]:
                self._close(run, show, rec[0])
                show = [rec[2], rec[0], [], False]
            if rec[0] - show[1] <= FIRST_MS:
                show[3] = show[3] or j >= shared
                show[2].append((rec[1], (records[j + 1][0] if j + 1 < len(records) else rec[0] + 16) - rec[0]))
            last = rec
        if last is not None:
            self._put(run, last, 16, None, len(records) <= shared, called)
            self._close(run, show, last[0] + 16)
        self._share_tables()

    def _close(self, run, show, now):
        if show is not None and show[3] and now - show[1] >= SHORTEST_MS:
            up = collections.Counter()
            for raw, ms in show[2]:
                i = self.pics.find(raw)
                if i is not None:
                    up[i] += ms
            self.shows.append((show[0] | self.version[run] << 8, list(up), frozenset(i for i, ms in up.items() if ms < STRAY_MS), run))

    def _put(self, run, rec, ms, change=None, again=False, called=False):
        tick, raw, screen, previous, age = rec
        i = self.pics.find(raw)
        if i is None:
            i = self.pics.add(raw)
            self._loose.add(i)
            self.seen.append({})
            self.before.append(self._same(frozenset()))
            self.under.append({})
            self.long.append(self._nothing)
            self.held.append(self._nothing)
            self.anew.append(self._same(frozenset()))
            self.called.append(self._nothing)
        elif i not in self._loose:
            self._own_tables(i)
        # The number often changes well before the new screen is drawn. The old screen counts as still up
        # until the picture differs a lot from its last one, and for `tail` ms in any case. The number can move on
        # again while it does.
        if self._now != (run, screen, previous):
            still = self._from if self._held is not None else frozenset()
            if not still:
                self._whose = previous      # the number that the last picture came up under
            self._now, self._held, self._from = (run, screen, previous), self._last, still | {previous}
            if still and screen == self._whose:      # back on that: it is that screen's own
                self._held, self._from = None, frozenset([previous])
        if self._held is not None and self._held != i:
            a, b = self.pics[self._held], int.from_bytes(raw, "little")
            either = lit(a) | lit(b)
            if popcount(differ(a, b)) > 0.4 * popcount(either):
                self._held = None
        self._last = i
        place = screen | self.version[run] << 8
        slot = self.seen[i].get(place)
        if slot is None:
            slot = self.seen[i][place] = [0, 0, self._same(frozenset())]
        # A picture can stay up while the number changes under it: only the part after `lag` counts.
        late = max(0, ms - max(0, self.lag - age))
        if late and run not in slot[2]:
            slot[2] = slot[2] | {run} if slot[2] else self._same(frozenset([run]))
        if again:
            return
        slot[0] += late
        slot[1] += ms - late
        # The same goes for the excuse that the old screen may still be up: it is a matter of time, not of the picture.
        soon = max(0, min(age + ms, self.tail) - max(age, self.lag))
        excused = late if self._held is not None else soon
        # And the next screen can be up a moment before the number changes to it.
        early = 0 if change is None or change[1] in self.none else min(late, max(0, tick + ms - max(tick, change[0] - EARLY_MS)))
        old, both = min(excused, late - early), max(0, excused + early - late)
        for part, was in ((old, self._from), (both, self._from | {change[1]} if both else ()), (late - old - early, frozenset()),
                          (early - both, frozenset([change[1]]) if early else ())):
            if part:
                self._add(self.under, i, self._same((place, self._same(was))), part)
        if old > soon:
            self._add(self.long, i, self._same((place, self._same(self._from))), old - soon)
        others = (self._from if excused or age < self.tail else frozenset()) | ({change[1]} if early else frozenset())
        if others - self.before[i]:
            self.before[i] = self._same(self.before[i] | others)
        if late and (called or self._held is not None):
            self._add(self.held if self._held is not None else self.called, i, place, late)
            if self._held not in (None, i) and place not in self.anew[i]:
                self.anew[i] = self._same(self.anew[i] | {place})

    def _own_tables(self, i):
        """Gives a picture tables of its own again, before they are changed."""
        self._loose.add(i)
        self.seen[i] = {place: list(x) for place, x in self.seen[i].items()}
        for tables in (self.under, self.long, self.held, self.called):
            if tables[i] is not self._nothing:
                tables[i] = dict(tables[i])

    def _share_tables(self):
        """Most pictures are up once, for as long as many others of the same recording: equal tables of those just read become one."""
        same = {}
        for i in self._loose:
            self.seen[i] = same.setdefault(tuple([(place,) + tuple(x) for place, x in self.seen[i].items()]), self.seen[i])
            for tables in (self.under, self.long, self.held, self.called):
                if tables[i] is not self._nothing:
                    tables[i] = self._tables.setdefault(tuple(tables[i].items()), tables[i])
        self._loose = set()
        if len(self._tables) > 100000:      # what they are found by takes as much memory as they do
            self._tables.clear()

    def _same(self, x):
        """The one copy kept of equal sets and keys: with millions of pictures they would fill the memory."""
        return self._once.setdefault(x, x)

    def _add(self, tables, i, key, ms):
        if tables[i] is self._nothing:
            tables[i] = {}
        tables[i][key] = tables[i].get(key, 0) + ms


def read_fast(path):
    """Read a binary recording: see RECORD."""
    with open(path, "rb") as f:
        data = f.read()
    if len(data) % RECORD.size:
        raise ValueError("%s: not a whole number of %d-byte records" % (path, RECORD.size))
    return RECORD.iter_unpack(data)


def read_text(path):
    """Read a standard text dump (a 0x tick line, then 32 rows of 128 digits). It has no screen numbers."""
    with open(path, "rb") as f:
        packed = f.read(2) == b"\x1f\x8b"        # the PIN2DMD editor loads a dump only as .txt.gz
    tick, rows = None, []
    with (gzip.open if packed else open)(path, "rt") as f:
        for line in f:
            line = line.strip()
            if line.startswith("0x"):
                tick, rows = int(line, 16), []
            elif len(line) == WIDTH:
                rows.append(line)
                if len(rows) == HEIGHT:
                    digits = "".join(rows)
                    raw = bytes(int(digits[i]) | int(digits[i + 1]) << 2 | int(digits[i + 2]) << 4 |
                                int(digits[i + 3]) << 6 for i in range(0, DOTS, 4))
                    yield tick, raw, 0, 0, 65535


# ---- layouts -----------------------------------------------------------------------------------

LEAST_LIT = 20   # lit dots a mask must see on the layout it is used for
HALF = 25.0      # lit dots at which a rectangle scores half of its coverage


class Layout(object):
    """One recurring look of a screen: ``core`` is the rectangle that found it and ``value`` its content.

    After :meth:`settle`, ``stable`` holds every dot that never changes while the layout is shown and
    ``ref`` the picture shown longest. :meth:`same` compares all the stable dots, so a picture that
    passes it cannot be told from this layout by any mask made for it.
    """

    def __init__(self, screen, core, value, support, runs):
        self.screen, self.core, self.value, self.support, self.runs = screen, core, value, support, runs
        self.core_dots = full(rect(*core))      # the dots compared; fewer than the rectangle if some were blanked out
        self.stable = self.ref = self.marks = self.stable_dots = self.stable_value = None

    def shows(self, pic):
        return pic & self.core_dots == self.value

    def settle(self, pics, weights, runs=None, keep=0.99, ids=None):
        """Find the stable dots over ``keep`` of the display time, and in any case in more than one recording if ``runs`` says in which
        ones each picture was seen; returns the picture numbers, longest first. ``ids``: the pictures that show the layout, if that is known."""
        ids = [i for i in range(len(pics)) if self.shows(pics[i])] if ids is None else list(ids)
        ids.sort(key=lambda i: weights[i], reverse=True)
        goal, acc, moving, among = keep * sum(weights[i] for i in ids), 0.0, 0, set()
        self.ref = pics[ids[0]]
        for i in ids:
            if acc < goal or (runs is not None and len(among) < 2 and runs[i] - among):
                moving |= differ(self.ref, pics[i])
                acc += weights[i]
                among |= runs[i] if runs is not None else set()
        self.stable = ALL & ~moving
        self.marks = lit(self.ref) & self.stable
        self.stable_dots = full(self.stable)
        self.stable_value = self.ref & self.stable_dots
        return ids

    def same(self, pic):
        return pic & self.stable_dots == self.stable_value


def tighten(r, marks):
    """The rectangle cut down to the lit dots in ``marks``, with one dot to spare where there is room."""
    x0, y0, x1, y1 = bounds(marks & rect(*r))
    return max(r[0], x0 - 1), max(r[1], y0 - 1), min(r[2], x1 + 1), min(r[3], y1 + 1)


def _nudges(r):
    x0, y0, x1, y1 = r
    for d in (1, 2, 4, 8, 16, 32):
        if x1 - x0 > d + 7:
            yield x0 + d, y0, x1, y1
            yield x0, y0, x1 - d, y1
        if y1 - y0 > d + 4:
            yield x0, y0 + d, x1, y1
            yield x0, y0, x1, y1 - d


def mine(pics, weights, runs, rng, screen=None, foreign=(), trials=60, sample=1200, most=12, least=0.02, versions=None):
    """Layouts of one screen number, best first.

    Two pictures from different recordings are compared; every rectangle on which they agree is a
    guess, scored by how much of the display time shows the same content there and by how many lit
    dots it holds. The best guess is trimmed while that helps, its pictures are set aside, and the
    search repeats on the rest. ``pics``: distinct pictures; ``weights``: display time of each;
    ``runs``: the set of recordings each was seen in; ``foreign``: a sample of pictures of other
    screens. Content that is also found there (a plain border, a credits line) scores a fifth, so it is
    used only when nothing on the screen is its own. ``versions``: the set of versions each picture was seen in; pictures of
    different versions are then compared more often, to find what they have in common. Returns ``(layouts, share of time covered)``.
    """
    order = [i for i in range(len(pics)) if weights[i] > 0 and popcount(lit(pics[i])) >= LEAST_LIT]
    if not order:
        return [], 0.0
    total = float(sum(weights[i] for i in order))
    if len(order) > sample:  # a weighted sample without replacement
        order = heapq.nlargest(sample, order, key=lambda i: rng.random() ** (1.0 / weights[i]))
        # the draw already favoured pictures shown for long, so the rest all stand for the same time
        weights = {i: max(weights[i], total / sample) for i in order}
    pics = {i: pics[i] for i in order}      # no others are looked at from here on
    scale = float(sum(weights[i] for i in order))
    left, found = order, []

    def score(r, pic, marks, beat=0.0):
        n = popcount(marks & rect(*r))
        if n < LEAST_LIT:
            return None
        sel = full(rect(*r))
        val = pic & sel
        hit = sum(weights[i] for i in left if pics[i] & sel == val)
        if hit < least * scale:
            return None
        s = hit * n / (n + HALF)
        if s > beat and any(q & sel == val for q in foreign):
            s *= 0.2
        return s, r, val, hit

    while left and len(found) < most:
        best, best_pic, tried = None, None, set()
        w = [weights[i] for i in left]
        for _ in range(trials):
            f = rng.choices(left, w)[0]
            others = [g for g in rng.choices(left, w, k=12) if runs[g] - runs[f] or len(runs[g]) > 1]
            if not others:
                continue
            if versions:
                far = [g for g in others if versions[g] - versions[f]]
                if far and rng.random() < .5:
                    others = far
            pf = pics[f]
            lf = lit(pf)
            g = others[0] if rng.random() < .5 else max(others, key=lambda g: popcount(lf & ~differ(pf, pics[g])))
            agree = ALL & ~differ(pf, pics[g])
            guesses = {}
            for r in maximal_rects(agree):
                n = popcount(lf & rect(*r))
                if n >= LEAST_LIT:
                    guesses[tighten(r, lf)] = n
            for r in sorted(guesses, key=guesses.get, reverse=True)[:8]:
                if (r, pf & full(rect(*r))) in tried:
                    continue
                tried.add((r, pf & full(rect(*r))))
                s = score(r, pf, lf, best[0] if best else 0.0)
                if s and (best is None or s[0] > best[0]):
                    best, best_pic = s, pf
        while best is not None:
            marks = lit(best_pic)
            better = max((s for s in (score(r, best_pic, marks, best[0]) for r in _nudges(best[1])) if s), default=None)
            if better is None or better[0] <= best[0]:
                break
            best = better
        if best is None:
            break
        core = tighten(best[1], lit(best_pic))
        lay = Layout(screen, core, best_pic & full(rect(*core)), best[3] / scale, set())
        rest = []
        for i in left:
            if lay.shows(pics[i]):
                lay.runs |= runs[i]
            else:
                rest.append(i)
        left = rest
        if len(lay.runs) > 1:
            found.append(lay)
    covered = scale - sum(weights[i] for i in left)
    return found, covered / scale if total else 0.0


# ---- masks -------------------------------------------------------------------------------------

WHOLE = (0, 0, WIDTH, HEIGHT)


def area(shape):
    return sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in shape)


def candidates(layout, limit=10, blocks=3):
    """Rectangles inside the stable area with enough lit dots: the largest ones and tight ones, few of them solid blocks."""
    marks, out = layout.marks, {layout.core: popcount(layout.marks & rect(*layout.core))}
    for r in maximal_rects(layout.stable):
        dots = rect(*r)
        n = popcount(marks & dots)
        if n < LEAST_LIT:
            continue
        out[r] = max(out.get(r, 0), n)
        tight = tighten(r, marks)
        out[tight] = max(out.get(tight, 0), n)
    ranked, some = sorted(out, key=lambda r: (-out[r], (r[2] - r[0]) * (r[3] - r[1]))), []
    for r in ranked:
        if solid(rect(*r), layout):
            blocks -= 1
            if blocks < 0:
                continue
        some.append(r)
    return some[:limit] + [layout.core] * (layout.core not in some[:limit])


def overlap(a, b):
    r = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    return r if r[0] < r[2] and r[1] < r[3] else None


def whole_picture(screen, pic, support, runs):
    """A layout that is one exact picture: a trigger for it needs no mask."""
    lay = Layout(screen, WHOLE, pic, support, runs)
    lay.ref, lay.stable, lay.marks, lay.stable_dots, lay.stable_value = pic, ALL, lit(pic), full(ALL), pic
    return lay


def fits(shape_dots, layout):
    """The mask lies in the layout's stable area and sees enough lit dots there."""
    return shape_dots & layout.stable == shape_dots and popcount(shape_dots & layout.marks) >= LEAST_LIT


def pool(items, most=1500):
    """Candidate masks for a whole game: each layout's own rectangles and overlaps that serve several layouts."""
    own = set()
    for it in items:
        it["own"] = [WHOLE] if it.get("whole") else candidates(it["layout"])
        own.update(it["own"])
    tops = sorted({r for it in items for r in it["own"][:4]})
    shared = collections.Counter()
    for i, a in enumerate(tops):
        for b in tops[i + 1:]:
            r = overlap(a, b)
            if r and r not in own and (r[2] - r[0]) * (r[3] - r[1]) >= LEAST_LIT:
                shared[r] += 1
    ranked, count = [], popcount
    looks = [(ALL & ~it["layout"].stable, it["layout"].marks) for it in items]
    # the overlaps that most pairs have are the ones most layouts can use
    for r in sorted(shared, key=lambda r: (-shared[r], r))[:3 * most]:
        dots = rect(*r)
        n = sum([1 for moving, marks in looks if not dots & moving and count(dots & marks) >= LEAST_LIT])       # as fits() has it
        if n > 2:
            ranked.append((n, popcount(dots), r))
    ranked.sort(reverse=True)
    return sorted((r,) for r in own | {r for _, _, r in ranked[:max(0, most - len(own))]})


def solid(dots, layout, form="levels"):
    """All that the mask ``dots`` sees of the layout is one even level, as any solid block or thick letter shows it."""
    return seen_as(layout.ref, dots, form) in (dots, dots << 1, full(dots))


def blank(dots, ref, form="levels"):
    """At least nine tenths of what the mask ``dots`` sees of a picture is lit at one level: any large area can show that for a moment."""
    value = seen_as(ref, dots, form)
    if form != "levels":
        return 10 * popcount(value) >= 9 * popcount(dots)
    low, high = value & ALL, value >> 1 & ALL
    return 10 * max(popcount(low & ~high), popcount(high & ~low), popcount(low & high)) >= 9 * popcount(dots)


def screens_of(item, dots, form="levels", version=None):
    """The screens a layout counts for through a mask: all it belongs to, in any version or in the one given, but a solid block only for
    its own screen and that one's variants (``group``), because it says nothing about the picture around it."""
    own = item["screens"] if version is None else item.get("screens_in", {}).get(version, item["screens"])
    if solid(dots, item["layout"], form):
        return own & item.get("group", frozenset([item["layout"].screen]))
    return own


def _home(item, dots, form, versions):
    """The same for each version."""
    some = item.get("screens_in", {})
    every = [some.get(v, item["screens"]) for v in range(versions)]
    if solid(dots, item["layout"], form):
        group = item.get("group", frozenset([item["layout"].screen]))
        return [own & group for own in every]
    return every


def _own(item, dots, form="levels", versions=1):
    """For each version the screens on which a trigger may fire: its own, and those drawn ``over`` them, where they are still partly up."""
    over = item.get("over_in", {})
    return [home | over.get(v, item.get("over", frozenset())) for v, home in enumerate(_home(item, dots, form, versions))]


def _foreign_by(i, own, pictures, strict=False):
    """How long picture ``i`` was shown under a screen number outside ``own`` (a set for each version), not counting the time after a
    change from a number in it when the old screen may still have been up; if ``strict``, no more than the first moments of it. Nor is the
    moment before a change to a number in ``own`` counted. Per version."""
    late, out = pictures.long[i] if strict else {}, {}
    for (place, was), ms in pictures.under[i].items():
        n, v = place & 255, place >> 8
        if n not in own[v] and n not in pictures.none:
            ms = late.get((place, was), 0) if was & own[v] else ms
            if ms:
                out[v] = out.get(v, 0) + ms
    return out


def _foreign_ms(i, own, pictures, strict=False):
    return sum(_foreign_by(i, own, pictures, strict).values())


# The forms in which colourising tools compare a picture: all four levels, lit or not, the low or the high bit
# plane. A tool that works on planes tries both planes of a picture against every code, so a code made from
# one plane is compared with either plane of the other pictures ("planes").
FORMS = {"levels": "levels", "shape": "shape", "plane0": "planes", "plane1": "planes"}


def seen_as(pic, dots, form):
    """What a tool working in ``form`` sees of ``pic`` through the dot set ``dots``."""
    if form == "shape":
        return lit(pic) & dots
    return pic & full(dots) if form == "levels" else pic >> (form == "plane1") & dots


def allowed(item, version=0, share=STRAY_SHARE):
    """How long a mask for this layout may stray in one version. ``shown``: per version, how long the layout itself was up."""
    return max(STRAY_MS, share * item.get("shown", {}).get(version, 0))


def unlike(pic, other, planes=False):
    """The dots in which a picture differs from ``other``; with ``planes`` those in which either of its bit planes does, ``other`` being one."""
    return ((pic ^ other) & ALL, (pic >> 1 ^ other) & ALL) if planes else (differ(pic, other),)


def too_dark(pic, dots, planes=False):
    """Whether there is too little to see for a mask that lies in the dot set."""
    return popcount((pic if planes else lit(pic)) & dots) < (LEAST_LIT // 2 if planes else LEAST_LIT)


class _Look(object):
    """Stands for a layout when only one code matters: ``value`` is what a bit plane shows, and no picture counts as the layout itself."""

    def __init__(self, screen, value):
        self.screen, self.ref, self.stable_dots, self.stable_value = screen, value, 0, 1

    def same(self, pic):
        return False


class Search(object):
    """Compares masks with every recorded picture, in plain Python."""

    def __init__(self, pictures):
        self.pictures, self.spans, self.known = pictures, collections.defaultdict(collections.Counter), {}
        self._pics, self._one = None, threading.Lock()
        for under in pictures.under:
            for (place, was), ms in under.items():
                if place & 255 not in pictures.none:
                    self.spans[place][was] += ms

    @property
    def pics(self):
        """The pictures as integers, which take as much memory again: all of them are gone through for every mask. ``find_accel.c`` does without."""
        if self._pics is None:
            with self._one:         # or every thread would make a list of its own
                if self._pics is None:
                    self._pics = list(self.pictures.pics)
        return self._pics

    def caps(self, own, loose=False):
        """For each place with a number outside ``own`` (a set for each version), how long a trigger for that may match there, and whether all
        time counts: ``{place: (ms, all)}``.

        That is :data:`TAKES` of the time in which no screen in ``own`` may still have been up, and only a match in that time counts. A screen
        that lasts hardly longer than such a change-over has next to none of it. Then it is that part of all its time, and every match counts but
        those of pictures that were up on a screen in ``own`` as well, at a time when this one could not still be up, and not just because they stayed. With ``loose`` it is a limit that no smaller ``own`` has a higher one than.
        """
        key = tuple(map(frozenset, own)), loose
        if key not in self.known:
            out = {}
            for place, by in self.spans.items():
                mine, every = own[place >> 8], sum(by.values())
                if place & 255 not in mine and every >= SHORTEST_MS:
                    ms = sum(ms for was, ms in by.items() if not was & mine)
                    out[place] = int(TAKES * (every if loose or 2 * ms < every else ms)), not loose and 2 * ms < every
            self.known[key] = out
        return self.known[key]

    def counts(self, i, place, was, own, caps):
        """Whether time of picture ``i`` counts against the limit of :meth:`caps`."""
        mine, seen, held = own[place >> 8], self.pictures.seen[i], self.pictures.held[i]
        return not was & mine or (caps.get(place, (0, False))[1] and not any(p >> 8 == place >> 8 and p & 255 in mine and p & 255 not in self.pictures.none and
                                                                              place & 255 not in before and (seen[p][0] > held.get(p, 0) or p in self.pictures.anew[i]) for p, before in self.pictures.under[i]))

    def taken(self, ids, own):
        """How long the pictures ``ids`` were up at each place outside ``own``, as :meth:`caps` counts it: ``{place: ms}``."""
        caps, out = self.caps(own), collections.Counter()
        for i in ids:
            for (place, was), ms in self.pictures.under[i].items():
                if place & 255 not in own[place >> 8] and place & 255 not in self.pictures.none and self.counts(i, place, was, own, caps):
                    out[place] += ms
        return dict(out)

    def matches(self, sel, val):
        return [i for i, pic in enumerate(self.pics) if pic & sel == val]

    def matching(self, ref, dots, form):
        """The pictures that a code of ``ref`` matches through these dots. The code of a bit plane is compared with both planes."""
        value = seen_as(ref, dots, form)
        if form == "levels":
            return set(self.matches(full(dots), value))
        if form == "shape":
            return {i for i in self.matches(full(dots & ~value), 0) if lit(self.pictures.pics[i]) & value == value}
        return set(self.matches(dots, value)) | set(self.matches(dots << 1, value << 1))

    def clash(self, shape, items, form="levels"):
        """:meth:`clash_by` with all versions added up."""
        return [tuple(map(sum, zip(*[row[:4] for row in rows]))) for rows in self.clash_by(shape, items, form)]

    def clash_by(self, shape, items, form="levels", dots=None, apart=False):
        """For one mask (or its ``dots``) and the layouts it fits, per layout and version: ``[[(ms, pictures, ms at home, ms elsewhere, too much)]]``.

        The first two say what the mask confuses with the layout. Such a clash is a picture that looks the same as the
        layout through the mask, differs from it in some other stable dot, and is shown under a screen number the
        layout does not belong to. For a solid block the other dots do not matter. The next two are all the time the mask
        matches on the layout's screens and on any others, also those drawn ``over`` them. Moments just after a change of
        screen are not counted either way. An old picture that stays up for longer is no clash, but it is time elsewhere, as in
        the test. The last says if the mask matches for too much of some other screen's time, whatever the pictures, see :meth:`caps`: a
        layout with few dots may show in all of them. ``form``: how the layout is seen, see :data:`FORMS`, or both planes one after the other,
        which takes hardly longer than one. With ``apart`` there is a sixth number, the ms elsewhere without those on screens drawn over them, and
        a seventh, all the ms on other screens that count against the limits, as in :meth:`taken`.
        """
        if isinstance(form, tuple):
            return [rows for f in form for rows in self.clash_by(shape, items, f, dots, apart)]
        dots, want = dots or rects(shape), {}
        out = [[[0, 0, 0, 0] for _ in range(self.pictures.versions)] for _ in items]
        beyond = [[0] * self.pictures.versions for _ in items]
        home, own = [[of(it, dots, form, self.pictures.versions) for it in items] for of in (_home, _own)]
        block, spread, caps = [solid(dots, it["layout"], form) for it in items], [collections.Counter() for _ in items], [self.caps(mine) for mine in own]
        for k, it in enumerate(items):
            want.setdefault(seen_as(it["layout"].ref, dots, form), []).append(k)
        for i, pic in enumerate(self.pics):
            views = ("plane0", "plane1") if FORMS[form] == "planes" else (form,)
            for k in {k for v in views for k in want.get(seen_as(pic, dots, v), ())}:
                for (place, was), ms in self.pictures.under[i].items():
                    if place & 255 in home[k][place >> 8] and place & 255 not in self.pictures.none:
                        out[k][place >> 8][2] += ms
                    if self.counts(i, place, was, own[k], caps[k]):
                        spread[k][place] += ms
                for v, ms in _foreign_by(i, home[k], self.pictures, True).items():
                    out[k][v][3] += ms
                for v, ms in _foreign_by(i, own[k], self.pictures, True).items():
                    beyond[k][v] += ms
                if block[k] or not items[k]["layout"].same(pic):
                    for v, ms in _foreign_by(i, own[k], self.pictures).items():
                        out[k][v][0] += ms
                        out[k][v][1] += 1
        far = [{place >> 8 for place, ms in some.items() if ms > most.get(place, (ms,))[0]} for some, most in zip(spread, caps)]
        much = [[sum(ms for place, ms in some.items() if place >> 8 == v and place & 255 not in mine[v] | self.pictures.none) for v in range(self.pictures.versions)]
                for some, mine in zip(spread, own)]
        return [[tuple(x) + (v in bad,) + ((some[v], all_of[v]) if apart else ()) for v, x in enumerate(rows)] for rows, bad, some, all_of in zip(out, far, beyond, much)]

    def barred(self, pic, sets, own, allow, planes=False):
        """For each of the dot sets: whether no mask at all that lies in it can catch ``pic`` and be safe.

        If pictures of screens outside ``own`` (a set for each version) agree with ``pic`` in all of its dots for longer than ``allow`` (ms
        per version), or on one such screen for longer than :meth:`caps` allows at most, they match every such mask too, also one that
        belongs to fewer screens. The same goes for a set with too few lit dots. With ``planes``, ``pic`` is a single
        bit plane, and a picture agrees with it if either of its planes does.
        """
        out = [too_dark(pic, dots, planes) for dots in sets]
        times, spread, caps = [collections.Counter() for _ in sets], [collections.Counter() for _ in sets], self.caps(own, True)
        for i, x in enumerate(self.pics):
            off = unlike(x, pic, planes)
            hit = [j for j, dots in enumerate(sets) if not out[j] and any(not d & dots for d in off)]
            for v, ms in _foreign_by(i, own, self.pictures).items() if hit else ():
                for j in hit:
                    times[j][v] += ms
                    out[j] = out[j] or times[j][v] > allow[v]
            for (place, was), ms in self.pictures.under[i].items() if hit else ():
                if place in caps and not was & own[place >> 8]:
                    for j in hit:
                        spread[j][place] += ms
                        out[j] = out[j] or spread[j][place] > caps[place][0]
        return out

    def alike(self, pic, sets, some, planes=False):
        """For each of the dot sets: how long the pictures in ``some`` (``{number: ms}``) that look like ``pic`` in it were up."""
        pics = self.pics
        return [sum(ms for i, ms in some.items() if any(not d & dots for d in unlike(pics[i], pic, planes))) for dots in sets]

    def cover(self, shape, items, views, planes=None):
        return cover(shape, items, self, views, planes)     # with the integers above

    def looks(self, sels, some, least):
        """Per mask in ``sels``, the pictures in ``some`` (``[(number, ms)]``) that look the same through it as others with which they come to
        ``least`` ms: a list for each look."""
        for sel in sels:
            by = collections.defaultdict(list)
            for i, ms in some:
                by[self.pics[i] & sel].append((i, ms))
            yield [rows for rows in by.values() if sum(ms for _, ms in rows) >= least]

    def agreeing(self, pic, some, least, planes=False):
        """The dots that look as in ``pic`` in the pictures ``some`` (``{number: how much it counts}``) for at least so much: a dot set for each number in ``least``."""
        def agree(i):
            off = unlike(self.pics[i], pic, planes)
            return ALL & ~(off[0] & off[1] if planes else off[0])
        sums = tally((much, agree(i)) for i, much in some.items())
        return [reaching(sums, x) for x in least]

    def rivals(self, dots, item, form="levels", most=3000):
        """The pictures that look like a layout through ``dots`` but not in all its stable dots, for ``form`` a bit plane with either of their planes.

        Returns for how long they were up on screens the layout does not belong to, per version, and the ``most`` that count for the longest:
        ``[(picture, plane, ms)]``. For that, the time after a change counts too if the other screen is a short one, see :meth:`caps`."""
        lay, own, value = item["layout"], _own(item, dots, form, self.pictures.versions), seen_as(item["layout"].ref, dots, form)
        sel, caps, left, cost = full(dots) if form == "levels" else dots, self.caps(own), collections.Counter(), {}
        found = [(i, p) for p in ((0,) if form == "levels" else (0, 1)) for i in self.matches(sel << p, value << p) if not lay.same(self.pics[i])]
        for i in {i for i, _ in found}:
            ms = _foreign_by(i, own, self.pictures)
            left.update(ms)
            cost[i] = max(sum(ms.values()), sum([t for (place, was), t in self.pictures.under[i].items() if place in caps and self.counts(i, place, was, own, caps)]))
        return [left[v] for v in range(self.pictures.versions)], sorted([(i, p, cost[i]) for i, p in found if cost[i]], key=lambda x: (-x[2], x[0], x[1]))[:most]

    def ruled_out(self, look, rows, areas, form="levels"):
        """For each of the dot sets ``areas``: the time in all of the ``rows`` from :meth:`rivals` that do not show there what ``look`` does."""
        pics = self.pics
        off = [(differ(pics[i], look) if form == "levels" else (pics[i] >> p ^ look) & ALL, ms) for i, p, ms in rows]
        return [sum([ms for dots, ms in off if dots & area]) for area in areas]

    def margin(self, shape, item, most=DOTS):
        """Fewest dots by which another screen that is not refused outright differs from the layout through the mask, or ``most`` if that is less."""
        dots = rects(shape)
        sel, lay, best, own = full(dots), item["layout"], most, _own(item, dots, versions=self.pictures.versions)
        val = lay.ref & sel
        for i, pic in enumerate(self.pics):
            d = (pic & sel) ^ val
            n = popcount((d | d >> 1) & ALL)
            if 0 < n < best and not lay.same(pic) and _foreign_ms(i, own, self.pictures) >= GLIMPSE_MS:
                best = n
        return best


class FastSearch(Search):
    """The same results from ``find_accel.c``, compiled with the system C compiler into ``folder`` if it is not there yet."""

    class _Table(ctypes.Structure):
        _fields_ = [(n, ctypes.c_void_p) for n in ("blocks", "from_", "ms", "late", "sort", "list", "kind", "screen", "version", "before", "drawn")] + [
            (n, ctypes.c_int64) for n in ("n", "nv", "nl")] + [(n, ctypes.c_void_p) for n in ("few", "change")]

    def __init__(self, pictures, folder):
        Search.__init__(self, pictures)
        source = os.path.join(os.path.dirname(os.path.abspath(__file__)), "find_accel.c")
        library = os.path.join(folder, "find_accel.so")
        if not os.path.exists(library):
            subprocess.check_call(["cc", "-O3", "-shared", "-fPIC", "-o", library, source])
        self.lib = ctypes.CDLL(library)
        self.lib.matches.restype = self.lib.shown.restype = self.lib.looks.restype = self.lib.rivals.restype = ctypes.c_int64
        n = len(pictures.pics)
        start, ms, late, sort, kinds, lists = array.array("I", [0]), array.array("I"), array.array("I"), array.array("I"), {}, {}
        for under, long, seen, held, anew in zip(pictures.under, pictures.long, pictures.seen, pictures.held, pictures.anew):
            keys = [key for key in under if key[0] & 255 not in pictures.none]
            sort.append(lists.setdefault(tuple([kinds.setdefault(key + (seen[key[0]][0] > held.get(key[0], 0) or key[0] in anew,), len(kinds)) for key in keys]), len(lists)))
            ms.extend([min(under[key], 0xffffffff) for key in keys])
            late.extend([min(long.get(key, 0), 0xffffffff) for key in keys])
            start.append(len(ms))
        first, kind = array.array("I", [0]), array.array("I")
        for some in lists:
            kind.extend(some)
            first.append(len(kind))
        screen, version, drawn = [bytes(some) or b"\0" for some in zip(*[(place & 255, place >> 8, drawn) for place, _, drawn in kinds])] or [b"\0"] * 3
        before = self._bits([[was for _, was, _ in kinds]]) or b"\0"
        some = [block.buffer_info()[0] for block in pictures.pics.blocks]
        blocks = (ctypes.c_void_p * max(1, len(some)))(*some)      # where they are: they are not copied
        few, change = [(ctypes.c_uint64 * max(1, size))() for size in (FRAME_BYTES // 8 * 256, 2 * n)]
        self.capped, self.lock, self.whole, self.nobody = {}, threading.Lock(), weakref.WeakKeyDictionary(), array.array("Q", [0])
        self.sets, self.moments, self.most = {}, None, 1 + 2 * len(lists) + len(kind)
        self.keep = [blocks, start, ms, late, sort, first, kind, screen, version, before, drawn, few, change, pictures.pics.blocks]
        self.table = self._Table(*[x.buffer_info()[0] if isinstance(x, array.array) else ctypes.addressof(x) if isinstance(x, ctypes.Array) else ctypes.cast(ctypes.c_char_p(x), ctypes.c_void_p).value for x in self.keep[:-3]],
                                 n, pictures.versions, len(lists), *map(ctypes.addressof, (few, change)))
        self.lib.look_over(ctypes.byref(self.table), few, change)

    @staticmethod
    def _pack(values):
        return b"".join(v.to_bytes(FRAME_BYTES, "little") for v in values)

    @staticmethod
    def _bits(some):
        """Sets of screens, one for each version, one after the other."""
        return b"".join([sum([1 << n for n in numbers]).to_bytes(32, "little") for sets in some for numbers in sets])

    def matches(self, sel, val):
        out = (ctypes.c_uint32 * max(1, len(self.pictures.pics)))()
        n = self.lib.matches(ctypes.byref(self.table), self._pack([sel]), self._pack([val]), out)
        return array.array("I", ctypes.string_at(out, 4 * n))

    def taken(self, ids, own):
        ids, out = array.array("I", ids), (ctypes.c_uint64 * (256 * self.pictures.versions))()
        self.lib.taken(ctypes.byref(self.table), ctypes.c_void_p(ids.buffer_info()[0]), ctypes.c_int64(len(ids)), self._bits([own]),
                       ctypes.c_void_p(self._caps(own)), out)
        return {place: ms for place, ms in enumerate(out) if ms}

    def _caps(self, own, loose=False):
        """The address of :meth:`caps` as 256 numbers for each version, with the highest bit set where all time counts."""
        key = tuple(map(frozenset, own)), loose
        if key not in self.capped:
            with self.lock:
                full_of = array.array("Q", [(1 << 63) - 1]) * (256 * self.pictures.versions)
                for place, (ms, every) in self.caps(own, loose).items():
                    full_of[place] = ms | every << 63
                self.capped.setdefault(key, full_of)
        return self.capped[key].buffer_info()[0]

    def _sets(self, item, dots, form, block):
        """The screens in :func:`_own` and :func:`_home` as bits, and the address of the :meth:`_caps`. Beside the item they only depend on whether
        the mask sees a solid block, so they are kept, for as long as there are not too many."""
        old = self.sets.get((id(item), block))
        if old is None or old[0] is not item:
            own, nv = _own(item, dots, form, self.pictures.versions), self.pictures.versions
            if len(self.sets) > 20000:
                self.sets.clear()
            old = self.sets[id(item), block] = item, (self._bits([own]), self._bits([_home(item, dots, form, nv)]), self._caps(own))
        return old[1]

    def _shown(self, lay, dots, form):
        """For how long the pictures that are :meth:`Layout.same` were up, as ``shown()`` in ``find_accel.c`` has it, once for all masks."""
        key, inside = (lay.stable_dots, lay.stable_value), not full(dots) & ~lay.stable_dots
        if key[1] & ~key[0]:        # no picture is
            return self.nobody
        old = self.whole.get(lay)
        if inside and old and old[0] == key:
            return old[1]
        ids = self.matches(*key)
        if not inside:         # not all of them look the same through a mask that takes in dots which change
            planes, pics = ("plane0", "plane1") if FORMS[form] == "planes" else (form,), self.pictures.pics
            ids = array.array("I", [i for i in ids if any(seen_as(pics[i], dots, f) == seen_as(lay.ref, dots, form) for f in planes)])
        some = (ctypes.c_uint64 * self.most)()
        n = self.lib.shown(ctypes.byref(self.table), ctypes.c_void_p(ids.buffer_info()[0]), ctypes.c_int64(len(ids)), some)
        if n < 0:
            raise MemoryError
        out = array.array("Q", some[:n])
        if inside:
            self.whole[lay] = key, out
        return out

    def clash_by(self, shape, items, form="levels", dots=None, apart=False):
        some = [(it, f) for f in (form if isinstance(form, tuple) else (form,)) for it in items]
        if not some:
            return []
        dots, k, mode, nv = dots or rects(shape), len(some), ("levels", "shape", "planes").index(FORMS[some[0][1]]), self.pictures.versions
        ms, here, away, beyond, much = [(ctypes.c_uint64 * (k * nv))() for _ in range(5)]
        count, far = (ctypes.c_uint32 * (k * nv))(), (ctypes.c_uint8 * (k * nv))()
        blocks = [solid(dots, it["layout"], f) for it, f in some]
        own, home, caps = zip(*[self._sets(it, dots, f, block) for (it, f), block in zip(some, blocks)])
        # for a solid block no picture counts as the layout itself
        whole = [self.nobody if block else self._shown(it["layout"], dots, f) for (it, f), block in zip(some, blocks)]
        if not self.lib.clash(ctypes.byref(self.table), self._pack([dots if mode else full(dots)]), k, self._pack(seen_as(it["layout"].ref, dots, f) for it, f in some),
                              (ctypes.c_void_p * k)(*[x.buffer_info()[0] for x in whole]), b"".join(own), b"".join(home), ms, count, here, away, beyond, much,
                              (ctypes.c_void_p * k)(*caps), far, mode):
            raise MemoryError
        rows = list(zip(ms, count, here, away, map(bool, far), *([beyond, much] if apart else [])))
        return [rows[j * nv:(j + 1) * nv] for j in range(k)]

    def barred(self, pic, sets, own, allow, planes=False):
        out = bytearray(too_dark(pic, dots, planes) for dots in sets)
        limits = (ctypes.c_uint64 * self.pictures.versions)(*[int(ms) for ms in allow])
        for j in range(0, len(sets), 4096):
            part = sets[j:j + 4096]
            bad = (ctypes.c_uint8 * len(part)).from_buffer(out, j)
            self.lib.barred(ctypes.byref(self.table), self._pack([pic]), len(part), self._pack(full(ALL & ~dots) for dots in part), self._bits([own]), limits,
                            ctypes.c_void_p(self._caps(own, True)), bad, 2 * planes)
            del bad
        return [bool(b) for b in out]

    def alike(self, pic, sets, some, planes=False):
        (ids, ms), out = (some if isinstance(some, Times) else Times(some)).flat, (ctypes.c_uint64 * max(1, len(sets)))()
        self.lib.alike(ctypes.byref(self.table), self._pack([pic]), len(sets), self._pack(full(ALL & ~dots) for dots in sets),
                       ctypes.c_void_p(ids.buffer_info()[0]), ctypes.c_void_p(ms.buffer_info()[0]), len(ids), out, 2 * planes)
        return out[:len(sets)]

    def cover(self, shape, items, views, planes=None):
        with self.lock:
            if self.moments is None or self.moments[0] is not views:
                size = max([len(some) for view in views.values() for some in view[:2]] or [0]) // 64 + 1
                at, ids, bits = {}, [], []
                for n, view in views.items():
                    at[n] = len(ids), len(ids) + len(view[2])
                    ids += view[2]
                    bits += [x.to_bytes(8 * size, "little") for some in view[2].values() for x in some]
                self.moments = views, at, size, self._pack(self.pictures.pics[i] for i in ids), b"".join(bits)
        _, at, size, pics, bits = self.moments
        dots, rows, out = rects(shape), [], [(0, 0)] * len(items)
        sel = full(dots) if planes is None else dots
        for j, it in enumerate(items):
            lay, forms = it["layout"], ("levels",) if planes is None else planes[j]
            if it.get("whole") or not any(blank(dots, lay.ref, form) for form in forms):
                rows += [(j, sel, seen_as(lay.ref, dots, form), 0 if planes is None else 2) for form in forms]
            elif full(dots) & ~lay.stable_dots:
                out[j] = cover(shape, [it], self.pictures, views, planes and [forms])[0]
            else:
                rows.append((j, lay.stable_dots, lay.stable_value, 0))
        got = bytearray(24 * size * len(rows))
        if rows:
            self.lib.cover(pics, bits, size, len(rows), self._pack(x[1] for x in rows), self._pack(x[2] for x in rows),
                           (ctypes.c_uint32 * (3 * len(rows)))(*[x for j, _, _, mode in rows for x in at[items[j]["layout"].screen] + (mode,)]), (ctypes.c_char * len(got)).from_buffer(got))
        for x, (j, _, _, _) in enumerate(rows):
            start = 24 * size * x
            t, a = [int.from_bytes(got[start + y:start + y + 8 * size], "little") for y in (0, 8 * size)]
            out[j] = out[j][0] | t, out[j][1] | a
        return out

    def looks(self, sels, some, least):
        ids, much = array.array("I", [i for i, _ in some]), array.array("Q", [ms for _, ms in some])
        out, size = [(ctypes.c_uint32 * max(1, len(some)))() for _ in range(2)]
        for sel in sels:
            n = self.lib.looks(ctypes.byref(self.table), self._pack([sel]), ctypes.c_void_p(ids.buffer_info()[0]), ctypes.c_void_p(much.buffer_info()[0]),
                               ctypes.c_int64(len(ids)), ctypes.c_uint64(max(0, least)), out, size)
            if n < 0:
                raise MemoryError
            ends = list(itertools.accumulate(size[:n], initial=0))
            yield [[some[x] for x in out[a:b]] for a, b in zip(ends, ends[1:])]

    def agreeing(self, pic, some, least, planes=False):
        ids, much, out = array.array("I", some), array.array("I", some.values()), ctypes.create_string_buffer(FRAME_BYTES * len(least))
        self.lib.agreeing(ctypes.byref(self.table), self._pack([pic]), ctypes.c_void_p(ids.buffer_info()[0]), ctypes.c_void_p(much.buffer_info()[0]), len(ids),
                          len(least), (ctypes.c_uint64 * len(least))(*least), out, 2 * planes)
        return [int.from_bytes(out.raw[x:x + FRAME_BYTES], "little") for x in range(0, len(out), FRAME_BYTES)]

    def rivals(self, dots, item, form="levels", most=3000):
        lay, block, left = item["layout"], solid(dots, item["layout"], form), (ctypes.c_uint64 * self.pictures.versions)()
        own, _, caps = self._sets(item, dots, form, block)
        ids, ms = (ctypes.c_uint32 * (2 * most))(), (ctypes.c_uint64 * most)()
        n = self.lib.rivals(ctypes.byref(self.table), self._pack([full(dots) if form == "levels" else dots]), self._pack([seen_as(lay.ref, dots, form)]),
                            self._pack([lay.stable_dots]), self._pack([lay.stable_value]), own, ctypes.c_void_p(caps), 0 if form == "levels" else 2, ctypes.c_int64(most), left, ids, ms)
        if n < 0:
            raise MemoryError
        return list(left), list(zip(ids[:2 * n:2], ids[1:2 * n:2], ms[:n]))

    def ruled_out(self, look, rows, areas, form="levels"):
        ids, ms, out = array.array("I", [x for i, p, _ in rows for x in (i, p)]), array.array("Q", [ms for _, _, ms in rows]), (ctypes.c_uint64 * max(1, len(areas)))()
        self.lib.ruled_out(ctypes.byref(self.table), self._pack([look]), ctypes.c_void_p(ids.buffer_info()[0]), ctypes.c_void_p(ms.buffer_info()[0]), ctypes.c_int64(len(rows)),
                           len(areas), self._pack(areas), 0 if form == "levels" else 2, out)
        return out[:len(areas)]

    def margin(self, shape, item, most=DOTS):
        dots, lay = rects(shape), item["layout"]
        sel = full(dots)
        return self.lib.margin(ctypes.byref(self.table), self._pack([sel]), self._pack([lay.ref & sel]),
                               self._pack([lay.stable_dots]), self._pack([lay.stable_value]), self._bits([_own(item, dots, versions=self.pictures.versions)]), GLIMPSE_MS, most)


def sample_views(pictures, layouts_by_screen, rng, times=300, shows=60, weight=None):
    """What to cover on each screen: pictures drawn by display time, and the first moments of appearances.

    Returns, per screen number, those two lists, ``{picture: (its bits in the first, its bits in the second, those of appearances in which it
    was up too briefly to count by itself)}`` and ``{version: (its part of the first, of the second)}``. Every version that shows the screen gets as large a part as the others. A screen with a
    ``weight`` stands for several scenes, so more is drawn for it. What is drawn for one screen does not depend on the others.
    """
    seed, least = rng.random(), shows // 4 if shows <= 60 else shows // 8        # ``least``: appearances per version
    by = collections.defaultdict(lambda: collections.defaultdict(lambda: (array.array("I"), array.array("d"))))      # screen -> version -> its pictures, their weights
    app = collections.defaultdict(lambda: collections.defaultdict(list))        # screen -> version -> its appearances
    for i, s in enumerate(pictures.seen):
        for place, (ms, _, runs) in s.items():
            if ms and place & 255 in layouts_by_screen:
                ids, counts = by[place & 255][place >> 8]
                ids.append(i)
                counts.append(min(pictures.weigh(i, place), 2000 * len(runs)))
    for place, pics, brief, _ in pictures.shows:
        if place & 255 in layouts_by_screen:
            app[place & 255][place >> 8].append((pics, brief))
    out = {}
    for n, parts in by.items():
        rng = random.Random("%r/%d" % (seed, n))
        long = [v for v in sorted(parts) if sum(pictures.seen[i][n | v << 8][0] for i in parts[v][0]) >= SHORTEST_MS]
        long, many = long or sorted(parts), max(1, int((weight or {}).get(n, 1)))
        each, some_of = times * many, shows * many
        if len(long) > 1:
            each, some_of = max(360 if many > 1 else 60, -(-each // len(long))), max(6 * least if many > 1 else least, -(-some_of // len(long)))
        ids, some, bits, slices = [], [], collections.defaultdict(lambda: [0, 0, 0]), {}
        for v in long:
            have = app[n][v]
            slices[v] = [((1 << each) - 1) << len(ids), 0]
            ids += rng.choices(*parts[v], k=each)
            few = rng.sample(have, min(some_of, len(have)))
            if len(long) > 1 and have and len(few) < some_of:     # so that every version counts the same
                few += rng.choices(have, k=some_of - len(few))
            slices[v][1] = ((1 << len(few)) - 1) << len(some)
            some += few
        for j, i in enumerate(ids):
            bits[i][0] |= 1 << j
        for j, (show, brief) in enumerate(some):
            for i in show:
                bits[i][2 if i in brief else 1] |= 1 << j
        out[n] = (ids, some, dict(bits), {v: tuple(x) for v, x in slices.items()})
    return out


def caught_in(bits, view):
    """Of one version after the other, the share of the screen that a trigger with these ``bits`` catches."""
    out = {}
    for v, (times, shows) in view[3].items():
        part = popcount(bits[0] & times) / float(popcount(times)), popcount(bits[1] & shows) / float(popcount(shows) or 1)
        out[v] = (part[0] + part[1]) / 2 if shows else part[0]
    return out


def cover(shape, items, pictures, views, planes=None):
    """For one mask and the layouts it fits: ``[(time bits, appearance bits)]``, the views each trigger fires on. An appearance counts if one
    picture matches that is up for :data:`STRAY_MS`, or two shorter ones: a trigger that only flashes by is of no use. ``planes``: for a tool
    that compares single bit planes, per layout the planes (:data:`FORMS`) it has a code for. Where the mask sees hardly more than an even area, only
    pictures count that show the rest of the layout too, see :func:`blank`."""
    dots, pics, tables, out = rects(shape), pictures.pics, {}, []
    sel = full(dots)
    for j, it in enumerate(items):
        lay, t, a = it["layout"], 0, 0
        if not it.get("whole") and any(blank(dots, lay.ref, form) for form in (("levels",) if planes is None else planes[j])):
            brief_too = 0
            wanted = {(p, seen_as(lay.ref, dots, form)) for form in (("levels",) if planes is None else planes[j]) for p in ((None,) if planes is None else (0, 1))}
            for i, (times, shows, brief) in views[lay.screen][2].items():
                if lay.same(pics[i]) and any((pics[i] & sel if p is None else pics[i] >> p & dots) == value for p, value in wanted):
                    t, a, brief_too = t | times, a | shows | brief_too & brief, brief_too | brief
            out.append((t, a))
            continue
        table = tables.get(lay.screen)
        if table is None:       # what the screen shows through the mask -> the views
            table = tables[lay.screen] = {}
            for i, (times, shows, brief) in views[lay.screen][2].items():
                for value in (pics[i] & sel,) if planes is None else {pics[i] & dots, pics[i] >> 1 & dots}:
                    old = table.get(value, (0, 0, 0))
                    table[value] = old[0] | times, old[1] | shows | old[2] & brief, old[2] | brief
        for form in ("levels",) if planes is None else planes[j]:
            times, shows, _ = table.get(seen_as(lay.ref, dots, form), (0, 0, 0))
            t, a = t | times, a | shows
        out.append((t, a))
    return out


def _worth(bits, view):
    """Share of the screen's time and appearances, half each; appearances only count when there are some."""
    t, a = popcount(bits[0]) / float(len(view[0])), len(view[1])
    return (t + popcount(bits[1]) / float(a)) / 2 if a else t


def _value(bits, view):
    """The same, and :data:`ALONE` as much again for what follows in ``bits``: the part in which no other screen shows the look."""
    return _worth(bits, view) + (ALONE * _worth(bits[2:], view) if len(bits) > 2 else 0)


def _four(bits):
    return tuple(bits) + (0, 0) if len(bits) == 2 else bits


PIN2DMD_MASKS = 25   # what can be picked in the window of the PIN2DMD editor
SERUM_MASKS = 64     # what the ColorizingDMD editor can hold
PAIRED = (120, 400)  # moments of a screen compared in search of a mask for two versions: those it might be made from, and those it should catch
SHARES = (0.99, 0.98, 0.95) + tuple(k / 20.0 for k in range(18, 0, -1)) + (0.02, 0.01, 0.0)      # tried for it, the last one being any time at all
AMPLE = 20           # a margin of so many dots or more is as good as any
BONUS = 0.06         # how much better a trigger may be for other reasons than what it adds, see take()
ALONE = 0.5          # how much more it is worth to catch a moment of a screen with a look that no other screen shows
APART = 0.2          # but only if the look is up for this much of the screen in a version: a shorter one is likely a value that by chance never came up elsewhere
HARDLY = 0.01        # and if it fires on others for no more than this share of its own time
LITTLE = 0.02        # the least that a screen's only trigger may catch
OPEN = 0.05          # a smaller share is as good as nothing when versions are compared
MOSTLY = 0.75        # and one from here on as good as most of it
LOSS = 0.25         # what one version has to lose of a screen before a mask for some versions only comes back, if it is not proven that none can be shared
MANY = 240           # appearances of a screen that are looked at when triggers are added for given masks; 60 while the masks are chosen
FILL = 0.01          # the share of a screen, time and appearances on average, that one more trigger has to add once the masks are chosen: it costs no mask
FEW = 0.003          # the share of time or appearances that one more trigger has to add on a screen that stands for several, like the score: it costs no mask
EXCEPTION = 0.1      # what a mask for some versions only has to add of a screen in one of them, to be worth a place
EACH = 4             # masks of the list tried for the same moment of a screen, see more_of()
CHANCE, NEAR = 4, 2  # a look seen in so few recordings, that another screen misses by so few dots, may be typed letters or a value: see by_chance()
SURELY = 0.95        # triggers that are right for less of their time are left out where the others do as well for their screen but for less than
                     # OPEN of its time in any version and FILL of its appearances
CLEAN = 0.8          # a trigger that is right for less of its time is only for screens that have no better one
MOST_WHOLE = 6       # codes of whole pictures listed per screen


def by_first(pairs):
    """``(mask, item)`` pairs sorted by their masks: ``{mask: pairs}``."""
    out = collections.defaultdict(list)
    for key in pairs:
        out[key[0]].append(key)
    return dict(out)


def choose_bank(shapes, items, covers, ok, views, least=0.04, weight=None, planes=None, hard=PIN2DMD_MASKS, most=SERUM_MASKS, base=None, share=0.5, side=None, known=None):
    """Masks in order of how much each adds over all screens, every screen weighing the same. Returns the masks, what each
    adds for tools that compare all four levels, and how many of them, from the start, are for PIN2DMD.

    ``covers``: from :func:`cover`, each with the part of it that counts :data:`ALONE` more, if any; ``ok``: the ``(mask, item)`` pairs without a clash; ``planes``: the same as ``covers`` for the codes
    of single bit planes, for those pairs that may be used with one. The first masks are the ``hard`` best for PIN2DMD, which needs such codes and lets people pick no more;
    what they add for the four levels counts ``share`` as much, going by the pairs in ``side`` if given, so that what is left out for
    those tools alone makes no difference here. Then masks are added for the levels, until no further one
    would add ``least`` of one screen, or tell as much apart from other screens when that is counted; but a screen that would be left with next to nothing gets its best mask if that catches
    :data:`LITTLE` of it. If that makes more than ``most``, screens caught by codes of whole pictures, which need no mask, are left to
    those, and then ``least`` is raised. If there is room, versions in which a screen would be left with next to nothing get a mask in the
    same way, and so do, among the first masks, screens and versions that would have next to nothing for PIN2DMD.
    ``base``: per screen, what such codes catch, for the levels and for a bit plane. ``weight``:
    how much a screen number counts, if not 1. ``known``: a dictionary for what another call with other pairs, but the same ``covers`` and
    ``planes`` for each, can use again. Whoever has the pairs by mask already, see :func:`by_first`, can give ``ok`` and ``side`` like that, and
    ``planes`` as two dictionaries: the pairs by mask, and what they catch.
    """
    weight, known = weight or {}, {} if known is None else known
    nothing = {n: (0, 0, 0, 0) for n in views}
    whole = [{n: _four(bits) for n, bits in some.items()} for some in base or (nothing, nothing)]

    def union(name, pairs, covers):
        per = collections.defaultdict(dict)    # mask -> screen -> union of what its triggers cover
        for m, keys in (pairs if isinstance(pairs, dict) else by_first(pairs)).items():
            if known.get((name, m), (None,))[0] != keys:
                caught = {}
                for (n, _), bits in {(items[key[1]]["layout"].screen, id(covers[key])): covers[key] for key in keys}.items():     # many are the same
                    caught[n] = tuple([a | b for a, b in zip(caught.get(n, nothing[n]), _four(bits))])
                known[name, m] = keys, caught
            per[m] = known[name, m][1]
        return per
    levels, single = union("levels", ok, covers), union("planes", *(planes if isinstance(planes, tuple) else (list(planes or ()), planes)))

    def adds(bits, have):
        """What a mask adds, and what it adds with looks that no other screen shows, counted as in :func:`_value`."""
        caught = alone = 0
        for n, b in bits.items():
            new = tuple(x & ~h for x, h in zip(b, have[n]))
            caught += weight.get(n, 1) * _worth(new, views[n])
            alone += weight.get(n, 1) * ALONE * _worth(new[2:], views[n])
        return caught, alone

    def add(have, bits):
        for n, b in bits.items():
            have[n] = tuple(x | h for x, h in zip(b, have[n]))

    def greedy(main, side, have, have_side, least, count, taken=()):
        """The best masks one by one: by what they add in ``main`` and, for ``share`` as much, in ``side``."""
        picked, at, at_side = [], *[{n: known.setdefault((n, bits), {}) for n, bits in some.items()} for some in (have, have_side)]

        def more_by(bits, have, at):
            """As :func:`adds`, but what a mask adds on a screen to the same that is caught there is worked out once."""
            caught = alone = 0
            for n, b in bits.items():
                x = at[n].get(id(b))
                if x is None or x[0] is not b:
                    x = at[n][id(b)] = (b,) + adds({n: b}, have)
                caught += x[1]
                alone += x[2]
            return caught, alone

        def worth(m):
            g = more_by(main[m], have, at)
            return max(g), sum(g) + share * sum(more_by(side.get(m, {}), have_side, at_side))
        # Upper bounds. A mask that catches the same as in a call before is worth the same to begin with.
        queue, begun = [], known.setdefault((share, tuple(sorted(have.items())), tuple(sorted(have_side.items()))), {})
        for m in main:
            if m not in taken:
                if m not in begun or begun[m][0] is not main[m] or begun[m][1] is not side.get(m):
                    begun[m] = main[m], side.get(m), worth(m)[1]
                queue.append((-begun[m][2], area(shapes[m]), m))
        heapq.heapify(queue)
        while queue and len(picked) < count:
            best, tried = None, []
            while queue and (best is None or -queue[0][0] > best[0]):
                _, size, m = heapq.heappop(queue)
                most_of, value = worth(m)
                if most_of < least:       # it can only become less
                    continue
                tried.append((-value, size, m))
                if best is None or value > best[0]:
                    best = (value, m)
            if best is None:
                break
            for x in tried:
                if x[2] != best[1]:
                    heapq.heappush(queue, x)
            picked.append(best[1])
            for some, now, states in (main, have, at), (side, have_side, at_side):
                add(now, some.get(best[1], {}))
                states.update((n, known.setdefault((n, now[n]), {})) for n in some.get(best[1], {}))
        return picked

    def rest(first, start, least):
        have = dict(start)
        for m in first:
            add(have, levels[m])
        more = greedy(levels, {}, have, dict(nothing), least, len(levels), set(first))
        taken = set(first) | set(more)
        for n in sorted(views):
            if _worth(start[n], views[n]) < LITTLE and not any(n in levels[m] and _worth(levels[m][n], views[n]) >= LITTLE for m in taken):
                own, m = max([(_worth(levels[m][n], views[n]), -m) for m in levels if m not in taken and n in levels[m]], default=(0, 0))
                if own >= LITTLE:
                    more.append(-m)
                    taken.add(-m)
                    add(have, levels[-m])
        return more

    def rescue(table, picked, have, base, count):
        """While there is room, the best mask for a screen that has next to nothing, then for a version in which it has."""
        while len(picked) < count:
            seen = {n: tuple(a | b for a, b in zip(have[n], base[n])) for n in views}
            offers = [(_worth(table[m][n], views[n]), -m) for n in views if _worth(seen[n], views[n]) < LITTLE for m in table if m not in picked and n in table[m]]
            if max(offers, default=(0, 0))[0] < LITTLE and any(len(view[3]) > 1 for view in views.values()):
                poor = [(n, v) for n in sorted(views) for v, x in caught_in(seen[n], views[n]).items() if x < LITTLE]
                offers = [(caught_in(table[m][n], views[n])[v], -m) for n, v in poor for m in table if m not in picked and n in table[m]]
            best = max(offers, default=(0, 0))
            if best[0] < LITTLE:
                break
            picked.append(-best[1])
            add(have, table[-best[1]])
        return picked
    first, have = greedy(single, levels if side is None else union("levels", side, covers), dict(whole[1]), dict(nothing), least, hard), dict(nothing)
    # masks that only tell screens apart make room for a screen that has nothing yet
    extras = []
    for m in first:
        extras += [m] if adds(single[m], {n: tuple(a | b for a, b in zip(have[n], whole[1][n])) for n in views})[0] < least else []
        add(have, single[m])
    bare = [n for n in views if _worth(tuple(a | b for a, b in zip(have[n], whole[1][n])), views[n]) < LITTLE
            and any(n in by and _worth(by[n], views[n]) >= LITTLE for by in single.values())]
    room, have = set(extras[-len(bare):] if bare and len(first) + len(bare) > hard else ()), dict(nothing)
    first = [m for m in first if m not in room]
    for m in first:
        add(have, single[m])
    first = rescue(single, first, have, whole[1], hard)
    more = rest(first, nothing, least)
    if len(first) + len(more) > most:
        more = rest(first, whole[0], least)
    while len(first) + len(more) > most and least < 1:
        least += 0.01
        more = rest(first, whole[0], least)
    more = more[:most - len(first)]
    gains, have = {}, dict(nothing)
    for m in first + more:
        gains[m] = adds(levels[m], have)[0]
        add(have, levels[m])
    bank, done = rescue(levels, first + more, dict(have), whole[0], most), len(gains)
    for m in bank[done:]:
        gains[m] = adds(levels[m], have)[0]
        add(have, levels[m])
    return bank, gains, len(first)


def take(offers, view, first, more, have=(0, 0), most=None):
    """Choose triggers one by one, each the best of those that still add enough in at least one version of the game: ``first`` where the
    version has nothing yet, ``more`` where it has, up to ``most`` triggers. ``offers``: ``(bits, share of its time it is right, bonus,
    order, anything)``; the bonus only decides between those that add enough. It is at most ``BONUS``, and may be a function, which is
    then only asked where it can matter. ``bits`` may have a second part, see :func:`_value`, which is then enough by itself too. Returns the offers taken and what they catch together."""
    taken, left = [], list(offers)
    if any(len(c[0]) > 2 for c in left):
        have = _four(have)

    def enough(bits, right, need):
        return any(much * x * right >= need[v] for much, part in ((1, bits), (ALONE, bits[2:])) if part for v, x in caught_in(part, view).items())
    while True:
        need, rated = {v: more if x >= first else first for v, x in caught_in(have, view).items()}, []
        for c in left:
            bits = tuple(x & ~h for x, h in zip(c[0], have))
            if enough(bits, c[1], need):
                rated.append((_value(bits, view) * c[1], c))
        if not rated or len(taken) == most:
            return taken, have
        near, left = max(x for x, _ in rated) - BONUS, [c for _, c in rated]
        taken.append(max([(x, c) for x, c in rated if x >= near], key=lambda x: (x[0] + (x[1][2]() if callable(x[1][2]) else x[1][2]), x[1][3]))[1])
        left.remove(taken[-1])
        have = tuple(x | h for x, h in zip(taken[-1][0], have))


def sample(some, most):
    """``{picture: weight}`` standing for all of ``{picture: ms}``: the pictures up at ``most`` moments spread over the time, one at random
    in each of as many equal parts of it, or all of them if there are no more than that."""
    if len(some) <= most:
        return {i: int(ms) for i, ms in some.items()}
    step, out, rng = sum(some.values()) / float(most), collections.Counter(), random.Random(1)
    ids, passed, j = sorted(some), 0.0, 0
    for k in range(most):
        at = (k + rng.random()) * step
        while passed + some[ids[j]] < at and j + 1 < len(ids):
            passed += some[ids[j]]
            j += 1
        out[ids[j]] += 1
    return dict(out)


class Times(dict):
    """``{picture: ms}``, for how long some pictures were up, with what is asked of it more than once. It has to stay as it is from then on."""

    @functools.cached_property
    def total(self):
        return sum(self.values())

    @functools.cached_property
    def digest(self):
        """Stands for all that is in it: the pictures themselves would fill the memory."""
        return len(self), hash(array.array("I", self).tobytes()), hash(array.array("d", self.values()).tobytes())

    @functools.cached_property
    def flat(self):
        """The pictures, and their times."""
        return array.array("I", self), array.array("I", [int(ms) for ms in self.values()])

    @functools.cached_property
    def _drawn(self):
        return {}

    def sample(self, most):
        """:func:`sample`, once."""
        drawn = self._drawn         # threads that ask at the same time may each make one
        if most not in drawn:
            drawn[most] = sample(self, most)
        return drawn[most]


def packed(ids):
    """Picture numbers in order, in 4 bytes each instead of the 60 or more of a set. The same numbers are equal, and can be a key."""
    return array.array("I", sorted(ids)).tobytes()


def numbers(raw):
    """What was :func:`packed`."""
    return memoryview(raw).cast("I")


def tally(sets):
    """Adds up numbers per dot: ``sets`` are ``(number, dots it counts for)``. The sums come as dot sets, one per binary digit."""
    out = []
    for number, dots in sets:
        k = 0
        while number:
            carry, j = dots if number & 1 else 0, k
            while carry:
                while len(out) <= j:
                    out.append(0)
                out[j], carry = out[j] ^ carry, out[j] & carry
                j += 1
            number, k = number >> 1, k + 1
    return out


def reaching(sums, least):
    """The dots whose sum in :func:`tally` is at least ``least``."""
    if least >> len(sums):
        return 0
    above, level = 0, ALL
    for k in range(len(sums) - 1, -1, -1):
        if least >> k & 1:
            level &= sums[k]
        else:
            above |= level & sums[k]
            level &= ~sums[k]
    return above | level


def unite(mine, others, pictures, search, own, allow, least=None, planes=False):
    """Could one mask catch a screen's pictures in two versions?

    ``mine``: ``{picture: ms}`` of those to match; ``others``: the same of what the screen shows in another version, both without the
    pictures that have too little to see for any mask. ``own`` and ``allow`` as in :meth:`Search.barred`. Where there are many pictures a
    sample of the time stands for them, see PAIRED and :func:`sample`. ``planes``: a mask with one code of a single bit plane.

    Say a mask catches one of the first pictures, and with it a share ``x`` of the time on this side and ``least`` on the other, or ``x`` on
    both if that is not given. Then each of its dots looks as in that picture for at least so much of the time. So the mask lies in the
    set of all dots of which that is true, and if that set is not safe, neither is the mask. Trying this for every first picture and for
    falling ``x`` gives the most that any mask can catch.

    Returns ``(limit, best)``: no safe mask of whatever shape that catches ``least`` of the others catches more than ``limit`` of the first,
    give or take a few points if they were sampled; ``best`` are the largest safe sets themselves: ``(share of the first that they catch, of
    the others, dots, picture)``. If the others were sampled, half of ``least`` is enough, so that chance does not rule a mask out.
    """
    mine, others = [some if isinstance(some, Times) else Times(some) for some in (mine, others)]
    pics, here, there = pictures.pics, mine.sample(PAIRED[1]), others.sample(PAIRED[1])
    first, sums = mine.sample(PAIRED[0]), [float(some.total or 1) for some in (mine, others)]
    times = [sum(some.values()) for some in (here, there)]
    limit, best = 0.0, []
    if least is not None and len(others) > PAIRED[1]:
        least /= 2.0
    # the longest shown first; the others then only have to be tried for as much as those reach
    for i, pic in [(i, pics[i] >> p & ALL if planes else pics[i]) for i in sorted(first, key=lambda i: (-mine[i], i)) for p in range(1 + planes)]:
        if too_dark(pic, ALL, planes):
            continue
        shares, steps, sets = [x for x in SHARES if x >= limit or not limit], [], []
        for k, (a, b) in enumerate(zip(search.agreeing(pic, here, [max(1, int(math.ceil(x * times[0]))) for x in shares], planes),
                                       search.agreeing(pic, there, [max(1, int(math.ceil((x if least is None else least) * times[1]))) for x in shares], planes))):
            if not too_dark(pic, a & b, planes):
                steps.append(k)
                sets.append(a & b)
        for k, dots, bad in zip(steps, sets, search.barred(pic, sets, own, allow, planes) if sets else ()):
            if not bad:
                # not barred at this share, but barred, or with too little to see, at the one before
                limit = max(limit, SHARES[k - 1] if k else 1.0)
                best.append(tuple(search.alike(pic, [dots], some, planes)[0] / total for some, total in zip((mine, others), sums)) + (dots, i))
                break
    return limit, best


def in_common(mine, others, pictures, search, own=None, allow=None):
    """Safe sets of dots that catch something in either of two versions: ``[(share of mine, share of the others, dots, picture)]``.
    Without ``own`` every set counts as safe.

    The sets of :func:`unite` hold every dot that agrees often enough, each for itself. They may never do so all together, and then say
    nothing about which mask to use. These are made from one picture of either version: the dots that agree in both, less those in
    which the pictures nearest to them differ, for as many of these as make up a certain share of the time on both sides. The three best
    by the smaller of the two shares.
    """
    mine, others = [some if isinstance(some, Times) else Times(some) for some in (mine, others)]
    pics, sides, found = pictures.pics, [some.sample(PAIRED[1]) for some in (mine, others)], collections.defaultdict(set)
    for i in sorted(mine.sample(10), key=lambda i: (-mine[i], i)):
        for j in sorted(others.sample(15), key=lambda j: (-others[j], j)):
            both = ALL & ~differ(pics[i], pics[j])
            if too_dark(pics[i], both):
                continue
            near = []
            for some in sides:
                rows = sorted((popcount(d), k, d) for k, d in [(k, differ(pics[k], pics[i]) & both) for k in some])
                off, ms, least, table = 0, 0, float(sum(some.values()) or 1), []
                for _, k, d in rows:
                    off, ms = off | d, ms + some[k]
                    table.append((ms / least, off))
                near.append(table)
            for x in (0.95, 0.8, 0.6, 0.4, 0.2, 0.1):
                dots = both & ~next(off for share, off in near[0] if share >= x - 1e-9) & ~next(off for share, off in near[1] if share >= x - 1e-9)
                if not too_dark(pics[i], dots):
                    found[i].add(dots)
    sums, out = [float(some.total or 1) for some in (mine, others)], []
    for i, sets in sorted(found.items()):
        sets = sorted(sets)
        if own:
            sets = [d for d, bad in zip(sets, search.barred(pics[i], sets, own, allow)) if not bad]
        if sets:
            out += [(a / sums[0], b / sums[1], d, i) for d, a, b in zip(sets, *[search.alike(pics[i], sets, some) for some in (mine, others)])]
    return sorted(out, key=lambda x: (-min(x[:2]), x[3], x[2]))[:3]


def works(caught, shown):
    """The versions in which a trigger works: it catches at least a tenth as much of the screen there as in the version where it does best.
    Both are ``{version: ms}``, ``shown`` the time the screen was up."""
    best = max([caught.get(v, 0) / float(ms) for v, ms in shown.items() if ms] or [0])
    return {v for v, ms in shown.items() if caught.get(v, 0) >= max(1, best * ms / 10)}


def look_of(shape, layout):
    """What a mask shows of a layout. Layouts of several screens can be one look through a mask."""
    return layout.ref & full(rects(shape))


def solve(items, pictures, rng, search=None, each=map, least=0.04, extra=0.04, weight=None, screens=None, again=None, rounds=2, common=None, bank=None, hard=0, listed=(), also=()):
    """Find the shared bank and the triggers of every screen.

    Every candidate is compared with every picture. ``search``: a :class:`Search`; ``each``: a ``map``
    that may use threads (useful with :class:`FastSearch`); ``screens``: all screen numbers, also those without a layout;
    ``again``: a function that is given, per screen, the pictures no mask catches so far and the layouts that have one, and
    returns more items, which are added to ``items``; it is asked up to ``rounds`` times. ``common``: a function that makes items of
    layouts that a trigger could share with a version it does not work in (see :func:`unite`). An item marked ``whole`` is one
    exact picture (:func:`whole_picture`), one marked ``detail`` a detail that unlike screens share. ``bank``: masks that were chosen
    before, the first ``hard`` of them for PIN2DMD; then no others are tried, and only triggers are looked for. Returns a dictionary:

    ``shapes`` all candidate masks; ``bank`` mask numbers, those for PIN2DMD first (``hard`` many) and each used by some
    trigger; under free, the number of the mask that keeps the whole picture, which stands for no mask at all; ``gains``, for
    either tool, what the triggers listed for each mask, those before it and whole pictures catch together, all screens counting as in ``counts``; ``serum`` and ``pin2dmd``: for either tool, per screen a list of ``(mask, item, share of time,
    share of appearances, margin)``, each adding at least ``extra`` to the ones before, whole pictures last; ``shared`` for
    screens that ``serum`` leaves half uncovered, ``(mask, item, share, share, {other screen: ms})`` for looks that other screens
    share, which is all a ``detail`` is ever used for; ``forms`` for each ``(mask, item)`` used, the forms that stray no more than
    the four-level one does, give or take the usual allowance; ``where``: for either tool and each of its ``(mask, item)``, how long it fires in
    each place (screen number and version); ``parts`` the share of its screen it catches in each version; ``counts`` how much every
    screen counted; ``alone``: for each ``(tool, screen, mask, item)`` that does not work in every version that shows the screen, see
    :func:`works`, per version it is missing in: the largest share of what it catches that any mask at all could catch that also catches
    ``OPEN`` of the screen there, 0 if none can, see :func:`unite`; the share of the screen there that no trigger of the
    tool catches that works both there and where this one does; and whether masks that serve every version catch the screen there with
    codes of their own. The first is None where one of the others settles it. ``some_only``: for either tool the masks that do not serve
    every version that shows their screens, and those they do. ``told``: for either tool, per screen the share that its triggers catch, the share
    caught by looks that no other screen shows, and the most of that there would be with all masks tried. ``visible``: how long each screen was up in each version, not counting
    pictures with too little to see for any mask, which are left out of all this.
    """
    search, weight = search or Search(pictures), weight or {}
    # with the masks given, a kind of appearance that the sample misses would be left without a trigger for good, so the sample is larger then
    views = sample_views(pictures, set(screens or ()) | {it["layout"].screen for it in items}, rng, shows=60 if bank is None else MANY, weight=weight)
    shapes, fixed = (pool(items), None) if bank is None else (list(bank), hard)
    if also:        # masks of an earlier list: each search tries others, and one that people use already should stay if it does as well
        had = {rects(shape) for shape in shapes}
        shapes += [shape for shape in also if rects(shape) not in had]
    if (WHOLE,) not in shapes:
        shapes.append((WHOLE,))
    free = shapes.index((WHOLE,))             # keeps the whole picture, so it is no mask at all
    clash_ms, covers, right = {}, {}, {}      # per mask and layout
    homes, apart = {}, {}                     # per mask and layout, for each version: the screens it belongs to; per form, whether it fires on no other
    single, usable = {}, {}                   # the same for bit planes: what a code catches and with which planes, and per plane how much it strays: a place in STEPS
    steps = (STRAY_SHARE,) + LAST_RESORT

    stands = {}         # per mask and layout: the layout as it counts there, see stand_in()
    fitting, copies = collections.defaultdict(list), {}       # per mask the layouts compared with it; and see the_one()
    clean_pairs = set()         # the pairs of mask and layout for which the mask strays no more than usual, see within()

    def the_one(x, key=None):
        """The one copy kept of equal results: there are millions of pairs of mask and layout, and most have one of a few."""
        return copies.setdefault(x if key is None else key, x)

    def as_item(m, k):
        return stands.get((m, k), items[k])

    def home(m, k):
        if (m, k) not in homes:
            some = _home(as_item(m, k), rects(shapes[m]), "levels", pictures.versions)
            homes[m, k] = the_one(some, tuple(map(frozenset, some)))
        return homes[m, k]

    def variants(k):
        return items[k].get("group", frozenset()) | {items[k]["layout"].screen}

    def lone(shape, some, form, found):
        """For each layout and version, whether a trigger is for this screen and its variants alone and :data:`HARDLY` fires on any other, for
        whatever reason that is allowed, but for those drawn over it, which do show it. ``found``: from :meth:`Search.clash_by`, with ``apart``."""
        dots, out = rects(shape), []
        for it, row in zip(some, found):
            mine, own = it.get("group", frozenset()) | {it["layout"].screen}, _home(it, dots, form, pictures.versions)
            away = 5 if any(it.get("over_in", {}).values()) and not solid(dots, it["layout"], form) else 3
            out.append([own[v] <= mine and part[away] <= allowed(it, v, HARDLY) for v, part in enumerate(row)])
        return out

    def inside(n, bits, some):
        """The part of ``bits`` in versions for which ``some`` is true, where that is at least :data:`APART` of the screen."""
        times, shows, caught = 0, 0, caught_in(bits, views[n])
        for v, part in views[n][3].items():
            if some[v] and caught[v] >= APART:
                times, shows = times | part[0], shows | part[1]
        return bits[0] & times, bits[1] & shows

    def only_here(m, k, used):
        return [all(apart[m, k].get(form, never)[v] for form in used) for v in range(pictures.versions)]
    never = [False] * pictures.versions

    def told(m, k, bits, used=("levels",)):
        """What a trigger with these forms catches, followed by the part of it in versions where it fires on no other screen.
        Nothing for a whole picture: that hardly any still of an animation comes back elsewhere is no merit."""
        return tuple(bits[:2]) + ((0, 0) if m == free else inside(items[k]["layout"].screen, bits, only_here(m, k, used)))

    def planes_of(codes, m, k):
        return [form for form in codes[m, k] if form.startswith("plane")]

    def as_safe(name, key, other, versions, codes):
        """Whether trigger ``key`` belongs to no screen in these versions that the ``other`` does not belong to, and fires on no further one if that does not."""
        (some, most), (here, there) = [home(*x) for x in (key, other)], [only_here(*x, used=("levels",) if name == "serum" else planes_of(codes, *x)) for x in (key, other)]
        return all(some[v] <= most[v] | variants(other[1]) and (here[v] or not there[v]) for v in versions)

    def also_as(shape, some, usual, found, form):
        """For each layout, how much more a code of another form strays than the four-level one: the first of ``steps`` that is enough, or None.
        ``found`` and ``usual``: from :meth:`Search.clash_by`, the first with ``apart``."""
        dots, out = rects(shape), []
        for it, rows, before in zip(some, found, usual):
            def good(share):
                for v, ((ms, _, here, away, far), (was, _, was_here, was_away, was_far)) in enumerate(zip([row[:5] for row in rows], [row[:5] for row in before])):
                    more = here / float(here + away or 1) < was_here / float(was_here + was_away or 1) - max(0.02, share)
                    if (far and not was_far) or ms > was + allowed(it, v, share) or (more and away > was_away + allowed(it, v, share)):
                        return False
                return True
            step = next((j for j, share in enumerate(steps) if good(share)), None) if popcount(seen_as(it["layout"].ref, dots, form)) >= LEAST_LIT // 2 else None
            # a mask of the last resort takes a little of short screens: this code of it may not take more either
            out.append(step if step is None or not any(row[4] for row in rows) or all(row[6] <= allowed(it, v, LAST_RESORT[-1]) for v, row in enumerate(rows)) else None)
        return out

    def modest(it, dots):
        """Whether all the time that a mask takes of other screens, also of short ones that always follow its own, is as little as the last resort allows."""
        by = collections.Counter()
        for place, ms in search.taken(search.matching(it["layout"].ref, dots, "levels"), _own(it, dots, versions=pictures.versions)).items():
            by[place >> 8] += ms
        return all(ms <= allowed(it, v, LAST_RESORT[-1]) for v, ms in by.items())

    def worst(rows):
        """Share of its time a trigger is on its own screens, in the version where that is lowest. A second is too short to tell."""
        shares = [row[2] / float(row[2] + row[3]) for row in rows if row[2] + row[3] >= 1000]
        here, away = sum(r[2] for r in rows), sum(r[3] for r in rows)
        return min(shares + [here / float(here + away or 1)])

    def compare(numbers, start=0):
        """Compare masks with the layouts from number ``start`` on."""
        def job(m):
            dots = rects(shapes[m])
            ks = [k for k, it in enumerate(items) if k >= start and it["layout"].screen in views and
                  (dots == ALL if it.get("whole") else fits(dots, it["layout"]))]
            some = [items[k] for k in ks]
            if not ks:
                return m, [], [], [], [], {}, []
            found = search.clash_by(shapes[m], some, apart=True)
            only = [{"levels": x} for x in lone(shapes[m], some, "levels", found)]
            # bit planes matter only for what may be used at all
            fit = [j for j, (it, rows) in enumerate(zip(some, found)) if not it.get("detail") and within(astray(rows), it, LAST_RESORT[-1])]
            plane, left = [{} for _ in ks], [some[j] for j in fit]
            both = search.clash_by(shapes[m], left, ("plane0", "plane1"), apart=True) if fit else []
            for form, rows in (("plane0", both[:len(fit)]), ("plane1", both[len(fit):])) if fit else ():
                for j, step, only[j][form] in zip(fit, also_as(shapes[m], left, [found[j] for j in fit], rows, form), lone(shapes[m], left, form, rows)):
                    if step is not None:
                        plane[j][form] = step
            fit = [j for j in fit if 0 in plane[j].values()]
            alone = dict(zip(fit, search.cover(shapes[m], [some[j] for j in fit], views, [strays(plane[j]) for j in fit])))
            # no more than what is kept, for the results of all masks may be waiting at once
            return (m, ks, [(the_one(tuple(astray(rows))), worst(rows)) for rows in found], search.cover(shapes[m], some, views),
                    [the_one(x, tuple(x.items())) for x in plane], alone, [the_one(x, tuple([(form, tuple(y)) for form, y in x.items()])) for x in only])
        for m, ks, found, seen, plane, alone, only in each(job, numbers):
            fitting[m] += ks
            for j, (k, (times, sure), bits) in enumerate(zip(ks, found, seen)):
                key = m, k
                apart[key] = only[j]
                clash_ms[key], covers[key], right[key] = times, the_one(told(m, k, bits)), sure
                if within(clash_ms[key], items[k]):
                    clean_pairs.add(key)
                if plane[j]:
                    usable[key] = plane[j]
                if j in alone:
                    single[key] = the_one((told(m, k, alone[j], strays(plane[j])), strays(plane[j])))
        stand_in(numbers, start)

    def stand_in(numbers, start=0):
        """Two layouts can be one look through a mask. If it is safe for one of them, which counts the screen of the other as its own there, then the
        trigger is in the list with that screen beside it anyway, and it may be listed for that screen as well. So the second layout counts as the first
        does. It still wants a mask of its own, so the searches that follow go by what it is by itself."""
        def job(m):
            good, bad, out = collections.defaultdict(list), [], []
            sel = full(rects(shapes[m]))
            for k in fitting[m]:
                if (m, k) not in stands and not items[k].get("detail") and not items[k].get("whole"):
                    if (m, k) in clean_pairs:
                        good[items[k]["layout"].ref & sel].append(k)
                    else:
                        bad.append(k)
            for k in bad if good else ():
                n, on = items[k]["layout"].screen, items[k].get("on") or range(pictures.versions)
                same = [j for j in good.get(items[k]["layout"].ref & sel, ()) if (j >= start or k >= start) and all(n in home(m, j)[v] for v in on)]
                if same:
                    j = max(same, key=lambda j: (sum(items[j].get("shown", {}).values()), -j))
                    planes = strays(usable.get((m, j), {}))
                    out.append((k, j, planes, search.cover(shapes[m], [items[k]], views, [planes])[0] if planes else None))
            return m, out
        for m, out in each(job, [m for m in numbers if m != free]):
            for k, j, planes, bits in out:
                there = items[j]
                stands[m, k] = dict(items[k], times=list(clash_ms[m, j]), group=items[k].get("group", frozenset()) | there.get("group", frozenset()) | {there["layout"].screen},
                                    **{name: there[name] for name in ("screens", "screens_in", "over", "over_in", "shown") if name in there})
                homes[m, k], apart[m, k] = home(m, j), apart[m, j]
                right[m, k], covers[m, k] = right[m, j], told(m, k, covers[m, k][:2])
                usable.pop((m, k), None)
                single.pop((m, k), None)
                if (m, j) in usable:
                    usable[m, k] = usable[m, j]
                if planes:
                    single[m, k] = told(m, k, bits, planes), planes

    def strays(plane, step=0):
        """The planes whose code strays no more than ``step`` allows."""
        return tuple(sorted(form for form, j in plane.items() if j <= step))

    def astray(rows):
        """How long a mask strays in each version, by :meth:`Search.clash_by`: longer than anything allowed where it takes too much of another screen."""
        return [row[0] + (row[4] << 40) for row in rows]

    def within(times, item, share=STRAY_SHARE):
        """Whether a mask strays no more than allowed, in every version."""
        return all((ms & (1 << 40) - 1 if share == LAST_RESORT[-1] else ms) <= allowed(item, v, share) for v, ms in enumerate(times))

    def pair_up(start=0):
        """Two rectangles together, for layouts that no single rectangle singles out."""
        if fixed is not None:
            return
        lone = sorted({k for k, it in enumerate(items) if k >= start and not it.get("detail") and not it.get("whole") and not it.get("listed")}
                      - {k for _, k in clean_pairs})
        have = set(shapes)
        pairs = sorted({tuple(sorted((a, b))) for k in lone for n, a in enumerate(items[k]["own"][:8])
                        for b in items[k]["own"][n + 1:8] if not overlap(a, b)} - have)
        shapes.extend(pairs)
        compare(range(len(shapes) - len(pairs), len(shapes)))

    def add_up(start=0, always=False):
        """Up to four rectangles together, for layouts that no pair singles out either: to the best one so far, add the rectangle that
        rules out the most of what still looks the same. Only where they would catch something new, unless ``always``: then more
        rectangles are allowed too, and they may be small ones that have enough lit dots only between them."""
        if fixed is not None:
            return
        most, number, passed = MOST_PARTS if always else PARTS, {shape: m for m, shape in enumerate(shapes)}, collections.defaultdict(lambda: (0, 0, 0, 0))
        singled = set(clean_pairs)
        for key in singled:
            n = items[key[1]]["layout"].screen
            passed[n] = tuple(a | b for a, b in zip(passed[n], covers[key]))
        done, tried = {k for _, k in singled}, collections.defaultdict(list)
        for m, k in clash_ms:
            if k >= start and k not in done and not items[k].get("detail") and not items[k].get("whole") and not items[k].get("listed") and len(shapes[m]) < most:
                tried[k].append(m)
        for k in range(start, len(items)) if always else ():
            if k not in done and not items[k].get("detail") and not items[k].get("whole") and not items[k].get("listed"):
                tried[k]        # also those that no rectangle fits

        new = sorted({shape for shape in each(lambda k: build(k, tried[k], most, None if always else passed), sorted(tried)) if shape} - set(number))
        shapes.extend(new)
        compare(range(len(shapes) - len(new), len(shapes)))

    def build(k, starts, most, passed=None, form="levels"):
        """A mask for layout ``k`` made of rectangles, starting from the best mask of ``starts``. For ``form`` a bit plane, one whose code
        tells the screen apart on either plane of every picture."""
        it, lay = items[k], items[k]["layout"]
        look = seen_as(lay.ref, ALL, form)
        enough, marks = (LEAST_LIT, lay.marks) if form == "levels" else (LEAST_LIT // 2, lay.marks & look)
        more, there = [], 0         # for each dot the largest rectangle it is in
        for r in sorted(maximal_rects(lay.stable), key=lambda r: (-(r[2] - r[0]) * (r[3] - r[1]), r)):
            if rect(*r) & ~there:
                more.append((r, rect(*r)))
                there |= rect(*r)

        def lights(area):
            return popcount(marks & area)
        if starts:
            m = min(starts, key=lambda m: (sum(clash_ms[m, k]), m))
            if passed is not None:      # what it would catch of its screen alone counts too, once it is safe
                bits = covers[m, k][:2] + inside(lay.screen, covers[m, k], [some <= variants(k) for some in home(m, k)])
                new = tuple(b & ~h for b, h in zip(bits, passed[lay.screen]))
                if max(_worth(new, views[lay.screen]), ALONE * _worth(new[2:], views[lay.screen])) < extra:
                    return None
            parts, dots = list(shapes[m]), rects(shapes[m])
        else:
            r, dots = max(more, key=lambda x: (lights(x[1]), x[0]))
            parts = [r]
        while True:
            left, alike = search.rivals(dots, it, form)
            clean = within(left, it) and not (dots and any(row[4] for row in search.clash_by((), [it], form, dots)[0]))
            if clean and lights(dots) >= enough:
                parts = [r for r in parts if not any(q != r and not rect(*r) & ~rect(*q) for q in parts)]
                return tuple(sorted(parts)) if fits(dots, lay) and dots != ALL else None
            if len(parts) >= most:
                return None
            gain, r, area = max(((ms, lights(area & ~dots), popcount(area & ~dots)), r, area)
                                for ms, (r, area) in zip([0] * len(more) if clean else search.ruled_out(look, alike, [area for _, area in more], form), more))
            if not any(gain[:2]):
                return None
            parts.append(r)
            dots |= area

    def add_planes(start=0):
        """For tools that compare bit planes: larger masks for looks that a mask of their own singles out with four levels only. Those that
        together catch the most of what no plane code catches yet, three times over if some come to nothing."""
        if fixed is not None:
            return
        tried = set()
        for _ in range(3):
            have, offers = {n: (0, 0, 0, 0) for n in views}, collections.defaultdict(dict)
            for m, k in clash_ms:
                n = items[k]["layout"].screen
                if (m, k) not in clean_pairs or items[k].get("detail") or items[k].get("whole") or items[k].get("listed"):
                    continue
                if (m, k) in single:
                    have[n] = tuple(a | b for a, b in zip(have[n], single[m, k][0]))
                elif k >= start and k not in tried:
                    old = offers[n].get(k)
                    if old is None or (_worth(covers[m, k], views[n]), -m) > (_worth(covers[old, k], views[n]), -old):
                        offers[n][k] = m
            todo = []
            for n, best in sorted(offers.items()):
                need = extra / weight.get(n, 1)
                got = take([(covers[m, k], right[m, k], 0, -k, (k, m)) for k, m in sorted(best.items())], views[n], need, need, have[n], 12)[0]
                todo += [(o[4], form) for o in got for form in ("plane0", "plane1")]
            tried |= {k for (k, _), _ in todo}
            new = sorted({shape for shape in each(lambda x: build(x[0][0], [x[0][1]], PARTS, form=x[1]), todo) if shape} - set(shapes))
            if not todo:
                break
            shapes.extend(new)
            compare(range(len(shapes) - len(new), len(shapes)))

    all_taken = {}
    poor = {n: {} for n in views}         # per screen the versions in which it has next to nothing without masks that stray by some share more

    def fine(key, times):
        it, n = as_item(*key), items[key[1]]["layout"].screen
        times = it.get("times", times)
        return not it.get("detail") and ((within(times, it) if key in stands else key in clean_pairs) or any(
            within(times, it, share) and serves(covers[key], n, some) and (share != LAST_RESORT[-1] or max(times) < 1 << 40 or little(key, it)) for share, some in poor[n].items()))

    def little(key, it):
        """:func:`modest` for the four-level code, worked out once."""
        if key not in all_taken:
            all_taken[key] = modest(it, rects(shapes[key[0]]))
        return all_taken[key]

    def serves(bits, n, versions):
        """Whether it catches something of the screen in one of the versions."""
        return bool(versions) and any(x >= LITTLE for v, x in caught_in(bits, views[n]).items() if v in versions)

    def sorted_pairs():
        """The pairs that are fine in any case, and those that are only :func:`fine` on a screen that has next to nothing, if at all."""
        sure, others = [], []
        for key, times in clash_ms.items():
            if not items[key[1]].get("detail"):
                if key in clean_pairs or key in stands:
                    sure.append(key)
                elif within(times, items[key[1]], LAST_RESORT[-1]):
                    others.append(key)
        return sure, others

    def joined(keys, table, start=None):
        """Per screen, what pairs catch together, and with what ``start`` says is caught. ``table``: what each of them catches."""
        union = dict(start or {n: (0, 0) for n in views})
        for key in keys:
            n, bits = items[key[1]]["layout"].screen, table[key]
            union[n] = (union[n][0] | bits[0], union[n][1] | bits[1])
        return union

    def covered(union, base=None):
        """How much of each screen that is, per version. ``base``: per screen what is caught besides; then only the share of time counts, for
        a few codes of whole pictures can catch many appearances for a moment."""
        if base:
            return {n: {v: popcount((u[0] | base[n][0]) & times) / float(popcount(times)) for v, (times, _) in views[n][3].items()} for n, u in union.items()}
        return {n: caught_in(u, views[n]) for n, u in union.items()}

    def resort(ok):
        """For bit planes, what each pair catches and with which planes. Where that leaves a screen with next to nothing, codes that stray more count too."""
        table, alone, union = {key: single[key] for keys in ok.values() for key in keys if key in single}, collections.defaultdict(set), None
        for m, k in [key for keys in ok.values() for key in keys] if listed else ():       # codes that stray more, but were let in when the masks were chosen
            some = tuple(form for form in listed.get((m, k), ()) if form in usable.get((m, k), {}))
            if len(some) > len(table.get((m, k), (0, ()))[1]):
                table[m, k] = told(m, k, search.cover(shapes[m], [items[k]], views, [some])[0], some), some
        more = [key for m, keys in ok.items() if m != free for key in keys if key in usable and any(usable[key].values())]
        for step in range(1, len(steps)):
            if union is None:
                seen = {key: x[0] for key, x in table.items()}
                union, whole = joined([key for key in seen if key[0] != free], seen), with_whole({key: seen[key] for key in ok.get(free, ()) if key in seen})
                masks, every = covered(union), covered(union, whole)
            for n in views:
                alone[n] = {v for v, x in masks[n].items() if x < 0.5 and every[n][v] < CLEAN}
            todo = collections.defaultdict(list)
            for m, k in more:
                n = items[k]["layout"].screen
                if alone[n] and len(strays(usable[m, k], step)) > len(table.get((m, k), (0, ()))[1]) and serves(covers[m, k], n, alone[n]):
                    todo[m].append(k)
            union = union if not todo else None
            for m, got in zip(sorted(todo), each(lambda m: search.cover(shapes[m], [items[k] for k in todo[m]], views, [strays(usable[m, k], step) for k in todo[m]]), sorted(todo))):
                table.update({(m, k): (told(m, k, bits, strays(usable[m, k], step)), strays(usable[m, k], step)) for k, bits in zip(todo[m], got)})
        return table
    compare(range(len(shapes)))
    pair_up()
    add_up()

    def uncaught(tired=()):
        """Per screen, the pictures that no layout with a mask for this screen alone catches, and those layouts. ``tired``: layouts that do not count."""
        best = {}
        sure, others = sorted_pairs()
        for m, k in sure + [key for key in others if fine(key, clash_ms[key])]:
            if right[m, k] >= CLEAN and k not in tired and any(only_here(m, k, ("levels",))) and not items[k].get("whole"):
                best[k] = max(best.get(k, (0, -m)), (_worth(covers[m, k], views[items[k]["layout"].screen]), -m))       # the first of those that catch the most
        best = {k: (x, -m) for k, (x, m) in best.items()}
        have = collections.defaultdict(list)
        for k in sorted(best):
            have[items[k]["layout"].screen].append(items[k]["layout"])
        caught = {n: set() for n in have}

        def note(k):
            # added up at once: the lists of all layouts together would be many times as long as that of all pictures
            caught[items[k]["layout"].screen].update(search.matches(full(rects(shapes[best[k][1]])), look_of(shapes[best[k][1]], items[k]["layout"])))
        list(each(note, sorted(best)))
        left = collections.defaultdict(list)
        for i, s in enumerate(pictures.seen):
            for n in sorted({place & 255 for place, v in s.items() if v[0]}):
                if n in views and i not in caught.get(n, ()):
                    left[n].append(i)
        return {n: (ids, have[n]) for n, ids in left.items()}

    def extend(more):
        """Take in further layouts and the masks they suggest. Returns the number of the first."""
        old, had = len(items), set(shapes)
        new = [shape for shape in pool(more) if shape not in had] if fixed is None else []
        items.extend(more)
        compare(range(len(shapes)), old)
        shapes.extend(new)
        compare(range(len(shapes) - len(new), len(shapes)))
        pair_up(old)
        return old
    for _ in range(rounds if again else 0):
        more = again(uncaught())
        if not more:
            break
        add_up(extend(more))
    add_planes()
    gaps, forms, struck = {}, {}, set()         # struck: codes of bit planes that fire through another mask of the list
    dropped = {"serum": set(), "pin2dmd": set()}        # (mask, screen): not used, see drop()
    crowd = {"serum": set(), "pin2dmd": set()}          # (mask, item): left out, see together()

    def shares(n, bits):
        return popcount(bits[0]) / float(len(views[n][0])), popcount(bits[1]) / float(len(views[n][1]) or 1)

    def with_whole(covers):
        """Per screen, what the best few codes of whole pictures catch."""
        by, out = collections.defaultdict(list), {n: (0, 0, 0, 0) for n in views}
        for (m, k), bits in covers.items():
            if m == free:
                by[items[k]["layout"].screen].append((bits, right[m, k], 0, -k, k))
        for n, offers in by.items():
            need = max(least, extra) / weight.get(n, 1)       # they stand in for a mask, so they have to be worth as much
            out[n] = take(offers, views[n], need, need, most=MOST_WHOLE)[1]
        return out

    def assign(ok, bank, hard, planes):
        """The triggers of every screen for either tool, given the masks in order; and the pairs a PIN2DMD pack cannot have. ``ok``: the pairs by mask.
        ``planes``: what the pairs of these masks with a code for a bit plane catch, and the planes."""
        def least_of(n):
            return min(extra / weight[n], FEW / 2) if weight.get(n, 1) > 1 else extra      # the two shares are halved, see caught_in()
        place = {m: j for j, m in enumerate(bank)}
        offer = {"serum": collections.defaultdict(dict), "pin2dmd": collections.defaultdict(dict)}
        for m, k in [key for m in [free] + bank for key in ok.get(m, ())]:
            n = items[k]["layout"].screen
            for name, there, bits in (("serum", (m, n) not in dropped["serum"] and (m, k) not in crowd["serum"], covers[m, k]),
                                      ("pin2dmd", (place.get(m, hard) < hard or m == free) and (m, k) in planes, planes.get((m, k), (0,))[0])):
                if there:
                    offer[name][n][m, bits] = min(k, offer[name][n].get((m, bits), k), key=lambda k: (-right[m, k], k))
        asked = {}
        for name, by in offer.items():
            for n, d in by.items():
                ranked, need = sorted(d, key=lambda key: (-_value(key[1], views[n]), place.get(key[0], -1), d[key])), least_of(n)
                lone, rest = [key for key in ranked if key[0] != free], [key for key in ranked if key[0] == free]
                # the best ones, and in any case enough of them to catch all that can be caught
                must = {o[4] for o in take([(bits, right[m, d[m, bits]], 0, -place[m], (m, bits)) for m, bits in lone], views[n], min(need, LITTLE / weight.get(n, 1)), need)[0]}
                asked[name, n] = [(m, d[m, bits], bits) for m, bits in lone[:40] + [key for key in lone[40:] if key in must] + rest[:20]]
        every = sorted({(m, k) for rows in asked.values() for m, k, _ in rows})

        # One mask and one look give one set of codes, whatever number of screens the look is listed for.
        alike = collections.defaultdict(lambda: collections.defaultdict(list))
        for m, k in every:
            alike[m][look_of(shapes[m], items[k]["layout"])].append(k)

        def forms_of(todo):
            m, groups = todo
            merged = [dict(items[ks[0]], shown={v: max(as_item(m, k).get("shown", {}).get(v, 0) for k in ks) for v in range(pictures.versions)},
                           **{name: frozenset().union(*[as_item(m, k).get(name, ()) for k in ks]) for name in ("screens", "over", "group")}) for ks in groups]
            for it, ks in zip(merged, groups):
                for name in ("screens", "over"):
                    it[name + "_in"] = {v: frozenset().union(*[as_item(m, k).get(name + "_in", {}).get(v, as_item(m, k).get(name, ())) for k in ks]) for v in range(pictures.versions)}
            for it, ks in zip(merged, groups):
                it["group"] |= {items[k]["layout"].screen for k in ks}
            usual, good = search.clash_by(shapes[m], merged), [["levels"] for _ in merged]
            planed = search.clash_by(shapes[m], merged, ("plane0", "plane1"), apart=True)
            for form, rows in ("shape", search.clash_by(shapes[m], merged, "shape", apart=True)), ("plane0", planed[:len(groups)]), ("plane1", planed[len(groups):]):
                for out, ks, step in zip(good, groups, also_as(shapes[m], merged, usual, rows, form)):
                    if (m, look_of(shapes[m], items[ks[0]]["layout"]), form) in struck:
                        continue
                    if step == 0 or (step and form != "shape" and all(form in planes[m, k][1] for k in ks if (m, k) in planes) and any((m, k) in planes for k in ks)):
                        out.append(form)
            return [((m, ks), out) for ks, out in zip(groups, good)]
        groups = {m: [tuple(sorted(set(ks))) for _, ks in sorted(by.items())] for m, by in alike.items()}
        todo = [(m, gs[j:j + 200]) for m, gs in ((m, [ks for ks in gs if (m, ks) not in forms]) for m, gs in sorted(groups.items())) for j in range(0, len(gs), 200)]
        for got in each(forms_of, todo):
            forms.update(got)
        group = {(m, k): (m, ks) for m, gs in groups.items() for ks in gs for k in ks}

        def gap(m, k, most=AMPLE):
            """:meth:`Search.margin`, once. The exact number, for which ``most`` has to be :data:`DOTS`, takes longer."""
            value, limit = gaps.get((m, k), (0, 0))
            if value == limit < most:
                value, limit = gaps[m, k] = search.margin(shapes[m], as_item(m, k), most), most
            return min(value, most)

        def by_chance(m, k):
            """Whether the look is only typed letters or a value that a few recordings happened to share, and another screen comes close to it."""
            lay, some = items[k]["layout"], home(m, k)
            return (m != free and len(lay.runs) <= CHANCE and 2 * len(lay.runs) < len(runs_of[lay.screen]) and not any(own - variants(k) for own in some) and gap(m, k) <= NEAR)

        def has_plane(m, k):
            return any(f.startswith("plane") for f in forms[group[m, k]])

        def codes_of(m, k):
            return {seen_as(items[k]["layout"].ref, rects(shapes[m]), f) for f in forms[group[m, k]] if f.startswith("plane")}

        def joined(offers):
            have = (0, 0, 0, 0)
            for o in offers:
                have = tuple(a | b for a, b in zip(have, _four(o[0])))
            return have

        def pick(name, n):
            rows, need = [x for x in asked.get((name, n), []) if not by_chance(*x[:2])], least_of(n)
            if name == "pin2dmd":       # fewer planes may be left than the pair had by itself
                rows = [(m, k, bits if set(planes[m, k][1]) <= set(forms[group[m, k]]) else
                         told(m, k, search.cover(shapes[m], [items[k]], views, [planes_of(forms, *group[m, k])])[0], planes_of(forms, *group[m, k])))
                        for m, k, bits in rows if has_plane(m, k)]
            offers = [(bits, right[m, k], lambda m=m, k=k: BONUS / 2 * (gap(m, k) / float(AMPLE) + (name == "serum" and place.get(m, hard) < hard and has_plane(m, k))),
                       -place.get(m, 0), (m, k)) for m, k, bits in rows]
            taken, have = take([o for o in offers if o[4][0] != free], views[n], min(need, LITTLE / weight.get(n, 1)), need)
            # one that is up on other screens as well flashes there: it is not worth a little more time, or one rare appearance
            sure, before = [o for o in offers if o[4][0] != free and o[1] >= SURELY], have
            for o in [o for o in reversed(taken) if o[1] < SURELY]:
                rest = [x for x in taken if x is not o]
                gone = before[1] & ~joined(rest)[1]
                if rest and all(popcount(gone & shows) <= FILL * popcount(shows) for _, shows in views[n][3].values()):
                    new, have = take([x for x in sure if x not in rest], views[n], need, need, joined(rest))        # surer ones may make up for it
                    lost = before[0] & ~have[0]
                    if all(popcount(lost & times) < OPEN * popcount(times) for times, _ in views[n][3].values()):
                        taken = rest + new
            have = joined(taken)
            more, have = take([o for o in offers if o[4][0] == free], views[n], need, need, have, MOST_WHOLE)
            taken += more
            for o in reversed(taken) if name == "pin2dmd" else ():       # one whose codes are all in the others adds nothing
                if codes_of(*o[4]) <= set().union(*[codes_of(*x[4]) for x in taken if x is not o] or [set()]):
                    taken = [x for x in taken if x is not o]
            if name == "serum":         # a solid block looks the same in several layouts, and each counts what it catches there: that is one trigger
                same = collections.OrderedDict()
                for o in taken:
                    same.setdefault((o[4][0], look_of(shapes[o[4][0]], items[o[4][1]]["layout"])), []).append(o)
                taken = [(joined(some),) + some[0][1:] for some in same.values()]
            return [(m, k) + shares(n, bits) + (gap(m, k, DOTS),) for bits, _, _, _, (m, k) in taken], have
        todo = [(name, n) for name in offer for n in views]
        lists = {name: {} for name in offer}
        for (name, n), got in zip(todo, each(lambda one: pick(*one), todo)):
            lists[name][n] = got
        out = {name: {n: got[0] for n, got in table.items()} for name, table in lists.items()}
        used = sorted({(t[0], t[1]) for table in out.values() for ts in table.values() for t in ts})
        codes = {key: forms[group[key]] for key in used}
        # A PIN2DMD code is not tied to its mask: it fires wherever any mask of the pack, or none, leaves the same dots
        chosen = [(t[0], t[1]) for ts in out["pin2dmd"].values() for t in ts]
        keep = sorted({m for m, _ in chosen if m != free})

        def elsewhere(key):
            m, k = key
            bad, dots = [], rects(shapes[m])
            for form in codes[key][1:]:
                value = seen_as(items[k]["layout"].ref, dots, form) if form != "shape" else 0
                for other in keep + [None] if value else []:
                    seen = ALL if other is None else rects(shapes[other])
                    if other != m and seen != dots and not value & ~seen:
                        it = dict(as_item(m, k), layout=_Look(items[k]["layout"].screen, value))
                        if not within(astray(search.clash_by(((0, 0, 0, 0),), [it], "plane0", seen)[0]), it, steps[usable.get(key, {}).get(form, 0)]):
                            bad.append(form)
                            break
            return bad
        wrong = {key: bad for key, bad in zip(chosen, each(elsewhere, chosen)) if bad}
        for (m, k), bad in wrong.items():
            forms[group[m, k]] = [f for f in forms[group[m, k]] if f not in bad]
            struck.update((m, look_of(shapes[m], items[k]["layout"]), f) for f in bad)
        return out, {n: got[1] for n, got in lists["serum"].items()}, codes, {key for key in wrong if not has_plane(*key)}, bool(wrong)

    def together(lists, codes):
        """The triggers to leave out because those of one screen take too much of another between them, though none does alone: ``{tool: pairs}``.
        A PIN2DMD code fires through every mask of the pack that holds its dots. They are added one by one, once from the best to the least and once
        from the one that takes least, without those with which another screen goes over its limit; what catches more stays. With each trigger left
        out goes every other mask for the same layout that takes as much there: it would only be offered next."""
        keep = [rects(shapes[m]) for m in sorted({t[0] for ts in lists["pin2dmd"].values() for t in ts if t[0] != free})] + [ALL]

        def fired(name, m, k):
            dots, ref = rects(shapes[m]), items[k]["layout"].ref
            if name == "serum":
                return search.matches(full(dots), ref & full(dots))
            some = set()
            for value in {seen_as(ref, dots, form) for form in codes[m, k] if form.startswith("plane")}:
                for seen in {dots} | {x for x in keep if not value & ~x}:
                    for p in (0, 1):
                        some.update(search.matches(seen << p, value << p))
            return some

        def crowded(task):
            name, n = task
            at = collections.OrderedDict(((t[0], t[1]), packed(fired(name, t[0], t[1]))) for t in lists[name][n])
            homes = {(m, k): _own(as_item(m, k), rects(shapes[m]), versions=pictures.versions) for m, k in at}

            def over_limit(keys):
                own = [frozenset().union(*some) for some in zip(*[homes[key] for key in keys])]
                caps, last = search.caps(own), [key for key in keys if max(clash_ms[key]) >= 1 << 40]
                over = {place for place, ms in search.taken(set().union(*[numbers(at[key]) for key in keys]), own).items() if ms > caps.get(place, (ms,))[0]}
                # not where one that is only there as the last resort does it by itself
                return over - {place for key in last for place, ms in search.taken(numbers(at[key]), own).items() if place in over and ms > caps[place][0]}, own

            def added(order):
                """What stays if each is added in turn unless another screen then goes over its limit, and what does not, with the reason."""
                stay, lost = [], {}
                for key in order:
                    over, own = over_limit(stay + [key])
                    if over:
                        lost[key] = over, own
                    else:
                        stay.append(key)
                return stay, lost

            def worth(keys):
                have = (0, 0, 0, 0)
                for key in keys:
                    have = tuple(a | b for a, b in zip(have, _four(catches(name, *key, codes))))
                return _value(have, views[n])
            over, own = over_limit(list(at))
            if not over:
                return set()
            much, gone = {key: sum(search.taken(numbers(ids), own).values()) for key, ids in at.items()}, set()
            _, lost = max((added(list(at)), added(sorted(at, key=lambda key: much[key]))), key=lambda x: worth(x[0]))
            for key, (over, own) in lost.items():
                part = search.taken(numbers(at[key]), own)
                gone |= {(m, k) for m, k in codes if m == key[0] and items[k]["layout"].screen == n
                         and look_of(shapes[m], items[k]["layout"]) == look_of(shapes[m], items[key[1]]["layout"])} | {key}
                bad = [place for place in over if part.get(place)]
                gone |= {(m, k) for m, k in (offered_for(key[1]) if bad else ()) if m not in (key[0], free) and all(
                    search.taken(search.matches(full(rects(shapes[m])), look_of(shapes[m], items[k]["layout"])), own).get(place, 0) >= part[place] for place in bad)}
            return gone

        def offered_for(k):
            return [(m, k) for m in range(len(shapes)) if (m, k) in clash_ms and fine((m, k), clash_ms[m, k])]
        todo, out = [(name, n) for name, table in sorted(lists.items()) for n in sorted(table) if len(table[n]) > (name == "serum")], {}
        for (name, _), gone in zip(todo, each(crowded, todo)):
            if gone:
                out.setdefault(name, set()).update(gone)
        return out

    def settle(ok):
        """The bank and the triggers. A mask that no trigger needs is left out, and the others are put in order again."""
        def without(pairs, masks, gone):
            """Pairs by mask, but not those of ``masks`` for which ``gone`` is true."""
            some = {m: [key for key in keys if not gone(key)] if m in masks else keys for m, keys in pairs.items()}
            return {m: keys for m, keys in some.items() if keys}

        def unused(name, pairs):
            return without(pairs, {m for m, _ in dropped[name]}, lambda key: (key[0], items[key[1]]["layout"].screen) in dropped[name])
        table, every = resort(ok), {m: keys for m, keys in ok.items() if m != free}      # ``every``, ``pairs`` and ``planes``: pairs by mask
        seen, whole = {key: x[0] for key, x in table.items()}, {key: covers[key] for key in ok.get(free, ())}
        pairs, planes = unused("serum", every), unused("pin2dmd", by_first(table))
        start, base = (pairs, planes, every), None
        forms.clear()       # they go by what is allowed this time
        struck.clear()
        for some in crowd.values():
            some.clear()
        known = {}
        while True:
            if base is None:
                base = with_whole({key: bits for key, bits in whole.items() if key not in crowd["serum"]}), with_whole({key: seen[key] for key in planes.get(free, ())})
            if fixed is None:
                bank, _, hard = choose_bank(shapes, items, covers, pairs, views, least, counts, ({m: keys for m, keys in planes.items() if m != free}, seen), base=base, side=every, known=known)
            else:
                hers, his = set(pairs), {m for m in planes if m < fixed}
                bank, hard = sorted(his) + sorted(hers - his - {free}), len(his)
            lists, caught, codes, never, wrong = assign(ok, bank, hard, {key: table[key] for m in [free] + bank for key in planes.get(m, ())})
            needed = {name: {t[0] for ts in table.values() for t in ts} for name, table in lists.items()}
            idle = set(bank) - needed["serum"] - needed["pin2dmd"]
            spare = {m for m in bank[:hard] if m not in needed["pin2dmd"]} - idle
            many = {} if wrong or idle or spare else together(lists, codes)
            if wrong or many:       # choose again from all but those: other masks may only have been of no use beside them
                crowd["pin2dmd"] |= never
                for name, some in many.items():
                    crowd[name] |= some
                pairs, planes = [without(some, {m for m, _ in crowd[name]}, crowd[name].__contains__) for some, name in zip(start, ("serum", "pin2dmd"))]
                every, base = start[2], None
                continue
            if not idle and not spare:
                return bank, hard, lists, caught, codes
            pairs, every, planes = [{m: keys for m, keys in some.items() if m not in gone} for some, gone in ((pairs, idle), (every, idle), (planes, spare | idle))]

    # a screen counts for as many versions as show it, so a mask that works in all of them comes before one for a single version
    counts = {n: weight.get(n, 1) * len(views[n][3]) / float(pictures.versions) for n in views}

    def in_order(bank, hard, lists, codes):
        """The masks sorted by how much the triggers listed for them add, those for PIN2DMD first. Also what is caught up to each, for
        either tool, as a share of all screens: ``{tool: {mask: share}}``."""
        catch = {name: collections.defaultdict(dict) for name in lists}
        for name, table in lists.items():
            for n, ts in table.items():
                for t in ts:
                    catch[name][t[0]][n] = tuple(a | b for a, b in zip(catch[name][t[0]].get(n, (0, 0)), catches(name, t[0], t[1], codes)))

        def adds(name, m, have):
            return sum(counts[n] * _worth(tuple(b & ~h for b, h in zip(bits, have[name][n])), views[n]) for n, bits in catch[name][m].items())
        have, order, gains = {name: {n: catch[name][free].get(n, (0, 0)) for n in views} for name in lists}, [], {name: {} for name in lists}
        for name, left in (("pin2dmd", list(bank[:hard])), ("serum", list(bank[hard:]))):
            while left:
                m = max(left, key=lambda m: (adds(name, m, have), -left.index(m)))
                left.remove(m)
                order.append(m)
                for tool in lists:
                    for n, bits in catch[tool][m].items():
                        have[tool][n] = tuple(a | b for a, b in zip(have[tool][n], bits))
                    if catch[tool][m]:
                        gains[tool][m] = sum(counts[n] * _worth(bits, views[n]) for n, bits in have[tool].items()) / (sum(counts.values()) or 1)
        return order, gains

    def fires(name, m, k, codes):
        """The pictures on which a trigger fires in one tool."""
        dots, ref = rects(shapes[m]), items[k]["layout"].ref
        if name == "serum":
            return search.matches(full(dots), ref & full(dots))
        return frozenset().union(*[search.matches(dots << p, seen_as(ref, dots, form) << p) for form in codes[m, k] if form.startswith("plane") for p in (0, 1)])

    def where(name, m, k, codes):
        shown = collections.Counter()
        for i in frozenset(fires(name, m, k, codes)):       # as a set, for the order in which the places are listed
            for place, v in pictures.seen[i].items():
                shown[place] += v[0]
        return dict(shown)
    runs_of = collections.defaultdict(set)      # screen -> the recordings that have it
    for s in pictures.seen:
        for place, (ms, _, runs) in s.items():
            if ms:
                runs_of[place & 255] |= runs
    time = collections.defaultdict(lambda: collections.defaultdict(Times))      # screen -> version -> {picture: ms}, of those a mask can catch
    kin = {n: frozenset([n]).union(*[it.get("group", ()) for it in items if it["layout"].screen == n]) for n in views}

    def own_time(i, place):
        """How long a picture was up on a screen, but for an old one of an unlike screen that just stayed: the game drew nothing new then."""
        return pictures.seen[i][place][0] - sum(ms for (at, was), ms in pictures.long[i].items() if at == place and not was & kin[place & 255])
    for i, s in enumerate(pictures.seen):
        some = [(place, own_time(i, place)) for place, v in s.items() if v[0] and place & 255 in views]
        some = [x for x in some if x[1] > 0]
        if some and popcount(lit(pictures.pics[i])) >= LEAST_LIT:
            for place, ms in some:
                time[place & 255][place >> 8][i] = ms
    total = {n: {v: sum(some.values()) for v, some in by.items()} for n, by in time.items()}

    def hits_of(n, keys, codes, shows):
        """Per trigger of a screen the pictures of it on which it fires, :func:`packed`, and per version for how long the same triggers do: ``{version: {triggers: ms}}``.
        The triggers are the bits of a number, in the order of ``keys``."""
        up = frozenset().union(*[time[n][v] for v in shows])
        hits, by, sums = dict(zip(keys, each(lambda key: packed(i for i in fires(*key, codes=codes) if i in up), keys))), {}, {}
        for j, key in enumerate(keys):
            for i in numbers(hits[key]):
                by[i] = by.get(i, 0) | 1 << j
        for v in shows:
            some = sums[v] = collections.Counter()
            for i, ms in time[n][v].items():
                some[by.get(i, 0)] += ms
        return hits, sums

    def long(sums, bits):
        """For how long any of these triggers fires, by what :func:`hits_of` gives for a version."""
        return sum([ms for some, ms in sums.items() if some & bits])

    def owned_by(n, m, k):
        """Per version, the screens on which a mask in place of this trigger may fire, those drawn over its own included, and how long it may
        stray. It has to be as safe as the trigger: a screen that the trigger does not belong to is not excused because another look does."""
        on = items[k].get("on") or range(pictures.versions)
        every = frozenset().union(*[home(m, k)[v] for v in on])     # where the look is never up, a mask for it may do what it does elsewhere
        ours = [frozenset([n]) | (some if v in on else some | every) for v, some in enumerate(home(m, k))]
        over = [as_item(m, k).get("over_in", {}).get(v, as_item(m, k).get("over", ())) for v in range(pictures.versions)]
        share = max([STRAY_SHARE] + list(poor[n]))
        return tuple(some.union(more) for some, more in zip(ours, over)), tuple(max(STRAY_MS, share * sum(total.get(o, {}).get(v, 0) for o in some)) for v, some in enumerate(ours))

    proved = {}

    def limit(n, mine, others, own, allow, *how):
        """What :func:`unite` says. It is asked the same more than once."""
        key = (n, mine.digest, others.digest, own, allow) + how
        if key not in proved:
            proved[key] = unite(mine, others, pictures, search, own, allow, *how)
        return proved[key]

    def missing(lists, codes):
        """The triggers that do not work in every version that shows their screen, and whether any mask could: ``{(tool, screen, mask, item):
        {version: [limit, uncaught]}}``. Also the layouts such a mask could be made for, and in which versions each trigger works."""
        out, new, fine_in = {}, {}, {}
        for n in sorted(views):
            shows = {v: ms for v, ms in total.get(n, {}).items() if ms >= SHORTEST_MS}
            # one screen at a time, for the lists of pictures are long
            if len(shows) < 2:
                continue
            keys = [(name, t[0], t[1]) for name in sorted(lists) for t in lists[name].get(n, ())]
            (hits, sums), bit = hits_of(n, keys, codes, shows), {key: 1 << j for j, key in enumerate(keys)}
            good = {key: works({v: long(sums[v], bit[key]) for v in shows}, shows) for key in keys}
            fine_in.update({(key[0], n) + key[1:]: some for key, some in good.items()})
            left, todo, rests = {}, {}, {}
            for key, fine in good.items():
                for v in sorted(set(shows) - fine) if fine else ():
                    # what triggers of the same tool that work on both sides and are as safe catch is shared already
                    both = sum([bit[other] for other in good if other[0] == key[0] and good[other] >= fine | {v} and as_safe(key[0], other[1:], key[1:], fine, codes)])
                    rest = v, frozenset([some for some in sums[v] if not some & both])      # the pictures left, by the triggers that fire on them
                    left[key, v] = sum([sums[v][some] for some in rest[1]]) / float(total[n][v]), (v, frozenset(fine), hits[key], None) + owned_by(n, *key[1:])
                    todo[left[key, v][1]] = time[n][v]
                    if left[key, v][0] >= OPEN:
                        if rest not in rests:
                            caught = frozenset().union(*[numbers(hits[other]) for other in good if bit[other] & both])
                            rests[rest] = Times((i, ms) for i, ms in time[n][v].items() if i not in caught)
                        todo[left[key, v][1][:3] + (rest,) + owned_by(n, *key[1:])] = rests[rest]

            def of_each(job, tasks):
                """What ``job`` says of each task. Those for the same pictures of one side go together, and these are not kept."""
                some, out = {}, dict.fromkeys(tasks)
                for task in tasks:
                    some.setdefault(task[1:3], []).append(task)

                def turn(x):
                    mine = both_sides(n, *x)
                    return [job(mine, task) for task in some[x]]
                for x, rows in zip(some, each(turn, list(some))):
                    out.update(zip(some[x], rows))
                return [out[task] for task in tasks]
            got = dict(zip(todo, of_each(lambda mine, task: limit(n, mine, todo[task], task[4], task[5], OPEN if task[3] is None else None), list(todo))))
            # Where no safe mask will do, one might that also matches a screen with the same picture. Whose it is, the rules have to say
            # once it is known, and then the proof is made again.
            wide = [task for task in todo if task[3] is None and got[task][0] < MOSTLY] if common else []
            offers = [best for _, best in got.values()] + [[x for x in best if x[0] > got[task][0]] for task, best in zip(wide, of_each(
                lambda mine, task: in_common(mine, todo[task], pictures, search), wide))]
            for (key, v), (share, task) in left.items():
                out.setdefault((key[0], n) + key[1:], {})[v] = [max(got[task][0], reached(key, v, n, bit, sums, good[key], codes)), share]
            for best in offers:
                suggest(new, n, {x for order in (lambda x: min(x[:2]), lambda x: x[0]) for x in sorted(best, key=lambda x: (-order(x), x[3]))[:2]})
        return out, laid(new), fine_in

    def more_of(lists, codes, bank, hard):
        """Layouts for what else the masks in the list show on each screen while none of its triggers fires, in two recordings or more and for
        :data:`OPEN` of its time in some version, or ``extra`` if the masks are given, or :data:`FEW` on a screen that stands for several, like
        the score. A code for that costs no mask."""
        def job(task):
            name, n = task
            part, found = FEW if weight.get(n, 1) > 1 else OPEN if fixed is None else extra, []
            fired = frozenset().union(*[fires(name, t[0], t[1], codes) for t in lists[name].get(n, ())])
            for v, some in time[n].items():
                left = [(i, ms) for i, ms in some.items() if i not in fired]
                if total[n][v] < SHORTEST_MS or sum(ms for _, ms in left) < part * total[n][v]:
                    continue
                masks = [(m, full(rects(shapes[m]))) for m in (bank[:hard] if name == "pin2dmd" else bank)]
                for (m, sel), looks in zip(masks, search.looks([sel for _, sel in masks], left, int(part * total[n][v]) - 1)):
                    for rows in looks:
                        share, value = sum(ms for _, ms in rows) / float(total[n][v]), pictures.pics[rows[0][0]] & sel
                        if share >= part and popcount(lit(value)) >= LEAST_LIT and (n, sel, value) not in offered and len(frozenset().union(*[pictures.seen[i][n | v << 8][2] for i, _ in rows])) > 1:
                            found.append((share, m, sel, value, max(rows, key=lambda x: (x[1], -x[0]))[0]))
            new, times = {}, collections.Counter()
            for share, m, sel, value, i in sorted(found, key=lambda x: (-x[0], x[1], x[4])):
                if (n, sel, value) not in new and times[i] < EACH and len(new) < 6 * EACH:       # a few masks for the same moment are enough
                    times[i] += 1
                    new[n, sel, value] = i, share
            return new
        new = {}
        for some in each(job, [(name, n) for name in sorted(lists) for n in sorted(time)]):
            new.update((look, x) for look, x in some.items() if x[1] > new.get(look, (0, 0))[1])
        return laid(new)

    def both_sides(n, versions, fired):
        """How long the pictures in ``fired``, :func:`packed`, were up on a screen in some versions together."""
        mine = Times()
        for v in versions:
            some = time[n][v]
            for i in numbers(fired):
                if i in some:
                    mine[i] = mine.get(i, 0) + some[i]
        return mine

    def suggest(new, n, best):
        """Notes sets of dots, as :func:`unite` gives them, that were not tried before."""
        for share, dots, i in sorted((min(x[:2]),) + x[2:] for x in best):
            look = n, full(dots), pictures.pics[i] & full(dots)
            if share >= LITTLE and look not in offered:
                new[look] = i, max(share, new.get(look, (0, 0))[1])

    def laid(new):
        """The layouts of such sets."""
        offered.update(new)

        def layout(one):
            (n, dots, value), (i, share) = one
            ids = sorted(j for j in search.matches(dots, value) if any(j in some for some in time[n].values()))
            marks = lit(pictures.pics[i]) & dots
            core = max(maximal_rects(dots & ALL), key=lambda r: popcount(marks & rect(*r)))
            lay = Layout(n, tighten(core, marks) if marks & rect(*core) else core, 0, share, set().union(*[r[2] for j in ids for r in pictures.seen[j].values()]))
            lay.core_dots, lay.value = dots, value
            lay.settle(Some(pictures.pics, ids), [sum(v.get(j, 0) for v in time[n].values()) for j in ids],
                       [the_one(frozenset().union(*[r[2] for r in pictures.seen[j].values()])) for j in ids], ids=range(len(ids)))
            return lay
        return list(each(layout, sorted(new.items(), key=lambda x: (x[0][0], -x[1][1], x[1][0]))))

    def closer(lists, codes, alone, some_only, fine_in):
        """Layouts for the triggers that are for some versions only although a shared mask is not ruled out: see :func:`in_common`."""
        todo, new = {}, {}
        for (name, n, m, k), by in sorted(alone.items()):
            if m in some_only[name] and any(x[0] is not None and x[0] >= MOSTLY and x[1] >= OPEN for x in by.values()):
                fired, fine = packed(fires(name, m, k, codes)), frozenset(fine_in[name, n, m, k])
                todo.update({(n, v, fine, fired) + owned_by(n, m, k): None for v, x in by.items() if x[0] is not None and x[1] >= OPEN})
        rows = list(todo)
        for row, best in zip(rows, each(lambda x: in_common(both_sides(x[0], x[2], x[3]), time[x[0]][x[1]], pictures, search, *x[4:]), rows)):
            suggest(new, row[0], best)
        return laid(new)

    def reached(key, v, n, bit, sums, fine, codes):
        """The most of what a trigger catches that one listed for the same tool, and as safe, catches which also works in version ``v``. The proof is
        a little stricter than the rules for the list, see :meth:`Search.clash_by`, so this can be more than it allows. ``bit``: the bit of each trigger in ``sums``, see :func:`hits_of`."""
        mine = [(some, ms) for w in fine for some, ms in sums[w].items() if some & bit[key]]
        most = float(sum([ms for _, ms in mine]) or 1)
        return max([sum([ms for some, ms in mine if some & at]) / most for other, at in bit.items()
                    if other[0] == key[0] and other != key and long(sums[v], at) >= OPEN * total[n][v] and as_safe(key[0], other[1:], key[1:], fine, codes)] or [0.0])

    def reasons(lists, codes, alone, fine_in):
        """Completes ``alone``: ``{version: (limit, uncaught, served)}``. ``served``: the trigger's mask serves every version of its screens,
        and masks that do so catch this screen there too, with other codes. Where that settles it, there is no limit.
        For PIN2DMD the limit is worked out again for one bit plane at a time. Also returns, per tool, the versions each mask serves if
        not all that show its screens."""
        some_only, out = {}, {}
        for name in lists:
            serve, need = collections.defaultdict(set), collections.defaultdict(set)
            for n, ts in lists[name].items():
                shows = {v for v, ms in total.get(n, {}).items() if ms >= SHORTEST_MS}
                for t in ts:
                    serve[t[0]] |= fine_in.get((name, n, t[0], t[1]), shows)
                    need[t[0]] |= shows
            some_only[name] = {m: sorted(vs) for m, vs in sorted(serve.items()) if m != free and vs != need[m]}
        done, planes = {}, {}
        for (name, n, m, k), by in sorted(alone.items()):
            if (name, n) not in done:
                keys, shows = [(name, t[0], t[1]) for t in lists[name][n]], [v for v, ms in total[n].items() if ms >= SHORTEST_MS]
                done[name, n] = {key: 1 << j for j, key in enumerate(keys)}, hits_of(n, keys, codes, shows)[1]
            bit, sums = done[name, n]
            shared = sum([at for key, at in bit.items() if key[1] not in some_only[name]])
            for v, (most, left) in sorted(by.items()):
                served = m not in some_only[name] and long(sums[v], shared) >= OPEN * total[n][v]
                if served or left < OPEN:
                    most = None
                elif name == "pin2dmd":
                    own, allow = owned_by(n, m, k)
                    fine = fine_in[name, n, m, k]
                    parts = []
                    for form in codes[m, k]:
                        if form.startswith("plane"):
                            dots, value = rects(shapes[m]), seen_as(items[k]["layout"].ref, rects(shapes[m]), form)
                            if (n, m, k, form) not in planes:
                                planes[n, m, k, form] = both_sides(n, fine, packed(frozenset().union(*[search.matches(dots << p, value << p) for p in (0, 1)])))
                            mine = planes[n, m, k, form]
                            if mine:
                                parts.append((mine.total, limit(n, mine, time[n][v], own, allow, OPEN, True)[0]))
                    most = max(sum(ms * x for ms, x in parts) / float(sum(ms for ms, _ in parts) or 1), reached((name, m, k), v, n, bit, sums, fine, codes))
                out.setdefault((name, n, m, k), {})[v] = most, left, served
        return out, some_only
    def catches(name, m, k, codes):
        """What a listed trigger catches in one tool."""
        return covers[m, k] if name == "serum" else told(m, k, search.cover(shapes[m], [items[k]], views, [planes_of(codes, m, k)])[0], planes_of(codes, m, k))

    def by_mask(lists, codes):
        """Per tool and screen, what the triggers listed for each mask catch, and under None all of them together."""
        out = {}
        for name, table in lists.items():
            for n, ts in table.items():
                by = out[name, n] = {None: (0, 0, 0, 0)}
                for t in ts:
                    bits = catches(name, t[0], t[1], codes)
                    for m in (None, t[0]):
                        by[m] = tuple(a | b for a, b in zip(by.get(m, (0, 0, 0, 0)), bits))
        return out

    def in_versions(n, bits):
        """The share caught in each version at all, and by triggers that fire on no other screen, of the time and of the appearances:
        ``{(version, 0 or 1, 0 or 1): share}``."""
        return {(v, j, q): popcount(bits[2 * j + q] & part) / float(popcount(part)) for j in (0, 1) for v, parts in views[n][3].items() for q, part in enumerate(parts) if part}

    def usable_pairs():
        """The pairs that may be used, by the rules for the masks found so far: ``{mask: pairs}``."""
        # a screen with next to nothing so far in some version may use masks that stray a little more, if they serve it there
        poor.update({n: {} for n in views})
        sure, others = sorted_pairs()
        union, whole = joined([key for key in sure if key[0] != free], covers), [key for key in sure if key[0] == free]
        for share in LAST_RESORT:
            some = [key for key in others if fine(key, clash_ms[key])]
            for n, by in covered(joined([key for key in some if key[0] != free], covers, union),
                                 with_whole({key: covers[key] for key in whole + [key for key in some if key[0] == free]})).items():
                low = {v for v, x in by.items() if x < (EXCEPTION if share == LAST_RESORT[-1] else 0.5)}
                if low:
                    poor[n][share] = low
        ok = sure + [key for key in others if fine(key, clash_ms[key])]
        # The rules still allow a mask that often fires on a screen drawn over its own. Beside clean ones it is no help.
        clean = covered(joined([key for key in ok if right[key] >= CLEAN and not items[key[1]].get("whole")], covers))
        open_in = {n: {v for v, x in some.items() if x < 0.5} for n, some in clean.items()}
        pairs = by_first(key for key in ok if right[key] >= CLEAN or serves(covers[key], items[key[1]]["layout"].screen, open_in[items[key[1]]["layout"].screen]))
        return {m: sorted(keys) for m, keys in pairs.items()}       # always in one order: sums of fractions depend on it, and with them which of two equal masks is taken

    def drop(ok, lists, codes, alone, some_only, kept, strict):
        """Leaves out masks that serve some versions only although nothing shows that they could not be shared, so that the list has room for
        masks that serve all, and those that hardly add anything there. ``kept``: those that have to stay. ``strict``: leave out all others that serve some versions only, chosen or not.
        False if there is nothing to leave out."""
        fair = {name: set() for name in lists}      # proven, or serving all that show the screen
        found, idle, by = set(), set(), by_mask(lists, codes)
        for name in lists:
            for n, ts in lists[name].items():
                for m in {t[0] for t in ts} & set(some_only[name]):
                    rest = [bits for other, bits in by[name, n].items() if other not in (None, m)]
                    new = by[name, n][m]
                    for bits in rest:
                        new = tuple(a & ~b for a, b in zip(new, bits))
                    part = in_versions(n, new)
                    if (m, n) not in kept[name] and all(x + ALONE * part[v, 1, q] < EXCEPTION for (v, j, q), x in part.items() if not j):
                        idle.add((name, m, n))
                for t in ts:
                    # where it catches a little itself, it would be the only proof that a mask can
                    here = caught_in(covers[t[0], t[1]], views[n])
                    checked = [x for v, x in alone.get((name, n, t[0], t[1]), {}).items() if not x[2] and x[1] >= OPEN and here.get(v, 0) < OPEN / 2]
                    if t[0] in some_only[name] and checked and all(x[0] >= MOSTLY for x in checked):
                        found.add((name, t[0], n))
                    else:
                        fair[name].add((t[0], n))
        found -= {(name,) + key for name in fair for key in fair[name] | kept[name]}
        found |= idle
        for name, m, n in idle:
            fair[name].discard((m, n))
        if not found:
            return False
        if strict:
            for name in lists:
                union, fine = collections.defaultdict(dict), {m for m, _ in fair[name] | kept[name]} | {free}
                for m, k in [key for m, keys in ok.items() if m not in fine for key in keys]:
                    n = items[k]["layout"].screen
                    union[m][n] = tuple(a | b for a, b in zip(union[m].get(n, (0, 0)), covers[m, k]))
                for m, by in union.items():
                    part = {n: caught_in(bits, views[n]) for n, bits in by.items()}
                    found.update((name, m, n) for n, some in part.items() if any(x < min(OPEN / 2, max(some.values()) / 10) for x in some.values()))
        for name, m, n in found:
            dropped[name].add((m, n))
        return True
    turn, offered = 0, set()
    while True:
        ok = usable_pairs()
        bank, hard, lists, caught, codes = settle(ok)
        alone, lays, fine_in = missing(lists, codes) if pictures.versions > 1 else ({}, [], {})
        turn += 1
        more = common(lays) if common and lays and turn <= 3 else None
        if more:
            old = extend(more)
            add_up(old, True)
            add_planes(old)
        lays = more_of(lists, codes, bank, hard) if common and turn <= 3 else []
        some = common(lays) if lays else None
        if some:
            old = len(items)
            items.extend(dict(it, listed=True) for it in some)      # only for masks there are: no search for others
            compare(range(len(shapes)), old)
        if not more and not some:
            break
    alone, some_only = reasons(lists, codes, alone, fine_in)
    kept, had, gave, tired, turn = {name: set() for name in lists}, {}, collections.defaultdict(dict), set(), 0
    more = common(closer(lists, codes, alone, some_only, fine_in)) if common and alone else None
    if more:
        old = extend(more)
        add_up(old, True)
        add_planes(old)
        ok = usable_pairs()
        bank, hard, lists, caught, codes = settle(ok)
        alone, _, fine_in = missing(lists, codes)
        alone, some_only = reasons(lists, codes, alone, fine_in)
    while alone:        # it ends: every turn leaves out a mask that was listed, and one that came back stays
        for (name, n), by in by_mask(lists, codes).items():
            for m, bits in by.items():
                if m is None:
                    for at, x in in_versions(n, bits).items():
                        had[name, n, at] = max(had.get((name, n, at), 0), x)
                elif m != free:
                    gave[name, n][m] = tuple(a | b for a, b in zip(gave[name, n].get(m, (0, 0, 0, 0)), bits))
        was = {name: set(some) for name, some in dropped.items()}
        if not drop(ok, lists, codes, alone, some_only, kept, turn > 3):
            break
        # without them there may be room for looks that the versions share, which the search passed over
        gone = {(name, t[0], t[1]) for name in lists for n, ts in lists[name].items() for t in ts if (t[0], n) in dropped[name] - was[name]}
        tired.update(k for _, _, k in gone)
        left = {items[k]["layout"].screen for _, _, k in gone}
        turn += 1
        more = again({n: x for n, x in uncaught(tired).items() if n in left}) if again and turn < 3 else None
        if more:
            old = extend(more)
            add_up(old)
            add_planes(old)
            ok = usable_pairs()
        while True:
            bank, hard, lists, caught, codes = settle(ok)
            # A shared mask should have caught most of what they did. Where a version is left with much less, or nothing, the one that adds
            # most there comes back. The same where they told most of the screen from all others.
            back = set()
            for (name, n), by in by_mask(lists, codes).items():
                gone = {m: in_versions(n, tuple(a & ~b for a, b in zip(bits, by[None]))) for m, bits in gave[name, n].items() if (m, n) in dropped[name]}
                for at, x in in_versions(n, by[None]).items() if gone else ():
                    once = had.get((name, n, at), 0)
                    if x < MOSTLY * once and (once - x >= LOSS or (x < LITTLE and not at[1])) and (not at[1] or once >= MOSTLY):
                        most, m = max((part[at], -m) for m, part in gone.items())
                        if most >= LITTLE:
                            back.add((name, -m, n))
            if not back:
                break
            for name, m, n in back:
                dropped[name].discard((m, n))
                kept[name].add((m, n))
        alone, _, fine_in = missing(lists, codes)
        alone, some_only = reasons(lists, codes, alone, fine_in)
    bank, gains = in_order(bank, hard, lists, codes)
    looks = {}
    for n in views:
        def adds(bits):
            return _worth((bits[0] & ~caught[n][0], bits[1] & ~caught[n][1]), views[n])
        if _worth(caught[n], views[n]) < 0.5:
            # what is left has no look of its own: offer the least confusing masks and say what else they match
            rest = [(sum(ms & (1 << 40) - 1 for ms in clash_ms[key]) / (0.05 + adds(covers[key])), key) for key in covers
                    if items[key[1]]["layout"].screen == n and not fine(key, clash_ms[key]) and adds(covers[key]) > 0.2]
            out = []
            for _, (m, k) in sorted(rest)[:2]:
                dots, others = rects(shapes[m]), collections.Counter()
                own = _own(as_item(m, k), dots, versions=pictures.versions)
                for i in search.matches(full(dots), items[k]["layout"].ref & full(dots)):
                    for (place, was), ms in pictures.under[i].items():
                        if place & 255 not in items[k]["screens"] | own[place >> 8] | pictures.none and search.counts(i, place, was, own, search.caps(own)):
                            others[place & 255] += ms
                out.append((m, k) + shares(n, covers[m, k]) + (dict(others),))
            looks[n] = out

    used, told_by = sorted(codes), {name: {} for name in lists}
    can = {"serum": {n: (0, 0, 0, 0) for n in views}, "pin2dmd": {n: (0, 0, 0, 0) for n in views}}
    for name, table in (("serum", {key: covers[key] for keys in ok.values() for key in keys}), ("pin2dmd", {key: x[0] for key, x in resort(ok).items()})):
        for (m, k), bits in table.items():
            n = items[k]["layout"].screen
            can[name][n] = tuple(a | b for a, b in zip(can[name][n], bits))
    for (name, n), by in by_mask(lists, codes).items():
        told_by[name][n] = tuple(_worth(bits, views[n]) for bits in (by[None], by[None][2:], can[name][n][2:]))
    tools = [(name, m, k) for name in sorted(lists) for m, k in sorted({t[:2] for ts in lists[name].values() for t in ts})]
    shown = dict(zip(tools, each(lambda key: where(*key, codes=codes), tools)))
    return dict(shapes=shapes, bank=bank, hard=hard, free=free, gains=gains, serum=lists["serum"], pin2dmd=lists["pin2dmd"], shared=looks,
                forms=codes, where={name: {key[1:]: some for key, some in shown.items() if key[0] == name} for name in lists}, right={key: right[key] for key in used},
                stands={key: stands[key] for key in used if key in stands}, views={n: (len(v[0]), len(v[1])) for n, v in views.items()}, counts=counts, alone=alone, some_only=some_only, visible=total,
                told=told_by, parts={key: caught_in(covers[key], views[items[key[1]]["layout"].screen]) for key in used})


# ---- frame-by-frame masks ------------------------------------------------------------------------

def _boxes(dots, dx=3, dy=1):
    """Bounding rectangles of the connected parts of a dot set, joining parts up to ``dx``/``dy`` dots apart."""
    wide = dots
    for _ in range(dx):
        wide |= (wide & ~_RIGHT) << 2 | (wide & ~_LEFT) >> 2
    for _ in range(dy):
        wide |= (wide << ROW_BITS | wide >> ROW_BITS) & ALL
    out = []
    while wide:
        part = wide & -wide
        while True:
            more = grow(part) & wide
            if more == part:
                break
            part = more
        wide &= ~part
        if part & dots:
            out.append(bounds(part & dots))
    return out


def repeats(ids, weights, runs, pics, hide=0, foreign=()):
    """Share of display time whose picture, with ``hide`` left out, also occurs in another recording.

    A picture of which next to nothing is left does not count. With ``foreign``, pictures of other screens, one
    that then looks like one of those counts half.
    """
    keep = full(ALL & ~hide)
    where, time = collections.defaultdict(set), collections.Counter()
    for i in ids:
        v = pics[i] & keep
        where[v] |= runs[i]
        time[v] += weights[i]
    others = {q & keep for q in foreign}
    good = sum(ms * (0.5 if v in others else 1) for v, ms in time.items() if len(where[v]) > 1 and popcount(lit(v)) >= LEAST_LIT)
    total = sum(time.values())
    return good / float(total) if total else 0.0


MOST_HIDDEN = 0.82   # leave at least the height of a caption line
REPEATS = 0.9        # a screen whose whole frames repeat this often needs nothing hidden


def steady(pics, weights, ids, rng, share=0.8, sample=200):
    """The lit dots that have one and the same level for at least ``share`` of the time."""
    some, out = rng.choices(ids, [weights[i] for i in ids], k=sample), 0
    start = 256 - int(share * sample)
    for level in (1, 2, 3):
        count, over = [ALL if start >> b & 1 else 0 for b in range(8)], 0      # one counter per dot, bit by bit
        for i in some:
            low, high = pics[i] & ALL, pics[i] >> 1 & ALL
            carry = (low if level & 1 else ALL & ~low) & (high if level & 2 else ALL & ~high)
            for b in range(8):
                count[b], carry = count[b] ^ carry, count[b] & carry
            over |= carry
        out |= over
    return out


def _without(r, b):
    """The rectangle ``r`` with the part ``b`` cut out, as rectangles."""
    b = overlap(r, b)
    if b is None:
        return [r]
    parts = (r[0], r[1], r[2], b[1]), (r[0], b[3], r[2], r[3]), (r[0], b[1], b[0], b[3]), (b[2], b[1], r[2], b[3])
    return [x for x in parts if x[0] < x[2] and x[1] < x[3]]


def spare(chosen, fixed, score, least, most=6):
    """Cut out of the rectangles what is ``fixed``, such as a title, wherever the ``score`` then stays at ``least``."""
    chosen, tried = list(chosen), set()
    while True:
        offers = []
        for r in chosen:
            for b in _boxes(fixed & rect(*r)):
                b = max(r[0], b[0] - 1), max(r[1], b[1] - 1), min(r[2], b[2] + 1), min(r[3], b[3] + 1)
                rest = [x for x in chosen if x != r] + _without(r, b)
                gain = popcount(fixed & rects(chosen)) - popcount(fixed & rects(rest))
                if gain >= LEAST_LIT and len(rest) <= most and rects(rest) and rects(rest) not in tried:
                    offers.append((gain, sorted(rest)))
        for _, rest in sorted(offers, reverse=True):
            tried.add(rects(rest))
            if score(rects(rest)) >= least:
                chosen = rest
                break
        else:
            return chosen


def hide_mask(pics, weights, runs, rng, foreign=(), sample=700, most=4, gain=0.03):
    """Rectangles to leave out so that the rest of each frame repeats exactly from game to game.

    Each sampled picture is compared with the most similar one from another recording; the dots that
    still differ are the changing values. Rectangles around them are added one at a time while each
    makes clearly more of the display time repeat. Titles and other fixed parts are then cut out again where that costs nothing. ``foreign``: a sample of pictures of other screens; hiding
    what tells the screen from those counts against a rectangle. Returns ``(rectangles, share repeating with
    nothing hidden, share repeating with them hidden)``.
    """
    ids = [i for i in range(len(pics)) if weights[i] > 0 and popcount(lit(pics[i])) >= LEAST_LIT]
    if len(ids) < 2:
        same = repeats(ids, weights, runs, pics)      # one still picture at most
        return [], same, same
    if len(ids) > 3000:
        total = float(sum(weights[i] for i in ids))
        ids = heapq.nlargest(3000, ids, key=lambda i: rng.random() ** (1.0 / weights[i]))
        weights = {i: max(weights[i], total / 3000) for i in ids}     # as in mine()
    pics = {i: pics[i] for i in ids}
    some = ids if len(ids) <= sample else sorted(ids, key=lambda i: rng.random() ** (1.0 / weights[i]), reverse=True)[:sample]
    before = repeats(ids, weights, runs, pics)
    if before >= REPEATS:
        return [], before, before
    counts, pairs = collections.Counter(), 0
    for f in some:
        pf, best = pics[f], None
        for g in some:
            if g != f and runs[g] - runs[f]:
                d = differ(pf, pics[g])
                n = popcount(d)
                if n and (best is None or n < best[0]):
                    best = (n, d)
        if best and best[0] <= 0.6 * popcount(lit(pf)):
            pairs += 1
            for r in _boxes(best[1]):
                counts[r] += 1
    if not pairs:
        return [], before, before
    noisy = 0
    for r, c in counts.items():
        if c >= max(2, 0.01 * pairs):
            noisy |= rect(*r)
    def score(hidden):
        return repeats(ids, weights, runs, pics, hidden, foreign)
    options, chosen, hidden, now = _boxes(noisy, 4, 1), [], 0, before
    # whole-width bands are easy to draw and often what a score line needs
    options += [(0, r[1], WIDTH, r[3]) for r in options]
    while len(chosen) < most and options:
        tries = [(score(hidden | rect(*r)), -(r[2] - r[0]) * (r[3] - r[1]), r) for r in set(options)
                 if popcount(rect(*r) & ~hidden)]
        if not tries:
            break
        top = max(t[0] for t in tries)
        share, _, r = max((t for t in tries if t[0] >= top - 0.01), key=lambda t: t[1])
        if share < now + gain:
            # two parts can depend on each other: hide everything noisy at once if that helps
            every = _boxes(noisy, 4, 1)
            share = score(rects(every))
            if not chosen and share >= now + gain and len(every) <= most:
                chosen, hidden, now = every, rects(every), share
            break
        chosen.append(r)
        hidden |= rect(*r)
        now = share
    if popcount(hidden) > MOST_HIDDEN * DOTS:
        chosen, hidden, now = [], 0, before
    if now < 0.85:   # large digits that share few dots from one value to the next: try every full-width band
        bands = [(0, y0, WIDTH, y1) for y0 in range(HEIGHT) for y1 in range(y0 + 4, HEIGHT + 1)
                 if (y1 - y0) <= MOST_HIDDEN * HEIGHT]
        shares = [(score(rect(*r)), r) for r in bands]
        top = max(shares)[0]
        share, r = max((t for t in shares if t[0] >= top - 0.02), key=lambda t: -(t[1][3] - t[1][1]))
        if share >= now + 0.1:
            chosen, hidden = [r], rect(*r)
    if chosen:
        chosen = spare(chosen, steady(pics, weights, ids, rng), score, score(hidden) - 0.005)
        hidden = rects(chosen)
    return sorted(chosen), before, repeats(ids, weights, runs, pics, hidden)


def _mark(pic):
    """16 bytes that stand for a picture or a plane of it, which itself takes up to a kilobyte."""
    return hashlib.blake2b(pic.to_bytes(FRAME_BYTES, "little"), digest_size=16).digest()


def frame_check(screen, hide, own, pictures, tested, new, alike=(), masks=()):
    """Test one screen's frame-by-frame mask on other recordings, ``tested``. ``own`` maps the screen's numbers in ``pictures`` to their
    weight; ``new`` lists its pictures in ``tested`` as ``(number, weight)``.

    Returns ``(right, others, known, known without hiding, (right, others, plane, right with the worse plane) for PIN2DMD)``. ``known``: how much of
    the screen's time in ``tested`` shows a frame that was already met. ``right``: how much of the time in which one of the known frames is up, on any screen, this screen or one ``alike`` is on,
    judged as triggers are; None if that is next to nothing. ``others``: the share of that time on each other screen. Nearly empty pictures are
    left out, because every screen has them. Nor is a picture of the screen before that stayed up a frame of this one, for ``right``.
    PIN2DMD knows a frame by one of its bit planes, and either plane of a picture can match it, through any of the project's ``masks`` (dots to
    compare). For that, each frame has the plane that is seen less on other screens. ``plane``: None if either will do, ``low`` or ``high`` if
    that one is as good for all frames, ``each`` if it has to be chosen frame by frame.
    """
    # a screen can have millions of pictures, and as integers all that is noted of them here would take gigabytes
    def through(keep, ids=own):
        frames = (pictures.pics[i] & keep for i in ids)         # with too few dots in all, there are too few in `keep`
        return {_mark(v) for v in frames if popcount(lit(v)) >= LEAST_LIT}

    def met(frames, keep):
        rows = [(i, w) for i, w in new if popcount(lit(tested.pics[i])) >= LEAST_LIT]
        total = float(sum(w for _, w in rows))
        return sum(w for i, w in rows if _mark(tested.pics[i] & keep) in frames) / total if total else None
    keep, mine = full(ALL & ~rects(hide)), set(alike) | {screen}
    frames, here, away = through(keep), 0, collections.Counter()
    known = met(frames, keep)
    known_whole = met(through(full(ALL)), full(ALL)) if hide else known
    dots = keep & ALL
    # a code fires through another mask too, if that shows nothing more than the frame's own mask left over
    frames, pages, seen, through_all, others = set(), [], {}, {dots}, {ALL}.union(m & ALL for m in masks) - {dots}
    for i in own:
        if sum(ms for place, ms in pictures.held[i].items() if place & 255 == screen) < 0.9 * pictures.time(i, screen):
            frame = pictures.pics[i] & keep
            mark = _mark(frame)
            if popcount(lit(frame)) >= LEAST_LIT and mark not in frames:
                frames.add(mark)
                some = [p for p in (frame & ALL, frame >> 1 & ALL) if popcount(p) >= LEAST_LIT // 2]
                more = {m for m in others if any(not p & ~m for p in some)}
                through_all |= more
                others -= more
                pages.append(tuple(map(_mark, some)))
                for p in pages[-1]:
                    seen.setdefault(p, [0, 0])

    def times(i):
        """How long the picture was up on this screen, and on each of the others."""
        on, off = 0, {}
        for (place, was), ms in tested.under[i].items():
            n = place & 255
            if n in mine:
                on += ms
            elif n not in tested.none:
                off[n] = off.get(n, 0) + (tested.long[i].get((place, was), 0) if was & mine else ms)
        return on, off

    def result(here, away):
        total = float(here + sum(away.values()))
        return (None, {}) if total < STRAY_MS else (here / total, {n: ms / total for n, ms in away.items() if ms})
    by = []
    for i, pic in enumerate(tested.pics):
        two = {p for m in through_all for p in (_mark(pic & m), _mark(pic >> 1 & m)) if p in seen}
        known_one = _mark(pic & keep) in frames
        if two or known_one:
            on, off = times(i)
            if known_one:
                here += on
                away.update(off)
            for p in two:
                seen[p][0] += on
                seen[p][1] += sum(off.values())
            by.append((two, on, off))

    def chosen(pick):
        """The figures if ``pick`` chooses the bit plane of every frame."""
        codes, on_all, off_all = {pick(some) for some in pages if some}, 0, collections.Counter()
        for two, on, off in by:
            if two & codes:
                on_all += on
                off_all.update(off)
        return result(on_all, off_all)

    def wrong(p):
        return seen[p][1] / float(sum(seen[p]) or 1)
    best, low, high, worse = [chosen(pick) for pick in (lambda some: min(some, key=lambda p: (wrong(p), some.index(p))), lambda some: some[0],
                                                        lambda some: some[-1], lambda some: max(some, key=lambda p: (wrong(p), some.index(p))))]
    plane = None
    if best[0] is not None and worse[0] is not None and worse[0] < best[0] - 0.02:
        plane = max([(r[0], name) for r, name in ((high, "high"), (low, "low")) if r[0] is not None] or [(0, "each")])
        plane = plane[1] if plane[0] >= best[0] - 0.01 else "each"
    return result(here, away) + (known, known_whole, best + (plane, worse[0]))
