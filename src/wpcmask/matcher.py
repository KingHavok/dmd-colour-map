"""Baseline matcher: evaluate a bank of trigger records against a capture, field by field.

Scope and refusal rules

* Records are checked with :func:`wpcmask.records.check_record`. ``invalid`` and ``unknown``
  records (unknown target, revision outside the supplied catalogue view, unknown
  representation) are reported and never matched.
* If a catalogue view (``known_revisions``) is supplied and the capture header names a
  ``revision_id`` outside it, the whole capture is ``unknown-revision`` and nothing is matched.
  With a full :class:`wpcmask.records.CatalogueView`, a capture ``romset_id`` outside the view
  is ``unknown-romset``, and a ``title_id`` or ``romset_id`` that the view assigns to a
  different revision makes the capture ``capture-identity-mismatch``
  (:func:`wpcmask.capture.identity.catalogue_problems`).
* A capture whose identity fields (``capture_id``, ``title_id``, ``revision_id``,
  ``romset_id``) are not non-empty strings is ``bad-capture-header`` and nothing is matched.
* A rejected capture (integrity status ``rejected``) is not matched. When the whole capture is
  refused, bank rows show record validation only (no per-record scope) and are not evaluated.
* When the capture is accepted but no record of the bank is evaluated (each is invalid,
  unknown, out of scope or has no plane on the capture), the status is
  ``no-records-evaluated``: nothing was tested, so no result may be reported from the run.
* Plane mapping is explicit: a record's ``plane`` is looked up in the capture under the same
  name or through ``plane_map`` (record plane -> capture plane). Without a mapping the record
  is ``plane-unavailable``; no plane is guessed.

Per-record scope, applied in this order to every valid record (see
:mod:`wpcmask.capture.identity` for how a capture's kind and identity are established):

1. ``synthetic`` records are matched only against captures whose evidence kind is
   ``synthetic``; otherwise ``synthetic-record-on-non-synthetic-capture``. Never overridable:
   no option evaluates them elsewhere, and an adapter capture (text dump, probe file) cannot be
   declared ``synthetic`` (:func:`wpcmask.capture.identity.declare`). Only a container whose
   own header, or a declaration on a container that states no kind, says ``synthetic`` qualifies.
2. A record that names a ``capture_representation`` different from the capture header's
   ``representation`` is ``representation-mismatch`` (decision D-006: representations are not
   interchangeable), unless ``cross_representation=True``; then it is evaluated and flagged
   ``cross_representation``.
3. If the capture declares a ``title_id`` other than the record's, ``other-title``. Never
   overridable.
4. If the capture has no ``revision_id``, ``capture-revision-unknown``; if it names one the
   record does not list, ``out-of-scope``; if it declares a ``romset_id`` the record's
   ``romset_ids`` do not list, ``out-of-scope``. With ``transfer=True`` (testing a detector
   unchanged outside its declared scope) such records are evaluated and flagged ``transfer``,
   with the reason kept.

Outputs (field positions are 0-based; ranges are ``[start, end_exclusive]``)

* raw hits per record on its declared plane;
* activations: maximal runs of hits for one record inside one segment, where up to
  ``merge_gap`` consecutive non-hit fields may sit inside a run (default 0: strictly
  consecutive). A run never crosses a segment boundary (gap), so history resets at each gap.
  Fields whose plane is unavailable count as non-hit fields;
* retrigger flags: for records whose ``retrigger`` is ``forbidden`` (default policy for
  records without the field: ``allowed``, configurable), an activation is flagged
  ``retrigger`` when an earlier activation of the same record lies in the same segment with no
  activation of a different scene in between. Labelled adjudication is done in
  :mod:`wpcmask.metrics`;
* conflicts: fields where hits name more than one scene;
* wrong-plane matches: hits of a record's keys on capture planes other than its own;
* priority emulation (``priority="bank-order-first-match"``, off by default): an explicit,
  target-specific lab assumption that a target checks its rules in bank order and stops at
  the first hit. Records only compete with records of the same target. Every suppressed hit
  is reported as a hidden match, because an earlier rule can hide a good detector.
  Activations are then computed from winning hits only.

Ambiguity analysis (:func:`classify_negatives`) compares selected bytes as well as keys, so
identical masked content (``indistinguishable-under-mask``) is distinguished from distinct
content with the same key (``checksum-collision``).

Key derivation check (:func:`verify_keys`): a record does not prove which target its keys
were computed under, so a record whose ``target`` was edited without re-deriving its keys
still validates. Re-deriving keys from the record's positive planes catches that.
"""
from wpcmask import records as rec
from wpcmask import targets as tg
from wpcmask.capture import identity

