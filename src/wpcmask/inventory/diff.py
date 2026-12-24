"""``inventory diff``: compare two catalogue builds (for example two PinMAME snapshots).

Reports titles, ROM sets and revisions added, removed or changed, with field-level changes
for names, parents, generations, display layouts, scope, release classes and chip digests,
plus count deltas. Output identifies each side by snapshot label and commit, never by path.
"""
import os

from . import jsonutil

SCHEMA = "wpc-catalogue-diff/0.1"

TITLE_FIELDS = (
    ("name", lambda t: t["name"]),
    ("aliases", lambda t: sorted(a["alias"] for a in t.get("aliases", []))),
    ("manufacturer", lambda t: t.get("manufacturer")),
    ("model_number", lambda t: t.get("model_number")),
    ("origin", lambda t: t.get("origin")),
    ("scope", lambda t: [t["scope"]["decision"], t["scope"]["group"]]),
    ("generation_flags", lambda t: t["generation"]["flags_in_title"]),
    ("display", lambda t: [t["display"]["kind"], t["display"]["width"], t["display"]["height"]]),
    ("romsets", lambda t: t.get("romsets", [])),
)


def _chips(chips):
    return [[c.get("name"), c.get("size"), c.get("crc32"), c.get("sha1")] for c in chips]


def romset_fields(supporting):
    return (
        ("long_name", lambda r: r["long_name"]),
        ("parent_set", lambda r: r.get("parent_set")),
        ("title_id", lambda r: r.get("title_id")),
        ("revision_id", lambda r: r.get("revision_id")),
        ("year", lambda r: r.get("year_raw")),
        ("manufacturer", lambda r: r.get("manufacturer")),
        ("generation_flags", lambda r: r["game_data"]["generation_flags"]),
        ("display_layout", lambda r: r["display"]["layout"]),
        ("scope", lambda r: [r["scope"]["decision"], r["scope"]["group"]]),
        ("program_chips", lambda r: _chips(r["program_chips"])),
        ("supporting_chips", lambda r: _chips(supporting.get(r.get("supporting_chip_set"), []))),
        ("registered", lambda r: r["registration"]["registered"]),
        ("machine_driver", lambda r: r.get("machine_driver")),
    )


REVISION_FIELDS = (
    ("release_label", lambda r: r["release_label"]),
    ("release_class", lambda r: r["release_class"]),
    ("release_class_confidence", lambda r: r["release_class_confidence"]),
    ("program_image_id", lambda r: r.get("program_image_id")),
    ("origin", lambda r: r.get("origin")),
)


def load(catalogue_dir):
    def read(name):
        path = os.path.join(catalogue_dir, name)
        if not os.path.isfile(path):
            raise ValueError("%s not found in a catalogue directory" % name)
        return jsonutil.read_json(path)
    romsets = read("romsets.json")
    return {
        "titles": read("titles.json")["items"],
        "revisions": read("revisions.json")["items"],
        "romsets": romsets["items"],
        "supporting": dict((s["supporting_chip_set_id"], s["chips"]) for s in romsets.get("supporting_chip_sets", [])),
        "summary": read("summary.json"),
        "manifest": read("build-manifest.json"),
    }


def _compare(old_items, new_items, key, fields, describe):
    old = dict((i[key], i) for i in old_items)
    new = dict((i[key], i) for i in new_items)
    added = [describe(new[k]) for k in sorted(set(new) - set(old))]
    removed = [describe(old[k]) for k in sorted(set(old) - set(new))]
    changed = []
    for ident in sorted(set(old) & set(new)):
        changes = {}
        for name, getter in fields:
            before, after = getter(old[ident]), getter(new[ident])
            if before != after:
                changes[name] = {"old": before, "new": after}
        if changes:
            changed.append({"id": ident, "changes": changes})
    return {"added": added, "removed": removed, "changed": changed}


def _side(catalogue):
    manifest = catalogue["manifest"]
    return {"snapshot_label": manifest["snapshot_label"], "commit": manifest["source"]["commit"],
            "repository": manifest["source"].get("repository"), "catalogue_date": manifest["catalogue_date"],
            "tool_version": manifest["tool"]["version"]}


def _flatten(prefix, value, out):
    if isinstance(value, dict):
        for key in sorted(value):
            _flatten("%s.%s" % (prefix, key) if prefix else key, value[key], out)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        out[prefix] = value


