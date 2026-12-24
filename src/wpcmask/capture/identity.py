"""Capture identity: content-bound capture IDs, evidence kind and declared title, revision and ROM set.

Capture IDs. Adapters (``pinmame-dmd-txt/v1``, ``wpc-lab-probe/v1``) cannot read a name from
their files, so their default ``capture_id`` is content-bound: ``"sha256:"`` plus the SHA-256
of the source file. Labels name that ID, so a label file can only ever be scored against the
bytes it was written for, never against another run that happens to share a file name. A
container whose ``capture_id`` has that form must carry the same digest in ``source.sha256``.

Evidence kind (decision D-005 keeps synthetic, emulated and physical evidence apart) is read
from ``header.provenance.kind``. Adapters set the format default ``emulated`` (both formats are
written by the previous lab's emulator) with ``kind_basis: "format-default"``; anything else
without a recognised kind is ``unknown``.

Declarations. Title, revision and ROM set cannot be read from adapter files either. They may
be declared from outside the capture (command line) with :func:`declare`. A declaration may
fill in a value the capture lacks, or override an adapter's format-default evidence kind; it
may never contradict a value a container header already carries (container headers are
sealed by their digest). Declared keys are listed in
``header.provenance.declared_outside_capture`` and reported by the matcher.

An adapter capture can never be declared ``synthetic``: adapter formats are written by an
emulator (or a capture device), and synthetic material is generated as a container whose
header already says ``synthetic`` (``wpcmask synth``). Declaring ``physical`` remains possible.

Catalogue checks. :func:`catalogue_problems` checks a capture's title, revision and ROM set
against a catalogue view (``wpcmask inventory view``): a revision outside the view is
``unknown-revision``; with a full view, a ROM set outside it is ``unknown-romset``, and a title
or ROM set that the view links to another revision is ``capture-identity-mismatch``.
"""
from wpcmask import records as rec

KINDS = ("emulated", "physical", "synthetic")
FIELDS = ("title_id", "revision_id", "romset_id")
CONTAINER_SCHEMA = "wpc-capture/0.1"
FORMAT_DEFAULT = "format-default"
DIGEST_PREFIX = "sha256:"


def content_id(digest):
    """Content-bound capture ID for a source file with SHA-256 ``digest`` (hex)."""
    return DIGEST_PREFIX + digest


def adapter_provenance(adapter):
    return {"adapter": adapter, "kind": "emulated", "kind_basis": FORMAT_DEFAULT}


def evidence_kind(header):
    """``synthetic``, ``emulated``, ``physical`` or ``unknown``."""
    provenance = header.get("provenance") if isinstance(header, dict) else None
    kind = provenance.get("kind") if isinstance(provenance, dict) else None
    return kind if kind in KINDS else "unknown"


def describe(header):
    """Identity summary for reports (no content, no paths)."""
    header = header if isinstance(header, dict) else {}
    provenance = header.get("provenance") if isinstance(header.get("provenance"), dict) else {}
    return {
        "capture_id": header.get("capture_id"),
        "representation": header.get("representation"),
        "title_id": header.get("title_id"),
        "revision_id": header.get("revision_id"),
        "romset_id": header.get("romset_id"),
        "evidence_kind": evidence_kind(header),
        "repeats_preserved": header.get("repeats_preserved"),
        "declared_outside_capture": list(provenance.get("declared_outside_capture") or []),
    }


def _check_forms(title_id, revision_id, romset_id, kind):
    if title_id is not None and not (isinstance(title_id, str) and rec.SLUG_RE.match(title_id)):
        raise ValueError("title_id %r must be a lowercase slug" % (title_id,))
    if revision_id is not None:
        if not isinstance(revision_id, str) or not (rec.REVISION_RE.match(revision_id) or rec.ID_RE.match(revision_id)):
            raise ValueError("revision_id %r must be '<title_id>@<release>', '<title_id>@<release>~<set>' "
                             "or a lowercase synthetic id" % (revision_id,))
    if romset_id is not None and not (isinstance(romset_id, str) and rec.ROMSET_RE.match(romset_id)):
        raise ValueError("romset_id %r must be 'pinmame:<set>'" % (romset_id,))
    if kind is not None and kind not in KINDS:
        raise ValueError("kind must be one of %s" % ", ".join(KINDS))


