"""``python3 -m wpcmask inventory <command>``.

Commands:

  build    --source-root DIR --out DIR --catalogue-date YYYY-MM-DD --snapshot-label LABEL
           [--source-repo URL] [--source-commit SHA]
           [--evidence-status FILE] [--manual-revisions FILE]
  diff     OLD_DIR NEW_DIR --out FILE.json [--markdown FILE.md]
  resolve  TEXT --catalogue DIR
  identify PATH --catalogue DIR [--out FILE.json]
  validate --catalogue DIR
  view     --catalogue DIR [--scope SCOPE ...] [--full]
           the catalogue view that ``wpcmask record validate``, ``match``, ``metrics`` and
           ``capture check`` read with ``--revisions``: {"revision_ids": [...]}, or with --full
           {"revisions": [{"revision_id", "title_id", "romset_ids"}]} (also checks titles and ROM sets)

Exit codes: 0 success; 1 invalid catalogue (validate); 2 usage or input errors;
resolve 3 ambiguous, 4 unresolved; identify 3 conflicting, 4 partial, 5 unknown.
"""
import argparse
import os
import sys

from . import build as build_mod
from . import diff as diff_mod
from . import identify as identify_mod
from . import jsonutil
from . import resolve as resolve_mod
from . import validate as validate_mod


class UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _emit(obj):
    sys.stdout.write(jsonutil.dumps(obj))


def _build(argv):
    parser = _Parser(prog="wpcmask inventory build")
    parser.add_argument("--source-root", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--catalogue-date", required=True)
    parser.add_argument("--snapshot-label", required=True)
    parser.add_argument("--source-repo")
    parser.add_argument("--source-commit")
    parser.add_argument("--evidence-status", help="evidence-status.json to use (default: the one in --out, if any)")
    parser.add_argument("--manual-revisions", help="manual-revisions.json to use (default: the one in --out, if any)")
    args = parser.parse_args(argv)
    for path in (args.evidence_status, args.manual_revisions):
        if path is not None and not os.path.isfile(path):
            raise UsageError("input file not found: %s" % os.path.basename(path))
    try:
        summary = build_mod.build_catalogue(args.source_root, args.out, args.catalogue_date, args.snapshot_label,
                                            source_repo=args.source_repo, source_commit=args.source_commit,
                                            evidence_path=args.evidence_status, manual_path=args.manual_revisions)
    except build_mod.BuildError as exc:
        raise UsageError(str(exc))
    counts = summary["counts"]
    _emit({"status": "built", "snapshot_label": summary["snapshot_label"], "source_commit": summary["source_commit"],
           "titles": counts["titles"]["total"], "revisions": counts["revisions"]["total"],
           "romsets": counts["romsets"]["total"], "program_images": counts["program_images"]["total"],
           "exceptions": counts["exceptions"]["total"], "review_queue": counts["review_queue"]["total"],
           "romstart_occurrences": counts["romstart_occurrences"]})
    return 0


def _diff(argv):
    parser = _Parser(prog="wpcmask inventory diff")
    parser.add_argument("old_dir")
    parser.add_argument("new_dir")
    parser.add_argument("--out", required=True)
    parser.add_argument("--markdown", help="Markdown rendering (default: --out with .md instead of .json)")
    args = parser.parse_args(argv)
    try:
        result = diff_mod.diff(args.old_dir, args.new_dir)
    except (ValueError, KeyError) as exc:
        raise UsageError("cannot compare catalogues: %s" % exc)
    markdown = args.markdown
    if markdown is None:
        base = args.out[:-5] if args.out.endswith(".json") else args.out
        markdown = base + ".md"
    jsonutil.write_json(args.out, result)
    jsonutil.write_text(markdown, diff_mod.render_markdown(result))
    _emit({"status": "compared", "titles": dict((k, len(v)) for k, v in result["titles"].items()),
           "romsets": dict((k, len(v)) for k, v in result["romsets"].items()),
           "revisions": dict((k, len(v)) for k, v in result["revisions"].items())})
    return 0


def _resolve(argv):
    parser = _Parser(prog="wpcmask inventory resolve")
    parser.add_argument("text")
    parser.add_argument("--catalogue", required=True)
    args = parser.parse_args(argv)
    try:
        index = resolve_mod.load_index(args.catalogue)
    except (ValueError, KeyError) as exc:
        raise UsageError(str(exc))
    result = resolve_mod.resolve(index, args.text)
    _emit(result)
    return resolve_mod.STATUS_EXIT[result["status"]]


def _identify(argv):
    parser = _Parser(prog="wpcmask inventory identify")
    parser.add_argument("path")
    parser.add_argument("--catalogue", required=True)
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    if not os.path.exists(args.path):
        raise UsageError("input does not exist")
    try:
        result = identify_mod.identify_path(args.catalogue, args.path)
    except (ValueError, KeyError, OSError) as exc:
        raise UsageError(str(exc))
    if args.out:
        jsonutil.write_json(args.out, result)
    _emit(result)
    return identify_mod.STATUS_EXIT[result["status"]]


def _validate(argv):
    parser = _Parser(prog="wpcmask inventory validate")
    parser.add_argument("--catalogue", required=True)
    args = parser.parse_args(argv)
    result = validate_mod.validate_catalogue(args.catalogue)
    _emit(result)
    return 0 if result["valid"] else 1


def _view(argv):
    parser = _Parser(prog="wpcmask inventory view")
    parser.add_argument("--catalogue", required=True)
    parser.add_argument("--scope", action="append", default=[],
                        choices=("qualify-first", "tracked-separately", "review", "excluded"))
    parser.add_argument("--full", action="store_true",
                        help="also give each revision's title and ROM sets")
    args = parser.parse_args(argv)
    path = os.path.join(args.catalogue, "revisions.json")
    if not os.path.isfile(path):
        raise UsageError("revisions.json not found in the catalogue directory")
    revisions = jsonutil.read_json(path)["items"]
    romsets = dict((r["romset_id"], r) for r in jsonutil.read_json(os.path.join(args.catalogue, "romsets.json"))["items"])
    titles = dict((t["title_id"], t) for t in jsonutil.read_json(os.path.join(args.catalogue, "titles.json"))["items"])
    selected = []
    for revision in revisions:
        if revision.get("romset_id") in romsets:
            scope = romsets[revision["romset_id"]]["scope"]["decision"]
        else:
            scope = titles[revision["title_id"]]["scope"]["decision"]
        if not args.scope or scope in args.scope:
            selected.append(revision)
    selected.sort(key=lambda r: r["revision_id"])
    # Only the documented keys: the consumers (records.CatalogueView.from_json) refuse anything else.
    if not args.full:
        _emit({"revision_ids": [r["revision_id"] for r in selected]})
        return 0
    entries = []
    for revision in selected:
        entry = {"revision_id": revision["revision_id"], "title_id": revision["title_id"]}
        if revision.get("romset_id"):
            entry["romset_ids"] = [revision["romset_id"]]
        entries.append(entry)
    _emit({"revisions": entries})
    return 0


COMMANDS = {"build": _build, "diff": _diff, "resolve": _resolve, "identify": _identify, "validate": _validate,
            "view": _view}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        sys.stdout.write(__doc__.lstrip())
        return 0 if argv else 2
    command = COMMANDS.get(argv[0])
    if command is None:
        print("wpcmask inventory: unknown command %s" % argv[0], file=sys.stderr)
        return 2
    try:
        return command(argv[1:])
    except UsageError as exc:
        print("wpcmask inventory %s: %s" % (argv[0], exc), file=sys.stderr)
        return 2
