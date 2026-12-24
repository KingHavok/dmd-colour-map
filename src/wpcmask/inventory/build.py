"""``inventory build``: extract, model, validate and write a catalogue directory.

The build reads only the source snapshot and two optional inputs kept beside the output:
``evidence-status.json`` (evidence counts maintained by the lead) and
``manual-revisions.json`` (documented revisions with no simulator entry). It never reads
the clock: the catalogue date is an argument. Output is byte-identical for identical inputs.
"""
import hashlib
import os
import re
import subprocess

from . import INVENTORY_VERSION, extract, jsonutil, model, schema_check

GENERATED = ("titles", "revisions", "romsets", "configurations", "scenes", "qualifications", "exclusions",
             "review-queue", "exceptions", "summary")
EVIDENCE_FILE = "evidence-status.json"
MANUAL_FILE = "manual-revisions.json"
SCOPES = ("qualify-first", "tracked-separately", "review", "excluded")
ORIGINS = ("official", "community", "unknown")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{7,40}$")


class BuildError(Exception):
    pass


def git_commit(root):
    """Return HEAD of ``root`` if it is a git checkout, else ``None``.

    Uses ``--no-optional-locks`` and disables lazy fetching so a partial clone is never
    modified and never touches the network.
    """
    if not os.path.exists(os.path.join(root, ".git")):
        return None
    env = dict(os.environ)
    env["GIT_NO_LAZY_FETCH"] = "1"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        result = subprocess.run(["git", "-C", root, "--no-optional-locks", "rev-parse", "HEAD"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, check=False)
    except OSError as exc:
        raise BuildError("git is not available to read the snapshot commit: %s" % exc)
    if result.returncode != 0:
        raise BuildError("git rev-parse HEAD failed: %s" % result.stderr.decode("utf-8", "replace").strip())
    return result.stdout.decode("ascii").strip().lower()


def resolve_commit(root, given):
    found = git_commit(root)
    if given is not None:
        given = given.strip().lower()
        if not COMMIT_RE.match(given):
            raise BuildError("--source-commit must be 7 to 40 lowercase hexadecimal digits")
    if found is not None:
        if given is not None and not found.startswith(given):
            raise BuildError("--source-commit %s disagrees with the snapshot HEAD %s" % (given, found))
        return found, "git"
    if given is None:
        raise BuildError("the source root has no .git; --source-commit is required")
    return given, "argument"


def load_optional(path, kind):
    """Return (document, sha256 of the file bytes), or (None, None) when there is no file."""
    if path is None or not os.path.isfile(path):
        return None, None
    with open(path, "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    document = jsonutil.read_json(path)
    errors = schema_check.validate_document(document, kind)
    if errors:
        raise BuildError("%s is invalid: %s" % (os.path.basename(path), "; ".join(errors[:5])))
    return document, digest


def _count(items, key):
    result = {}
    for item in items:
        value = key(item)
        result[value] = result.get(value, 0) + 1
    return dict(sorted(result.items()))


def summarise(documents, builder, evidence, options):
    titles = documents["titles"]["items"]
    revisions = documents["revisions"]["items"]
    romsets = documents["romsets"]["items"]
    romset_by_id = dict((r["romset_id"], r) for r in romsets)
    title_by_id = dict((t["title_id"], t) for t in titles)

    def revision_scope(revision):
        if revision["romset_id"]:
            return romset_by_id[revision["romset_id"]]["scope"]["decision"]
        return title_by_id[revision["title_id"]]["scope"]["decision"]

    evidence = evidence or {}
    identified = set(evidence.get("identified_local_sets", []))
    captured = set(evidence.get("revisions_captured", []))
    scenes_labelled = evidence.get("scenes_labelled", [])
    recipes = evidence.get("recipes_verified", [])
    scene_universe = _universe(evidence.get("scenes_defined", []) + scenes_labelled, "scene_id")
    recipe_universe = _universe(evidence.get("recipes_defined", []) + recipes, "recipe_id")
    labelled_ids = set(s["scene_id"] for s in scenes_labelled)
    revision_ids = set(r["revision_id"] for r in revisions)
    set_origin = dict((r["romset_id"], r["origin"]) for r in revisions if r["romset_id"])
    referenced = set()
    for item in list(scene_universe.values()) + list(recipe_universe.values()):
        referenced.update(item)
    unmatched = sorted(set([i for i in identified if i not in romset_by_id] +
                           [c for c in captured if c not in revision_ids] +
                           [r for r in referenced if r not in revision_ids]))

    rows = []
    for scope in SCOPES + ("all",):
        for origin in ORIGINS + ("all",):
            def in_row(item_scope, item_origin):
                return (scope == "all" or item_scope == scope) and (origin == "all" or item_origin == origin)
            row_titles = [t for t in titles if in_row(t["scope"]["decision"], t["origin"])]
            row_revisions = [r for r in revisions if in_row(revision_scope(r), r["origin"])]
            row_sets = [s for s in romsets if in_row(s["scope"]["decision"], set_origin.get(s["romset_id"], "unknown"))]
            images = set(r["program_image_id"] for r in row_revisions if r["program_image_id"])
            row_revision_ids = set(r["revision_id"] for r in row_revisions)
            row_scenes = [k for k, ids in scene_universe.items() if row_revision_ids.intersection(ids)]
            row_recipes = set(k for k, ids in recipe_universe.items() if row_revision_ids.intersection(ids))
            verified = {}
            for recipe in recipes:
                if recipe["recipe_id"] in row_recipes:
                    verified.setdefault(recipe["target"], set()).add(recipe["recipe_id"])
            if not (row_titles or row_revisions or row_sets) and scope != "all" and origin != "all":
                continue
            rows.append({
                "scope": scope,
                "origin": origin,
                "titles": len(row_titles),
                "known_program_revisions": len(images),
                "revisions": len(row_revisions),
                "emulator_sets": len(row_sets),
                "identified_local_sets": {"count": len([s for s in row_sets if s["romset_id"] in identified]),
                                          "denominator": len(row_sets)},
                "revisions_captured": {"count": len([r for r in row_revisions if r["revision_id"] in captured]),
                                       "denominator": len(row_revisions)},
                "scenes_labelled": {"count": len([k for k in row_scenes if k in labelled_ids]),
                                    "denominator": len(row_scenes)},
                "recipes_verified_by_target": {"counts": dict((t, len(v)) for t, v in sorted(verified.items())),
                                               "denominator": len(row_recipes)},
            })
    review_items = documents["review-queue"]["items"]
    exceptions = documents["exceptions"]["items"]
    counts = {
        "titles": {"total": len(titles), "by_scope": _count(titles, lambda t: t["scope"]["decision"]),
                   "by_group": _count(titles, lambda t: t["scope"]["group"] or "none"),
                   "by_origin": _count(titles, lambda t: t["origin"])},
        "revisions": {"total": len(revisions), "by_scope": _count(revisions, revision_scope),
                      "by_origin": _count(revisions, lambda r: r["origin"]),
                      "by_release_class": _count(revisions, lambda r: r["release_class"]),
                      "by_release_class_confidence": _count(revisions, lambda r: r["release_class_confidence"]),
                      "by_source_kind": _count(revisions, lambda r: r["source_kind"])},
        "program_images": {"total": len(set(r["program_image_id"] for r in romsets if r["program_image_id"])),
                           "by_scope": dict(sorted(
                               (scope, len(set(r["program_image_id"] for r in romsets
                                               if r["program_image_id"] and r["scope"]["decision"] == scope)))
                               for scope in SCOPES))},
        "romsets": {"total": len(romsets), "by_scope": _count(romsets, lambda r: r["scope"]["decision"]),
                    "by_group": _count(romsets, lambda r: r["scope"]["group"] or "none"),
                    "registered": sum(1 for r in romsets if r["registration"]["registered"])},
        "alias_groups": len(documents["romsets"]["alias_groups"]),
        "exclusions": {"titles": sum(1 for e in documents["exclusions"]["items"] if e["kind"] == "title"),
                       "romsets": sum(1 for e in documents["exclusions"]["items"] if e["kind"] == "romset"),
                       "platforms": len(documents["exclusions"]["platforms"])},
        "review_queue": {"total": len(review_items), "by_category": _count(review_items, lambda i: i["category"])},
        "exceptions": {"total": len(exceptions), "by_kind": _count(exceptions, lambda i: i["kind"])},
        "romstart_occurrences": dict(documents["exceptions"]["romstart_occurrences"]),
    }
    return {
        "schema": model.SCHEMA,
        "kind": "summary",
        "catalogue_date": options["catalogue_date"],
        "snapshot_label": options["snapshot_label"],
        "source_commit": options["source_commit"],
        "counts": counts,
        "coverage": {"catalogue_date": options["catalogue_date"], "rows": rows},
        "evidence_status": {
            "provided": bool(options.get("evidence_provided")),
            "note": evidence.get("note", "no evidence-status file"),
            "identified_local_sets": len(identified),
            "revisions_captured": len(captured),
            "scenes_labelled": len(labelled_ids),
            "scenes_recorded": len(scene_universe),
            "recipes_verified": len(set(r["recipe_id"] for r in recipes)),
            "recipes_recorded": len(recipe_universe),
            "unmatched_ids": unmatched,
        },
    }


def _universe(items, key):
    """Merge evidence entries by ID: {id: set of revision IDs}."""
    merged = {}
    for item in items:
        merged.setdefault(item[key], set()).update(item.get("revision_ids", []))
    return merged


def extraction_command(options):
    """The build command without local paths. Optional inputs that were read appear as placeholders;
    their SHA-256 digests are in the manifest's ``inputs``."""
    parts = ["python3 -m wpcmask inventory build", "--source-root <PINMAME_SNAPSHOT>", "--out <CATALOGUE_DIR>",
             "--catalogue-date %s" % options["catalogue_date"], "--snapshot-label %s" % options["snapshot_label"]]
    if options.get("source_repo"):
        parts.append("--source-repo %s" % options["source_repo"])
    parts.append("--source-commit %s" % options["source_commit"])
    if options.get("evidence_provided"):
        parts.append("--evidence-status <EVIDENCE_STATUS_JSON>")
    if options.get("manual_provided"):
        parts.append("--manual-revisions <MANUAL_REVISIONS_JSON>")
    return " ".join(parts)


def render_coverage(summary, documents, manifest):
    counts = summary["counts"]
    lines = []
    lines.append("# Catalogue coverage")
    lines.append("")
    lines.append("Catalogue date: **%s**. Source: PinMAME snapshot `%s` (commit `%s`). Built by `wpcmask.inventory` %s."
                 % (summary["catalogue_date"], summary["snapshot_label"], summary["source_commit"],
                    manifest["tool"]["version"]))
    lines.append("")
    lines.append("These are catalogue counts taken from emulator source definitions. The evidence columns "
                 "(identified local sets, revisions captured, scenes labelled, recipes verified) come only from "
                 "`evidence-status.json`, which the lead maintains by hand; nothing else here is validated. A "
                 "revision counts as captured when that file lists it, whatever the kind of capture; the evidence "
                 "status note below says what the current entries rest on. A catalogue entry can have zero "
                 "recordings.")
    lines.append("")
    lines.append("Generated file. Rebuild with the command in `build-manifest.json`; do not edit by hand.")
    lines.append("")
    lines.append("## Release counts (BRIEF section 1)")
    lines.append("")
    lines.append("Every cell is *count of denominator*. Catalogue columns use the whole catalogue as denominator. "
                 "Identified sets and captured revisions use the row's own catalogue entries. Scenes labelled use "
                 "the scenes recorded in `evidence-status.json` (defined or labelled) that name a revision of the "
                 "row; recipes verified use the recipes recorded there (defined or verified) for the row's "
                 "revisions, counted per target. Scopes follow decision log D-001; origin separates official "
                 "releases from community modifications and community titles.")
    lines.append("")
    lines.append("| Scope | Origin | Titles | Known program revisions | Revision records | Emulator sets | "
                 "Identified local sets | Revisions captured | Scenes labelled | Recipes verified by target |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    total = [r for r in summary["coverage"]["rows"] if r["scope"] == "all" and r["origin"] == "all"][0]
    for row in summary["coverage"]["rows"]:
        recipes = row["recipes_verified_by_target"]["counts"]
        denominator = row["recipes_verified_by_target"]["denominator"]
        recipe_text = ", ".join("%s: %d of %d" % (k, v, denominator) for k, v in sorted(recipes.items())) \
            or "0 of %d (no target verified)" % denominator
        lines.append("| %s | %s | %d of %d | %d of %d | %d of %d | %d of %d | %d of %d | %d of %d | %d of %d | %s |" % (
            row["scope"], row["origin"], row["titles"], total["titles"], row["known_program_revisions"],
            total["known_program_revisions"], row["revisions"], total["revisions"],
            row["emulator_sets"], total["emulator_sets"],
            row["identified_local_sets"]["count"], row["identified_local_sets"]["denominator"],
            row["revisions_captured"]["count"], row["revisions_captured"]["denominator"],
            row["scenes_labelled"]["count"], row["scenes_labelled"]["denominator"], recipe_text))
    lines.append("")
    lines.append("Known program revisions count distinct program images (ordered program chips by size, CRC32 and "
                 "SHA-1). Revision records count one record per emulator set; sets that share a program image are "
                 "linked as candidate display-equivalent aliases (%d groups, all unreviewed)." % counts["alias_groups"])
    lines.append("")
    lines.append("Evidence status: %s." % summary["evidence_status"]["note"])
    lines.append("")
    lines.append("## Scope groups")
    lines.append("")
    lines.append("| Group | Titles | Emulator sets |")
    lines.append("|---|---:|---:|")
    groups = sorted(set(list(counts["titles"]["by_group"]) + list(counts["romsets"]["by_group"])))
    for group in groups:
        lines.append("| %s | %d | %d |" % (group, counts["titles"]["by_group"].get(group, 0),
                                          counts["romsets"]["by_group"].get(group, 0)))
    lines.append("")
    lines.append("Groups `wpc-dmd` and `wpc-fliptronics` are qualify-first. `wpc-dcs`, `wpc-security`, `wpc95-dcs` and "
                 "`wpc95` are tracked separately until their display paths are checked. Group `none` covers titles "
                 "or sets whose scope is under review or excluded without a generation group.")
    lines.append("")
    for scope in ("qualify-first", "tracked-separately", "review"):
        scoped = [t for t in documents["titles"]["items"] if t["scope"]["decision"] == scope]
        lines.append("## Titles: %s (%d)" % (scope, len(scoped)))
        lines.append("")
        lines.append("| Title | Model | Group | Origin | Emulator sets | Program images |")
        lines.append("|---|---|---|---|---:|---:|")
        romsets = dict((r["romset_id"], r) for r in documents["romsets"]["items"])
        for title in scoped:
            images = set(romsets[r]["program_image_id"] for r in title["romsets"] if romsets[r]["program_image_id"])
            lines.append("| %s (`%s`) | %s | %s | %s | %d | %d |" % (
                title["name"], title["title_id"], title["model_number"] or "not stated", title["scope"]["group"] or "-",
                title["origin"], len(title["romsets"]), len(images)))
        lines.append("")
    excluded = [t for t in documents["titles"]["items"] if t["scope"]["decision"] == "excluded"]
    lines.append("## Excluded titles (%d)" % len(excluded))
    lines.append("")
    for title in excluded:
        reasons = "; ".join(sorted(set(r["reason"] for r in title["scope"]["reasons"])))
        lines.append("- %s (`%s`): %s" % (title["name"], title["title_id"], reasons))
    lines.append("")
    lines.append("Platform-level exclusions (other hardware families present under `src/wpc`): %d entries in "
                 "`exclusions.json`, each with reason \"not WPC\"." % counts["exclusions"]["platforms"])
    lines.append("")
    lines.append("## Accounting")
    lines.append("")
    occ = counts["romstart_occurrences"]
    lines.append("- `WPC_ROMSTART`/`WPC_ROMSTARTNV` occurrences in the snapshot: %d; catalogued as ROM sets: %d; "
                 "listed in `exceptions.json`: %d." % (occ["total"], occ["catalogued"], occ["exceptions"]))
    lines.append("- Exceptions: %d (%s)." % (counts["exceptions"]["total"], ", ".join(
        "%s %d" % (k, v) for k, v in counts["exceptions"]["by_kind"].items())))
    lines.append("- Review queue: %d (%s)." % (counts["review_queue"]["total"], ", ".join(
        "%s %d" % (k, v) for k, v in counts["review_queue"]["by_category"].items())))
    lines.append("- Release classes: %s." % ", ".join(
        "%s %d" % (k, v) for k, v in counts["revisions"]["by_release_class"].items()))
    lines.append("")
    return "\n".join(lines) + "\n"


def build_catalogue(source_root, out_dir, catalogue_date, snapshot_label, source_repo=None, source_commit=None,
                    evidence_path=None, manual_path=None):
    """Build a catalogue into ``out_dir``. Returns the summary document."""
    if not DATE_RE.match(catalogue_date or ""):
        raise BuildError("--catalogue-date must be YYYY-MM-DD")
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", snapshot_label or ""):
        raise BuildError("--snapshot-label must be a plain label (letters, digits, '.', '_', '-')")
    source_root = os.path.abspath(source_root)
    if not os.path.isdir(source_root):
        raise BuildError("source root does not exist")
    commit, commit_source = resolve_commit(source_root, source_commit)
    os.makedirs(out_dir, exist_ok=True)
    if evidence_path is None:
        evidence_path = os.path.join(out_dir, EVIDENCE_FILE)
    if manual_path is None:
        manual_path = os.path.join(out_dir, MANUAL_FILE)
    evidence, evidence_digest = load_optional(evidence_path, "evidence-status")
    manual, manual_digest = load_optional(manual_path, "manual-revisions")
    try:
        facts = extract.extract(source_root)
    except extract.SourceError as exc:
        raise BuildError(str(exc))
    options = {"catalogue_date": catalogue_date, "snapshot_label": snapshot_label, "source_commit": commit,
               "source_repo": source_repo, "manual": manual, "evidence_provided": evidence is not None,
               "manual_provided": manual is not None}
    try:
        documents, builder = model.build(facts, options)
    except ValueError as exc:
        raise BuildError(str(exc))
    summary = summarise(documents, builder, evidence, options)
    documents["summary"] = summary

    rendered = {}
    for name in GENERATED:
        rendered[name + ".json"] = jsonutil.dumps(documents[name])
    loader = facts["loader"]
    files = []
    for relpath in sorted(loader.read):
        entry = loader.read[relpath]
        files.append({"path": relpath, "sha256": entry["sha256"], "roles": sorted(entry["roles"])})
    manifest = {
        "schema": model.SCHEMA,
        "kind": "build-manifest",
        "catalogue_date": catalogue_date,
        "snapshot_label": snapshot_label,
        "source": {"repository": source_repo, "commit": commit, "commit_source": commit_source,
                   "scope": extract.WPC_DIR, "files_read": len(files)},
        "extraction_command": extraction_command(options),
        "tool": {"name": "wpcmask.inventory", "version": INVENTORY_VERSION},
        "inputs": {"evidence_status": os.path.basename(evidence_path) if evidence is not None else None,
                   "evidence_status_sha256": evidence_digest,
                   "manual_revisions": os.path.basename(manual_path) if manual is not None else None,
                   "manual_revisions_sha256": manual_digest},
        "files": files,
        "outputs": {},
        "counts": {"titles": summary["counts"]["titles"]["total"], "revisions": summary["counts"]["revisions"]["total"],
                   "romsets": summary["counts"]["romsets"]["total"],
                   "program_images": summary["counts"]["program_images"]["total"],
                   "exceptions": summary["counts"]["exceptions"]["total"],
                   "review_queue": summary["counts"]["review_queue"]["total"],
                   "romstart_occurrences": summary["counts"]["romstart_occurrences"]},
        "unresolved_includes": facts["unresolved_includes"],
    }
    rendered["coverage.md"] = render_coverage(summary, documents, manifest)
    for name in sorted(rendered):
        manifest["outputs"][name] = hashlib.sha256(rendered[name].encode("utf-8")).hexdigest()
    rendered["build-manifest.json"] = jsonutil.dumps(manifest)
    documents["build-manifest"] = manifest

    errors = []
    for name, document in documents.items():
        for error in schema_check.validate_document(document, document["kind"]):
            errors.append("%s: %s" % (name, error))
    if errors:
        raise BuildError("generated catalogue fails its schema: %s" % "; ".join(errors[:10]))
    for name in sorted(rendered):
        jsonutil.write_text(os.path.join(out_dir, name), rendered[name])
    return summary
