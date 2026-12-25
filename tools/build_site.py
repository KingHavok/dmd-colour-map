"""Write everything that is made from the maps in ``maps/``: the web pages, the index for programs, the file for AI assistants and the tables.

    python3 tools/build_site.py [--check] [--out FILE --pictures FILE] [--publish FOLDER]

========================  ====================================================================================
``site/index.html``       the front page, from ``site/home.template.html``
``site/masks.html``       the mask browser, from ``site/template.html``: one file with all maps in it
``site/names.html``       the names of all screens for people who play, from ``site/names.template.html``
``site/games.json``       the index for programs: games, versions, figures, addresses
``site/llms.txt``         for AI assistants, from ``site/llms.template.txt``
``site/demo.svg``         the picture in the README, drawn by ``tools/demo.py``
``maps/RESULTS.md``       the tables in it, the short one in ``maps/README.md``, those in ``docs/try-one-mask.md`` and ``docs/use-with-pin2dmd.md``
========================  ====================================================================================

Screen names come from ``maps/names/`` and the credit line from ``src/wpcmask/project.py``: they are copied into the
maps first, so a corrected name needs no new recordings. What people report comes from ``contributed/tried.json``. All pages work
without a network. ``--check`` only reports whether everything is up to date. ``--pictures`` adds game pictures from a private file to the mask
browser for working copies; the result must stay outside the repository. ``--publish`` puts what goes online into a new folder,
with a project for the PIN2DMD editor for each game (``tools/pin2dmd_files.py``).
"""
import argparse
import collections
import datetime
import glob
import json
import os
import re
import shutil
import struct
import sys
import zlib
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import demo  # noqa: E402
import pin2dmd_files  # noqa: E402
from wpcmask import mapping, project  # noqa: E402


PACKS = ("serum", "pin2dmd")


def short(data):
    """One map with short keys: the page needs everything, but not the long names. Versions are given by their place in the list."""
    at = {v["set"]: j for j, v in enumerate(data["versions"])}

    def some(row, key):
        return {key[0]: [at[v] for v in row[key[1]]]} if key[1] in row else {}

    def part(m):
        """Per tool the versions a mask serves, if not all."""
        return {"o": [[at[v] for v in m["only_in"][name]] if name in m["only_in"] else None for name in PACKS]} if "only_in" in m else {}

    def test(t):
        out = dict(n=t["appearances"], c=[t[name][0] for name in PACKS], t=[t["time"][name] for name in PACKS])
        if "versions" in t:
            out["v"] = {at[v]: x for v, x in t["versions"].items()}
        return out
    own = {j: min((first for first, _, new in v["numbers"] if first != new), default=None) for j, v in enumerate(data["versions"]) if v.get("numbers")}
    out = dict(game=data["game"], title=data["title"], versions=[v["revision"] for v in data["versions"]], summary=data["summary"], renumbered=own,
               recordings=data["basis"]["recordings"], pictures=data["basis"]["pictures"],
               masks=[dict(id=m["id"], k=m["keep"], p=[int(name in m["for"]) for name in PACKS], **part(m)) for m in data["masks"]], screens=[])
    if out["summary"].get("versions"):
        out["summary"] = dict(out["summary"], versions=[out["summary"]["versions"][v] for v in at])
    for s in data["screens"]:
        f = s["frame_mask"]
        row = dict(n=s["number"], name=s["name"], kind=s["kind"], f=dict(h=f["hide"], test=f["test"], test0=f["test_without"], r=f["right"], a=f["also_on"], **({"rp": f["right_pin2dmd"], "ap": f["also_on_pin2dmd"]} if "right_pin2dmd" in f else {}), **({"pl": f["plane"], "rl": f["right_wrong_plane"]} if "plane" in f else {})), t=[
            dict(m=t["mask"], p=[int(name in t["for"]) for name in PACKS], c=[t["codes"].get(k) for k in ("serum", "serum_shape", "plane0", "plane1")], a=t["also_on"], **({"ai": {n: [at[v] for v in some] for n, some in t["also_in"].items()}} if t.get("also_in") else {}),
                 r=t["right"], w=t["elsewhere"], **some(t, ("o", "only_in")), **({"q": t["fired"]} if t["fired"] else {}),
                 **{short: t[key] for short, key in (("rs", "right_shape"), ("ws", "elsewhere_shape"), ("sw", "same_on"), ("fs", "search_same_on"), ("fr", "search_right"), ("fw", "search_elsewhere"), ("cs", "could_share"), ("u", "uncaught"), ("y", "why"), ("fl", "fills")) if key in t})
            for t in s["triggers"]], **some(s, ("o", "shown_in")))
        if s["seen"] == "forced":
            row["forced"] = True
        for k in ("note", "unsure", "recorded"):
            if k in s and s[k] is not False and s[k] != "":
                row[k] = s[k]
        if s.get("also_shows"):
            row["b"] = s["also_shows"]
            if "also_shows_in" in s:
                row["bi"] = {n: [at[v] for v in some] for n, some in s["also_shows_in"].items()}
        if s.get("not_unique"):
            row["nu"] = s["not_unique"]
        if s.get("test"):
            row["test"] = test(s["test"])
        out["screens"].append(row)
    return out


