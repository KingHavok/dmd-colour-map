"""Write the browsable page ``site/index.html`` and the tables in ``maps/README.md`` from the maps in ``maps/``.

    python3 tools/build_site.py [--check] [--out FILE --pictures FILE]

Screen names come from ``maps/names/`` and the credit line from ``src/wpcmask/project.py``: they are copied into the
maps first, so a corrected name needs no new recordings. The page is made from ``site/template.html`` and is one file that works without a network. ``--check``
only reports whether it is up to date. ``--pictures`` adds game pictures from a private file for working copies; the
result must stay outside the repository.
"""
import argparse
import collections
import glob
import json
import os
import sys
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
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
                 r=t["right"], w=t["elsewhere"], **some(t, ("o", "only_in")), **({"d": t["fired"]} if t["right"] is None and t["fired"] else {}),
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


def readme(maps, root=ROOT):
    with open(os.path.join(root, "maps", "README.md"), encoding="utf-8") as f:
        text = f.read()
    start, end = "<!-- tables: written by tools/build_site.py -->\n", "<!-- end of tables -->"
    a, b = text.index(start) + len(start), text.index(end)
    return text[:a] + table(maps) + "\n" + text[b:]


def page(maps, root=ROOT, pictures=None):
    with open(os.path.join(root, "site", "template.html"), encoding="utf-8") as f:
        html = f.read()

    def put(name, value, empty):
        slot = "/*%s*/%s" % (name, empty)
        if html.count(slot) != 1:
            raise ValueError("template needs exactly one %s" % slot)
        return html.replace(slot, json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    html = put("DATA", [short(m) for m in maps], "[]")
    html = put("PROJECT", dict(name=project.NAME if project.chosen(project.NAME) else None, credit=project.CREDIT, link=project.LINK if project.chosen(project.LINK) else None), "{}")
    if project.chosen(project.NAME):        # for link previews and search engines, which run no script
        for tag in ("<title>%s</title>", '<h1 id="project">%s</h1>'):
            html = html.replace(tag % "Mask map", tag % escape(project.NAME))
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
    a = parser.parse_args(argv)
    out = os.path.abspath(a.out or os.path.join(ROOT, "site", "index.html"))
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
        files[os.path.join(ROOT, "maps", "README.md")] = readme(maps)
        files.update((path, mapping.text(data)) for path, data in named)
    if a.check:
        same = True
        for path, text in files.items():
            with open(path, encoding="utf-8") as f:
                same = same and f.read() == text
        print("up to date" if same else "out of date: run python3 tools/build_site.py")
        return 0 if same else 1
    for path, text in files.items():
        same = False
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                same = f.read() == text
        if not same:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        print("%s: %d KB%s" % (os.path.basename(path), len(text.encode("utf-8")) // 1024, "" if same else ", changed"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