def diff(old_dir, new_dir):
    old, new = load(old_dir), load(new_dir)
    titles = _compare(old["titles"], new["titles"], "title_id", TITLE_FIELDS,
                      lambda t: {"id": t["title_id"], "name": t["name"], "scope": t["scope"]["decision"],
                                 "group": t["scope"]["group"]})
    romsets = {}
    old_rs = dict((r["romset_id"], r) for r in old["romsets"])
    new_rs = dict((r["romset_id"], r) for r in new["romsets"])

    def describe_set(r):
        return {"id": r["romset_id"], "long_name": r["long_name"], "title_id": r.get("title_id"),
                "parent_set": r.get("parent_set"), "scope": r["scope"]["decision"],
                "generation_flags": r["game_data"]["generation_flags"],
                "program_chips": _chips(r["program_chips"])}
    romsets["added"] = [describe_set(new_rs[k]) for k in sorted(set(new_rs) - set(old_rs))]
    romsets["removed"] = [describe_set(old_rs[k]) for k in sorted(set(old_rs) - set(new_rs))]
    changed = []
    old_fields, new_fields = romset_fields(old["supporting"]), romset_fields(new["supporting"])
    for ident in sorted(set(old_rs) & set(new_rs)):
        changes = {}
        for (name, get_old), (_, get_new) in zip(old_fields, new_fields):
            before, after = get_old(old_rs[ident]), get_new(new_rs[ident])
            if before != after:
                changes[name] = {"old": before, "new": after}
        if changes:
            changed.append({"id": ident, "changes": changes})
    romsets["changed"] = changed
    revisions = _compare(old["revisions"], new["revisions"], "revision_id", REVISION_FIELDS,
                         lambda r: {"id": r["revision_id"], "title_id": r["title_id"], "romset_id": r.get("romset_id"),
                                    "release_label": r["release_label"], "release_class": r["release_class"]})
    old_counts, new_counts = {}, {}
    _flatten("", old["summary"]["counts"], old_counts)
    _flatten("", new["summary"]["counts"], new_counts)
    counts = {}
    for key in sorted(set(old_counts) | set(new_counts)):
        before, after = old_counts.get(key, 0), new_counts.get(key, 0)
        if before != after:
            counts[key] = {"old": before, "new": after, "delta": after - before}
    old_files = dict((f["path"], f["sha256"]) for f in old["manifest"]["files"])
    new_files = dict((f["path"], f["sha256"]) for f in new["manifest"]["files"])
    files = {
        "added": sorted(set(new_files) - set(old_files)),
        "removed": sorted(set(old_files) - set(new_files)),
        "changed": sorted(k for k in set(old_files) & set(new_files) if old_files[k] != new_files[k]),
    }
    return {
        "schema": SCHEMA,
        "kind": "catalogue-diff",
        "old": _side(old),
        "new": _side(new),
        "titles": titles,
        "romsets": romsets,
        "revisions": revisions,
        "count_changes": counts,
        "source_files": files,
    }


def _fmt(value):
    if isinstance(value, list):
        return "[" + ", ".join(_fmt(v) for v in value) + "]"
    if value is None:
        return "none"
    return str(value)


def render_markdown(result):
    lines = ["# Catalogue diff: %s to %s" % (result["old"]["snapshot_label"], result["new"]["snapshot_label"]), ""]
    lines.append("- Old: `%s` (commit `%s`, catalogue date %s)" % (
        result["old"]["snapshot_label"], result["old"]["commit"], result["old"]["catalogue_date"]))
    lines.append("- New: `%s` (commit `%s`, catalogue date %s)" % (
        result["new"]["snapshot_label"], result["new"]["commit"], result["new"]["catalogue_date"]))
    lines.append("")
    lines.append("Generated by `python3 -m wpcmask inventory diff`. Only catalogue facts are compared; "
                 "nothing here has been validated against hardware or captures.")
    lines.append("")
    for section in ("titles", "romsets", "revisions"):
        part = result[section]
        lines.append("## %s: %d added, %d removed, %d changed" % (
            section.capitalize() if section != "romsets" else "ROM sets",
            len(part["added"]), len(part["removed"]), len(part["changed"])))
        lines.append("")
        for item in part["added"]:
            lines.append("- added `%s`: %s" % (item["id"], ", ".join(
                "%s=%s" % (k, _fmt(v)) for k, v in sorted(item.items()) if k not in ("id", "program_chips"))))
        for item in part["removed"]:
            lines.append("- removed `%s`: %s" % (item["id"], ", ".join(
                "%s=%s" % (k, _fmt(v)) for k, v in sorted(item.items()) if k not in ("id", "program_chips"))))
        for item in part["changed"]:
            lines.append("- changed `%s`: %s" % (item["id"], "; ".join(
                "%s %s -> %s" % (k, _fmt(v["old"]), _fmt(v["new"])) for k, v in sorted(item["changes"].items()))))
        if not (part["added"] or part["removed"] or part["changed"]):
            lines.append("No changes.")
        lines.append("")
    lines.append("## Count changes")
    lines.append("")
    if result["count_changes"]:
        lines.append("| Count | Old | New | Delta |")
        lines.append("|---|---:|---:|---:|")
        for key, value in sorted(result["count_changes"].items()):
            lines.append("| %s | %d | %d | %+d |" % (key, value["old"], value["new"], value["delta"]))
    else:
        lines.append("No count changes.")
    lines.append("")
    files = result["source_files"]
    lines.append("## Parsed source files: %d added, %d removed, %d changed" % (
        len(files["added"]), len(files["removed"]), len(files["changed"])))
    lines.append("")
    for kind in ("added", "removed", "changed"):
        for path in files[kind]:
            lines.append("- %s `%s`" % (kind, path))
    lines.append("")
    return "\n".join(lines) + "\n"
