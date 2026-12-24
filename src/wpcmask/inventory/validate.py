"""``inventory validate``: check a catalogue directory.

Checks every catalogue file against ``schemas/catalogue.schema.json``, the output digests
recorded in ``build-manifest.json``, cross references between files, and the
``WPC_ROMSTART`` accounting (catalogued plus exceptions equals occurrences).

The hand-maintained inputs kept beside the outputs (``evidence-status.json``,
``manual-revisions.json``) are compared with the SHA-256 digests the build recorded in
``build-manifest.json`` ``inputs``. A file that changed since the build, or that exists although
the build did not read it, is reported as stale (``rebuild needed``), because ``coverage.md``
and ``summary.json`` were generated from the old content. An input the build read from
elsewhere and that is absent here (a comparison build) is not checked. Every catalogue ID that
``evidence-status.json`` names (ROM sets, captured revisions, and the revisions of defined or
labelled scenes and defined or verified recipes) must exist in the catalogue.
"""
import hashlib
import os

from . import jsonutil, schema_check

REQUIRED = ("titles", "revisions", "romsets", "configurations", "scenes", "qualifications", "exclusions",
            "review-queue", "exceptions", "summary", "build-manifest")
OPTIONAL = ("evidence-status", "manual-revisions")
INPUT_DIGESTS = (("evidence-status.json", "evidence_status_sha256"), ("manual-revisions.json", "manual_revisions_sha256"))


def _read(path):
    with open(path, "rb") as handle:
        return handle.read()


def validate_catalogue(catalogue_dir):
    errors = []
    documents = {}
    for name in REQUIRED + OPTIONAL:
        path = os.path.join(catalogue_dir, name + ".json")
        if not os.path.isfile(path):
            if name in REQUIRED:
                errors.append("%s.json is missing" % name)
            continue
        try:
            document = jsonutil.read_json(path)
        except ValueError as exc:
            errors.append("%s.json is not valid JSON: %s" % (name, exc))
            continue
        documents[name] = document
        for error in schema_check.validate_document(document, name):
            errors.append("%s.json: %s" % (name, error))
        if _read(path).decode("utf-8") != jsonutil.dumps(document):
            errors.append("%s.json is not in canonical form (sorted keys, two-space indent, trailing newline)" % name)
    manifest = documents.get("build-manifest")
    if manifest:
        for name, digest in sorted(manifest.get("outputs", {}).items()):
            path = os.path.join(catalogue_dir, name)
            if not os.path.isfile(path):
                errors.append("build-manifest lists %s, which is missing" % name)
            elif hashlib.sha256(_read(path)).hexdigest() != digest:
                errors.append("%s does not match the digest in build-manifest.json" % name)
        errors.extend(_stale_inputs(catalogue_dir, manifest.get("inputs") or {}))
    if all(k in documents for k in ("titles", "revisions", "romsets", "exceptions")):
        errors.extend(_cross_check(documents))
    return {"catalogue": os.path.basename(os.path.normpath(catalogue_dir)), "valid": not errors,
            "errors": errors, "files": sorted(k + ".json" for k in documents)}


def _stale_inputs(catalogue_dir, inputs):
    errors = []
    for name, key in INPUT_DIGESTS:
        path = os.path.join(catalogue_dir, name)
        if not os.path.isfile(path):
            continue
        recorded = inputs.get(key)
        if recorded is None:
            errors.append("stale: %s exists but the build did not read it; rebuild needed" % name)
        elif hashlib.sha256(_read(path)).hexdigest() != recorded:
            errors.append("stale: %s changed since the build (SHA-256 differs from build-manifest.json inputs); "
                          "rebuild needed" % name)
    return errors


def _cross_check(documents):
    errors = []
    titles = dict((t["title_id"], t) for t in documents["titles"]["items"])
    revisions = dict((r["revision_id"], r) for r in documents["revisions"]["items"])
    romsets = dict((r["romset_id"], r) for r in documents["romsets"]["items"])
    supporting = set(s["supporting_chip_set_id"] for s in documents["romsets"].get("supporting_chip_sets", []))
    if len(titles) != len(documents["titles"]["items"]):
        errors.append("duplicate title IDs")
    if len(revisions) != len(documents["revisions"]["items"]):
        errors.append("duplicate revision IDs")
    if len(romsets) != len(documents["romsets"]["items"]):
        errors.append("duplicate ROM set IDs")
    for romset in romsets.values():
        if romset["title_id"] not in titles:
            errors.append("%s names unknown title %s" % (romset["romset_id"], romset["title_id"]))
        if romset["revision_id"] not in revisions:
            errors.append("%s names unknown revision %s" % (romset["romset_id"], romset["revision_id"]))
        if romset.get("supporting_chip_set") and romset["supporting_chip_set"] not in supporting:
            errors.append("%s names unknown supporting chip set" % romset["romset_id"])
    for revision in revisions.values():
        if revision["title_id"] not in titles:
            errors.append("%s names unknown title" % revision["revision_id"])
        if revision.get("romset_id") and revision["romset_id"] not in romsets:
            errors.append("%s names unknown ROM set" % revision["revision_id"])
    for title in titles.values():
        for romset_id in title.get("romsets", []):
            if romset_id not in romsets:
                errors.append("%s lists unknown ROM set %s" % (title["title_id"], romset_id))
        for revision_id in title.get("revisions", []):
            if revision_id not in revisions:
                errors.append("%s lists unknown revision %s" % (title["title_id"], revision_id))
    accounting = documents["exceptions"].get("romstart_occurrences")
    if accounting:
        if accounting["catalogued"] + accounting["exceptions"] != accounting["total"]:
            errors.append("WPC_ROMSTART accounting does not add up")
        if accounting["catalogued"] != len(romsets):
            errors.append("catalogued occurrences (%d) differ from ROM sets (%d)" % (
                accounting["catalogued"], len(romsets)))
    evidence = documents.get("evidence-status")
    if evidence:
        for romset_id in evidence.get("identified_local_sets", []):
            if romset_id not in romsets:
                errors.append("evidence-status names unknown ROM set %s" % romset_id)
        for revision_id in evidence.get("revisions_captured", []):
            if revision_id not in revisions:
                errors.append("evidence-status names unknown revision %s" % revision_id)
        for key, id_key in (("scenes_defined", "scene_id"), ("scenes_labelled", "scene_id"),
                            ("recipes_defined", "recipe_id"), ("recipes_verified", "recipe_id")):
            for entry in evidence.get(key, []):
                for revision_id in entry.get("revision_ids", []):
                    if revision_id not in revisions:
                        errors.append("evidence-status %s %s names unknown revision %s"
                                      % (key, entry.get(id_key), revision_id))
    return errors