def load(root=ROOT):
    """Every map with its path, by title. Names, kinds and notes are those in ``maps/names/``."""
    maps = []
    for path in glob.glob(os.path.join(root, "maps", "*.json")):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("format") != mapping.FORMAT:         # settings.json
            continue
        if "first_ten_caught" not in data["summary"]["pin2dmd"]:
            sys.exit("%s was made by an older program: make it again" % os.path.basename(path))
        head = collections.OrderedDict()
        for k, v in data.items():
            if k != "license":
                head[k] = v
            if k == "title":                                 # where about() puts it
                head["license"] = project.notice()
        data = head
        known, names = os.path.join(root, "maps", "names", data["game"] + ".json"), {}
        if os.path.exists(known):
            with open(known, encoding="utf-8") as f:
                names = json.load(f)
        for j, s in enumerate(data["screens"]):
            known = names.get(str(s["number"]), {})
            row = data["screens"][j] = collections.OrderedDict()
            for k, v in s.items():
                if k not in ("note", "unsure"):
                    row[k] = known.get(k, v) if k in ("name", "kind") else v
                if k == ("shown_in" if "shown_in" in s else "seen"):     # where make_map() puts them
                    row.update((x, known[x]) for x in ("note", "unsure") if known.get(x))
        maps.append((path, data))
    return sorted(maps, key=lambda m: m[1]["title"].replace("The ", ""))


def pct(x, digits=1):
    return "–" if x is None else "%.*f%%" % (digits, x)


