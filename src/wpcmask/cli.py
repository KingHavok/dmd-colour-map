"""Command-line entry point. ``python3 -m wpcmask <command> ...``

Commands (each prints JSON, or concise text where noted, and returns non-zero on invalid
input: 1 for invalid or rejected data, 2 for usage errors and unreadable files):

  inventory ...                      catalogue tools (delegated to wpcmask.inventory.cli)
  map make|read ...                  make and use mask maps (text output; see maps/README.md)
  mask validate FILE [--merge-adjacent]
  mask id FILE                       prints the stable mask ID (text)
  record validate FILE [--revisions FILE]
  labels validate FILE [--capture FILE [--format F]]
  targets                            lists registered (invented reference) targets
  key --mask FILE (--field-hex HEX | --capture FILE --position N --plane P)
      [--target ID] [--lab]
  capture check FILE [--format F] [--summary] [--convert OUT] [--revisions FILE] [identity options]
  capture compare-packing TEXT_DUMP PROBE
  match --bank FILE [--bank FILE ...] --capture FILE [options] [identity options]
      [--transfer] [--cross-representation]
  metrics --bank FILE [...] --capture FILE --labels FILE [options] [identity options]
      [--report-id ID --date YYYY-MM-DD [--report-version V] [--kind K] [--private-identities]]
  synth interop --out DIR

Identity options declare what a capture file cannot say about itself (text dumps and probe
files carry no title, revision or ROM set): ``--title-id``, ``--revision-id``, ``--romset-id``
and ``--capture-kind {synthetic,emulated,physical}``. They may fill in missing values or
override an adapter's format-default kind (``emulated``); they never override a container
header. Declared keys are reported in every result (``declared_outside_capture``) and are
sealed into the header by ``capture check --convert``. An adapter capture cannot be declared
``synthetic``. Without a declared revision, records are not evaluated
(``capture-revision-unknown``) unless ``--transfer`` is given. ``capture check --revisions``
checks the capture's identity against a catalogue view and refuses (exit 1, nothing converted)
a revision outside it or, with the full view, a title or ROM set the catalogue does not link
to that revision.

``metrics --report-id`` takes the evidence kind from the capture; ``--kind``, if given, must
agree with it, and a capture of unknown kind must be declared with ``--capture-kind``. The
report names captures by report-local pseudonyms and omits source digests, so it may be
redacted for publication; ``--private-identities`` keeps the content-bound capture IDs and
source digests, for private working reports kept under the private evidence root only.

FILE arguments for masks accept a geometry object or a record carrying ``geometry``. A bank
file holds one record, a list of records or ``{"records": [...]}``; bank order is argument
order, then file order. ``--revisions`` names a catalogue view: a JSON list of revision IDs,
``{"revision_ids": [...]}``, or ``{"revisions": [{"revision_id", "title_id", "romset_ids"}]}``
(the last form also checks record titles and ROM sets). ``inventory view --catalogue DIR``
prints the second form from the catalogue and ``inventory view --full`` the third.

``match`` and ``metrics`` exit 1 when no record was evaluated (``no-records-evaluated``): a run
in which nothing was tested is never reported as a result.
"""
import argparse
import json
import sys

from wpcmask import jsonio


def _inventory(argv):
    try:
        from wpcmask.inventory.cli import main as inventory_main
    except ImportError as exc:  # pragma: no cover - only while the inventory package is incomplete
        print("inventory commands unavailable: %s" % exc, file=sys.stderr)
        return 2
    return inventory_main(argv)


class UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _emit(obj):
    sys.stdout.write(jsonio.dumps(obj))


def _load_json(path):
    try:
        return jsonio.read_json(path)
    except (OSError, IOError) as exc:
        raise UsageError("cannot read %s: %s" % (path, exc))
    except ValueError as exc:
        raise UsageError("%s is not valid JSON: %s" % (path, exc))


def _geometry_of(obj):
    if isinstance(obj, dict) and "geometry" in obj and "schema" in obj:
        return obj["geometry"]
    return obj


def _revisions(path):
    from wpcmask import records
    if path is None:
        return None
    try:
        return records.CatalogueView.from_json(_load_json(path))
    except ValueError as exc:
        raise UsageError("%s: %s" % (path, exc))


def _bank(paths):
    records = []
    for path in paths:
        data = _load_json(path)
        if isinstance(data, dict) and "records" in data and "schema" not in data:
            data = data["records"]
        records.extend(data if isinstance(data, list) else [data])
    return records


