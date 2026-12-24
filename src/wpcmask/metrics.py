"""Detector metrics against ``wpc-labels/0.1`` labels (BRIEF section 7).

Every ratio is reported as ``{"numerator", "denominator", "value", "status"}``. A zero
denominator gives ``value: null`` and ``status: "unavailable"``, never 0.

Binding. Labels are scored only against the capture they name: ``capture_id`` and
``representation`` must both equal the capture header's (:func:`wpcmask.labels.check_binding`);
otherwise the status is ``capture-mismatch`` or ``representation-mismatch``. A match result
whose status is not ``evaluated`` (including ``no-records-evaluated``, when no record of the
bank was evaluated) is passed through as the status: nothing is measured, so no count of
negatives tested or false activations is ever reported for an untested run.

Episodes. An episode is *complete* when ``[entry_field, exit_field)`` lies inside one
capture segment (no gap), inside the capture, and contains no *relevant* incomplete window
reported by the capture reader. A window with no plane (a whole field) is always relevant. A
per-plane window is relevant to an episode of scene ``S`` only when an evaluated record of
scene ``S`` reads that capture plane, and to a negative only when any evaluated record reads
it (so a partial probe ``shadow`` does not spoil an episode judged on ``page``). Incomplete
episodes are excluded from recall and latency and counted.

Field units. Positions count the fields the capture holds. When the capture header says
``repeats_preserved: false`` (text dumps write changes only) those are written frames, not
display fields: ``field_basis``, ``latency.fields_unit`` and ``coverage.field_unit`` say so.

Adjudication of each activation (record scene ``R``, start field ``f``):

* ``f`` inside an episode of scene ``R``:
  - incomplete episode: ``excluded``; ineligible episode: ``unknown`` (reason
    ``ineligible-episode``);
  - otherwise activations of scene ``R`` starting inside the episode are taken in order. The
    first is ``correct`` if ``first_safe <= f <= last_acceptable_start``, else false
    (``early`` before the window, ``late`` after it). Each later one is false
    (``forbidden-retrigger``) when its record forbids retriggering; otherwise it is false
    ``early`` before the window, ``correct`` inside it, and after the window ``correct``
    (a repeat) only if the episode was already recalled, else ``late``;
* ``f`` inside an episode of another scene, or inside a negative whose ``actual_scene_id`` is
  not ``R``: false ``wrong-scene``;
* ``f`` inside a negative whose actual scene is ``R``: ``unknown`` (``label-conflict``);
* ``f`` inside an ``unknown`` interval: ``unknown`` (``unknown-label``); anywhere else:
  ``unknown`` (``unlabelled``).

Measures: timely recall (eligible complete episodes with a correct activation inside the
window / eligible complete episodes); precision (correct / (correct + false)), with unknown
and excluded activations counted separately; false activations by cause with distinct
causes, negative episodes tested and observed negative hours; latency in fields and, when the
timebase is ``us``, ``ms`` or ``ns``, in milliseconds (median, p95 by nearest rank, max, plus
misses); conflicts (multi-scene fields, stale activations after exit, priority losses,
wrong-plane matches); coverage; cost.

Negatives tested. A complete negative counts as tested only when at least one evaluated
record could fire on it: a record of a scene other than the negative's actual scene whose
capture plane is present in every field of the negative. Complete negatives that no record
could fire on are counted as ``negative_episodes_untested``; observed negative hours cover
tested negatives only.

Stale activation: an activation of scene ``R`` that starts outside every ``R`` episode, in the
same segment as, and after the exit of, the most recent episode, which was an ``R`` episode.
Negative-hours duration of ``[start, end)`` is ``t[end] - t[start]``, or ``t[N-1] - t[start]``
for an interval reaching the end of the capture (a lower bound).
"""
import math

from wpcmask import labels as lab

MS_PER_UNIT = {"us": 0.001, "ms": 1.0, "ns": 0.000001}