def table(maps):
    """Four tables: how well the triggers do, which are for some versions only, the first again per version, and the frame masks."""
    def both(s, key, show=str):
        return " / ".join(show(s[name][key]) for name in PACKS)
    rows = ["Two figures in a column are for Serum / PIN2DMD. They are rounded, so 100.0% can still leave a rare miss.", "",
            "| Game | Versions | Screens | With a trigger | Masks | For every version | Caught | Nothing else fired | Right screen |",
            "|---|---|---|---|---|---|---|---|---|"]
    for m in maps:
        s = m["summary"]
        rows.append("| [%s](%s.json) | %s | %d | %s |" % (m["title"], m["game"], ", ".join(v["revision"] for v in m["versions"]), s["screens"], " | ".join(
            [both(s, "with_trigger"), both(s, "masks"), both(s, "shared_masks")] + [both(s, key, pct) for key in ("caught", "alone", "right")])))
    whole = {k: tuple(sum(m["summary"][name][k] for m in maps) for name in PACKS) for k in ("with_trigger", "sharing", "sharing_variants")}
    rows += ["", "Of the %d / %d screens with a trigger, %d / %d have only triggers that also match a different screen, and %d / %d more only triggers that also match a variant of "
             "the same screen: see `also_on`." % (whole["with_trigger"] + whole["sharing"] + whole["sharing_variants"])]
    many = [m for m in maps if len(m["versions"]) > 1]
    if many:
        rows += ["", "| Game | Triggers | The same in every version | Codes for some versions | Not needed elsewhere | Cannot be shared | No shared one found |", "|---|---|---|---|---|---|---|"]
        for m in many:
            s = m["summary"]
            rows.append("| %s | %s | %s | %s |" % (m["title"], both(s, "triggers"), both(s, "in_every_version"), " | ".join(
                " / ".join(str(sum(s[name]["in_some_versions"][why] for why in some)) for name in PACKS) for some in (("codes",), ("extra",), ("apart", "partly"), ("not found",)))))
        few = ["%s %s" % (m["title"], ", ".join("%s (%s)" % (x["id"], "; ".join("%s: %s" % ({"serum": "Serum", "pin2dmd": "PIN2DMD"}[name], ", ".join(
            v["revision"] for v in m["versions"] if v["set"] in some)) for name, some in x["only_in"].items())) for x in m["masks"] if "only_in" in x)) for m in many if any("only_in" in x for x in m["masks"])]
        if few:
            rows += ["", "Masks for some versions only: %s." % ". ".join(few)]
    rows += ["", "| Game | Version | Screens | With a trigger | Caught | Right screen |", "|---|---|---|---|---|---|"]
    for m in maps:
        for v in m["versions"]:
            s = m["summary"].get("versions", {}).get(v["set"], m["summary"])
            rows.append("| %s | %s (`%s`) | %d | %s | %s | %s |" % (
                m["title"], v["revision"], v["set"], s["screens"], both(s, "with_trigger"), both(s, "caught", pct), both(s, "right", pct)))
    rows += ["", "| Game | Frame masks | Frames known, whole frames | Frames known, with the mask |", "|---|---|---|---|"]
    for m in maps:
        s = m["summary"]
        rows.append("| %s | %d | %s | %s |" % (m["title"], s["frame_masks"], pct(s["frames_known_without"], 0), pct(s["frames_known"], 0)))
    lost = ["%s number %s" % (m["title"], ", ".join(str(n) for n in m["summary"]["missing"])) for m in maps if m["summary"]["missing"]]
    if lost:
        rows += ["", "Seen for 0.4 s or more only in the test recordings, so not in the map: %s." % "; ".join(lost)]
    return "\n".join(rows)


def list_of(maps):
    """The short table in ``maps/README.md``."""
    rows = ["| Game | File | Versions | Screens | Masks for Serum / PIN2DMD |", "|---|---|---|---|---|"]
    for m in maps:
        s = m["summary"]
        rows.append("| %s | [`%s.json`](%s.json) | %s | %d | %d / %d |" % (m["title"], m["game"], m["game"], ", ".join(v["revision"] for v in m["versions"]), s["screens"], s["serum"]["masks"], s["pin2dmd"]["masks"]))
    return "\n".join(rows)


def tables(path, content, root=ROOT):
    """A text with the made part in it renewed."""
    with open(os.path.join(root, path), encoding="utf-8") as f:
        text = f.read()
    start, end = "<!-- tables: written by tools/build_site.py -->\n", "<!-- end of tables -->"
    a, b = text.index(start) + len(start), text.index(end)
    return text[:a] + content + "\n" + text[b:]


PLACES = {"editor": "editor", "board": "display board", "machine": "real machine", "cabinet": "virtual cabinet"}