PRIORITY_MODELS = ("bank-order-first-match",)


def _ranges(positions):
    out = []
    for p in positions:
        if out and out[-1][1] == p:
            out[-1][1] = p + 1
        else:
            out.append([p, p + 1])
    return out


def _segment_of(segments):
    index = {}
    for number, (start, end) in enumerate(segments):
        for p in range(start, end):
            index[p] = number
    return index


def _scope(record, header, transfer, cross_representation):
    """Return ``(status_or_None, reasons, flags)`` for one valid record (see module docs)."""
    reasons, flags = [], {}
    capture_kind = identity.evidence_kind(header)
    if record["kind"] == rec.SYNTHETIC_KIND and capture_kind != "synthetic":
        return ("synthetic-record-on-non-synthetic-capture",
                ["synthetic record on a capture of evidence kind %s" % capture_kind], flags)
    wanted = record.get("capture_representation")
    have = header.get("representation")
    if wanted is not None and wanted != have:
        if not cross_representation:
            return "representation-mismatch", ["record is for %s, capture is %s" % (wanted, have)], flags
        flags["cross_representation"] = True
        reasons.append("cross-representation: record is for %s, capture is %s" % (wanted, have))
    title = header.get("title_id")
    if title is not None and title != record["title_id"]:
        return "other-title", ["capture title %s is not the record's title" % title], flags
    revision = header.get("revision_id")
    problem = None
    if revision is None:
        problem = ("capture-revision-unknown", "capture-revision-unknown")
    elif revision not in record["revision_ids"]:
        problem = ("out-of-scope", "capture revision %s not in record" % revision)
    else:
        romset = header.get("romset_id")
        if romset is not None and "romset_ids" in record and romset not in record["romset_ids"]:
            problem = ("out-of-scope", "capture ROM set %s not in record" % romset)
    if problem is not None:
        if not transfer:
            return problem[0], reasons + [problem[1]], flags
        flags["transfer"] = True
        reasons.append(problem[1])
    return None, reasons, flags


def prepare_bank(records, capture_header, capture_planes, known_revisions=None, plane_map=None,
                 transfer=False, registry=None, default_retrigger="allowed", cross_representation=False,
                 apply_scope=True):
    """Validate and compile records. Returns ``(entries, bank_report)``."""
    registry = tg.REGISTRY if registry is None else registry
    plane_map = plane_map or {}
    entries = []
    report = []
    seen_ids = set()
    for order, record in enumerate(records):
        check = rec.check_record(record, known_revisions=known_revisions, registry=registry)
        record_id = record.get("id") if isinstance(record, dict) else None
        row = {"order": order, "record_id": record_id, "status": check["status"],
               "reasons": [e["code"] for e in check["errors"]] + [u["code"] for u in check["unknown"]],
               "evaluated": False, "transfer": False, "cross_representation": False,
               "mask_id": check["mask_id"]}
        report.append(row)
        if check["status"] != "valid":
            continue
        if record_id in seen_ids:
            row["status"] = "invalid"
            row["reasons"].append("duplicate-record-id")
            continue
        seen_ids.add(record_id)
        row.update({"scene_id": record["scene_id"], "layout_id": record["layout_id"],
                    "target": record["target"], "plane": record["plane"],
                    "keys": sorted(record["keys_hex"])})
        if not apply_scope:
            continue
        status, reasons, flags = _scope(record, capture_header, transfer, cross_representation)
        row["reasons"].extend(reasons)
        row.update(flags)
        if status is not None:
            row["status"] = status
            continue
        capture_plane = plane_map.get(record["plane"], record["plane"])
        if capture_plane not in capture_planes:
            row["status"] = "plane-unavailable"
            row["reasons"].append("capture has no plane %r" % capture_plane)
            continue
        target = registry[record["target"]]
        row["capture_plane"] = capture_plane
        row["evaluated"] = True
        retrigger = record.get("retrigger", default_retrigger)
        row["retrigger"] = retrigger
        entries.append({
            "order": order, "id": record_id, "record": record, "target": target,
            "mask": target.mask_bytes(record["geometry"]), "keys": frozenset(record["keys_hex"]),
            "scene_id": record["scene_id"], "plane": capture_plane, "retrigger": retrigger,
            "mask_id": check["mask_id"],
        })
    return entries, report


