"""Validator for ``wpc-detection/0.1`` detection records (contract C5).

Result statuses:

* ``invalid``: malformed, unknown schema, unknown kind, non-canonical geometry, or a
  non-synthetic record missing mandatory evidence. Never matched.
* ``unknown``: well formed, but it names something this build cannot resolve: a target that
  is not in :mod:`wpcmask.targets`, a revision missing from the supplied catalogue view, or a
  capture representation this toolkit does not know. Reported, never matched.
* ``valid``: may be matched.

Kinds. ``synthetic`` records follow the handover fixture exactly: they must carry the
``synthetic-only`` condition and evidence status. Every other accepted kind (``candidate``,
``recommendation``) is a real record and must also carry the fields in
``REAL_REQUIRED`` (BRIEF section 5, last paragraph). Unknown keys are refused.

Real-record fields (``REAL_EXTRA_REQUIRED``) are type-checked whenever they are present, on
any kind; only real records must carry them. A record may not supersede itself, and no
condition may be both supported and excluded. Real records may not name a synthetic-only
target.

Catalogue views. ``known_revisions`` may be any collection of revision IDs, or a
:class:`CatalogueView` that also maps each revision to its title and ROM sets. With a full
view, a record's ``title_id`` must match its revisions' title, every ``romset_ids`` entry must
belong to one of the record's revisions (a ROM set the view does not know is ``unknown``), and
each record revision that has ROM sets in the view must have at least one of them listed.

Patterns are anchored with ``\\Z``, so a value with a trailing newline never passes.

Test results. ``evidence.tests`` may map a compatibility column (``replay``, ``editor``,
``device``) to ``passed``, ``failed`` or ``untested``. An absent column is reported
as ``unknown``; it never means passed.
"""
import re

from wpcmask import geometry as geo
from wpcmask import targets as tg

SCHEMA = "wpc-detection/0.1"
SYNTHETIC_KIND = "synthetic"
REAL_KINDS = ("candidate", "recommendation")
KINDS = (SYNTHETIC_KIND,) + REAL_KINDS

SYNTHETIC_REQUIRED = ("conditions", "evidence", "geometry", "id", "keys_hex", "kind", "layout_id",
                      "plane", "revision_ids", "scene_id", "schema", "target", "title_id")
REAL_EXTRA_REQUIRED = ("adapter_version", "alternatives", "capture_representation", "confusers",
                       "dependencies", "excluded_conditions", "plane_numbering", "provenance_id",
                       "record_version", "retrigger", "review_status", "romset_ids", "supersedes",
                       "target_build", "trigger_role")
REAL_REQUIRED = tuple(sorted(SYNTHETIC_REQUIRED + REAL_EXTRA_REQUIRED))
OPTIONAL = ("notes",)
ALLOWED_KEYS = frozenset(REAL_REQUIRED + OPTIONAL)

EVIDENCE_SYNTHETIC_REQUIRED = ("report_id", "status")
EVIDENCE_REAL_REQUIRED = ("report_id", "report_version", "status")
EVIDENCE_ALLOWED = frozenset(EVIDENCE_REAL_REQUIRED + ("tests",))
EVIDENCE_REAL_STATUSES = ("experimental", "provisional", "unresolved", "withdrawn")
TEST_COLUMNS = ("device", "editor", "replay")
TEST_VALUES = ("failed", "passed", "untested")
RETRIGGER = ("allowed", "forbidden")
REVIEW_STATUSES = ("disputed", "reviewed", "unreviewed")
DEPENDENCY_KINDS = ("multi-field", "previous-scene", "priority", "timing")
CONFUSER_RESULTS = ("checksum-collision", "distinct", "indistinguishable-under-mask", "untested")
# Capture representations: what the frames were captured as (a capture header's
# ``representation``). ``wpc-capture/0.1`` is this project's container format, not a
# representation: a converted text dump keeps ``pinmame-dmd-txt/v1``, so a record naming the
# container would never match any capture and is reported ``unknown``.
KNOWN_REPRESENTATIONS = ("pinmame-dmd-txt/v1", "wpc-lab-probe/v1")

