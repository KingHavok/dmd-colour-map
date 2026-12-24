"""Make the mask map of a game from recordings of all its versions, and test it on other recordings.

    python3 -m wpcmask map make GAME --build DIR --test DIR --out FILE [--jobs N]

``--build`` and ``--test`` hold a folder of recordings (:data:`wpcmask.find.RECORD`) per version, named after its set. Masks are
found on the first and scored on the second; nothing from the test folder is used to find them. The result is one list
of masks and triggers for all versions: a trigger is safe only if it is safe in each, and what works in more of them comes
first. ``maps/settings.json`` says, per game, which versions there are, how their screen numbers go together, which numbers are not
screens and which screens are variants of each other; ``maps/names/GAME.json`` names the screens. ``maps/README.md`` explains
the result. Uses several processes where the system can fork, and a C compiler if there is one.
"""
import array
import collections
import collections.abc
import concurrent.futures
import functools
import gc
import glob
import heapq
import json
import multiprocessing
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

from . import find as F
from . import keys
from . import project

FORMAT = "wpc-mask-map/2"
LINGER = 1500   # ms after a change of screen for which the old picture may still be up without counting as a wrong match
OVER = 0.05     # share of a screen's time that shows another screen's picture, from which it counts as drawn over it
TURNS = 3       # so many times more a screen that runs through pages, like the attract sequence, counts once the masks are chosen
_G = {}     # what worker processes inherit


def _uncollected(job):
    """``job`` without Python's search for objects that only refer to each other. Here millions of small objects are made that all stay in use, and
    to go through them time and again would take up to half of the time. In a worker process it would also copy all the memory that is shared."""
    @functools.wraps(job)
    def run(*args, **more):
        was = gc.isenabled()
        gc.disable()
        try:
            return job(*args, **more)
        finally:
            if was:
                gc.enable()
    return run


# ---- settings and recordings -------------------------------------------------------------------

def settings(path, game):
    """The settings of one game: see ``maps/README.md``. Each version gets ``table``, from its screen numbers to the shared ones."""
    with open(path, encoding="utf-8") as f:
        every = json.load(f)
    out = dict(every["common"], **every["games"][game])
    out["game"] = game
    out["alike"] = [set(g) for g in out.get("alike", ())]
    out["apart"] = [tuple(map(set, pair)) for pair in out.get("apart", ())]
    out["weights"] = {int(k): v for k, v in out.get("weights", {}).items()}
    out["versions"] = [dict(v, table=_table(v.get("numbers")), late=out.get("late", []), pages=[(p["number"], F.rects([p["keep"]]), int(p["lit"], 16)) for p in out.get("pages", ())], leftovers=out.get("leftovers", ()), play_only=out.get("play_only", ())) for v in out["versions"]]
    return out


def _table(ranges):
    """``[[first, last, shared number of the first]]`` as a dictionary, or None if the version uses the shared numbers itself."""
    return None if ranges is None else {n: shared + n - first for first, last, shared in ranges for n in range(first, last + 1)}


MEMORY_TEST = (85, 170)     # what the memory test writes everywhere at a start: 85, then 170


def renumber(records, version):
    """Records with the version's own screen numbers changed to the shared ones. A number without one becomes 0: no screen.

    85 can be a real screen or the memory test at a start. The test goes on to 170 at once, so an 85 followed by 170 is no screen.
    The numbers in ``late`` are set long before anything is drawn. Until then they are no screen either. The old screen may still draw a
    frame or two in the first moments, so what was up in those counts as the old picture too.
    """
    recs, table = list(records), version.get("table")
    starts = [j for j, r in enumerate(recs) if not j or r[2] != recs[j - 1][2]] + [len(recs)]
    out, before = [], None      # what the number before was changed to
    for j, start in enumerate(starts[:-1]):
        n = recs[start][2]
        test = n == MEMORY_TEST[0] and starts[j + 1] < len(recs) and recs[starts[j + 1]][2] == MEMORY_TEST[1]
        new = 0 if test else n if table is None or n in (0, 170, 255) else table.get(n, 0)
        old = {recs[start - 1][1]} | {r[1] for r in recs[start:starts[j + 1]] if r[0] < recs[start][0] + F.EARLY_MS} if start and new in version.get("late", ()) else ()
        for tick, raw, _, previous, age in recs[start:starts[j + 1]]:
            was = before if before is not None else previous if table is None else table.get(previous, 0) if previous not in (0, 170, 255) else previous
            if raw not in old:
                old = ()
            out.append((tick, raw, 0 if old else new, was, age))
        before = new
    return _paged(out, version["pages"]) if version.get("pages") else out


def page_code(pic, dots):
    """What tells a page: the CRC-32 of the display's 1024 bytes with 1 for every lit dot in ``dots`` and 0 for the rest."""
    return zlib.crc32((F.lit(pic) & dots).to_bytes(F.FRAME_BYTES, "little")) & 0xFFFFFFFF


def _paged(recs, pages):
    """Records in which a page that several screens show in turn has a number of its own, as if the game had changed to it: ``[(number, dots, code)]``."""
    out, known, start, last, own, before = [], {}, 0, None, None, None
    for tick, raw, n, previous, age in recs:
        if raw not in known:
            pic = int.from_bytes(raw, "little")
            known[raw] = next((number for number, dots, code in pages if page_code(pic, dots) == code), None)
        new = n if n in (0, 170, 255) or known[raw] is None else known[raw]
        if (n, new) != last:
            if last is not None:
                before = last[1]
            own = last is None or n != last[0]      # the game changed its number, not only the page
            start, last = tick, (n, new)
        out.append((tick, raw, new, previous if before is None else before, age if own else tick - start))
    return out


def recording(path, version):
    """The records of a recording, with the shared screen numbers.

    Two settings are for recordings that called up a screen which does not clear what the game had up before. One of ``play_only`` is no
    screen there. One of ``leftovers`` takes turns with the old picture: a picture is left over if one of its bit planes came up first under
    another number, or in only one of the times the screen was up. Then the screen's own picture before it stands for it, or no screen if that is not back
    within 0.2 s. What is first drawn under no number, or in the last 0.2 s before the number changes, may still be the screen's own."""
    out, name = renumber(F.read_fast(path), version), run_name(path, version)
    n = int(re.sub(r"\D", "", name) or 0) % 1000 if forced(name) else None
    if n in version.get("play_only", ()):
        return [r if r[2] != n else (r[0], r[1], 0, r[3], r[4]) for r in out]
    if n not in version.get("leftovers", ()):
        return out
    soon, old, own, known = [False] * len(out), set(), set(), {}       # ``soon``: the number changes to this screen within a moment
    for j in range(len(out) - 2, -1, -1):
        soon[j] = out[j + 1][0] if out[j + 1][2] == n != out[j][2] else soon[j + 1] if out[j + 1][2] == out[j][2] else False
    left, times, up = [], 0, collections.defaultdict(set)       # ``up``: in which of the times the screen came up a bit plane was there
    for j, (tick, raw, now, was, age) in enumerate(out):
        if raw not in known:
            pic = int.from_bytes(raw, "little")
            known[raw] = {plane for plane in (pic & F.ALL, pic >> 1 & F.ALL) if plane}
        if now == n:
            times += not j or out[j - 1][2] != n
            for plane in known[raw]:
                up[plane].add(times)
    for j, (tick, raw, now, was, age) in enumerate(out):
        planes = known[raw]
        if now == n or now == 255 or (soon[j] is not False and soon[j] - tick <= F.EARLY_MS):
            left.append(now == n and (bool(planes & old) or times > 1 and any(len(up[plane]) < 2 for plane in planes)))
            if not planes & old:
                own |= planes
        else:
            left.append(False)
            old |= planes - own
    j = 0
    while j < len(out):
        end = j + 1
        if left[j]:
            while end < len(out) and left[end]:
                end += 1
            back = j and out[j - 1][2] == n and end < len(out) and out[end][2] == n and out[end][0] - out[j][0] <= F.EARLY_MS
            for i in range(j, end):
                out[i] = (out[i][0], out[j - 1][1], n) + out[i][3:] if back else (out[i][0], out[i][1], 0) + out[i][3:]
        j = end
    return out


def files(folder, conf):
    """``[(path, version)]`` of a folder that has a folder per set, or the recordings themselves if there is only one version."""
    out = []
    for v, version in enumerate(conf["versions"]):
        own = sorted(glob.glob(os.path.join(folder, version["set"], "*.bin")))
        if not own and len(conf["versions"]) == 1:
            own = sorted(glob.glob(os.path.join(folder, "*.bin")))
        empty = [p for p in own if not os.path.getsize(p)]
        if empty:
            print("left out, because there is nothing in them: %s" % ", ".join(empty), file=sys.stderr)
        if len(own) == len(empty):
            raise ValueError("no recordings (*.bin) of %s in %s" % (version["set"], folder))
        out += [(p, v) for p in own if p not in empty]
    return out