def _key_cache(entry):
    cache = {}
    target, mask = entry["target"], entry["mask"]

    def key_of(plane):
        found = cache.get(plane)
        if found is None:
            found = target.key(plane, mask)
            cache[plane] = found
        return found
    return key_of


def _activations(positions, segment_of, merge_gap):
    runs = []
    for p in positions:
        if runs:
            last = runs[-1]
            if segment_of.get(p) == segment_of.get(last[-1]) and p - last[-1] - 1 <= merge_gap:
                last.append(p)
                continue
        runs.append([p])
    return runs


def _header_problem(header, known_revisions):
    for key in ("capture_id", "title_id", "revision_id", "romset_id"):
        if key in header and header[key] is not None and not (isinstance(header[key], str) and header[key]):
            return "bad-capture-header"
    if known_revisions is None:
        return None
    problems = identity.catalogue_problems(header, known_revisions)
    return problems[0]["code"] if problems else None


def run(capture, records, known_revisions=None, plane_map=None, priority=None, merge_gap=0,
        transfer=False, registry=None, default_retrigger="allowed", check_wrong_plane=True,
        cross_representation=False):
    """Evaluate ``records`` (bank order matters only for priority) against ``capture``."""
    if priority is not None and priority not in PRIORITY_MODELS:
        raise ValueError("unknown priority model %r" % (priority,))
    if type(merge_gap) is not int or merge_gap < 0:
        raise ValueError("merge_gap must be a non-negative integer")
    if default_retrigger not in rec.RETRIGGER:
        raise ValueError("default_retrigger must be 'allowed' or 'forbidden'")
    header = capture.header or {}
    planes = capture.plane_ids()
    result = {
        "capture": dict(identity.describe(header), frames=len(capture.frames),
                        segments=capture.integrity["segments"], integrity=capture.integrity["status"]),
        "options": {"priority": priority or "not-emulated", "merge_gap": merge_gap, "transfer": transfer,
                    "cross_representation": cross_representation,
                    "plane_map": dict(sorted((plane_map or {}).items())),
                    "default_retrigger": default_retrigger,
                    "catalogue_view": "supplied" if known_revisions is not None else "not-supplied"},
        "status": "evaluated", "bank": [], "records": {}, "activations": [],
        "conflicts": {"fields": 0, "ranges": []},
        "wrong_plane": [], "priority": {"model": priority or "not-emulated", "hidden": []},
        "counts": {"records_in_bank": len(records), "records_evaluated": 0,
                   "records_not_evaluated": len(records), "raw_hits": 0, "activations": 0,
                   "retrigger_flags": 0, "conflict_fields": 0, "wrong_plane_fields": 0, "hidden_matches": 0},
    }
    if capture.integrity["status"] != "accepted":
        result["status"] = "rejected-capture"
    else:
        result["status"] = _header_problem(header, known_revisions) or "evaluated"
    entries, bank = prepare_bank(records, header, planes, known_revisions, plane_map, transfer,
                                 registry, default_retrigger, cross_representation,
                                 apply_scope=result["status"] == "evaluated")
    result["bank"] = bank
    if result["status"] != "evaluated":
        for row in bank:
            row["evaluated"] = False
        return result
    if not entries:
        result["status"] = "no-records-evaluated"
        return result
    if priority is not None:
        for entry in entries:
            if priority not in entry["target"].priority_models:
                raise ValueError("target %s does not offer priority model %s" % (entry["target"].id, priority))
    frames = capture.frames
    by_id = {entry["id"]: entry for entry in entries}
    segment_of = _segment_of(capture.integrity["segments"])
    key_of = {entry["id"]: _key_cache(entry) for entry in entries}
    raw = {entry["id"]: [] for entry in entries}
    unevaluable = {entry["id"]: 0 for entry in entries}
    wrong = {}
    for position, frame in enumerate(frames):
        for entry in entries:
            plane = frame.planes.get(entry["plane"])
            if plane is None:
                unevaluable[entry["id"]] += 1
            elif key_of[entry["id"]](plane) in entry["keys"]:
                raw[entry["id"]].append(position)
            if check_wrong_plane:
                for other in planes:
                    if other == entry["plane"] or frame.planes.get(other) is None:
                        continue
                    if key_of[entry["id"]](frame.planes[other]) in entry["keys"]:
                        wrong.setdefault((entry["id"], other), []).append(position)
    winners = raw
    if priority is not None:
        hits_at = {}
        for entry in entries:
            for p in raw[entry["id"]]:
                hits_at.setdefault(p, []).append(entry)
        winners = {entry["id"]: [] for entry in entries}
        hidden = {}
        for p in sorted(hits_at):
            by_target = {}
            for entry in hits_at[p]:
                by_target.setdefault(entry["target"].id, []).append(entry)
            for group in by_target.values():
                group.sort(key=lambda e: e["order"])
                winner = group[0]
                winners[winner["id"]].append(p)
                for loser in group[1:]:
                    hidden.setdefault((loser["id"], winner["id"]), []).append(p)
        result["priority"]["hidden"] = [
            {"hidden_record": h, "by_record": w, "fields": len(ps), "ranges": _ranges(ps),
             "different_scene": by_id[h]["scene_id"] != by_id[w]["scene_id"]}
            for (h, w), ps in sorted(hidden.items())]
    activations = []
    for entry in entries:
        for run_positions in _activations(winners[entry["id"]], segment_of, merge_gap):
            start = run_positions[0]
            activations.append({"record_id": entry["id"], "scene_id": entry["scene_id"], "start": start,
                                "end": run_positions[-1] + 1, "hits": len(run_positions),
                                "segment": segment_of.get(start), "t_start": frames[start].t,
                                "retrigger": False})
    activations.sort(key=lambda a: (a["start"], by_id[a["record_id"]]["order"]))
    last_by_record = {}
    for index, act in enumerate(activations):
        previous = last_by_record.get(act["record_id"])
        if previous is not None and by_id[act["record_id"]]["retrigger"] == "forbidden":
            prior = activations[previous]
            between = activations[previous + 1:index]
            if prior["segment"] == act["segment"] and all(b["scene_id"] == act["scene_id"] for b in between):
                act["retrigger"] = True
        last_by_record[act["record_id"]] = index
    result["activations"] = activations
    for entry in entries:
        result["records"][entry["id"]] = {
            "scene_id": entry["scene_id"], "target": entry["target"].id, "plane": entry["plane"],
            "mask_id": entry["mask_id"], "retrigger": entry["retrigger"],
            "raw_hit_fields": len(raw[entry["id"]]), "raw_hits": _ranges(raw[entry["id"]]),
            "winning_hit_fields": len(winners[entry["id"]]),
            "unevaluable_fields": unevaluable[entry["id"]],
            "activations": sum(1 for a in activations if a["record_id"] == entry["id"]),
        }
    scenes_at = {}
    for entry in entries:
        for p in raw[entry["id"]]:
            scenes_at.setdefault(p, set()).add(entry["scene_id"])
    conflict_positions = sorted(p for p, s in scenes_at.items() if len(s) > 1)
    groups = []
    for p in conflict_positions:
        scenes = sorted(scenes_at[p])
        if groups and groups[-1]["end"] == p and groups[-1]["scenes"] == scenes:
            groups[-1]["end"] = p + 1
        else:
            groups.append({"start": p, "end": p + 1, "scenes": scenes})
    result["conflicts"] = {"fields": len(conflict_positions), "ranges": groups}
    result["wrong_plane"] = [{"record_id": rid, "plane": pid, "fields": len(ps), "ranges": _ranges(ps)}
                             for (rid, pid), ps in sorted(wrong.items())]
    result["counts"] = {
        "records_in_bank": len(records),
        "records_evaluated": len(entries),
        "records_not_evaluated": len(records) - len(entries),
        "raw_hits": sum(len(v) for v in raw.values()),
        "activations": len(activations),
        "retrigger_flags": sum(1 for a in activations if a["retrigger"]),
        "conflict_fields": len(conflict_positions),
        "wrong_plane_fields": sum(len(v) for v in wrong.values()),
        "hidden_matches": sum(h["fields"] for h in result["priority"]["hidden"]),
    }
    return result