# ``\Z`` (not ``$``) so that a trailing newline is never accepted.
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*\Z")
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\Z")
# Catalogue revision IDs: ``<title_id>@<release-label slug>``, plus ``~<set name>`` when two
# sets of one title share a label (decision log D-012). This is the exact pattern of
# ``$defs/revision_id`` in ``schemas/catalogue.schema.json`` (a test keeps them equal); the
# compiled form ends in ``\Z`` instead of ``$``.
REVISION_PATTERN = "^[a-z0-9]+(-[a-z0-9]+)*@[a-z0-9]+([.-][a-z0-9]+)*(~[a-z0-9_]+)?$"
REVISION_RE = re.compile(REVISION_PATTERN[:-1] + "\\Z")
ROMSET_RE = re.compile(r"^pinmame:[a-z0-9_]+\Z")


def revision_title(revision):
    """The ``<title_id>`` part of a catalogue revision ID, or ``None`` if ``revision`` is not one."""
    if not (isinstance(revision, str) and REVISION_RE.match(revision)):
        return None
    return revision.split("@", 1)[0]


class CatalogueView(object):
    """Known revision IDs, optionally with each revision's title and ROM sets.

    Behaves as a read-only set of revision IDs (``in``, iteration, ``len``), so it can be
    passed wherever a plain collection of revision IDs is accepted.
    """

    def __init__(self, revision_ids, titles=None, romsets=None):
        self.revision_ids = frozenset(revision_ids)
        self.titles = dict(titles or {})
        self.romsets = dict((rev, frozenset(sets)) for rev, sets in (romsets or {}).items())

    def __contains__(self, revision):
        return isinstance(revision, str) and revision in self.revision_ids

    def __iter__(self):
        return iter(sorted(self.revision_ids))

    def __len__(self):
        return len(self.revision_ids)

    def romset_owners(self):
        owners = {}
        for revision, sets in self.romsets.items():
            for romset in sets:
                owners.setdefault(romset, set()).add(revision)
        return owners

    @classmethod
    def from_json(cls, data):
        """Accept ``[rev, ...]``, ``{"revision_ids": [...]}`` or
        ``{"revisions": [{"revision_id": str, "title_id"?: str, "romset_ids"?: [str]}]}``.
        Raises ``ValueError`` for anything else."""
        def strings(value):
            return isinstance(value, list) and all(isinstance(v, str) and v for v in value)

        if isinstance(data, list):
            if not strings(data):
                raise ValueError("a catalogue view list must hold revision ID strings")
            return cls(data)
        if not isinstance(data, dict) or len(data) != 1 or not ("revision_ids" in data or "revisions" in data):
            raise ValueError('a catalogue view is a list of revision IDs, {"revision_ids": [...]} '
                             'or {"revisions": [...]}')
        if "revision_ids" in data:
            if not strings(data["revision_ids"]):
                raise ValueError("revision_ids must be a list of revision ID strings")
            return cls(data["revision_ids"])
        entries = data["revisions"]
        if not isinstance(entries, list):
            raise ValueError("revisions must be a list")
        ids, titles, romsets = [], {}, {}
        for entry in entries:
            if (not isinstance(entry, dict) or not set(entry) <= {"revision_id", "title_id", "romset_ids"}
                    or not isinstance(entry.get("revision_id"), str) or not entry["revision_id"]):
                raise ValueError("each revision needs revision_id and optional title_id and romset_ids")
            revision = entry["revision_id"]
            if revision in ids:
                raise ValueError("revision %r listed twice" % revision)
            ids.append(revision)
            if "title_id" in entry:
                if not isinstance(entry["title_id"], str) or not entry["title_id"]:
                    raise ValueError("title_id must be a non-empty string")
                titles[revision] = entry["title_id"]
            if "romset_ids" in entry:
                if not strings(entry["romset_ids"]):
                    raise ValueError("romset_ids must be a list of ROM-set ID strings")
                romsets[revision] = entry["romset_ids"]
        return cls(ids, titles, romsets)


class _Collector(object):
    def __init__(self):
        self.errors = []
        self.unknown = []

    def error(self, code, path, message):
        self.errors.append({"code": code, "path": path, "message": message})

    def unresolved(self, code, path, message):
        self.unknown.append({"code": code, "path": path, "message": message})


def _nonempty_str(value):
    return isinstance(value, str) and value.strip() != ""