def _add_identity_args(parser):
    parser.add_argument("--title-id", help="declare the capture's title (e.g. twilight-zone)")
    parser.add_argument("--revision-id", help="declare the capture's revision (e.g. twilight-zone@9.2)")
    parser.add_argument("--romset-id", help="declare the capture's ROM set (e.g. pinmame:tz_92)")
    parser.add_argument("--capture-kind", choices=("synthetic", "emulated", "physical"),
                        help="declare the capture's evidence kind")


def _positive_int(text):
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError("expected a positive integer, got %r" % text)
    return value


def _load_capture(path, fmt, args=None, probe_capacity=None):
    from wpcmask import capture
    from wpcmask.capture import identity
    try:
        cap = capture.load(path, fmt, probe_capacity=probe_capacity)
    except (OSError, IOError) as exc:
        raise UsageError("cannot read %s: %s" % (path, exc))
    except ValueError as exc:
        raise UsageError(str(exc))
    if args is not None and cap.header:
        try:
            identity.declare(cap, title_id=args.title_id, revision_id=args.revision_id,
                             romset_id=args.romset_id, kind=args.capture_kind)
        except ValueError as exc:
            raise UsageError("%s: %s" % (path, exc))
    return cap


def _mask(argv):
    from wpcmask import geometry as geo
    parser = _Parser(prog="wpcmask mask")
    parser.add_argument("action", choices=("validate", "id"))
    parser.add_argument("file")
    parser.add_argument("--merge-adjacent", action="store_true",
                        help="merge touching spans on one row before validating")
    args = parser.parse_args(argv)
    geometry = _geometry_of(_load_json(args.file))
    if args.merge_adjacent:
        try:
            geometry = geo.merge_adjacent(geometry)
        except geo.GeometryError:
            pass
    errors = geo.geometry_errors(geometry)
    if args.action == "id":
        if errors:
            print("invalid geometry: %s" % errors[0], file=sys.stderr)
            return 1
        print(geo.mask_id(geometry))
        return 0
    report = {"valid": not errors,
              "errors": [{"code": e.code, "message": e.message} for e in errors],
              "mask_id": None if errors else geo.mask_id(geometry),
              "canonical": None if errors else {"width": geometry["width"], "height": geometry["height"],
                                                "keep_spans": geometry["keep_spans"]}}
    _emit(report)
    return 0 if not errors else 1


def _record(argv):
    from wpcmask import records
    parser = _Parser(prog="wpcmask record")
    parser.add_argument("action", choices=("validate",))
    parser.add_argument("file")
    parser.add_argument("--revisions")
    args = parser.parse_args(argv)
    data = _load_json(args.file)
    items = data if isinstance(data, list) else [data]
    results = [records.check_record(item, _revisions(args.revisions)) for item in items]
    _emit(results if isinstance(data, list) else results[0])
    return 0 if all(r["status"] == "valid" for r in results) else 1


def _labels(argv):
    from wpcmask import labels
    parser = _Parser(prog="wpcmask labels")
    parser.add_argument("action", choices=("validate",))
    parser.add_argument("file")
    parser.add_argument("--capture")
    parser.add_argument("--format", default="auto")
    args = parser.parse_args(argv)
    doc = _load_json(args.file)
    cap = _load_capture(args.capture, args.format) if args.capture else None
    result = labels.check_labels(doc, len(cap.frames) if cap is not None else None)
    if cap is not None:
        binding = labels.check_binding(doc, cap.header)
        result = {"valid": result["valid"] and not binding, "errors": result["errors"] + binding}
    _emit(result)
    return 0 if result["valid"] else 1


def _targets(argv):
    from wpcmask import targets
    _Parser(prog="wpcmask targets").parse_args(argv)
    _emit([targets.get(tid).describe() for tid in targets.ids()])
    return 0


