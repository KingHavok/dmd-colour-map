"""Measure, rather than assume, how probe page bytes map to display pixels.

:func:`compare_packing` takes a text-dump capture (planes from decimal levels, so pixel order
is unambiguous) and a probe capture of the same run, and counts how many non-blank text
``lit`` planes occur exactly among the probe planes under each packing hypothesis:

* ``lsb0``: probe bytes already in the interchange layout (bit ``x % 8``);
* ``msb0``: bits mirrored within each byte (bit ``7 - x % 8``);
* ``lsb0-rows-reversed`` and ``msb0-rows-reversed``: the same with rows in reverse order.

The text dump is brightness-composited from several fields, so planes taken during
transitions are not expected to match any single probe page; only the comparison between
hypotheses is meaningful. Output is counts only: no pixel data.

:func:`estimate_timebase` fits probe time against text ticks by least squares over the
exactly matched pages, after rejecting chance matches on pages shown for a single shot.
"""
import math
from fractions import Fraction

from wpcmask import geometry as geo

HYPOTHESES = ("lsb0", "msb0", "lsb0-rows-reversed", "msb0-rows-reversed")


def _rows_reversed(plane):
    return b"".join(plane[16 * y:16 * y + 16] for y in range(31, -1, -1))


def transform(plane, hypothesis):
    if hypothesis.startswith("msb0"):
        plane = geo.reverse_bits(plane)
    if hypothesis.endswith("rows-reversed"):
        plane = _rows_reversed(plane)
    return plane


def compare_packing(text_capture, probe_capture, text_plane="lit", probe_planes=("page", "shadow")):
    blank = bytes(512)
    text_planes = [f.planes.get(text_plane) for f in text_capture.frames]
    nonblank = [p for p in text_planes if p is not None and p != blank]
    distinct_text = set(nonblank)
    result = {
        "text_frames": len(text_planes),
        "text_nonblank_frames": len(nonblank),
        "text_distinct_nonblank": len(distinct_text),
        "probe_frames": len(probe_capture.frames),
        "planes": {},
    }
    for pid in probe_planes:
        raw = [f.planes.get(pid) for f in probe_capture.frames]
        raw = [p for p in raw if p is not None]
        per = {"probe_planes": len(raw), "probe_distinct": len(set(raw)), "hypotheses": {}}
        matched_by = {}
        for hypothesis in HYPOTHESES:
            pool = set(transform(p, hypothesis) for p in raw)
            hits = [p for p in nonblank if p in pool]
            distinct_hits = set(hits)
            matched_by[hypothesis] = distinct_hits
            per["hypotheses"][hypothesis] = {
                "text_frames_matched": len(hits),
                "text_distinct_matched": len(distinct_hits),
            }
        for hypothesis in HYPOTHESES:
            others = set()
            for other in HYPOTHESES:
                if other != hypothesis:
                    others |= matched_by[other]
            per["hypotheses"][hypothesis]["distinct_matched_only_by_this"] = len(matched_by[hypothesis] - others)
        best = sorted(HYPOTHESES, key=lambda h: (-per["hypotheses"][h]["text_distinct_matched"], h))
        per["best"] = best[0]
        per["best_is_unique"] = (per["hypotheses"][best[0]]["text_distinct_matched"]
                                 > per["hypotheses"][best[1]]["text_distinct_matched"])
        result["planes"][pid] = per
    return result


# A text plane that matches a probe page shown for a single shot is treated as a chance match.
TIMEBASE_METHOD = "least-squares"
CHANCE_RULE = "single-shot-probe-run"
MIN_FIT_PAIRS = 2


def timebase_pairs(text_capture, probe_capture, text_plane="lit", probe_plane="page"):
    """Unambiguous ``(tick, emulated_us, run_shots)`` triples, in text-frame order.

    A pair needs a non-blank plane that occurs in exactly one text frame and in exactly one
    contiguous run of probe shots. ``emulated_us`` is the time of the first shot of that run
    and ``run_shots`` is the run's length in shots.
    """
    blank = bytes(512)
    runs = {}
    previous = None
    for index, frame in enumerate(probe_capture.frames):
        plane = frame.planes.get(probe_plane)
        if plane is not None:
            if plane != previous:
                runs.setdefault(plane, []).append([index, 0])
            runs[plane][-1][1] += 1
        previous = plane
    text_count = {}
    for frame in text_capture.frames:
        plane = frame.planes.get(text_plane)
        if plane is not None and plane != blank:
            text_count[plane] = text_count.get(plane, 0) + 1
    pairs = []
    for frame in text_capture.frames:
        plane = frame.planes.get(text_plane)
        if frame.t is None or text_count.get(plane) != 1 or len(runs.get(plane, ())) != 1:
            continue
        start, shots = runs[plane][0]
        if probe_capture.frames[start].t is None:
            continue
        pairs.append((frame.t, probe_capture.frames[start].t, shots))
    return pairs