def _str_list(out, record, key, allow_empty, pattern=None):
    value = record.get(key)
    if not isinstance(value, list) or (not value and not allow_empty):
        out.error("bad-list", key, "%s must be a %slist of strings" % (key, "" if allow_empty else "non-empty "))
        return []
    if not all(_nonempty_str(v) for v in value):
        out.error("bad-list", key, "%s entries must be non-empty strings" % key)
        return []
    if len(set(value)) != len(value):
        out.error("duplicate", key, "%s has duplicate entries" % key)
    if pattern is not None:
        for item in value:
            if not pattern.match(item):
                out.error("bad-id", key, "%s entry %r has the wrong form" % (key, item))
    return value


def test_results(record):
    """Per-column test result. Absent columns (or an absent ``tests`` object) are ``unknown``."""
    tests = {}
    evidence = record.get("evidence") if isinstance(record, dict) else None
    if isinstance(evidence, dict) and isinstance(evidence.get("tests"), dict):
        tests = evidence["tests"]
    return {column: tests.get(column, "unknown") for column in TEST_COLUMNS}


def _check_evidence(out, record, real):
    evidence = record.get("evidence")
    if not isinstance(evidence, dict):
        out.error("missing-evidence", "evidence", "evidence must be an object")
        return
    for key in sorted(evidence):
        if key not in EVIDENCE_ALLOWED:
            out.error("unknown-key", "evidence." + key, "unknown evidence key")
    required = EVIDENCE_REAL_REQUIRED if real else EVIDENCE_SYNTHETIC_REQUIRED
    for key in required:
        if not _nonempty_str(evidence.get(key)):
            out.error("missing-evidence", "evidence." + key, "evidence.%s is mandatory" % key)
    status = evidence.get("status")
    if real and status not in EVIDENCE_REAL_STATUSES:
        out.error("bad-evidence-status", "evidence.status",
                  "real records need one of %s" % ", ".join(EVIDENCE_REAL_STATUSES))
    if not real and status != "synthetic-only":
        out.error("bad-evidence-status", "evidence.status", "synthetic records need 'synthetic-only'")
    tests = evidence.get("tests")
    if tests is not None:
        if not isinstance(tests, dict):
            out.error("bad-tests", "evidence.tests", "tests must be an object")
        else:
            for column in sorted(tests):
                if column not in TEST_COLUMNS:
                    out.error("unknown-key", "evidence.tests." + column, "unknown test column")
                elif tests[column] not in TEST_VALUES:
                    out.error("bad-test-value", "evidence.tests." + column,
                              "use one of %s (omit the column when unknown)" % ", ".join(TEST_VALUES))