def _key(argv):
    from wpcmask import geometry as geo
    from wpcmask import targets
    parser = _Parser(prog="wpcmask key")
    parser.add_argument("--mask", required=True)
    parser.add_argument("--target", default="reference-binary-lsb0-crc32-v1")
    parser.add_argument("--field-hex", help="512 bytes as 1024 hex digits, interchange layout")
    parser.add_argument("--capture")
    parser.add_argument("--format", default="auto")
    parser.add_argument("--position", type=int)
    parser.add_argument("--plane")
    parser.add_argument("--lab", action="store_true", help="also print the selected bytes")
    args = parser.parse_args(argv)
    if not targets.is_known(args.target):
        _emit({"status": "unknown-target", "target": args.target, "known": targets.ids()})
        return 1
    target = targets.get(args.target)
    geometry = _geometry_of(_load_json(args.mask))
    try:
        mask = target.mask_bytes(geometry)
    except geo.GeometryError as exc:
        _emit({"status": "invalid-mask", "error": str(exc)})
        return 1
    if args.field_hex is not None:
        try:
            plane = bytes.fromhex(args.field_hex)
        except ValueError:
            raise UsageError("--field-hex must be hex digits")
        if len(plane) != target.nbytes:
            _emit({"status": "invalid-field", "error": "expected %d bytes, got %d" % (target.nbytes, len(plane))})
            return 1
    elif args.capture and args.position is not None and args.plane:
        cap = _load_capture(args.capture, args.format)
        if not cap.accepted:
            _emit({"status": "rejected-capture", "integrity": cap.integrity["counts"]})
            return 1
        if not 0 <= args.position < len(cap.frames):
            _emit({"status": "invalid-position", "frames": len(cap.frames)})
            return 1
        plane = cap.frames[args.position].planes.get(args.plane)
        if plane is None:
            _emit({"status": "plane-unavailable", "plane": args.plane, "planes": cap.plane_ids()})
            return 1
    else:
        raise UsageError("give --field-hex, or --capture with --position and --plane")
    lab = target.lab(plane, mask)
    out = {"status": "ok", "target": target.id, "mask_id": geo.mask_id(geometry), "key": lab["key"]}
    if args.lab:
        out["selected_hex"] = lab["selected"].hex()
    _emit(out)
    return 0


def _capture(argv):
    from wpcmask import capture
    from wpcmask.capture import compare, container, identity
    if argv[:1] == ["compare-packing"]:
        parser = _Parser(prog="wpcmask capture compare-packing")
        parser.add_argument("text_dump")
        parser.add_argument("probe")
        parser.add_argument("--probe-capacity", type=_positive_int, metavar="N",
                            help="the capture build's probe shot capacity, from the run record (default 12000)")
        args = parser.parse_args(argv[1:])
        text = _load_capture(args.text_dump, "pinmame-dmd-txt")
        probe = _load_capture(args.probe, "wpc-lab-probe", probe_capacity=args.probe_capacity)
        _emit({"text": capture.summary(text.integrity), "probe": capture.summary(probe.integrity),
               "packing": compare.compare_packing(text, probe),
               "timebase_estimate": compare.estimate_timebase(text, probe)})
        return 0 if text.accepted and probe.accepted else 1
    parser = _Parser(prog="wpcmask capture")
    parser.add_argument("action", choices=("check",))
    parser.add_argument("file")
    parser.add_argument("--format", default="auto")
    parser.add_argument("--summary", action="store_true", help="counts only")
    parser.add_argument("--convert", metavar="OUT", help="write the capture as wpc-capture/0.1")
    parser.add_argument("--revisions", help="catalogue view to check the capture's identity against")
    parser.add_argument("--probe-capacity", type=_positive_int, metavar="N",
                        help="wpc-lab-probe only: the capture build's shot capacity, from the run record (default 12000)")
    _add_identity_args(parser)
    args = parser.parse_args(argv)
    view = _revisions(args.revisions)
    cap = _load_capture(args.file, args.format, args, probe_capacity=args.probe_capacity)
    out = dict(capture.summary(cap.integrity) if args.summary else cap.integrity)
    out["capture"] = identity.describe(cap.header)
    problems = None
    if view is not None:
        problems = identity.catalogue_problems(cap.header, view)
        named = any(cap.header.get(key) is not None for key in identity.FIELDS)
        status = "refused" if problems else ("consistent" if named else "no-identity-to-check")
        out["catalogue_check"] = {"status": status, "problems": problems}
    _emit(out)
    if not cap.accepted or problems:
        return 1
    if args.convert:
        jsonio.write_text(args.convert, container.capture_to_text(cap))
    return 0