def reports(maps, root=ROOT):
    """What people report from editors, boards and machines (``contributed/tried.json``), per game."""
    with open(os.path.join(root, "contributed", "tried.json"), encoding="utf-8") as f:
        rows = json.load(f)["reports"]
    games = {m["game"]: {v["revision"] for v in m["versions"]} for m in maps}
    out = {}
    for r in rows:
        if r.get("game") not in games or r.get("version") not in games[r["game"]] or r.get("tool") not in PACKS or r.get("where") not in PLACES or not r.get("by"):
            raise ValueError("contributed/tried.json: not a report on a listed game and version: %r" % r)
        datetime.datetime.strptime(r["date"], "%Y-%m-%d")
        if not (isinstance(r.get("right"), int) and isinstance(r.get("wrong"), int) and r["right"] + r["wrong"] > 0):
            raise ValueError("contributed/tried.json: needs the number of masks that were right and wrong: %r" % r)
        out.setdefault(r["game"], []).append(r)
    return out


def tried(rows):
    """The last column on the front page, for one game."""
    if not rows:
        return '<span class="not">not yet</span>'
    return "<br>".join("%s, %s, %s: %d right, %d wrong (%s, %s)" % (escape(r["version"]), {"serum": "Serum", "pin2dmd": "PIN2DMD"}[r["tool"]], PLACES[r["where"]], r["right"], r["wrong"], escape(r["by"]), r["date"]) for r in rows)


def first_try(m):
    """One mask to begin with: a single box, right whenever its screen came up in the test, in both tools and all versions, and no other screen
    like it. The volume display (22 in every WPC game) comes first, because anyone can call it up, then game over, then what was met most often."""
    boxes, best = {k["id"]: k["keep"] for k in m["masks"]}, None
    for s in m["screens"]:
        n = s.get("test", {}).get("appearances", 0)
        sure = [t for t in s["triggers"] if t["mask"] and len(boxes[t["mask"]]) == 1 and n and t["fired"] >= .98 * n and t["right"] == 100
                and not (t["also_on"] or t["elsewhere"] or t.get("only_in") or t.get("same_on") or t.get("search_right") or s.get("shown_in")) and s["seen"] == "played"]
        for x in sure:
            for y in sure:       # one row for both tools, or a row for each with the same mask
                c, d = x["codes"], y["codes"]
                if x["mask"] == y["mask"] and "serum" in x["for"] and "pin2dmd" in y["for"] and d.get("plane0") and d.get("plane0") == d.get("plane1"):
                    fired = min(x["fired"], y["fired"])
                    rank = (s["number"] == 22, s["name"].startswith("Game over"), s["kind"] not in ("score", "mixed", "attract"), fired)
                    if best is None or rank > best[0]:
                        best = rank, s, x["mask"], c["serum"], d["plane0"], fired, n
    if best is None:
        raise ValueError("%s: no mask to begin with" % m["game"])
    _, s, k, se, pi, fired, n = best
    a, b, c, d = boxes[k][0]
    return dict(title=m["title"], number=s["number"], screen=s["name"], mask=k, place="left %d, top %d, %d × %d" % (a, b, c - a, d - b), serum=se, pin2dmd=pi, fired=fired, n=n)


def tries(maps):
    rows = ["| Game | Screen | Mask | Box to compare, in dots | PIN2DMD code, either plane | Serum code | Right in the emulated test |", "|---|---|---|---|---|---|---|"]
    for t in map(first_try, maps):
        rows.append("| %(title)s | %(screen)s (%(number)d) | %(mask)s | %(place)s | `%(pin2dmd)s` | `%(serum)s` | %(fired)d of %(n)d |" % t)
    return "\n".join(rows)


def downloads(maps):
    """The PIN2DMD projects, which are made when the pages are published."""
    rows = ["| Game | Project | Masks |", "|---|---|---|"]
    for m in maps:
        rows.append("| %s | [`%s-pin2dmd.zip`](%s) | %d |" % (m["title"], m["game"], pin2dmd_files.address(m["game"]), m["summary"]["pin2dmd"]["masks"]))
    return "\n".join(rows)


def fill(text, values):
    for name, value in values.items():
        slot = "<!--%s-->" % name
        if slot not in text:
            raise ValueError("template needs %s" % slot)
        text = text.replace(slot, value)
    left = re.search(r"<!--[A-Z][A-Z 0-9]*-->", text)
    if left:
        raise ValueError("nothing for %s" % left.group())
    return text