def ratio(numerator, denominator):
    if denominator:
        return {"numerator": numerator, "denominator": denominator,
                "value": round(float(numerator) / denominator, 6), "status": "ok"}
    return {"numerator": numerator, "denominator": denominator, "value": None, "status": "unavailable"}


def stats(values):
    """Median, nearest-rank p95 and max; ``None`` for each when there are no values."""
    if not values:
        return {"n": 0, "median": None, "p95": None, "max": None}
    ordered = sorted(values)
    n = len(ordered)
    if n % 2:
        median = ordered[n // 2]
    else:
        median = (ordered[n // 2 - 1] + ordered[n // 2]) / 2.0
    p95 = ordered[int(math.ceil(0.95 * n)) - 1]
    return {"n": n, "median": _num(median), "p95": _num(p95), "max": _num(ordered[-1])}


def _num(value):
    if isinstance(value, float):
        return round(value, 6)
    return value


def _segment_index(segments):
    def find(position):
        for number, (start, end) in enumerate(segments):
            if start <= position < end:
                return number
        return None
    return find


def _complete(start, end, segment_of, field_count, incomplete, planes):
    """``incomplete``: ``(position, plane_or_None)`` windows; ``planes``: relevant capture planes."""
    if end > field_count or start >= end:
        return False
    first = segment_of(start)
    if first is None or segment_of(end - 1) != first:
        return False
    return not any(start <= p < end and (plane is None or plane in planes) for p, plane in incomplete)


def _negative_testable(negative, record_infos, frames):
    """Whether some evaluated record could fire on ``negative`` (see module docs)."""
    span = range(negative["start_field"], negative["end_field"])
    for info in record_infos:
        if info["scene_id"] == negative["actual_scene_id"]:
            continue
        if all(frames[p].planes.get(info["plane"]) is not None for p in span):
            return True
    return False


def field_basis(header):
    repeats = header.get("repeats_preserved") if isinstance(header, dict) else None
    if repeats is True:
        unit = "captured fields (repeats preserved)"
    elif repeats is False:
        unit = "written frames (repeats not preserved)"
    else:
        unit = "unknown"
    return {"repeats_preserved": repeats if type(repeats) is bool else None, "unit": unit}


def evaluate(match, labels, capture):
    """Compute metrics for one capture. ``match`` comes from :func:`wpcmask.matcher.run`."""
    field_count = len(capture.frames)
    check = lab.check_labels(labels, field_count)
    result = {"status": "ok", "capture_id": capture.header.get("capture_id"), "errors": []}
    if not check["valid"]:
        result.update(status="invalid-labels", errors=check["errors"])
        return result
    binding = lab.check_binding(labels, capture.header)
    if binding:
        status = "capture-mismatch" if any(e["path"] == "capture_id" for e in binding) else "representation-mismatch"
        result.update(status=status, errors=binding)
        return result
    if match["status"] != "evaluated":
        result["status"] = match["status"]
        return result
    segments = capture.integrity["segments"]
    segment_of = _segment_index(segments)
    incomplete = sorted({(w["position"], w.get("plane")) for w in capture.integrity["incomplete_windows"]
                         if isinstance(w.get("position"), int)}, key=lambda pw: (pw[0], str(pw[1])))
    planes_by_scene = {}
    for info in match["records"].values():
        planes_by_scene.setdefault(info["scene_id"], set()).add(info["plane"])
    all_planes = set(info["plane"] for info in match["records"].values())
    unit = (capture.header.get("timebase") or {}).get("unit")
    scale = MS_PER_UNIT.get(unit)
    times = capture.timestamps()

    episodes = []
    for e in labels["episodes"]:
        complete = _complete(e["entry_field"], e["exit_field"], segment_of, field_count, incomplete,
                             planes_by_scene.get(e["scene_id"], set()))
        episodes.append(dict(e, complete=complete, activations=[], recalled=False, latency=None))
    negatives = []
    record_infos = list(match["records"].values())
    for n in labels["negatives"]:
        complete = _complete(n["start_field"], n["end_field"], segment_of, field_count, incomplete, all_planes)
        tested = complete and _negative_testable(n, record_infos, capture.frames)
        negatives.append(dict(n, complete=complete, tested=tested, false_hits=0))
    retrigger_of = {rid: info["retrigger"] for rid, info in match["records"].items()}

    adjudicated = []
    for act in match["activations"]:
        f, scene = act["start"], act["scene_id"]
        row = {"record_id": act["record_id"], "scene_id": scene, "start": f, "end": act["end"],
               "outcome": None, "cause": None, "episode_id": None}
        own = [e for e in episodes if e["entry_field"] <= f < e["exit_field"] and e["scene_id"] == scene]
        other = [e for e in episodes if e["entry_field"] <= f < e["exit_field"] and e["scene_id"] != scene]
        negs = [n for n in negatives if n["start_field"] <= f < n["end_field"]]
        unknowns = [u for u in labels["unknown"] if u["start_field"] <= f < u["end_field"]]
        if own:
            episode = sorted(own, key=lambda e: e["entry_field"])[0]
            row["episode_id"] = episode["episode_id"]
            if not episode["complete"]:
                row["outcome"], row["cause"] = "excluded", "incomplete-episode"
            elif not episode["eligible"]:
                row["outcome"], row["cause"] = "unknown", "ineligible-episode"
            else:
                episode["activations"].append(row)
        elif other:
            row["outcome"], row["cause"] = "false", "wrong-scene"
            row["episode_id"] = other[0]["episode_id"]
        elif negs:
            negative = negs[0]
            row["episode_id"] = negative["episode_id"]
            if negative["actual_scene_id"] != scene:
                row["outcome"], row["cause"] = "false", "wrong-scene"
                negative["false_hits"] += 1
            else:
                row["outcome"], row["cause"] = "unknown", "label-conflict"
        elif unknowns:
            row["outcome"], row["cause"] = "unknown", "unknown-label"
        else:
            row["outcome"], row["cause"] = "unknown", "unlabelled"
        adjudicated.append(row)

    latencies_fields, latencies_ms, misses = [], [], []
    ms_available = scale is not None and all(t is not None for t in times)
    for episode in episodes:
        if not (episode["complete"] and episode["eligible"]):
            continue
        lo, hi = episode["first_safe_field"], episode["last_acceptable_start_field"]
        for k, row in enumerate(sorted(episode["activations"], key=lambda r: r["start"])):
            f = row["start"]
            if k and retrigger_of.get(row["record_id"]) == "forbidden":
                row["outcome"], row["cause"] = "false", "forbidden-retrigger"
            elif f < lo:
                row["outcome"], row["cause"] = "false", "early"
            elif f <= hi:
                row["outcome"], row["cause"] = "correct", "timely" if not episode["recalled"] else "repeat"
                if not episode["recalled"]:
                    episode["recalled"] = True
                    episode["latency"] = f - lo
                    latencies_fields.append(f - lo)
                    if ms_available:
                        latencies_ms.append((times[f] - times[lo]) * scale)
            elif episode["recalled"]:
                row["outcome"], row["cause"] = "correct", "repeat"
            else:
                row["outcome"], row["cause"] = "false", "late"
        if not episode["recalled"]:
            misses.append(episode["episode_id"])

    # Stale activations after exit.
    stale = 0
    for row in adjudicated:
        f, scene = row["start"], row["scene_id"]
        if any(e["entry_field"] <= f < e["exit_field"] and e["scene_id"] == scene for e in episodes):
            continue
        before = [e for e in episodes if e["exit_field"] <= f and segment_of(e["exit_field"] - 1) == segment_of(f)]
        if before:
            latest = max(before, key=lambda e: (e["exit_field"], e["entry_field"]))
            if latest["scene_id"] == scene:
                stale += 1

    # Priority losses: hidden hits of the labelled scene beaten by another scene.
    losses = None
    if match["priority"]["model"] != "not-emulated":
        losses = 0
        scene_of = {rid: info["scene_id"] for rid, info in match["records"].items()}
        for hidden in match["priority"]["hidden"]:
            if not hidden["different_scene"]:
                continue
            hidden_scene = scene_of[hidden["hidden_record"]]
            for start, end in hidden["ranges"]:
                for p in range(start, end):
                    if any(e["entry_field"] <= p < e["exit_field"] and e["scene_id"] == hidden_scene
                           and e["complete"] for e in episodes):
                        losses += 1

    correct = sum(1 for r in adjudicated if r["outcome"] == "correct")
    false = [r for r in adjudicated if r["outcome"] == "false"]
    unknown = [r for r in adjudicated if r["outcome"] == "unknown"]
    excluded = [r for r in adjudicated if r["outcome"] == "excluded"]
    eligible = [e for e in episodes if e["eligible"] and e["complete"]]
    recalled = [e for e in eligible if e["recalled"]]
    causes = {}
    for r in false:
        causes[r["cause"]] = causes.get(r["cause"], 0) + 1
    distinct = sorted({(r["record_id"], r["cause"], r["episode_id"] or "") for r in false})
    complete_negatives = [n for n in negatives if n["complete"]]
    tested_negatives = [n for n in complete_negatives if n["tested"]]
    negative_ms = None
    if ms_available and tested_negatives:
        total = 0.0
        for n in tested_negatives:
            end = n["end_field"] if n["end_field"] < field_count else field_count - 1
            total += (times[end] - times[n["start_field"]]) * scale
        negative_ms = total
    hit_fields = set()
    for info in match["records"].values():
        for start, end in info["raw_hits"]:
            hit_fields.update(range(start, end))
    labelled = set()
    unknown_fields = set()
    for e in labels["episodes"]:
        labelled.update(range(e["entry_field"], e["exit_field"]))
    for n in labels["negatives"]:
        labelled.update(range(n["start_field"], n["end_field"]))
    for u in labels["unknown"]:
        unknown_fields.update(range(u["start_field"], u["end_field"]))
    unlabelled = set(range(field_count)) - labelled - unknown_fields
    header = capture.header
    basis = field_basis(header)
    result.update({
        "field_basis": basis,
        "labels": {"labeller": labels["labeller"], "reviewed_by": labels["reviewed_by"]},
        "episodes": {
            "total": len(episodes),
            "eligible_complete": len(eligible),
            "eligible_incomplete": sum(1 for e in episodes if e["eligible"] and not e["complete"]),
            "ineligible": sum(1 for e in episodes if not e["eligible"]),
            "missed": sorted(misses),
        },
        "timely_recall": ratio(len(recalled), len(eligible)),
        "precision": ratio(correct, correct + len(false)),
        "activations": {
            "total": len(adjudicated), "correct": correct, "false": len(false),
            "unknown": len(unknown), "excluded": len(excluded),
            "unknown_by_reason": _count(unknown, "cause"),
        },
        "false_activations": {
            "count": len(false), "by_cause": dict(sorted(causes.items())),
            "distinct_causes": len(distinct),
            "negative_episodes_tested": len(tested_negatives),
            "negative_episodes_with_false_activation": sum(1 for n in complete_negatives if n["false_hits"]),
            "negative_episodes_untested": len(complete_negatives) - len(tested_negatives),
            "negative_episodes_incomplete": len(negatives) - len(complete_negatives),
            "observed_negative_hours": None if negative_ms is None else round(negative_ms / 3600000.0, 9),
            "observed_negative_hours_status": "ok" if negative_ms is not None else "unavailable",
        },
        "latency": {
            "fields": stats(latencies_fields),
            "ms": stats(latencies_ms) if ms_available else dict(stats([]), status="unavailable",
                                                                  reason="timebase %s" % unit),
            "misses": len(misses),
            "fields_unit": basis["unit"],
        },
        "conflicts": {
            "multi_scene_fields": match["conflicts"]["fields"],
            "stale_activations_after_exit": stale,
            "priority_losses": losses if losses is not None else "not-evaluated",
            "wrong_plane_fields": match["counts"]["wrong_plane_fields"],
        },
        "coverage": {
            "title_id": header.get("title_id"), "revision_id": header.get("revision_id"),
            "conditions": header.get("conditions") or {},
            "representation": header.get("representation"),
            "fields": field_count,
            "field_unit": basis["unit"],
            "direct_hit_fields": len(hit_fields),
            "fields_without_direct_hit": field_count - len(hit_fields),
            # Retained colour (a scene's colour persisting after its trigger) is not modelled,
            # so the uncoloured count is unknown too, not "fields without a direct hit".
            "retained_colour_fields": "unavailable",
            "uncoloured_fields": "unavailable",
            "unknown_label_fields": len(unknown_fields),
            "unlabelled_fields": len(unlabelled),
        },
        "cost": cost(match),
        "adjudication": adjudicated,
    })
    return result


def _count(rows, key):
    out = {}
    for row in rows:
        out[row[key]] = out.get(row[key], 0) + 1
    return dict(sorted(out.items()))


def cost(match):
    """Distinct masks and keys and worst-case per-field work for the evaluated bank.

    Worst case for the reference replay: every distinct (target, plane, mask) is applied to
    every field, and every key is compared (linear lookup). Memory and timing are
    target-specific and not measured here.
    """
    evaluated = [row for row in match["bank"] if row.get("evaluated")]
    masks = {(row["target"], row["capture_plane"], row["mask_id"]) for row in evaluated}
    keys = {(row["target"], key) for row in evaluated for key in row["keys"]}
    return {
        "records": len(evaluated),
        "distinct_masks": len({m[2] for m in masks}),
        "distinct_target_plane_masks": len(masks),
        "distinct_keys": len(keys),
        "worst_case_mask_evaluations_per_field": len(masks),
        "worst_case_key_comparisons_per_field": sum(len(row["keys"]) for row in evaluated),
        "memory": "unavailable",
        "timing": "unavailable",
    }


def aggregate(reports, group_by=None):
    """Sum numerators and denominators across per-capture reports, optionally grouped by a
    coverage condition (e.g. ``"pricing"``) or ``"revision_id"``. Worst cases are kept."""
    groups = {}
    for report in reports:
        if report.get("status") != "ok":
            key = "not-evaluated"
        elif group_by is None:
            key = "all"
        elif group_by in ("revision_id", "title_id", "representation"):
            key = report["coverage"].get(group_by) or "unknown"
        else:
            key = report["coverage"]["conditions"].get(group_by, "unknown")
        groups.setdefault(key, []).append(report)
    out = {}
    for key, members in sorted(groups.items()):
        ok = [m for m in members if m.get("status") == "ok"]
        recall_n = sum(m["timely_recall"]["numerator"] for m in ok)
        recall_d = sum(m["timely_recall"]["denominator"] for m in ok)
        prec_n = sum(m["precision"]["numerator"] for m in ok)
        prec_d = sum(m["precision"]["denominator"] for m in ok)
        worst = [m["timely_recall"]["value"] for m in ok if m["timely_recall"]["value"] is not None]
        out[key] = {
            "captures": len(members), "captures_evaluated": len(ok),
            "timely_recall": ratio(recall_n, recall_d),
            "precision": ratio(prec_n, prec_d),
            "false_activations": sum(m["false_activations"]["count"] for m in ok),
            "unknown_activations": sum(m["activations"]["unknown"] for m in ok),
            "worst_capture_recall": min(worst) if worst else None,
        }
    return out