def declare(capture, title_id=None, revision_id=None, romset_id=None, kind=None):
    """Declare identity for ``capture`` from outside the file (mutates its header in memory).

    Returns the sorted list of keys that were actually added or changed. Raises
    ``ValueError`` for a malformed value or a contradiction with the capture's own header.
    """
    _check_forms(title_id, revision_id, romset_id, kind)
    header = capture.header
    if not isinstance(header, dict) or not header:
        raise ValueError("capture has no usable header; nothing can be declared")
    sealed = capture.integrity.get("reader_format") == CONTAINER_SCHEMA
    values = {"title_id": title_id, "revision_id": revision_id, "romset_id": romset_id}
    title = title_id if title_id is not None else header.get("title_id")
    revision = revision_id if revision_id is not None else header.get("revision_id")
    if isinstance(revision, str) and isinstance(title, str):
        owner = rec.revision_title(revision)
        if owner is not None and owner != title:
            raise ValueError("revision %r does not belong to title %r" % (revision, title))
    changed = []
    for key in FIELDS:
        value = values[key]
        if value is None:
            continue
        existing = header.get(key)
        if existing is not None and existing != value:
            raise ValueError("capture already declares %s %r; refusing %r" % (key, existing, value))
        if existing is None:
            changed.append(key)
    provenance = header.get("provenance")
    provenance = dict(provenance) if isinstance(provenance, dict) else {}
    if kind is not None:
        existing = provenance.get("kind")
        overridable = not sealed and provenance.get("kind_basis") == FORMAT_DEFAULT
        if kind == "synthetic" and provenance.get("kind_basis") == FORMAT_DEFAULT:
            raise ValueError("an adapter capture cannot be declared synthetic; synthetic material is "
                             "generated as a wpc-capture/0.1 container that says so itself")
        if existing in KINDS and existing != kind and not overridable:
            raise ValueError("capture already declares evidence kind %r; refusing %r" % (existing, kind))
        if existing != kind or provenance.get("kind_basis") == FORMAT_DEFAULT:
            provenance["kind"] = kind
            provenance["kind_basis"] = "declared"
            changed.append("kind")
    if not changed:
        return []
    for key in FIELDS:
        if key in changed:
            header[key] = values[key]
    declared = sorted(set(provenance.get("declared_outside_capture") or []) | set(changed))
    provenance["declared_outside_capture"] = declared
    header["provenance"] = provenance
    return sorted(changed)


def catalogue_problems(header, view):
    """Problems between a capture's identity and a catalogue view, as ``[{"code", "message"}]``.

    ``view`` is a collection of revision IDs or a :class:`wpcmask.records.CatalogueView`.
    Missing identity fields are not problems here (the matcher reports them per record).
    """
    header = header if isinstance(header, dict) else {}
    title, revision, romset = header.get("title_id"), header.get("revision_id"), header.get("romset_id")
    problems = []
    if revision is not None and revision not in view:
        problems.append({"code": "unknown-revision",
                         "message": "revision %r is not in the catalogue view" % (revision,)})
    if not isinstance(view, rec.CatalogueView):
        return problems
    if revision is not None and title is not None:
        expected = view.titles.get(revision)
        if expected is not None and expected != title:
            problems.append({"code": "capture-identity-mismatch",
                             "message": "catalogue gives revision %r the title %r, not %r" % (revision, expected, title)})
    if romset is not None and view.romsets:
        owners = view.romset_owners().get(romset)
        if owners is None:
            problems.append({"code": "unknown-romset",
                             "message": "ROM set %r is not in the catalogue view" % (romset,)})
        elif revision is not None and revision not in owners:
            problems.append({"code": "capture-identity-mismatch",
                             "message": "catalogue links ROM set %r to %s, not to %r"
                             % (romset, ", ".join(sorted(owners)), revision)})
        elif title is not None and not any(view.titles.get(r) in (None, title) for r in owners):
            problems.append({"code": "capture-identity-mismatch",
                             "message": "catalogue links ROM set %r to another title" % (romset,)})
    return problems