def classify_negatives(geometry, target_id, positives, negatives, registry=None):
    """Classify each negative plane against the positives under one mask and target.

    ``positives`` / ``negatives``: lists of 512-byte planes (interchange layout). Each negative
    is ``indistinguishable-under-mask`` (same selected bytes as some positive),
    ``checksum-collision`` (different selected bytes, same key) or ``distinct``.
    """
    registry = tg.REGISTRY if registry is None else registry
    if target_id not in registry:
        raise tg.UnknownTargetError(target_id)
    target = registry[target_id]
    mask = target.mask_bytes(geometry)
    pos = [target.lab(p, mask) for p in positives]
    by_selected = {}
    by_key = {}
    for index, lab in enumerate(pos):
        by_selected.setdefault(lab["selected"], index)
        by_key.setdefault(lab["key"], index)
    out = []
    counts = {"distinct": 0, "indistinguishable-under-mask": 0, "checksum-collision": 0}
    for index, plane in enumerate(negatives):
        lab = target.lab(plane, mask)
        if lab["selected"] in by_selected:
            cls, ref = "indistinguishable-under-mask", by_selected[lab["selected"]]
        elif lab["key"] in by_key:
            cls, ref = "checksum-collision", by_key[lab["key"]]
        else:
            cls, ref = "distinct", None
        counts[cls] += 1
        out.append({"negative": index, "class": cls, "positive": ref, "key": lab["key"]})
    return {"target": target_id, "positive_keys": sorted(set(p["key"] for p in pos)),
            "negatives": out, "counts": counts}


def verify_keys(record, positives, registry=None):
    """Re-derive a record's keys from its positive planes under the record's own target.

    ``positives``: 512-byte planes (interchange layout) the record is meant to detect. Returns
    ``{"target", "derived_keys", "not_reproduced", "status"}`` where ``not_reproduced`` lists
    record keys that no positive produces; ``status`` is ``all-reproduced`` or
    ``keys-not-reproduced``. This is the only check that catches a record whose target was
    edited while its keys were left unchanged.
    """
    registry = tg.REGISTRY if registry is None else registry
    target_id = record["target"]
    if target_id not in registry:
        raise tg.UnknownTargetError(target_id)
    target = registry[target_id]
    mask = target.mask_bytes(record["geometry"])
    derived = sorted({target.key(plane, mask) for plane in positives})
    missing = sorted(set(record["keys_hex"]) - set(derived))
    return {"target": target_id, "derived_keys": derived, "not_reproduced": missing,
            "status": "keys-not-reproduced" if missing else "all-reproduced"}