def _check_real_fields(out, record, real):
    """Type and form checks for the real-record fields, whenever a field is present.

    Presence itself is required only for real records (checked by the caller); a synthetic
    record that carries one of these fields must still give it a well-formed value.
    """
    present = lambda key: key in record
    if present("romset_ids"):
        _str_list(out, record, "romset_ids", False, ROMSET_RE)
    excluded = _str_list(out, record, "excluded_conditions", True) if present("excluded_conditions") else []
    if present("alternatives"):
        _str_list(out, record, "alternatives", True, ID_RE)
    conditions = record.get("conditions")
    if excluded and isinstance(conditions, list):
        both = sorted(set(c for c in conditions if isinstance(c, str)) & set(excluded))
        if both:
            out.error("condition-conflict", "excluded_conditions",
                      "conditions both supported and excluded: %s" % ", ".join(both))
    for key in ("adapter_version", "plane_numbering", "provenance_id", "target_build", "trigger_role"):
        if present(key) and not _nonempty_str(record[key]):
            out.error("missing-field", key, "%s must be a non-empty string" % key)
    if present("retrigger") and record["retrigger"] not in RETRIGGER:
        out.error("bad-enum", "retrigger", "retrigger must be 'allowed' or 'forbidden'")
    if present("review_status") and record["review_status"] not in REVIEW_STATUSES:
        out.error("bad-enum", "review_status", "review_status must be one of %s" % ", ".join(REVIEW_STATUSES))
    if present("record_version"):
        version = record["record_version"]
        if type(version) is not int or version < 1:
            out.error("bad-version", "record_version", "record_version must be an integer >= 1")
    if present("supersedes"):
        supersedes = record["supersedes"]
        if supersedes is not None and not (isinstance(supersedes, str) and ID_RE.match(supersedes)):
            out.error("bad-id", "supersedes", "supersedes must be a record id or null")
        elif supersedes is not None and supersedes == record.get("id"):
            out.error("self-supersession", "supersedes", "a record cannot supersede itself")
    if present("capture_representation"):
        representation = record["capture_representation"]
        if not _nonempty_str(representation):
            out.error("missing-field", "capture_representation", "capture_representation must be a non-empty string")
        elif representation not in KNOWN_REPRESENTATIONS:
            out.unresolved("unknown-representation", "capture_representation",
                           "representation %r is not known to this build" % representation)
    if present("dependencies"):
        deps = record["dependencies"]
        if not isinstance(deps, list):
            out.error("bad-list", "dependencies", "dependencies must be a list (empty when none)")
        else:
            for index, dep in enumerate(deps):
                if not (isinstance(dep, dict) and set(dep) == {"kind", "description"}
                        and dep["kind"] in DEPENDENCY_KINDS and _nonempty_str(dep["description"])):
                    out.error("bad-dependency", "dependencies[%d]" % index,
                              "dependency needs exactly kind (%s) and description" % ", ".join(DEPENDENCY_KINDS))
    if present("confusers"):
        confusers = record["confusers"]
        if not isinstance(confusers, list):
            out.error("bad-list", "confusers", "confusers must be a list (empty when none)")
        else:
            for index, item in enumerate(confusers):
                if not (isinstance(item, dict) and set(item) == {"scene_id", "result"}
                        and _nonempty_str(item["scene_id"]) and item["result"] in CONFUSER_RESULTS):
                    out.error("bad-confuser", "confusers[%d]" % index,
                              "confuser needs exactly scene_id and result (%s)" % ", ".join(CONFUSER_RESULTS))
    if not real:
        return
    title = record.get("title_id")
    for revision in record.get("revision_ids") or []:
        owner = revision_title(revision)
        if owner is None:
            out.error("bad-id", "revision_ids",
                      "revision %r must be '<title_id>@<release>' or '<title_id>@<release>~<set>'" % (revision,))
        elif owner != title:
            out.error("bad-id", "revision_ids", "revision %r belongs to another title" % revision)
    if "synthetic-only" in (record.get("conditions") or []):
        out.error("bad-conditions", "conditions", "real records cannot be synthetic-only")
    if record.get("kind") == "recommendation" and record.get("review_status") != "reviewed":
        out.error("unreviewed-recommendation", "review_status", "a recommendation must be reviewed")


def _check_catalogue(out, record, revisions, view):
    """Title and ROM-set consistency against a full :class:`CatalogueView`."""
    for revision in revisions:
        title = view.titles.get(revision)
        if title is not None and title != record.get("title_id"):
            out.error("title-mismatch", "title_id",
                      "catalogue gives revision %r the title %r" % (revision, title))
    romset_ids = record.get("romset_ids")
    if not (isinstance(romset_ids, list) and all(isinstance(r, str) for r in romset_ids)):
        return
    owners = view.romset_owners()
    listed = set(romset_ids)
    for romset in sorted(listed):
        owned_by = owners.get(romset)
        if owned_by is None:
            if view.romsets:
                out.unresolved("unknown-romset", "romset_ids", "ROM set %r is not in the catalogue view" % romset)
        elif not owned_by & set(revisions):
            out.error("romset-revision-mismatch", "romset_ids",
                      "ROM set %r belongs to %s, not to the record's revisions" % (romset, ", ".join(sorted(owned_by))))
    for revision in revisions:
        sets = view.romsets.get(revision)
        if sets and not sets & listed:
            out.error("romset-revision-mismatch", "romset_ids",
                      "revision %r has none of its ROM sets (%s) listed" % (revision, ", ".join(sorted(sets))))


