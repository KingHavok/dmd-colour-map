"""Use a finished mask map: name the screens in a recording of any version of the game, with the codes for Serum or PIN2DMD.

    python3 -m wpcmask map read MAP DUMP [--tool pin2dmd] [--triggers]
    python3 -m wpcmask map check FILE...        (a file of masks that someone sent in)

Only the published masks and codes are used, as a colourising tool would, never the pictures the map was made from. ``DUMP`` is a
PinMAME text dump or a recording in this project's format.
"""
import collections
import json
import sys
import zlib

from . import contributed
from . import find as F
from . import mapping
from . import project


def levels(raw):
    """128 x 32 dots, one byte each, from a packed picture (dot 0 in the low bits)."""
    v = int.from_bytes(raw, "little")
    for shift, mask in _SPREAD:
        v = (v | v << shift) & mask
    return v.to_bytes(F.DOTS, "little")


def _spread():
    """Steps ``(shift, mask)`` that move dots packed two bits each to one byte each, all dots at once.

    Each step cuts every block of dots in half and moves the upper half to where its bytes start.
    """
    steps, half = [], F.DOTS        # bits in half a block; the first block is the whole picture
    while half >= 2:
        steps.append((half * 3, sum(((1 << half) - 1) << i for i in range(0, F.DOTS * 8, half * 4))))
        half //= 2
    return steps


_SPREAD = _spread()


def _squeeze():
    """Steps ``(shift, mask)`` that move dots two bits apart next to each other: the reverse, for a single bit plane."""
    steps, size = [], 1
    while size < F.DOTS:
        steps.append((size, sum(((1 << 2 * size) - 1) << i for i in range(0, 2 * F.DOTS, 4 * size))))
        size *= 2
    return steps


_SQUEEZE = _squeeze()


def packed(plane):
    """A bit plane or a dot set, one dot in every second bit, as PIN2DMD-style tools hold it: eight dots to a byte, the left one lowest."""
    for shift, mask in _SQUEEZE:
        plane = (plane | plane >> shift) & mask
    return plane


def slices(keep):
    """The kept dots of a mask as runs ``(start, stop)`` in reading order."""
    out = []
    for y in range(F.HEIGHT):
        row = sorted((x0, x1) for x0, y0, x1, y1 in keep if y0 <= y < y1)
        merged = []
        for a, b in row:
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(b, merged[-1][1])
            else:
                merged.append([a, b])
        out += [(y * F.WIDTH + a, y * F.WIDTH + b) for a, b in merged]
    return out


def code(dots, runs):
    """Serum-style code of the kept dots of a picture given as one byte per dot."""
    return zlib.crc32(b"".join([dots[a:b] for a, b in runs])) & 0xFFFFFFFF