def _least_squares(points):
    """Exact least-squares line ``u = offset + slope * t`` as Fractions, or None if undetermined."""
    n = len(points)
    if n < MIN_FIT_PAIRS:
        return None
    ts = [Fraction(t) for t, _ in points]
    us = [Fraction(u) for _, u in points]
    st, su = sum(ts), sum(us)
    dxx = n * sum(t * t for t in ts) - st * st
    if dxx == 0:
        return None
    dxy = n * sum(t * u for t, u in zip(ts, us)) - st * su
    slope = dxy / dxx
    return slope, (su - slope * st) / n


def _abs_stats(residuals):
    """Median, nearest-rank p95 and max of absolute residuals."""
    ordered = sorted(abs(r) for r in residuals)
    n = len(ordered)
    median = ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2.0
    return median, ordered[int(math.ceil(0.95 * n)) - 1], ordered[-1]


def estimate_timebase(text_capture, probe_capture, text_plane="lit", probe_plane="page"):
    """Estimate probe microseconds per text tick from exact plane matches (an estimate only).

    Candidate pairs come from :func:`timebase_pairs`. A pair whose probe run is a single shot
    is rejected as a chance match (``CHANCE_RULE``): a page shown for one scan that the text
    dump happens to repeat. The rule does not depend on the fit. The line is then fitted by
    least squares over all remaining pairs, and residuals are reported for them and for the
    rejected pairs against that line. With fewer than ``MIN_FIT_PAIRS`` remaining pairs, or
    all at one tick, nothing is fitted and ``status`` is ``too-few-pairs``. Counts only.

    ``pairs`` is the number of candidate pairs, as before; ``pairs_used`` plus
    ``pairs_rejected`` equals it. The rule also drops genuine pages shown for one scan, so
    ``pairs_rejected`` is an upper bound on chance matches, not a count of them; the rejected
    pairs' residual range shows how far off they were. Median is the true median; p95 is
    nearest rank.
    """
    pairs = timebase_pairs(text_capture, probe_capture, text_plane, probe_plane)
    used = [(t, u) for t, u, shots in pairs if shots > 1]
    rejected = [(t, u) for t, u, shots in pairs if shots <= 1]
    result = {"method": TIMEBASE_METHOD, "chance_rule": CHANCE_RULE, "status": "too-few-pairs",
              "pairs": len(pairs), "pairs_used": len(used), "pairs_rejected": len(rejected),
              "us_per_tick": None, "offset_us": None,
              "median_abs_residual_us": None, "p95_abs_residual_us": None,
              "max_abs_residual_us": None, "rms_residual_us": None,
              "rejected_min_abs_residual_us": None, "rejected_max_abs_residual_us": None}
    fit = _least_squares(used)
    if fit is None:
        return result
    slope, offset = fit

    def residuals(points):
        return [float(Fraction(u) - offset - slope * Fraction(t)) for t, u in points]

    kept = residuals(used)
    median, p95, largest = _abs_stats(kept)
    result.update({
        "status": "ok",
        "us_per_tick": round(float(slope), 3),
        "offset_us": round(float(offset), 1),
        "median_abs_residual_us": round(median, 1),
        "p95_abs_residual_us": round(p95, 1),
        "max_abs_residual_us": round(largest, 1),
        "rms_residual_us": round(math.sqrt(sum(r * r for r in kept) / len(kept)), 1),
    })
    if rejected:
        far = sorted(abs(r) for r in residuals(rejected))
        result["rejected_min_abs_residual_us"] = round(far[0], 1)
        result["rejected_max_abs_residual_us"] = round(far[-1], 1)
    return result