def run_name(path, version):
    """The name of a recording, with the shared number of the screen that was called up in it, if any."""
    name = os.path.basename(path)[:-4]
    if forced(name) and version.get("table") is not None:
        n = int(re.sub(r"\D", "", name) or 0)
        name = "sweep-%04d" % (n - n % 1000 + version["table"].get(n % 1000, 0))
    return name


def starts(paths, block=256):
    """For each recording how many of its first records another one of the list has as well, so that every shared start counts once.

    A game does the same after every start until the first coin or button. The recordings are read block by block, as far as some are alike.
    Of those that are, one has the start for its own. The last record they share may be up for longer in one than in the other, so it is not counted.
    """
    size, out, todo = F.RECORD.size, {}, [(sorted(paths), 0, 0)]
    while todo:
        some, at, first = todo.pop()        # alike up to here; what the one that has it for its own shares with others
        if len(some) == 1:
            out[some[0]] = first
            continue
        parts = collections.defaultdict(list)
        for path in some:
            with open(path, "rb") as f:
                f.seek(at * size)
                parts[f.read(block * size)].append(path)
        before = None
        for part, own in sorted(parts.items()):
            if before is not None:
                same = next((j for j in range(block) if part[j * size:(j + 1) * size] != before[j * size:(j + 1) * size] or not part[j * size:]), block)
                first = max(0, at + same - 1)
            before = part
            if len(part) == block * size:
                todo.append((own, at + block, first))
            else:       # the same to the end
                out.update({path: at + len(part) // size for path in own[1:]})
                out[own[0]] = first
    return out


def with_starts(folder, conf):
    """:func:`files`, each with the number of its first records that another recording of that version has too."""
    some, shared = files(folder, conf), {}
    for v in range(len(conf["versions"])):
        shared.update(starts([p for p, w in some if w == v]) if any(w == v for _, w in some) else {})
    return [(p, v, shared[p]) for p, v in some]


@_uncollected
def load(folder, conf):
    """All recordings of a folder: see :func:`files`."""
    pics = F.Pictures(none=conf["nobody"])
    for p, v, shared in with_starts(folder, conf):
        name = run_name(p, conf["versions"][v])
        pics.add(name, recording(p, conf["versions"][v]), v, shared, forced(name))
    return pics


def screen_time(pics, conf):
    """How long each place (screen number and version) was up in all, if long enough: one never up for as long as one
    appearance has to last, all its moments together, is not a screen."""
    total = collections.Counter()
    for s in pics.seen:
        for place, v in s.items():
            total[place] += v[0]
    return {place: ms for place, ms in total.items() if ms >= F.SHORTEST_MS and place & 255 not in conf["not_screens"]}


class Rows(collections.abc.Sequence):
    """``[(picture, weight, recordings)]``, kept as columns: a screen can have millions of them."""

    def __init__(self, rows=()):
        self.ids, self.weights, self.runs = array.array("I"), [], []
        for row in rows:
            self.append(*row)

    def append(self, i, weight, runs):
        self.ids.append(i)
        self.weights.append(weight)
        self.runs.append(runs)

    def __len__(self):
        return len(self.ids)

    def __getitem__(self, j):
        return self.ids[j], self.weights[j], self.runs[j]

    def __iter__(self):
        return zip(self.ids, self.weights, self.runs)


def by_screen(pics, conf):
    """Per screen number the :class:`Rows` of its pictures; one recording counts for at most 2 s per picture. Every version
    counts the same: one with less time on a screen is scaled up, but no more than ten times."""
    total, weight, most, by = screen_time(pics, conf), collections.Counter(), collections.Counter(), {}

    def places(i, seen):
        for place, (ms, _, runs) in seen.items():
            if ms > 0 and place in total:
                yield place, min(pics.weigh(i, place), 2000 * len(runs)), runs
    for i, seen in enumerate(pics.seen):
        for place, w, _ in places(i, seen):
            weight[place] += w
    for place, w in weight.items():
        most[place & 255] = max(most[place & 255], w)
    for i, seen in enumerate(pics.seen):
        got = {}        # this picture on the screens of all versions
        for place, w, runs in places(i, seen):
            n = place & 255
            w = w * min(10.0, most[n] / float(weight[place])) if pics.versions > 1 else w
            got[n] = (got[n][0] + w, got[n][1] | runs) if n in got else (w, runs)
        for n, (w, runs) in got.items():
            by.setdefault(n, Rows()).append(i, w, runs)
    return by


def forced(name):
    """Recordings in which screens were called up on purpose rather than reached by playing: ``sweep-<number>``."""
    return name.startswith("sweep")


def supports(name, n, conf):
    """Whether a recording may vouch for a look of screen ``n``. One in which another screen was called up may not: the
    game can then hold a number that does not go with the picture. The last three digits say which one it was."""
    if not forced(name):
        return True
    called, split = int(re.sub(r"\D", "", name) or 0) % 1000, conf.get("split", {})
    return called in _alike(n, conf) or (called == split.get("number") and n in split["scenes"].values())


def _each(job, todo, jobs):
    """``map`` over worker processes that share ``_G``, or in this process where fork is not available."""
    if jobs > 1 and "fork" in multiprocessing.get_all_start_methods():
        with multiprocessing.get_context("fork").Pool(jobs) as pool:
            return pool.map(job, todo, chunksize=1)
    return [job(t) for t in todo]


# ---- finding -----------------------------------------------------------------------------------

def in_version(n, v, pics, by, only=None):
    """The rows of :func:`by_screen` for one version alone, or those of the pictures in ``only``."""
    place = n | v << 8
    return [(i, min(pics.weigh(i, place), 2000 * len(pics.seen[i][place][2])), pics.seen[i][place][2])
            for i in by[n].ids if (only is None or i in only) and pics.seen[i].get(place, (0,))[0] > 0]


def _mine(n, blank=0, only=None, least=0.02, version=None):
    """The layouts of one screen, found with the dots in ``blank`` left out and, if given, in the pictures ``only`` or in one version."""
    p, conf = _G["pics"], _G["conf"]
    rows, keep = _G["by"][n], F.full(F.ALL & ~blank)
    if version is not None:
        rows = Rows(in_version(n, version, p, _G["by"], only))
    elif only is not None:
        rows = Rows(x for x in rows if x[0] in only)
    pics, w, runs = F.Some(p.pics, rows.ids, keep if blank else None), rows.weights, rows.runs
    rng = random.Random(n)
    alike = _alike(n, conf)
    foreign = [p.pics[i] & keep for m in sorted(_G["by"]) if m not in alike
               for i, _, _ in rng.sample(_G["by"][m], min(25, len(_G["by"][m]))) if n not in p.on(i) and n not in p.before[i]]
    many = conf["weights"].get(n, 1)
    versions = {x: frozenset(p.version[r] for r in x) for x in set(runs)}      # many pictures are of the same recordings
    kinds = [versions[x] for x in runs] if p.versions > 1 and version is None else None
    lays, _ = F.mine(pics, w, runs, rng, screen=n, foreign=foreign, most=12 * min(many, 5), least=least / many,
                     versions=kinds, trials=60 if kinds is None else 90)
    pics, shown = F.Some(p.pics, rows.ids), [[] for _ in lays]
    for lay in lays:
        lay.core_dots &= keep
    for j, pic in enumerate(pics):      # each is read once for all layouts
        for lay, ids in zip(lays, shown):
            if lay.shows(pic):
                ids.append(j)
    for lay, ids in zip(lays, shown):
        lay.settle(pics, w, runs, ids=ids)
    ours = [lay for lay in lays if any(supports(p.runs[r], n, conf) for r in lay.runs)]
    return [dict(layout=lay, screens={n}, group=frozenset(alike), vouched=bool(ours)) for lay in ours or lays]


def _whole(n):
    """Exact pictures of a screen that come back in game after game: those shown longest and those in most recordings."""
    p, rows, conf = _G["pics"], [x for x in _G["by"][n] if len(x[2]) > 2 and F.popcount(F.lit(_G["pics"].pics[x[0]])) >= F.LEAST_LIT], _G["conf"]
    total, many = sum(x[1] for x in _G["by"][n]), max(1, int(conf["weights"].get(n, 1)))
    some = {x[0]: x for key in (lambda x: (-x[1], x[0]), lambda x: (-len(x[2]), x[0])) for x in sorted(rows, key=key)[:20 * many]}
    return [dict(layout=F.whole_picture(n, p.pics[i], w / float(total), set(runs)), screens={n}, group=frozenset(_alike(n, conf)), whole=True)
            for i, w, runs in (some[i] for i in sorted(some)) if any(supports(p.runs[r], n, conf) for r in runs)]


def _mine_again(todo):
    """Search the pictures of a screen that no mask catches so far, with everything blanked out that was tried there in
    vain. A border that is always up, for example, can hide a caption that flashes inside it. In one version alone if it is given."""
    n, blank, only, share, version = todo
    return _mine(n, blank, only, min(0.3, 0.02 / share), version)


def _some(n):
    """Up to 40 of a screen's pictures, drawn by display time."""
    rng, rows = random.Random(n), _G["by"][n]
    return n, [i for i, _, _ in heapq.nlargest(40, rows, key=lambda x: rng.random() ** (1.0 / x[1]))]


def _hide(n):
    p, rows, alike = _G["pics"], _G["by"][n], _alike(n, _G["conf"])
    foreign = sorted({p.pics[i] for m, ids in _G["some"].items() if m not in alike for i in ids if n not in p.on(i) and n not in p.before[i]})
    return n, F.hide_mask(F.Some(p.pics, rows.ids), rows.weights, rows.runs, random.Random(n), foreign)


def owners(times, totals, conf, left=None):
    """The screens a layout belongs to, given how long each screen number showed it.

    Many screens are drawn over another one, or are still showing the last one, so a layout found under one
    number can really be another screen's. What counts is the share of each screen's time that it fills. It
    belongs to a screen if it fills half as much of that screen as of any other, or if most of its own time
    is there. Several screens can share one picture. The attract sequence also owns the pages it takes from
    other screens, if it shows them by itself (``left``: the times without a last picture that just stays up). A screen under whose number a look
    only ever stays up from the screen before does not own it if another shows it by itself. Also says if the look is plain: its owners have less than 80% both of its time and of what
    it fills.
    Such a look, like a border that several awards share, is a last resort for a screen it fills for half the
    time and no use to any other.
    """
    group = {n: frozenset(g) for g in conf["alike"] for n in g}
    time, fills = collections.Counter(), collections.defaultdict(float)
    for n, ms in times.items():
        if ms and n not in conf["not_screens"]:
            g = group.get(n, frozenset([n]))
            time[g] += ms
            fills[g] = max(fills[g], ms / float(totals[n]))
    top, total = max(fills.values()) if fills else 0, float(sum(time.values()))
    own = [g for g in fills if (fills[g] >= top / 2 and fills[g] >= 0.1) or time[g] >= 0.5 * total
           or (g & set(conf["sequences"]) and sum((left or times)[n] for n in g if n in times) >= 0.01 * total)]
    if left:
        new = {g: sum(left[n] for n in g if n in times) for g in fills}
        own = [g for g in own if new[g] >= OVER * time[g] or max([ms for other, ms in new.items() if other != g] or [0]) < 0.1 * time[g]]
    plain = sum(time[g] for g in own) < 0.8 * total and sum(fills[g] for g in own) < 0.8 * sum(fills.values())
    return set() if plain and top < 0.5 else set().union(*own), plain


LONGEST = 40    # pictures of a screen compared to see if it is unlike another one


def unlike(rows, n, screens, pics, conf):
    """Which of ``screens`` share only a detail with screen ``n``, such as a border or a line, not the whole picture.

    ``rows``: per screen number ``[(ms, picture)]``. Even the closest of their longest-shown pictures differ in more
    than half of the lit dots.
    """
    def longest(numbers):
        return [pics.pics[i] for _, i in heapq.nlargest(LONGEST, (r for m in numbers for r in rows.get(m, ())))]
    ours, out = longest(_alike(n, conf)), set()
    for m in screens - _alike(n, conf):
        near = min((F.popcount(F.differ(a, b)) / float(F.popcount(F.lit(a) | F.lit(b)) or 1) for a in ours for b in longest([m])), default=0)
        if near > 0.5:
            out.add(m)
    return out


def _belongs(item, search, pics, conf, totals):
    """The screens a layout belongs to, judged for every version by itself: a picture that one version shares between two screens may be
    a single screen's in the others. Per version in which the layout is up for long enough to tell: its screens, if it is plain, if it
    is only a detail, how long each screen number shows it, and which of them are ``like`` its own there. A detail is something that unlike screens share and show for more than half
    of its time. ``totals``: per version, how long each screen was up."""
    lay = item["layout"]
    times, left, rows = [collections.defaultdict(kind) for kind in (collections.Counter, collections.Counter, lambda: collections.defaultdict(list))]
    play = collections.defaultdict(collections.Counter)
    at = collections.defaultdict(lambda: [0, 0, 0, []])      # per place the same four, for there can be very many pictures, and of rows no more than unlike() looks at
    for i in [pics.index[lay.ref]] if item.get("whole") else search.matches(lay.stable_dots, lay.stable_value):
        for place, (ms, _, _) in pics.seen[i].items():
            some, held = at[place], pics.held[i].get(place, 0)
            some[0] += ms
            some[1] += ms - held
            some[2] += ms - held - pics.called[i].get(place, 0)
            if ms > held:      # not just the last picture staying up
                (heapq.heappush if len(some[3]) < LONGEST else heapq.heappushpop)(some[3], (ms, i))
    for place, some in at.items():
        n, version = place & 255, place >> 8
        times[version][n], left[version][n], play[version][n] = some[:3]
        if some[3]:
            rows[version][n] = some[3]
    most, out = max([sum(some.values()) for some in times.values()] or [0]), {}
    for v, some in sorted(times.items()):
        if sum(some.values()) < min(most, F.SHORTEST_MS):
            continue
        screens, plain = owners(some, totals[v], conf, left[v])
        # a screen that is reached by playing never looks like that in play, but others do: it was only called up over them
        if lay.screen | v << 8 in pics.reached() and play[v][lay.screen] < F.STRAY_MS and sum(play[v].values()) >= F.SHORTEST_MS:
            screens = screens - {lay.screen}
        never = set().union(*[there for pair in conf.get("apart", ()) for here, there in (pair, pair[::-1]) if lay.screen in here])
        screens = screens - never
        shown = {n for n, ms in some.items() if ms >= F.SHORTEST_MS and n not in conf["not_screens"]} - never
        others = unlike(rows[v], lay.screen, screens | shown, pics, conf)
        other, screens = screens & others, screens - others
        out[v] = dict(screens=screens, plain=plain, detail=sum(some[n] for n in screens) < sum(some[n] for n in other), times=some, like=shown - others)
    return out


def _search(pics, folder):
    """The fast search if there is a C compiler that works, else the plain one, which gives the same result."""
    if shutil.which("cc"):
        try:
            return F.FastSearch(pics, folder)
        except (OSError, subprocess.CalledProcessError):
            print("the C compiler does not work: going on without it, which is much slower", file=sys.stderr)
    return F.Search(pics)


def _placing(search, pics, conf, totals, threads, borrowed, drawn, over, items=()):
    """Two functions: which screens layouts belong to, and which of them are worth having. The first notes in ``drawn`` and ``borrowed`` how much
    of a screen shows another one, per version and at most, and in ``over`` which screens are drawn over which. ``items``: those placed before."""
    score = set().union(*[_alike(n, conf) for n in conf["weights"]])
    own = {it["layout"].screen for it in items if not it["screens"] & score}        # screens with a look that is not the score's

    def place(items):
        """Say which screens each layout belongs to, and leave out those that are another screen's."""
        items, kept = sorted(items, key=lambda it: (it["layout"].screen, -it["layout"].support)), []
        for it, of in zip(items, threads(lambda it: _belongs(it, search, pics, conf, totals), items)):
            n = it["layout"].screen
            clear = [x["screens"] for x in of.values() if not x["detail"]] or [x["screens"] for x in of.values()]
            screens, detail = set().union(*clear), all(x["detail"] for x in of.values())
            part = collections.Counter()      # of the screen, how much shows this although it is another screen's, all versions counting the same
            for v, x in of.items():
                share = x["times"][n] / float(totals[v][n] or 1) / sum(1 for some in totals.values() if some[n])
                top = max(x["times"], key=lambda m: (x["times"][m], -m))
                if n not in x["screens"]:
                    parts = x["screens"]
                elif x["detail"] and 2 * x["times"][top] > sum(x["times"].values()) and top not in conf["not_screens"]:
                    parts = {top}
                else:
                    parts = ()
                for m in parts:
                    part[m] += share
                    if not it.get("whole"):
                        drawn[n, m, v] = max(drawn[n, m, v], x["times"][n] / float(totals[v][n] or 1))
            if not it.get("whole"):
                for m, share in part.items():
                    if m != n:
                        borrowed[n][m] = max(borrowed[n][m], share)
            if n in screens:
                shown = {v: sum(x["times"][m] for m in screens) for v, x in of.items()}
                # the versions in which this is a look of the screen, and those in which it is no better than a border would be
                on = {v for v, x in of.items() if x["times"][n] >= min(F.SHORTEST_MS, max(y["times"][n] for y in of.values()))}
                # in each version it belongs to those of them that do share it there, for what one version shows is no excuse in another
                inside = {v: _alike(n, conf) | (screens & (of[v]["screens"] | of[v]["like"]) if v in of else set()) for v in range(pics.versions)}
                kept.append(dict(it, shown=shown, screens=screens, screens_in=inside, detail=detail, on=on, plain={v for v in on if of[v]["plain"]}))
        # What a screen drawn over the score shares with it, such as the last zero, is the score's: a trigger for it would fire all through play.
        own.update(it["layout"].screen for it in kept if not it["screens"] & score)
        kept = [it for it in kept if not it["screens"] & score or it["layout"].screen not in own - score or max(borrowed[it["layout"].screen][m] for m in score) < OVER]
        # a screen drawn over another one may well show part of it: its triggers firing there is no clash
        over.clear()
        for (n, m, v), share in drawn.items():
            if n != m and share >= (F.LITTLE if borrowed[n][m] >= OVER else OVER):
                over[m, v].add(n)
        for it in kept:
            it["over_in"] = {v: frozenset().union(*[over[m, v] for m in some]) - some for v, some in it["screens_in"].items()}
            it["over"] = frozenset().union(*it["over_in"].values())
        return kept

    def best(items, others=()):
        """A plain look only where the screen has nothing better in the same version."""
        better = {(it["layout"].screen, v) for it in list(items) + list(others) if not it["detail"] for v in it["on"] - it["plain"]}
        return [it for it in items if it["detail"] or it["on"] - it["plain"] or any((it["layout"].screen, v) not in better for v in it["on"])]
    return place, best


def _totals(pics):
    """Per version, how long each screen was up."""
    totals = collections.defaultdict(collections.Counter)
    for s in pics.seen:
        for place, v in s.items():
            totals[place >> 8][place & 255] += v[0]
    return totals


@_uncollected
def find_masks(pics, conf, jobs=6, also=()):
    """Layouts, bank, triggers and frame-by-frame masks of every screen. ``also``: masks to try besides those that the search comes up with, see :func:`masks_of`."""
    found = choose_masks(pics, conf, jobs, also)
    gc.collect()        # what the first search needed is not needed any more
    return fill(found, pics, conf, jobs)


def masks_of(paths):
    """The masks of finished maps, each once."""
    out = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            masks = json.load(f)["masks"]
        for m in masks:
            shape = tuple(tuple(r) for r in m["keep"])
            if not shape or not all(len(r) == 4 and 0 <= r[0] < r[2] <= 128 and 0 <= r[1] < r[3] <= 32 for r in shape):
                raise ValueError("%s: mask %s is no list of rectangles" % (path, m.get("id")))
            if shape not in out:
                out.append(shape)
    return out


@_uncollected
def choose_masks(pics, conf, jobs=6, also=()):
    """The same with the triggers that the masks were chosen for, and no others: see :func:`fill`."""
    by = by_screen(pics, conf)
    _G.update(pics=pics, by=by, conf=conf)
    order = sorted(by, key=lambda n: (-len(by[n]), n))
    mined = {n: got for n, got in zip(order, _each(_mine, order, jobs))}
    _G["some"] = dict(_each(_some, order, jobs))
    hide = dict(_each(_hide, order, jobs))
    totals = _totals(pics)

    def threads(job, todo):
        with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
            return list(ex.map(job, todo))
    with tempfile.TemporaryDirectory() as tmp:
        search, borrowed, drawn = _search(pics, tmp), collections.defaultdict(collections.Counter), collections.Counter()

        over = collections.defaultdict(set)
        place, best = _placing(search, pics, conf, totals, threads, borrowed, drawn, over)
        # exact pictures come last and change nothing for the rest
        items = best(place([it for got in mined.values() for it in got]))
        items += best([it for it in place([it for n in order for it in _whole(n)]) if not it["detail"]], items)

        whole = {}      # per screen and version, how much its pictures count together, and how long they were up

        def again(left):
            todo, more = [], []
            for n in sorted(left, key=lambda n: (-len(left[n][0]), n)):
                (ids, good), marks = left[n], 0
                ids = set(ids)
                ours = sum(w for i, w, _ in by[n] if i in ids)
                share, need = ours / float(sum(w for _, w, _ in by[n]) or 1), 0.03 / conf["weights"].get(n, 1)
                for it in mined[n]:
                    if not any(it["layout"] is lay for lay in good):
                        marks |= it["layout"].marks
                if share >= need:
                    todo.append((n, marks, ids, share, None))
                for v in range(pics.versions) if pics.versions > 1 else ():        # much of it in one version and little in the others
                    if (n, v) not in whole:
                        rows = in_version(n, v, pics, by)
                        whole[n, v] = float(sum(w for _, w, _ in rows) or 1), sum(pics.seen[i][n | v << 8][0] for i, _, _ in rows)
                    rows = in_version(n, v, pics, by, ids)
                    lone = sum(w for _, w, _ in rows)
                    alone, part = lone / whole[n, v][0], lone / float(ours or 1)
                    # there a much larger share of the screen, or so little of what is searched together that it would be passed over
                    if alone >= need and (alone >= 2 * share or part < 0.1) and whole[n, v][1] >= F.SHORTEST_MS:
                        todo.append((n, marks, {i for i, _, _ in rows}, alone, v))
            for (n, _, _, _, _), got in zip(todo, _each(_mine_again, todo, jobs)):
                if any(it["vouched"] for it in mined[n]):      # looks that only turned up where another screen was called up are no better now
                    got = [it for it in got if it["vouched"]]
                mined[n] = mined[n] + got
                more += got
            return best(place(more), items)

        def common(lays):
            return best(place([dict(layout=lay, screens={lay.screen}, group=frozenset(_alike(lay.screen, conf))) for lay in lays]), items)
        found = F.solve(items, pics, random.Random(1), search, threads, weight=conf["weights"], screens=order, again=again, common=common, also=also)
    natural = {(place & 255, run) for place, _, _, run in pics.shows if not forced(pics.runs[run])}
    played = {n: sum(1 for m, _ in natural if m == n) for n in by}
    showing = collections.defaultdict(dict)
    for place, ms in sorted(screen_time(pics, conf).items()):
        showing[place & 255][place >> 8] = ms
    recorded = collections.Counter(n for n, _ in {(place & 255, run) for place, _, _, run in pics.shows})
    recorded = {n: recorded[n] for n in by}
    found.update(items=items, hide=hide, played=played, recorded=recorded, showing=dict(showing))
    return _note(found, pics, borrowed, over)


def _note(found, pics, borrowed, over):
    """Notes in ``found`` which screens show another one, and which lose most of their time to a trigger that is not for them."""
    every, items = collections.Counter(), found["items"]       # all time of each place, also while the picture before may still be up
    for seen in pics.seen:
        for place, times in seen.items():
            every[place] += times[0]
    # screens that a trigger is not for, but that it matched for most of all the time they were up
    fills = {name: {(m, k): {place for place, ms in at.items() if place & 255 not in items[k]["screens_in"][place >> 8] and
                             every[place] >= F.SHORTEST_MS and ms > F.ALONE * every[place]} for (m, k), at in some.items()}
             for name, some in found["where"].items()}
    found.update(borrowed={n: dict(c) for n, c in borrowed.items()}, fills=fills, over={key: frozenset(some) for key, some in over.items()})
    return found


@_uncollected
def fill(found, pics, conf, jobs=6):
    """Look once more what else the chosen masks tell apart. A mask costs a place in the list, but one more look for it only a trigger, so
    here a trigger has to add no more than :data:`find.FILL` of its screen. The masks stay the same, except that one may prove needless."""
    items, totals = list(found["items"]), _totals(pics)
    borrowed, drawn, over = collections.defaultdict(collections.Counter), collections.Counter(), collections.defaultdict(set)
    for n, some in found["borrowed"].items():
        borrowed[n].update(some)
    for (m, v), some in found["over"].items():
        drawn.update({(n, m, v): 1.0 for n in some})

    def threads(job, todo):
        with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
            return list(ex.map(job, todo))
    with tempfile.TemporaryDirectory() as tmp:
        search = _search(pics, tmp)
        place, best = _placing(search, pics, conf, totals, threads, borrowed, drawn, over, items)

        def common(lays):
            return best(place([dict(layout=lay, screens={lay.screen}, group=frozenset(_alike(lay.screen, conf))) for lay in lays]), items)
        over.update({key: set(some) for key, some in found["over"].items()})
        # a page of the attract sequence is a small part of it and yet up for longer than most screens, so one like the score counts there too
        weight = {n: conf["weights"].get(n, TURNS) for n in set(conf["weights"]) | set(conf.get("sequences", ()))}
        new = F.solve(items, pics, random.Random(1), search, threads, extra=F.FILL, weight=weight, screens=sorted(found["hide"]), common=common,
                      bank=[found["shapes"][m] for m in found["bank"]], hard=found["hard"],
                      listed={(found["bank"].index(m), k): [form for form in found["forms"][m, k] if form.startswith("plane")] for _, m, k in used(found, "pin2dmd") if m in found["bank"]})
    # where nothing is a screen's own, the least confusing of all masks tried are named, not only of those in the list
    for n in new["shared"]:
        new["shared"][n] = [(len(new["shapes"]) + j,) + row[1:] for j, row in enumerate(found["shared"].get(n, ()))]
        new["shapes"] = new["shapes"] + [found["shapes"][row[0]] for row in found["shared"].get(n, ())]
    new.update({key: found[key] for key in ("hide", "played", "recorded", "showing")}, items=items)
    return _note(new, pics, borrowed, over)


# ---- testing -----------------------------------------------------------------------------------

def _alike(n, conf):
    """The screen and the numbers that are variants of it."""
    return {n}.union(*[g for g in conf["alike"] if n in g])


PACKS = ("serum", "pin2dmd")


def used(found, name="serum"):
    """``[(screen, mask, item)]``: the triggers listed for one kind of tool."""
    return [(n, t[0], t[1]) for n, ts in sorted(found[name].items()) for t in ts]


def looks(found, versions=1):
    """What each trigger shows, ``{(mask, item): look}``, and for each version the screens every look is listed for or belongs to."""
    look, own = {}, collections.defaultdict(lambda: [set() for _ in range(versions)])
    for m, k in found["forms"]:
        item = found["items"][k]
        look[m, k] = (m, F.look_of(found["shapes"][m], item["layout"]))
        for v, some in enumerate(own[look[m, k]]):
            some |= {item["layout"].screen} | F.screens_of(found.get("stands", {}).get((m, k), item), F.rects(found["shapes"][m]), version=v)
    return look, own


def behind(found, n):
    """Screens whose picture is up for a good part of the time under this number, because it is drawn over them, and in which versions."""
    under = collections.defaultdict(set)
    for (o, v), some in found["over"].items():
        if n in some and o in found["played"]:
            under[o].add(v)
    # where the other screen is up most of the time, its look belongs to this number too
    for it in found["items"]:
        if it["layout"].screen in under and not it.get("detail"):
            under[it["layout"].screen].update(v for v, some in it.get("screens_in", {}).items() if n in some)
    share = found["borrowed"].get(n, {})
    return [(o, under[o]) for o in sorted(under, key=lambda o: (-share.get(o, 0), o))]


PAGES = struct.Struct("<I512s512s512s")     # place of a picture in the recording, and the three single-bit pages behind it


def pages(path, count):
    """The pages a machine sent for the pictures of a recording whose three pages all differ, ``{place: (page, page, page)}``.

    A machine sends three single-bit pages per picture. If two of them are the same, the two bit planes of the picture are just those
    pages. If not, neither plane need be one, so those pages are recorded beside the pictures (``.raw``).
    """
    path = path[:-4] + ".raw"
    if not os.path.exists(path):
        return {}
    with open(path, "rb") as f:
        data = f.read()
    if len(data) % PAGES.size or (data and PAGES.unpack_from(data, len(data) - PAGES.size)[0] >= count):
        raise ValueError("%s does not go with its recording" % path)
    return {row[0]: row[1:] for row in PAGES.iter_unpack(data)}


_WIDE = [struct.pack("<H", sum((b >> k & 1) << 2 * k for k in range(8))) for b in range(256)]


def spread(page):
    """A single-bit page as a dot set."""
    return int.from_bytes(b"".join([_WIDE[b] for b in page]), "little")


def _made_of(pic, one, two, three):
    """Whether three pages make up a picture: a dot is as bright as the number of pages it is lit on."""
    return pic & F.ALL == one ^ two ^ three and pic >> 1 & F.ALL == one & two | one & three | two & three


def shown_on(pics, pic):
    """The screens a picture belongs to, going by the recordings in ``pics``: it was up there for a twentieth of its time or more, not
    counting the last picture of the screen before that just stays up."""
    i = pics.index.get(pic)
    if i is None:
        return frozenset()
    time = collections.Counter()
    for place, v in pics.seen[i].items():
        time[place & 255] += v[0] - pics.held[i].get(place, 0)
    return frozenset(n for n, ms in time.items() if ms and ms >= OVER * sum(v[0] for v in pics.seen[i].values()))


def leftover(pics, pic, own):
    """Whether a picture was up on the screens ``own`` only next to another one that showed it for longer, still or already."""
    i = pics.index[pic]
    here = [(others, ms) for (place, others), ms in pics.under[i].items() if place & 255 in own]
    longer = {n for n in pics.on(i) - own if pics.time(i, n) > sum(ms for _, ms in here)}
    return bool(longer) and sum(ms for others, ms in here if not others & longer) < OVER * sum(v[0] for v in pics.seen[i].values())


def _score_file(todo):
    """One recording: its version, whether it is all play, appearances per screen, and per trigger and screen in how many of them it fired, for how long
    it fired there, and for how long it did while another one showed a whole picture of the trigger's own. What another recording has as well from the start, see :func:`starts`, is left out."""
    path, version, shared = todo
    trig, tables, conf = [dict(x, own=x["own"][version], over=x["over"][version]) for x in _G["trig"]], _G["tables"], _G["conf"]
    by = collections.defaultdict(lambda: collections.defaultdict(list))     # (form, dots) -> value -> triggers
    codes = collections.defaultdict(list)       # what a page must show -> triggers for PIN2DMD
    for t, x in enumerate(trig):
        if x["form"].startswith("plane"):
            codes[x["value"]].append(t)
        else:
            by[F.FORMS[x["form"]], x["dots"]][x["value"]].append(t)
    # A PIN2DMD code fires on any page and whatever mask of the pack, or none, leaves just its dots. ``early``: what a pack of the first ten masks does.
    seen_through = sorted({x["dots"] for x in trig if x["form"].startswith("plane")} | {F.ALL}) if codes else []
    cache, shown, homes, stale = {}, [], {}, {}
    fired, on_time, same_time = collections.Counter(), collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    recs, natural = recording(path, conf["versions"][version]), not forced(os.path.basename(path))
    sent = pages(path, len(recs)) if codes else {}
    cur, last, linger = None, (), set()
    coming, change = [None] * len(recs), None       # per record: when the number changes next, and to what
    for j in range(len(recs) - 2, -1, -1):
        if recs[j + 1][2] != recs[j][2]:
            change = recs[j + 1][0], recs[j + 1][2]
        coming[j] = change

    def look(raw, three):
        pic, hits, early = int.from_bytes(raw, "little"), set(), set()
        if three and not _made_of(pic, *[spread(page) for page in three]):
            three = None        # the pages of a picture that :func:`recording` has put another one for
        for (form, dots), values in by.items():
            hits.update(values.get(F.seen_as(pic, dots, form), ()))
        for page in () if not codes else {spread(p) for p in three} if three else {pic & F.ALL, pic >> 1 & F.ALL}:
            for dots in seen_through:
                hits.update(codes.get(page & dots, ()))
                if dots in _G["ten"]:
                    early.update(codes.get(page & dots, ()))
        return sorted(hits), early & tables.get("ten", set())

    def close(tick):
        if cur and cur["new"] and cur["n"] not in conf["not_screens"] and tick - cur["from"] >= F.SHORTEST_MS:
            wrong = {t for t, ms in cur["wrong"].items() if ms >= F.STRAY_MS}
            shown.append((cur["n"], tick - cur["from"], cur["lit"], {name: (first - cur["from"], on, not wrong & tables[name])
                                                         for name, (first, on) in cur["caught"].items()}))
            fired.update((t, cur["n"]) for t in cur["right"])
    for j, (tick, raw, n, previous, age) in enumerate(recs):
        end = recs[j + 1][0] if j + 1 < len(recs) else tick + 16
        three = sent.get(j)
        if (raw, three) not in cache:
            cache[raw, three] = look(raw, three) + (F.popcount(F.lit(int.from_bytes(raw, "little"))) >= F.LEAST_LIT,)
        hits, early, bright = cache[raw, three]
        if cur is None or cur["n"] != n:
            close(tick)
            cur = dict(n=n, caught={}, right=set(), wrong=collections.Counter(), lit=0, new=False)
            cur["from"] = tick
        cur["new"] = cur["new"] or (j >= shared and tick - cur["from"] <= F.FIRST_MS)
        cur["lit"] += bright * (end - tick)
        cur["right"].update(t for t in hits if n in trig[t]["own"])
        mine = {t for t in hits if trig[t]["screen"] == n}
        for name, ts in tables.items():
            if mine & (early if name == "ten" else ts):
                first, on = cur["caught"].get(name, (tick, 0))
                cur["caught"][name] = (first, on + end - tick)
        # The number moves on before the old picture goes: a trigger that has kept matching since then is not a new match,
        # but only for a moment, unless no screen is set at all: then nothing new is drawn.
        if j and recs[j - 1][2] != n:
            linger = {t for t in last if recs[j - 1][2] in trig[t]["own"] or t in linger}
        linger = linger & set(hits) if age < LINGER or n in conf["nobody"] else set()
        last = hits
        if n in conf["nobody"] or j < shared:
            continue
        for t in hits:
            own = trig[t]["own"]
            if n in own:
                on_time[t][n] += end - tick
                continue
            if t in linger or (age < LINGER and previous in own):
                ms = max(0, end - tick - (LINGER - age))
            else:
                ms = end - tick if end - tick > max(0, 200 - age) else 0
            if coming[j] and coming[j][1] in own:       # its own screen is about to start and may be up already
                ms = min(ms, max(0, coming[j][0] - F.EARLY_MS - tick))
            if ms and _G["known"]:
                if raw not in homes:
                    homes[raw] = shown_on(_G["known"], int.from_bytes(raw, "little"))
                if homes[raw] & own:        # no mask could tell this from its own screen, unless it is none of its own
                    if (raw, own) not in stale:
                        stale[raw, own] = leftover(_G["known"], int.from_bytes(raw, "little"), own)
                    if not stale[raw, own]:
                        same_time[t][n] += ms
                        continue
            if ms:
                on_time[t][n] += ms
                if n not in trig[t]["over"]:
                    cur["wrong"][t] += ms
    close(recs[-1][0] + 16 if recs else 0)
    return version, natural, shown, fired, {t: dict(c) for t, c in on_time.items()}, {t: dict(c) for t, c in same_time.items()}


def first_ten(found):
    """The masks of a PIN2DMD pack for old firmware, which may take only ten, and no mask at all."""
    need = {m for _, m, _ in used(found, "pin2dmd")}
    return set([m for m in found["bank"] if m in need and m != found.get("free")][:10]) | {found.get("free")}


PLAYED = 3


@_uncollected
def test_triggers(found, folder, conf, jobs=6, pics=None):
    """Score the triggers on recordings that were not used to find them.

    For every appearance of a screen (its number stays up for 0.4 s or more): did one of its own triggers fire, how
    soon, and did a trigger of another screen fire as well, for 0.1 s or more. A trigger listed only for another
    screen that shares the picture does not count either way, nor does one of a screen this one is drawn over.
    For every trigger: how long it fired on each screen number. The old picture staying up for a moment after the
    number has changed does not count as another screen, nor does the new one being up just before the change. If ``pics`` are given, those of the
    search, time in which another number shows a whole picture that belongs to the trigger's own screen is kept apart (``same_time``): see
    :func:`shown_on`. All of it for the triggers and codes listed for ``serum``, for its lit-dots
    codes (``shape``), and for ``pin2dmd``, whose codes fire through any mask of the pack, on the pages the machine sent if those were
    recorded, or else on the bit planes of the picture. Times are kept per place: screen number and version.

    A screen that came up by playing :data:`PLAYED` times or more in a version is judged there by play alone. Called up on purpose, it can show what it never does in play.
    """
    items, versions = found["items"], len(conf["versions"])
    look, own = looks(found, versions)
    trig, index, tables, ten = [], {}, collections.defaultdict(set), first_ten(found)
    over = collections.defaultdict(lambda: [set() for _ in range(versions)])     # by the same account as the map's also_shows
    for (o, v), some in found["over"].items():
        over[o][v].update(some)
    for n in found["played"]:
        for o, some in behind(found, n):
            for v in some:
                over[o][v].add(n)

    def add(m, k, form, name=False):
        if (m, k, form) not in index:
            index[m, k, form] = len(trig)
            screen, dots = items[k]["layout"].screen, F.rects(found["shapes"][m])
            trig.append(dict(form=form, dots=dots, value=F.seen_as(items[k]["layout"].ref, dots, form),
                             own=[frozenset(some) for some in own[look[m, k]]], screen=screen,
                             over=[frozenset().union(over[screen][v], *[over[o][v] for o in some]) for v, some in enumerate(own[look[m, k]])]))
        if name is not False:
            tables[name].add(index[m, k, form])
    for _, m, k in used(found, "serum"):
        add(m, k, "levels", "serum")
        if "shape" in found["forms"][m, k]:
            add(m, k, "shape", "shape")
    for _, m, k in used(found, "pin2dmd"):
        for form in found["forms"][m, k]:
            if form.startswith("plane"):
                add(m, k, form, "pin2dmd")
                if m in ten:
                    add(m, k, form, "ten")
    _G.update(trig=trig, conf=conf, tables=dict(tables), known=pics, ten={F.rects(found["shapes"][m]) for m in ten if m is not None} | {F.ALL})
    todo = with_starts(folder, conf)
    screens = collections.defaultdict(lambda: dict(n=0, ms=0, played=0, caught=collections.Counter(), clean=collections.Counter(), on=collections.Counter(), late=[],
                                                       by=collections.defaultdict(lambda: dict(n=0, ms=0, lit=0, caught=collections.Counter(), clean=collections.Counter()))))
    fired, on_time, same_time = collections.Counter(), collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    scores = _each(_score_file, todo, jobs)
    often = collections.Counter(n | version << 8 for version, natural, shown, *_ in scores if natural for n, *_ in shown)
    for version, natural, shown, f, *times in scores:
        def counts(n):
            return natural or often[n | version << 8] < PLAYED
        for (t, n), k in f.items():
            fired[t] += k if counts(n) else 0
        for table, some in zip((on_time, same_time), times):
            for t, c in some.items():
                table[t].update({n | version << 8: ms for n, ms in c.items() if counts(n)})
        for n, ms, bright, by in shown:
            if not counts(n):
                continue
            s, own_part = screens[n], screens[n]["by"][version]
            s["n"] += 1
            own_part["n"] += 1
            own_part["ms"] += ms
            own_part["lit"] += bright
            s["played"] += natural
            s["ms"] += ms
            for name, (first, on, clean) in by.items():
                s["caught"][name] += 1
                s["clean"][name] += clean
                own_part["caught"][name] += 1
                own_part["clean"][name] += clean
                s["on"][name] += on
                if name == "serum":
                    s["late"].append(first)
    for s in screens.values():
        s["by"] = {v: x for v, x in sorted(s["by"].items())}
    return dict(recordings=len(todo), screens=dict(screens), fired={key: fired[t] for key, t in index.items()},
                on_time={key: dict(on_time[t]) for key, t in index.items()}, same_time={key: dict(same_time[t]) for key, t in index.items()}, tables={name: sorted(ts) for name, ts in tables.items()})


def _frames(n):
    conf = _G["conf"]
    return n, F.frame_check(n, _G["hide"][n][0], {i: w for i, w, _ in _G["by"][n]}, _G["pics"], _G["tested"], _G["new"].get(n, ()), _alike(n, conf), _G["masks"])


@_uncollected
def test_frames(found, pics, folder, conf, jobs=6):
    """Test the frame-by-frame masks: see :func:`wpcmask.find.frame_check`."""
    other, by = load(folder, conf), by_screen(pics, conf)
    new = {n: [(i, w) for i, w, _ in rows] for n, rows in by_screen(other, conf).items()}
    masks = {F.rects(found["shapes"][m]) for _, m, _ in used(found, "pin2dmd") if m != found.get("free")}
    _G.update(pics=pics, by=by, conf=conf, hide=found["hide"], tested=other, new=new, masks=masks)
    return dict(_each(_frames, sorted(by, key=lambda n: (-len(by[n]), n)), jobs))


# ---- the map -----------------------------------------------------------------------------------

def _pct(x):
    return None if x is None else round(100 * x, 1)


def _codes(found, m, k):
    """Trigger codes in the forms in which the trigger still singles out its screen."""
    pic, dots, good = found["items"][k]["layout"].ref, F.rects(found["shapes"][m]), found["forms"][m, k]
    out = {"serum": keys.serum(pic, dots)}
    if "shape" in good:
        out["serum_shape"] = keys.serum(pic, dots, True)
    for p in (0, 1):
        if "plane%d" % p in good:
            out["plane%d" % p] = keys.plane(pic, dots, p)
    return {name: "%08X" % v for name, v in out.items()}


WHY = ("apart", "partly", "not found", "codes", "extra")      # why a trigger does not work in every version, the first that applies: see maps/README.md


def _why(checked):
    """Why a trigger does not work in some versions. ``checked``: for each of these ``(limit, uncaught, served)``, see :func:`wpcmask.find.solve`,
    or None. Versions that need no sharing do not matter if there are others. One mask for all can catch no more than one for the hardest of them."""
    def case(x):
        return "not found" if x is None else "extra" if x[1] < F.OPEN else "codes" if x[2] else "apart" if x[0] <= F.OPEN else "partly" if x[0] < F.MOSTLY else "not found"
    kinds = [case(x) for x in checked]
    out = dict(why=min(kinds, key=WHY.index))
    hard = [x for x, kind in zip(checked, kinds) if kind not in ("extra", "codes")]
    if hard and None not in hard:
        out.update(could_share=_pct(min(x[0] for x in hard)), uncaught=_pct(max(x[1] for x in hard)))
    elif out["why"] == "extra":
        out.update(uncaught=_pct(max(x[1] for x in checked)))
    return out


SURE = 98       # per cent: a trigger that was right less often than this in the recordings searched says where it went wrong there


def make_map(found, conf, names, about, pics, tested, frames, searched=None):
    """Put everything together as the public map (plain JSON types). ``searched``: the triggers scored on the recordings of the search
    itself, which shows clashes that the test did not happen to meet."""
    items, shapes, bank = found["items"], found["shapes"], found["bank"]
    label = {m: "M%02d" % (j + 1) for j, m in enumerate(bank)}
    label[found.get("free")] = None        # a code of the whole picture needs no mask
    versions = [v["set"] for v in conf["versions"]]
    # the versions that show a screen, in the recordings searched or in the test
    showing = {n: sorted(set(found["showing"].get(n, {})) | set(tested["screens"].get(n, {"by": {}})["by"])) for n in found["played"]}
    everywhere = list(range(len(versions)))
    listing = {name: {(m, k) for _, m, k in used(found, name)} for name in PACKS}
    masks = []
    for m in bank:
        masks.append({"id": label[m], "for": [name for name in PACKS if any(a == m for a, _ in listing[name])], "keep": [list(r) for r in shapes[m]],
                      "dots": F.popcount(F.rects(shapes[m])), "covered_so_far": {name: _pct(found["gains"][name][m]) for name in PACKS if m in found["gains"][name]},
                      "screens": sorted({n for name in PACKS for n, a, _ in used(found, name) if a == m})})
    look, owned = looks(found, len(versions))
    listed = collections.defaultdict(set)      # what a mask must show -> the screens it is listed for
    for m, k in look:
        listed[look[m, k]].add(items[k]["layout"].screen)
    pooled, counted = collections.defaultdict(lambda: [0, 0]), set()     # list of triggers (and version) -> ms on the right screen, ms in all

    def times(m, k, form, scored=tested):
        """How long the trigger fired: per version ``[on its own screens, in all]``, and per screen number on its own and on others."""
        on, off, parts = collections.Counter(), collections.Counter(), collections.defaultdict(lambda: [0, 0])
        for place, ms in scored["on_time"].get((m, k, form), {}).items():
            n, v = place & 255, place >> 8
            good = n in owned[look[m, k]][v]
            (on if good else off)[n] += ms
            parts[v][0] += ms if good else 0
            parts[v][1] += ms
        return parts, on, off

    def seconds(tables):
        """``{screen: seconds}`` of the worst of some codes, the longest first."""
        top = collections.Counter()
        for table in tables:
            for o, ms in table.items():
                top[o] = max(top[o], ms)
        return {str(o): round(ms / 1000.0, 1) for o, ms in sorted(top.items(), key=lambda x: (-x[1], x[0])) if ms >= F.STRAY_MS}

    def same(m, k, form, scored=tested):
        """How long it fired on other screens while they showed a whole picture of its own."""
        out = collections.Counter()
        for place, ms in scored.get("same_time", {}).get((m, k, form), {}).items():
            out[place & 255] += ms
        return out

    def rate(m, k, form, scored=tested):
        """Share of its firing time in which a screen it belongs to was up: of all versions together, or in one with a second or more of
        firing if it is lower there. None for a mere flash."""
        parts = times(m, k, form, scored)[0].values()
        here, every = sum(p[0] for p in parts), sum(p[1] for p in parts)
        shares = [p[0] / float(p[1]) for p in parts if p[1] >= 1000] + [here / float(every or 1)]
        return _pct(min(shares)) if every >= F.STRAY_MS else None

    def much_of(off):
        """Whether a trigger fired for more than :data:`OVER` of the time of any of these screens in the search: little for the trigger can be a lot for a short screen."""
        return any(ms >= max(F.STRAY_MS, OVER * searched["screens"][o]["ms"]) for o, ms in off.items() if o in searched["screens"])

    def works_in(name, m, k, n):
        """The versions in which the trigger works for screen ``n``, in the recordings searched or in the test. A version that shows next
        to nothing under this number for as long as it was seen has nothing to catch, so it does not count against the trigger."""
        up = {v: x["lit"] for v, x in tested["screens"].get(n, {"by": {}})["by"].items()}
        built, *test = [{place >> 8: ms for place, ms in table.items() if place & 255 == n} for table in
                        [found["where"][name][m, k]] + [tested["on_time"].get((m, k, form), {}) for form in forms_of(name, m, k)]]
        seen = found["visible"].get(n) or found["showing"].get(n, {})
        good = F.works(built, seen).union(*[F.works(some, up) for some in test])
        return [v for v in showing[n] if v in good or max(seen.get(v, 0), up.get(v, 0)) < F.SHORTEST_MS]

    def forms_of(name, m, k):
        return ["levels"] if name == "serum" else [form for form in found["forms"][m, k] if form.startswith("plane")]

    def count(name, m, k, form):
        """Add a trigger to the totals of a list, once however many screens it is listed for. Looks with the same lit dots are one trigger in shape mode."""
        seen = (m, F.seen_as(items[k]["layout"].ref, F.rects(found["shapes"][m]), form)) if form == "shape" else look[m, k]
        if (name, seen, form) not in counted:
            counted.add((name, seen, form))
            for v, (here, every) in times(m, k, form)[0].items():
                for part in (name, (name, v)):
                    pooled[part][0] += here
                    pooled[part][1] += every
    screens = []
    for n in sorted(found["played"]):
        known = names.get(str(n), {})
        rows = collections.OrderedDict()
        for name in PACKS:
            for m, k, t, a, gap in found[name].get(n, ()):
                own, use = set().union(*owned[look[m, k]]), forms_of(name, m, k)
                on, shown = collections.Counter(), collections.Counter()
                for form in use:
                    count(name, m, k, form)
                    on.update(times(m, k, form)[1])
                for place, ms in found["where"][name][m, k].items():
                    shown[place & 255] += ms
                # listed for the screen, or seen there through this mask for as long as an appearance has to last
                seen = {o for o in own if o in listed[look[m, k]] or shown[o] >= F.SHORTEST_MS or on.get(o)}
                row = {"mask": label[m], "for": [name], "codes": {c: v for c, v in _codes(found, m, k).items() if c.startswith("plane") == (name == "pin2dmd")},
                       "time": _pct(t), "appearances": _pct(a), "nearest": gap, "also_on": sorted((seen - {n}) & set(found["played"])),
                       "also_in": {str(o): [versions[v] for v in everywhere if o in owned[look[m, k]][v]] for o in sorted((seen - {n}) & set(found["played"]))
                                   if any(o not in owned[look[m, k]][v] for v in showing[o])},
                       "fired": (max if name == "serum" else min)(tested["fired"].get((m, k, form), 0) for form in use),
                       "right": min((r for r in (rate(m, k, form) for form in use) if r is not None), default=None),
                       "elsewhere": seconds(times(m, k, form)[2] for form in use)}
                if any(same(m, k, form) for form in use):
                    row["same_on"] = seconds(same(m, k, form) for form in use)
                if not row.get("same_on"):
                    row.pop("same_on", None)
                more = seconds(same(m, k, form, searched) for form in use) if searched else {}
                more = {o: x for o, x in more.items() if o not in row.get("same_on", {}) and o not in map(str, row["also_on"])}
                if more:
                    row["search_same_on"] = more
                before = [r for r in (rate(m, k, form, searched) for form in use) if r is not None] if searched else []
                if before and (min(before) < SURE or any(much_of(times(m, k, form, searched)[2]) for form in use)):
                    row.update(search_right=min(before), search_elsewhere=seconds(times(m, k, form, searched)[2] for form in use))
                if "serum_shape" in row["codes"]:
                    count("shape", m, k, "shape")
                    if rate(m, k, "shape") != row["right"]:
                        row.update(right_shape=rate(m, k, "shape"), elsewhere_shape=seconds([times(m, k, "shape")[2]]))
                if not row["also_in"]:
                    del row["also_in"]
                fills = {place & 255 for place in found.get("fills", {}).get(name, {}).get((m, k), ()) if place & 255 not in owned[look[m, k]][place >> 8]}
                fills = (fills & set(found["played"])) - set(row["also_on"])        # those in also_on have also_in
                if fills:
                    row["fills"] = sorted(fills)
                works = works_in(name, m, k, n)
                if len(works) < len(showing[n]):
                    row["only_in"] = [versions[v] for v in works]
                    row.update(_why([found["alone"].get((name, n, m, k), {}).get(v) for v in showing[n] if v not in works]))
                rows[name, m, k] = row
        triggers = []
        for (name, m, k), row in rows.items():
            twin = rows.get(("serum", m, k))
            if name != "serum" and twin and all(twin.get(x) == row.get(x) for x in set(twin) | set(row) if x not in ("for", "codes", "right_shape", "elsewhere_shape")):
                twin["for"].append(name)        # one row will do where all figures are the same for both tools
                twin["codes"].update(row["codes"])
            else:
                triggers.append(row)
        s = tested["screens"].get(n)
        row = dict(number=n, name=known.get("name") or "Screen %d" % n, kind=known.get("kind", "other"),
                   seen="played" if found["played"][n] or (s and s["played"]) else "forced", triggers=triggers)
        if found.get("recorded", {}).get(n, 3) < 3:
            row["recorded"] = found["recorded"][n]
        if showing[n] != everywhere:
            row["shown_in"] = [versions[v] for v in showing[n]]
        for extra in ("note", "unsure"):
            if known.get(extra):
                row[extra] = known[extra]
        under = behind(found, n)
        if under:
            row["also_shows"] = [o for o, _ in under]
            some = {str(o): [versions[v] for v in sorted(vs)] for o, vs in under if not vs >= set(showing[n])}
            if some:
                row["also_shows_in"] = some
        shared = [dict(keep=[list(r) for r in shapes[m]], time=_pct(t),
                       also_on=[o for o in sorted(others, key=lambda o: (-others[o], o)) if others[o] >= 0.05 * max(others.values())][:6])
                  for m, k, t, a, others in found["shared"].get(n, ()) if not triggers]
        if shared:
            row["not_unique"] = shared
        if s:
            late = sorted(s["late"])
            row["test"] = dict(appearances=s["n"], **{name: [s["caught"][name], s["clean"][name]] for name in PACKS + ("shape",)})
            row["test"].update(time={name: _pct(s["on"][name] / float(s["ms"])) for name in PACKS}, delay_ms=late[len(late) // 2] if late else None)
            if len(versions) > 1:
                row["test"]["versions"] = {versions[v]: [x["n"]] + [x["caught"][name] for name in PACKS] for v, x in s["by"].items()}
        rects, before, after = found["hide"][n]
        good, others, met, met_before, plane = frames[n]

        def worst(others):
            return [o for o, w in sorted(others.items(), key=lambda x: (-x[1], x[0])) if w >= 0.02][:6]
        row["frame_mask"] = dict(hide=[list(r) for r in rects], repeats_without=_pct(before), repeats=_pct(after), test_without=_pct(met_before),
                                 test=_pct(met), right=_pct(good), also_on=worst(others))
        if plane[0] is not None and (plane[2] or (_pct(plane[0]), worst(plane[1])) != (_pct(good), worst(others))):
            row["frame_mask"].update(right_pin2dmd=_pct(plane[0]), also_on_pin2dmd=worst(plane[1]))
        if plane[2]:
            row["frame_mask"].update(plane=plane[2], right_wrong_plane=_pct(plane[3]))
        screens.append(row)
    results = tested["screens"]
    tried = sum(s["n"] for s in results.values())

    def pack(name, version=None):
        """What one list of triggers does, over all versions or in one."""
        inside = [s for s in screens if version is None or version in showing[s["number"]]]
        kind = "serum" if name == "shape" else name

        def listed_for(s):
            return [t for t in s["triggers"] if kind in t["for"] and (name != "shape" or "serum_shape" in t["codes"])
                    and (version is None or versions[version] in t.get("only_in", versions))]
        having = [(s, listed_for(s)) for s in inside if listed_for(s)]
        parts = [s if version is None else s["by"].get(version) for s in results.values()]
        parts = [x for x in parts if x]
        times = float(sum(x["n"] for x in parts))
        here, every = pooled[name if version is None else (name, version)]
        return having, dict(with_trigger=len(having), masks=len({t["mask"] for _, ts in having for t in ts} - {None}),
                            triggers=sum(len(ts) for _, ts in having), caught=_pct(sum(x["caught"][name] for x in parts) / times) if times else None,
                            alone=_pct(sum(x["clean"][name] for x in parts) / times) if times else None, right=_pct(here / float(every)) if every else None)
    for m in masks:         # those that do not serve every version that shows their screens
        some = {}
        for name in m["for"]:
            use = [(t.get("only_in", at), at) for s in screens for at in [[versions[v] for v in showing[s["number"]]]] for t in s["triggers"] if t["mask"] == m["id"] and name in t["for"]]
            served, need = [set().union(*[x[j] for x in use]) for j in (0, 1)]
            if served != need:
                some[name] = [v for v in versions if v in served]
        if some:
            m["only_in"] = some
    summary = dict(screens=len(screens), test_recordings=tested["recordings"], test_appearances=tried,
                   frame_masks=len({json.dumps(s["frame_mask"]["hide"]) for s in screens if s["frame_mask"]["hide"]}))
    for name in PACKS:
        having, summary[name] = pack(name)
        rights = [max([t["right"] for t in ts if t["right"] is not None], default=None) for _, ts in having]
        shares = [s for s, ts in having if all(set(t["also_on"]) - _alike(s["number"], conf) for t in ts)]
        summary[name].update(sharing=len(shares), sharing_variants=sum(1 for s, ts in having if s not in shares and all(t["also_on"] for t in ts)),
                             reliable=sum(1 for r in rights if r is not None and r >= 95), untested=sum(1 for r in rights if r is None),
                             whole=sum(1 for _, ts in having for t in ts if t["mask"] is None),
                             shared_masks=sum(1 for m in masks if name in m["for"] and name not in m.get("only_in", {})),
                             in_every_version=sum(1 for _, ts in having for t in ts if "only_in" not in t),
                             in_some_versions={why: sum(1 for _, ts in having for t in ts if t.get("why") == why) for why in WHY})
    # what is left for old PIN2DMD firmware, which may take ten masks
    ten = {label[m] for m in first_ten(found)}
    summary["pin2dmd"]["first_ten"] = sum(1 for s in screens if any("pin2dmd" in t["for"] and t["mask"] in ten for t in s["triggers"]))
    summary["pin2dmd"]["first_ten_caught"] = _pct(sum(s["caught"]["ten"] for s in results.values()) / float(tried)) if tried else None
    summary["shape"] = pack("shape")[1]
    for key, k in (("frames_known_without", 3), ("frames_known", 2)):
        got = [v[k] for v in frames.values() if v[k] is not None]
        summary[key] = _pct(sum(got) / len(got)) if got else None
    if len(versions) > 1:
        summary["versions"] = {}
        for v, name in enumerate(versions):
            summary["versions"][name] = dict(screens=sum(1 for s in screens if v in showing[s["number"]]),
                                             test_appearances=sum(s["by"][v]["n"] for s in results.values() if v in s["by"]),
                                             **{kind: pack(kind, v)[1] for kind in PACKS})
    # screens that only the test recordings show
    summary["missing"] = sorted(set(results) - set(found["played"]))
    return dict(format=FORMAT, **about, basis=dict(
        method="found and tested automatically on emulated games; not tried in an editor or on a real display",
        recordings=len(pics.runs), pictures=len(pics.pics)), summary=summary, masks=masks, screens=screens)


def text(data):
    """A map as JSON with one mask, screen or trigger per line, so that changes are easy to compare."""
    def line(x):
        return json.dumps(x, ensure_ascii=False, sort_keys=False)
    out = ["{"]
    for key in data:
        if key not in ("masks", "screens"):
            out.append(" %s: %s," % (line(key), line(data[key])))
    out.append(' "masks": [')
    out.append(",\n".join("  " + line(m) for m in data["masks"]))
    out.append(' ],\n "screens": [')
    rows = []
    for s in data["screens"]:
        rest = {k: v for k, v in s.items() if k != "triggers"}
        body = ",\n".join("    " + line(t) for t in s["triggers"])
        rows.append("  %s, \"triggers\": [%s]}" % (line(rest)[:-1], "\n" + body + "\n   " if body else ""))
    out.append(",\n".join(rows))
    out.append(" ]\n}")
    return "\n".join(out) + "\n"


def about(game, conf):
    """The head of a map: which game it is and which versions it covers."""
    return dict(game=game, title=conf.get("title", game), license=project.notice(),
                versions=[{k: v[k] for k in ("set", "revision", "revision_id", "screen_number_at", "numbers") if k in v} for v in conf["versions"]])


def make(game, build, test, out, maps, jobs=6, keep=None, earlier=()):
    """Find, test and write the map of one game. ``keep``: a function given everything found, for further use. ``earlier``: maps whose masks are tried too."""
    conf = settings(os.path.join(maps, "settings.json"), game)
    files(test, conf)
    if not os.path.isdir(os.path.dirname(os.path.abspath(out))):
        raise ValueError("no such folder: %s" % os.path.dirname(out))
    path = os.path.join(maps, "names", game + ".json")
    names = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            names = json.load(f)
    also = masks_of(earlier)
    pics = load(build, conf)
    found = find_masks(pics, conf, jobs, also)
    tested, searched = [test_triggers(found, folder, conf, jobs, pics) for folder in (test, build)]
    frames = test_frames(found, pics, test, conf, jobs)
    data = make_map(found, conf, names, about(game, conf), pics, tested, frames, searched)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text(data))
    if keep:
        keep(pics, found, tested, frames, conf)
    return data