class Reader(object):
    """Looks up a map's triggers in pictures, with the codes for ``tool``: "serum" or "pin2dmd"."""

    def __init__(self, data, tool="serum"):
        keep = {m["id"]: m["keep"] for m in data["masks"]}
        keep[None] = [F.WHOLE]      # a trigger without a mask compares the whole picture
        table = collections.defaultdict(lambda: collections.defaultdict(list))
        self.triggers, self.tool = [], tool
        for s in data["screens"]:
            for t in s["triggers"]:
                if tool in t["for"]:        # one entry for each code: the two bit planes may show in different frames
                    for value in sorted({value for form, value in t["codes"].items() if (form == "serum" if tool == "serum" else form.startswith("plane"))}):
                        table[t["mask"]][int(value, 16)].append(len(self.triggers))
                        self.triggers.append((s["number"], t, value))
        if tool == "serum":
            self.table = [(slices(keep[m]), dict(codes)) for m, codes in table.items()]
        else:       # such a code is not tied to its mask: it counts wherever any mask, or none, gives it
            codes = collections.defaultdict(list)
            for some in table.values():
                for value, ts in some.items():
                    codes[value] += ts
            self.table = [(packed(F.rects(keep[m])), dict(codes)) for m in sorted(set(table) | {None}, key=str)]
        self.names = {s["number"]: s["name"] for s in data["screens"]}
        self.often = {s["number"]: s.get("test", {}).get("appearances", 0) for s in data["screens"]}
        self._cache = {}

    def look(self, raw):
        """Numbers (positions in ``triggers``) of the codes that fire on a packed picture."""
        hit = self._cache.get(raw)
        if hit is None:
            hit = []
            if self.tool == "serum":
                dots = levels(raw)
                for runs, codes in self.table:
                    hit += codes.get(code(dots, runs), ())
            else:
                pic = int.from_bytes(raw, "little")
                planes = {packed(pic & F.ALL), packed(pic >> 1 & F.ALL)}
                for mask, codes in self.table:
                    for value in {zlib.crc32((plane & mask).to_bytes(F.DOTS // 8, "little")) for plane in planes}:
                        hit += codes.get(value, ())
                hit = sorted(set(hit))
            self._cache[raw] = hit
        return hit

    def screens(self, raw):
        """Screen numbers a packed picture is recognised as: the one with most triggers first, then the most common one."""
        votes = collections.Counter(n for n, _ in {(self.triggers[t][0], id(self.triggers[t][1])) for t in self.look(raw)})
        return sorted(votes, key=lambda n: (-votes[n], -self.often[n], n))

    def alone(self, raw):
        """Those with a trigger that the map lists for no other screen."""
        return {self.triggers[t][0] for t in self.look(raw) if not self.triggers[t][1]["also_on"]}

    def same(self, raw):
        """The other screens that the map says show the parts of the picture that were recognised."""
        return {n for t in self.look(raw) for n in self.triggers[t][1]["also_on"]}


def read(path):
    """Records of a text dump or of a recording in this project's format."""
    with open(path, "rb") as f:
        start = f.read(2)
    return F.read_text(path) if start in (b"0x", b"\x1f\x8b") else F.read_fast(path)


def spans(reader, records, join=300):
    """The stretches in which a trigger fires; gaps under ``join`` ms are closed.

    Returns ``[(from ms, to ms, screen numbers, numbers with the same picture)]``. A stretch lasts while one screen can
    explain all of its pictures, by its own triggers or because the map says that it shows the same. The first number is
    that screen, or of several the one whose triggers fired longest, where one that no other screen shares counts twice; the
    others are those whose triggers also fired in the stretch. The last list is what the map says shares their pictures. A tick that goes backwards starts a new stretch:
    some programs append to a dump.
    """
    out, open_, last = [], None, None

    def close():
        if open_["to"] is None:     # still up when the recording ends or starts again
            open_["to"] = last + 16
            count(16)
        votes, order = open_["votes"], open_["order"]
        ranked = sorted(votes, key=lambda n: (n not in open_["can"], -votes[n], order.index(n)))
        out.append((open_["from"], open_["to"], ranked, sorted(open_["same"] - set(ranked))))

    def count(ms):
        open_["votes"].update({n: ms * (1 + (n in open_["alone"])) for n in open_["now"]})
    for tick, raw, _, _, _ in records:
        if last is not None and tick < last:
            if open_:
                close()
            open_ = last = None
        if open_ and open_["to"] is None:
            open_["to"] = tick
            count(tick - last)
        got = reader.screens(raw)
        if got:
            same = reader.same(raw)
            can = set(got) | same
            if open_ and (not can & open_["can"] or tick - open_["to"] > join):
                close()
                open_ = None
            if not open_:
                open_ = dict(votes=collections.Counter(), same=set(), can=can, order=[])
                open_["from"] = tick
            open_.update(to=None, now=got, alone=reader.alone(raw), can=can & open_["can"])
            open_["same"] |= same
            open_["order"] += [n for n in got if n not in open_["order"]]
        last = tick
    if open_:
        close()
    return out


def matches(reader, records):
    """``{number of the trigger's code: [tick of its first match, ms it fired in all, {frame: ms}]}``. Each different picture counts as one
    frame. It has the number that the tool's editor gives it after loading the same dump, by their source code: ColorizingDMD leaves out
    pictures that it has already, the PIN2DMD editor counts every frame, so there it is the first one with that picture."""
    out, last, now, frames, frame = collections.OrderedDict(), None, (), {}, None
    for j, (tick, raw, _, _, _) in enumerate(records):
        for t in now:
            out[t][1] += max(0, tick - last)
            out[t][2][frame] += max(0, tick - last)
        frame, now = frames.setdefault(raw, len(frames) if reader.tool == "serum" else j), reader.look(raw)
        for t in now:
            out.setdefault(t, [tick, 0, collections.OrderedDict()])[2].setdefault(frame, 0)
        last = tick
    return out


def _jobs(text):
    n = int(text)
    if n < 1:
        raise ValueError(text)
    return n


_jobs.__name__ = "number of processes"      # as argparse names it in its message


def main(argv):
    import argparse
    parser = argparse.ArgumentParser(prog="wpcmask map", description="Make and use mask maps.")
    sub = parser.add_subparsers(dest="command")
    sub.required = True
    p = sub.add_parser("make", help="find and test the masks of one game, all its versions together")
    p.add_argument("game")
    p.add_argument("--build", required=True, help="recordings to find masks on: a folder per version, named after its set")
    p.add_argument("--test", required=True, help="other recordings to test them on, in the same way")
    p.add_argument("--out", required=True)
    p.add_argument("--maps", default="maps", help="folder with settings.json and names/")
    p.add_argument("--earlier", nargs="+", default=[], metavar="MAP", help="finished maps of this game: their masks are tried too, so that those people use already can stay")
    p.add_argument("--jobs", type=_jobs, default=4)
    p = sub.add_parser("read", help="list the screens shown in a recording")
    p.add_argument("map")
    p.add_argument("dump")
    p.add_argument("--tool", choices=mapping.PACKS, default="serum", help="whose masks and codes to use")
    p.add_argument("--triggers", action="store_true", help="list each code that matched instead: first match, time in all, different "
                   "frames matched, the first frame and the one shown longest, mask, code, screen")
    p = sub.add_parser("check", help="check a file of masks that someone sent in, before it goes into contributed/")
    p.add_argument("files", nargs="+", metavar="file")
    a = parser.parse_args(argv)
    if a.command == "check":
        wrong = {path: contributed.check_file(path) for path in a.files}
        for path, some in wrong.items():
            print("%s: %s" % (path, "complete" if not some else "\n  " + "\n  ".join(some)))
        return 1 if any(wrong.values()) else 0
    if a.command == "make":
        data = mapping.make(a.game, a.build, a.test, a.out, a.maps, a.jobs, earlier=a.earlier)
        print(json.dumps(data["summary"]))
        return 0
    with open(a.map, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("format") != mapping.FORMAT:
        print("%s: not a %s file" % (a.map, mapping.FORMAT))
        return 1
    reader = Reader(data, a.tool)
    if a.triggers:
        found = matches(reader, read(a.dump))
        if found:
            print("  first s     all s  frames  first  longest  mask  code      screen")
        for t, (tick, ms, frames) in found.items():
            n, trigger, value = reader.triggers[t]
            print("%9.2f %9.2f  %6d %6d  %7d  %-4s  %s  %3d  %s%s" % (
                tick / 1000.0, ms / 1000.0, len(frames), next(iter(frames)), max(frames, key=lambda f: (frames[f], -f)), trigger["mask"] or "none", value, n, reader.names[n],
                "  (also matches %s)" % ", ".join(str(o) for o in trigger["also_on"]) if trigger["also_on"] else ""))
    else:
        found = spans(reader, read(a.dump))
        for start, end, numbers, same in found:
            extra = ["or " + "; ".join("%d %s" % (n, reader.names[n]) for n in numbers[1:4]) + ("; ..." if len(numbers) > 4 else "")] if len(numbers) > 1 else []
            extra += ["also matches " + ", ".join(str(n) for n in same)] if same else []
            print("%9.2f s  %8.2f s  %3d  %s%s" % (start / 1000.0, (end - start) / 1000.0, numbers[0], reader.names[numbers[0]],
                                                   "  (%s)" % "; ".join(extra) if extra else ""))
    if not found:
        print("no screen recognised: is this %s, %s?" % (data.get("title"), " or ".join(v["revision"] for v in data["versions"])))
    else:
        sys.stdout.flush()          # apart from the list, which may go to another program
        print("\nIf you use these masks in a colourisation, put this line in its build notes:\n%s" % project.CREDIT, file=sys.stderr)
    return 0 if found else 1