def home(maps, root=ROOT):
    """The front page. The table of games is plain HTML, for readers that run no script."""
    with open(os.path.join(root, "site", "home.template.html"), encoding="utf-8") as f:
        html = f.read()
    known, rows = reports(maps, root), []
    for m in maps:
        s = m["summary"]
        rows.append('<tr id="game-%s"><th scope="row"><a href="masks.html#%s">%s</a></th><td data-is="ROM versions:">%s</td><td class="n" data-is="Screens:">%d</td><td class="n" data-is="Masks, Serum / PIN2DMD:">%d / %d</td><td data-is="Tried for real:">%s</td></tr>' % (
            m["game"], m["game"], escape(m["title"]), ", ".join(escape(v["revision"]) for v in m["versions"]), s["screens"], s["serum"]["masks"], s["pin2dmd"]["masks"], tried(known.get(m["game"]))))
    one = first_try([m for m in maps if m["game"] == "fish-tales"][0])
    html = fill(html, {"TRY": "In %(title)s, draw %(mask)s (%(place)s) and go to a frame of the screen “%(screen)s” that is fully up. The PIN2DMD editor should show the code <code>%(pin2dmd)s</code>." % one,
                       "ROWS": "\n".join(rows), "VERSIONS": str(sum(len(m["versions"]) for m in maps)), "ADDAMS": str([m for m in maps if m["game"] == "the-addams-family"][0]["summary"]["screens"]),
                       "CREDIT": escape(project.CREDIT), "LEAST": str(int(min(m["summary"][name]["caught"] for m in maps for name in PACKS))), "STILL 2": demo.still(2), "STILLS": "".join("<li>%s<p>%s</p></li>" % (demo.still(n), escape(text)) for n, (_, _, _, text) in enumerate(demo.STILLS))})
    for slot, value in (("/*GAMES*/[]", [m["game"] for m in maps]), ("/*FILM*/null", demo.film())):
        if html.count(slot) != 1:
            raise ValueError("template needs exactly one %s" % slot)
        html = html.replace(slot, json.dumps(value, separators=(",", ":")).replace("</", "<\\/"))
    return html


def names(maps, root=ROOT):
    """Every screen by number and name, with when it comes up: for people who know the games and need no masks."""
    with open(os.path.join(root, "site", "names.template.html"), encoding="utf-8") as f:
        html = f.read()
    rows = []
    for m in maps:
        rows.append('<details id="%s"><summary>%s <span>%d names</span></summary><ul>' % (m["game"], escape(m["title"]), len(m["screens"])))
        for s in m["screens"]:
            note = "; ".join(filter(None, [s.get("note", ""), "we are not sure of this one" if s.get("unsure") else ""]))
            rows.append('<li><i>%d</i><p><b>%s</b>%s</p></li>' % (s["number"], escape(s["name"]), "<br>%s." % escape(note) if note else ""))
        rows.append("</ul></details>")
    return fill(html, {"GAMES": "\n".join(rows)})


def index(maps, root=ROOT):
    """All games for programs, in few words and with full addresses."""
    known = reports(maps, root)
    games = []
    for m in maps:
        s = m["summary"]
        games.append(collections.OrderedDict([
            ("game", m["game"]), ("title", m["title"]), ("map", project.PAGE + "maps/%s.json" % m["game"]), ("page", project.PAGE + "masks.html#" + m["game"]), ("pin2dmd_project", pin2dmd_files.address(m["game"])),
            ("versions", [collections.OrderedDict([("name", v["revision"]), ("rom_set", v["set"])]) for v in m["versions"]]), ("screens", s["screens"]),
            ("tools", collections.OrderedDict((name, collections.OrderedDict([("masks", s[name]["masks"]), ("screens_with_trigger", s[name]["with_trigger"]), ("emulated_test_caught_percent", s[name]["caught"]),
                                                                              ("emulated_test_right_screen_percent", s[name]["right"])])) for name in PACKS)),
            ("tried_for_real", known.get(m["game"], []))]))
    return json.dumps(collections.OrderedDict([
        ("format", "dmd-colour-map-index/1"), ("project", project.LINK), ("guide_for_assistants", project.PAGE + "llms.txt"), ("map_format", project.LINK + "/blob/HEAD/maps/FORMAT.md"),
        ("tested", "On emulated games only. What people report from editors, boards and real machines is in tried_for_real."), ("license", project.notice()), ("games", games)]), indent=1, ensure_ascii=False) + "\n"