def check_record(record, known_revisions=None, registry=None):
    """Validate one record. Returns ``{"status", "errors", "unknown", "tests", "mask_id"}``.

    ``known_revisions``: optional collection of catalogue revision IDs or a
    :class:`CatalogueView`. When given, any revision outside it makes the record ``unknown``;
    a full view also checks titles and ROM sets. ``registry``: optional mapping of target IDs
    to targets (defaults to :data:`wpcmask.targets.REGISTRY`).
    """
    registry = tg.REGISTRY if registry is None else registry
    out = _Collector()
    result = {"status": "invalid", "errors": out.errors, "unknown": out.unknown,
              "tests": test_results(record), "mask_id": None}
    if not isinstance(record, dict):
        out.error("not-object", "", "a record must be a JSON object")
        return result
    if record.get("schema") != SCHEMA:
        out.error("unknown-schema", "schema", "expected %r, got %r" % (SCHEMA, record.get("schema")))
        return result
    kind = record.get("kind")
    if kind not in KINDS:
        out.error("unknown-kind", "kind", "kind must be one of %s" % ", ".join(KINDS))
        return result
    real = kind != SYNTHETIC_KIND
    for key in sorted(record):
        if key not in ALLOWED_KEYS:
            out.error("unknown-key", key, "unknown record key")
    for key in (REAL_REQUIRED if real else SYNTHETIC_REQUIRED):
        if key not in record:
            out.error("missing-evidence" if real and key in REAL_EXTRA_REQUIRED else "missing-field",
                      key, "%s is mandatory for %s records" % (key, kind))
    if out.errors:
        return result
    if not (isinstance(record["id"], str) and ID_RE.match(record["id"])):
        out.error("bad-id", "id", "id must match %s" % ID_RE.pattern)
    if not (isinstance(record["title_id"], str) and SLUG_RE.match(record["title_id"])):
        out.error("bad-id", "title_id", "title_id must be a lowercase slug")
    if not (isinstance(record["scene_id"], str) and ID_RE.match(record["scene_id"])):
        out.error("bad-id", "scene_id", "scene_id must match %s" % ID_RE.pattern)
    layout = record["layout_id"]
    if layout is not None and not (isinstance(layout, str) and ID_RE.match(layout)):
        out.error("bad-id", "layout_id", "layout_id must be null or match %s" % ID_RE.pattern)
    revisions = _str_list(out, record, "revision_ids", False)
    conditions = _str_list(out, record, "conditions", False)
    if not real and "synthetic-only" not in conditions:
        out.error("bad-conditions", "conditions", "synthetic records must carry 'synthetic-only'")
    for problem in geo.geometry_errors(record["geometry"]):
        out.error("geometry-" + problem.code, "geometry", problem.message)
    if not geo.geometry_errors(record["geometry"]):
        result["mask_id"] = geo.mask_id(record["geometry"])
    _check_evidence(out, record, real)
    _check_real_fields(out, record, real)
    keys = record["keys_hex"]
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys):
        out.error("bad-keys", "keys_hex", "keys_hex must be a non-empty list of strings")
        keys = []
    elif len(set(keys)) != len(keys):
        out.error("duplicate", "keys_hex", "keys_hex has duplicates")
    if not isinstance(record["plane"], str) or not record["plane"]:
        out.error("bad-plane", "plane", "plane must be a non-empty string")
    target_id = record["target"]
    if not isinstance(target_id, str) or not target_id:
        out.error("bad-target", "target", "target must be a non-empty string")
    elif target_id not in registry:
        out.unresolved("unknown-target", "target", "target %r is not in the registry" % target_id)
    else:
        target = registry[target_id]
        if real and getattr(target, "synthetic_only", False):
            out.error("synthetic-only-target", "target",
                      "target %s is synthetic-only and cannot carry a real record" % target_id)
        for key in keys:
            if not target.valid_key(key):
                out.error("bad-key", "keys_hex", "key %r does not match the %s key format" % (key, target_id))
        if record["plane"] not in target.planes:
            out.error("bad-plane", "plane", "target %s has planes %s" % (target_id, list(target.planes)))
        geometry = record["geometry"]
        if isinstance(geometry, dict) and (geometry.get("width"), geometry.get("height")) != (target.width, target.height):
            out.error("dimension-mismatch", "geometry", "target %s needs %dx%d" % (target_id, target.width, target.height))
    if known_revisions is not None:
        for revision in revisions:
            if revision not in known_revisions:
                out.unresolved("unknown-revision", "revision_ids", "revision %r is not in the catalogue" % revision)
        if isinstance(known_revisions, CatalogueView):
            _check_catalogue(out, record, revisions, known_revisions)
    if out.errors:
        result["status"] = "invalid"
    elif out.unknown:
        result["status"] = "unknown"
    else:
        result["status"] = "valid"
    return result