def _match_args(prog, with_labels):
    parser = _Parser(prog=prog)
    parser.add_argument("--bank", action="append", required=True)
    parser.add_argument("--capture", required=True)
    parser.add_argument("--format", default="auto")
    parser.add_argument("--plane-map", action="append", default=[], metavar="RECORD_PLANE=CAPTURE_PLANE")
    parser.add_argument("--priority", choices=("bank-order-first-match",))
    parser.add_argument("--merge-gap", type=int, default=0)
    parser.add_argument("--transfer", action="store_true",
                        help="evaluate records outside their declared revision or ROM-set scope (flagged)")
    parser.add_argument("--cross-representation", action="store_true",
                        help="evaluate records on a capture representation they were not made for (flagged)")
    parser.add_argument("--revisions")
    parser.add_argument("--default-retrigger", choices=("allowed", "forbidden"), default="allowed")
    parser.add_argument("--full", action="store_true", help="include per-activation detail")
    _add_identity_args(parser)
    if with_labels:
        parser.add_argument("--labels", required=True)
        parser.add_argument("--report-id", help="wrap the result in a wpc-evidence-report/0.1")
        parser.add_argument("--report-version", default="1")
        parser.add_argument("--date", help="report date YYYY-MM-DD (required with --report-id)")
        parser.add_argument("--kind", choices=("synthetic", "emulated", "physical"),
                            help="assert the report's evidence kind (must match the capture)")
        parser.add_argument("--private-identities", action="store_true",
                            help="keep content-bound capture IDs and source digests (private reports only)")
    return parser


def _run_match(args):
    from wpcmask import matcher
    plane_map = {}
    for item in args.plane_map:
        if item.count("=") != 1:
            raise UsageError("--plane-map needs RECORD_PLANE=CAPTURE_PLANE")
        left, right = item.split("=")
        plane_map[left] = right
    if args.merge_gap < 0:
        raise UsageError("--merge-gap must be >= 0")
    cap = _load_capture(args.capture, args.format, args)
    result = matcher.run(cap, _bank(args.bank), known_revisions=_revisions(args.revisions),
                         plane_map=plane_map, priority=args.priority, merge_gap=args.merge_gap,
                         transfer=args.transfer, default_retrigger=args.default_retrigger,
                         cross_representation=args.cross_representation)
    return cap, result


def _match(argv):
    args = _match_args("wpcmask match", False).parse_args(argv)
    _cap, result = _run_match(args)
    if not args.full:
        result = dict(result, activations=len(result["activations"]))
    _emit(result)
    return 0 if result["status"] == "evaluated" else 1


def _report_kind(args, cap):
    from wpcmask.capture import identity
    found = identity.evidence_kind(cap.header)
    if found == "unknown":
        raise UsageError("the capture's evidence kind is unknown; declare it with --capture-kind")
    if args.kind is not None and args.kind != found:
        raise UsageError("--kind %s contradicts the capture's evidence kind %s" % (args.kind, found))
    return found


def _metrics(argv):
    from wpcmask import evidence, metrics
    args = _match_args("wpcmask metrics", True).parse_args(argv)
    if args.report_id and not args.date:
        raise UsageError("--report-id needs --date (dates are never read from the clock)")
    cap, result = _run_match(args)
    kind = _report_kind(args, cap) if args.report_id else None
    labels_doc = _load_json(args.labels)
    report = metrics.evaluate(result, labels_doc, cap)
    if not args.full:
        report.pop("adjudication", None)
    if args.report_id and report["status"] == "ok":
        try:
            report = evidence.build(args.report_id, args.report_version, args.date, kind,
                                    [(cap, result, labels_doc, report)], result["options"],
                                    identities="content-bound" if args.private_identities else "pseudonymous")
        except ValueError as exc:
            raise UsageError(str(exc))
        _emit(report)
        return 0
    _emit(report)
    return 0 if report["status"] == "ok" else 1


def _synth(argv):
    from wpcmask import synth
    parser = _Parser(prog="wpcmask synth")
    parser.add_argument("kind", choices=("interop",))
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        paths = synth.write_interop(args.out)
    except (OSError, ValueError) as exc:
        raise UsageError(str(exc))
    for name in sorted(paths):
        print(name)
    return 0


def _map(argv):
    from wpcmask.mapuse import main as map_main
    try:
        return map_main(argv)
    except (OSError, ValueError, KeyError) as exc:
        print("wpcmask map: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 2


COMMANDS = {
    "capture": _capture, "inventory": _inventory, "key": _key, "labels": _labels, "map": _map, "mask": _mask,
    "match": _match, "metrics": _metrics, "record": _record, "synth": _synth, "targets": _targets,
}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: python3 -m wpcmask {%s} ..." % ",".join(sorted(COMMANDS)))
        return 0 if argv else 2
    command = COMMANDS.get(argv[0])
    if command is None:
        print("unknown command: %s" % argv[0], file=sys.stderr)
        return 2
    if argv[0] in ("inventory", "map"):
        return command(argv[1:])
    try:
        return command(argv[1:])
    except UsageError as exc:
        print("wpcmask %s: %s" % (argv[0], exc), file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:  # pragma: no cover - defensive
        print("wpcmask %s: %s" % (argv[0], exc), file=sys.stderr)
        return 2