def assistants(maps, root=ROOT):
    """``llms.txt``: what an assistant that was only given the address needs."""
    with open(os.path.join(root, "site", "llms.template.txt"), encoding="utf-8") as f:
        text = f.read()
    rows = ["- [%s](%smaps/%s.json): %s. %d screens; %d masks for Serum, %d for PIN2DMD" % (m["title"], project.PAGE, m["game"], ", ".join("%s (`%s`)" % (v["revision"], v["set"]) for v in m["versions"]),
            m["summary"]["screens"], m["summary"]["serum"]["masks"], m["summary"]["pin2dmd"]["masks"]) for m in maps]
    n = sum(len(r) for r in reports(maps, root).values())
    return fill(text, {"GAMES": "\n".join(rows), "TRIED": "None so far." if not n else "%d so far, in `tried_for_real` of the index." % n, "CREDIT": project.CREDIT,
                       "FILES": project.files(project.LINK), "FOLDER": project.LINK.rstrip("/").rsplit("/", 1)[-1]})


def png(width, height, dot):
    """A picture file, dot by dot, without a library."""
    raw = b"".join(b"\0" + b"".join(bytes(dot(x, y)) for x in range(width)) for y in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def preview():
    """What forums and chats show beside a link: the invented screen in orange and, below it, in colour. Made when the page is published."""
    s, left, tops = 9, 24, (18, 324)
    rows = demo.score(7890120, 6)

    def rgb(colour):
        return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))
    ink = {k: (rgb(demo.AMBER[level]), rgb(colour) if level else rgb(demo.AMBER[0])) for k, (level, colour) in demo.INK.items()}

    def dot(px, py):
        for which, top in enumerate(tops):
            x, y = px - left, py - top
            if 0 <= x < 128 * s and 0 <= y < 32 * s:
                return ink[rows[y // s][x // s]][which] if x % s < s - 1 and y % s < s - 1 else (18, 13, 11)
        return (22, 20, 42)
    return png(1200, 630, dot)


def publish(folder, maps):
    """What goes online: the pages, the index, the file for assistants, the preview picture, the maps themselves and the PIN2DMD projects."""
    os.makedirs(os.path.join(folder, "maps"))
    os.makedirs(os.path.join(folder, "pin2dmd"))
    for name in ("index.html", "masks.html", "start.html", "names.html", "style.css", "games.json", "llms.txt", "demo.svg"):
        shutil.copyfile(os.path.join(ROOT, "site", name), os.path.join(folder, name))
    for path, data in maps:
        shutil.copyfile(path, os.path.join(folder, "maps", os.path.basename(path)))
        with open(os.path.join(folder, "pin2dmd", pin2dmd_files.name(data["game"]) + ".zip"), "wb") as f:
            f.write(pin2dmd_files.pack(data))
    with open(os.path.join(folder, "preview.png"), "wb") as f:
        f.write(preview())


def page(maps, root=ROOT, pictures=None):
    with open(os.path.join(root, "site", "template.html"), encoding="utf-8") as f:
        html = f.read()

    def put(name, value, empty):
        slot = "/*%s*/%s" % (name, empty)
        if html.count(slot) != 1:
            raise ValueError("template needs exactly one %s" % slot)
        return html.replace(slot, json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    html = put("DATA", [short(m) for m in maps], "[]")
    html = put("PROJECT", dict(name=project.NAME if project.chosen(project.NAME) else None, credit=project.CREDIT, link=project.LINK if project.chosen(project.LINK) else None, page=project.PAGE), "{}")
    if project.chosen(project.NAME):        # for link previews and search engines, which run no script
        html = html.replace("<title>Masks</title>", "<title>Masks: %s</title>" % escape(project.NAME))
    if html.count("<!--PRIVATE-->") != 1:
        raise ValueError("template needs exactly one <!--PRIVATE-->")
    html = html.replace("<!--PRIVATE-->", "" if pictures is None else "<p><b>Private copy with game pictures. Do not share.</b></p>")
    return put("PICTURES", pictures, "null") if pictures is not None else html


def inside(path, folder=ROOT):
    """Whether a path is in a folder, whatever links lead there and however the system lets it be spelled."""
    path = os.path.realpath(path)
    while not (os.path.exists(path) and os.path.samefile(path, folder)):
        if path == os.path.dirname(path):
            return False
        path = os.path.dirname(path)
    return True


def without(maps, pictures):
    """What a file of pictures has nothing for, per game: it goes with one state of the maps. See ``picturesOf()`` in the template."""
    out = {}
    for m in maps:
        have = pictures.get(m["game"], {"t": {}, "f": {}})
        rows = [(s["number"], t["mask"] or "", [t["codes"][k] for k in ("serum", "serum_shape", "plane0", "plane1") if t["codes"].get(k)]) for s in m["screens"] for t in s["triggers"]]
        lost = [sum(1 for n, mask, codes in rows if codes[0] not in have["t"] and "/".join([str(n), mask] + codes) not in have["t"]),
                sum(1 for s in m["screens"] if str(s["number"]) not in have["f"])]
        if any(lost):
            out[m["game"]] = lost
    return out


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out")
    parser.add_argument("--pictures")
    parser.add_argument("--publish")
    a = parser.parse_args(argv)
    out = os.path.abspath(a.out or os.path.join(ROOT, "site", "masks.html"))
    pictures = None
    if a.pictures:
        if not a.out or inside(out) or inside(a.pictures):
            print("a page with pictures needs --out, and both files outside the repository", file=sys.stderr)
            return 2
        with open(a.pictures, encoding="utf-8") as f:
            pictures = json.load(f)
    named = load()
    maps = [data for _, data in named]
    if pictures is not None:
        for game, lost in sorted(without(maps, pictures).items()):
            print("%s: no picture for %d triggers and %d screens; make the pictures anew from this map" % (game, lost[0], lost[1]), file=sys.stderr)
    files = {out: page(maps, pictures=pictures)}
    if not a.out:
        for path, text in (("maps/README.md", tables("maps/README.md", list_of(maps))), ("maps/RESULTS.md", tables("maps/RESULTS.md", table(maps))), ("docs/try-one-mask.md", tables("docs/try-one-mask.md", tries(maps))), ("docs/use-with-pin2dmd.md", tables("docs/use-with-pin2dmd.md", downloads(maps))), ("site/index.html", home(maps)), ("site/names.html", names(maps)),
                           ("site/games.json", index(maps)), ("site/llms.txt", assistants(maps)), ("site/demo.svg", demo.picture())):
            files[os.path.join(ROOT, *path.split("/"))] = text
        files.update((path, mapping.text(data)) for path, data in named)
    if a.check:
        same = True
        for path, text in files.items():
            if not os.path.exists(path):
                same = False
                continue
            with open(path, encoding="utf-8") as f:
                same = same and f.read() == text
        print("up to date" if same else "out of date: run python3 tools/build_site.py")
        return 0 if same else 1
    if a.publish and os.path.exists(a.publish):
        print("%s is there already" % a.publish, file=sys.stderr)
        return 2
    for path, text in files.items():
        same = False
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                same = f.read() == text
        if not same:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        print("%s: %d KB%s" % (os.path.basename(path), len(text.encode("utf-8")) // 1024, "" if same else ", changed"))
    if a.publish:
        publish(a.publish, named)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
