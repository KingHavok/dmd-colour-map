"""Timebase estimate (KD-12): least squares after rejecting chance matches, on synthetic captures only.

Every capture here is built from scratch: one distinct lit dot per page, probe shots 8192 µs
apart, text ticks in milliseconds. The true line is ``emulated_us = 1000 * tick + 5000``.
"""
import math
import os
import shutil
import tempfile
import unittest

from wpcmask import geometry as geo
from wpcmask.capture import compare
from wpcmask.capture import pinmame_txt as txt
from wpcmask.capture import probe
from tests.synthetic.test_milestone1_exit import run

SHOT_US = 8192
SLOPE, OFFSET = 1000, 5000
# Signs orthogonal to both 1 and the page index over eight pages: least squares recovers the
# true line exactly, while a line through the first and last pairs does not.
SIGNS = (1, -1, -1, 1, -1, 1, 1, -1)


def pixels(k):
    return [(k % 128, k // 128 + 1)]


def genuine(ticks, jitter_us=0, shots=3):
    """Pages held for ``shots`` probe shots, first shot at the true line plus a jitter pattern."""
    return [(tick, SLOPE * tick + OFFSET + jitter_us * SIGNS[j % len(SIGNS)], shots)
            for j, tick in enumerate(ticks)]


def chance(page, lag_ms, after_us=24000):
    """A page shown for one shot ``after_us`` after ``page`` starts, dumped ``lag_ms`` off the line."""
    tick, first_us, _ = page
    us = first_us + after_us
    return ((us - OFFSET) // SLOPE + lag_ms, us, 1)


def render(pages, text_only=(), probe_only=()):
    """Text-dump and probe bytes. ``pages``: (tick, first_us, shots) for each page in both
    captures; ``text_only`` ticks and ``probe_only`` shot times add pages seen in one only."""
    shots, frames = [], []
    k = 0
    for tick, first_us, count in pages:
        plane = geo.pack_pixels(pixels(k))
        shots.extend((first_us + SHOT_US * i, 0, 0, 32, plane, plane) for i in range(count))
        frames.append((tick, k))
        k += 1
    for tick in text_only:
        frames.append((tick, k))
        k += 1
    for first_us in probe_only:
        plane = geo.pack_pixels(pixels(k))
        shots.append((first_us, 0, 0, 32, plane, plane))
        k += 1
    shots.sort(key=lambda shot: shot[0])
    text_frames = []
    for tick, page in sorted(frames):
        rows = [["0"] * 128 for _ in range(32)]
        for x, y in pixels(page):
            rows[y][x] = "3"
        text_frames.append((tick, ["".join(r) for r in rows]))
    return txt.render(text_frames).encode("ascii"), probe.render(shots)


def build(pages, text_only=(), probe_only=()):
    text_bytes, probe_bytes = render(pages, text_only, probe_only)
    text = txt.parse(text_bytes, "t")
    probe_capture = probe.parse(probe_bytes, "probe.bin")
    assert text.accepted and probe_capture.accepted
    return text, probe_capture


TICKS = [1000 + 40 * j for j in range(8)]


class CleanPairs(unittest.TestCase):
    def test_exact_line(self):
        estimate = compare.estimate_timebase(*build(genuine(TICKS)))
        self.assertEqual(estimate["status"], "ok")
        self.assertEqual((estimate["pairs"], estimate["pairs_used"], estimate["pairs_rejected"]), (8, 8, 0))
        self.assertEqual((estimate["us_per_tick"], estimate["offset_us"]), (1000.0, 5000.0))
        for field in ("median_abs_residual_us", "p95_abs_residual_us", "max_abs_residual_us", "rms_residual_us"):
            self.assertEqual(estimate[field], 0.0, field)
        self.assertIsNone(estimate["rejected_min_abs_residual_us"])
        self.assertIsNone(estimate["rejected_max_abs_residual_us"])
        self.assertEqual((estimate["method"], estimate["chance_rule"]), ("least-squares", "single-shot-probe-run"))

    def test_fit_uses_every_pair_not_the_end_points(self):
        text, probe_capture = build(genuine(TICKS, jitter_us=4000))
        estimate = compare.estimate_timebase(text, probe_capture)
        self.assertEqual((estimate["us_per_tick"], estimate["offset_us"]), (1000.0, 5000.0))
        for field in ("median_abs_residual_us", "p95_abs_residual_us", "max_abs_residual_us", "rms_residual_us"):
            self.assertEqual(estimate[field], 4000.0, field)
        (t0, u0, _), (t1, u1, _) = compare.timebase_pairs(text, probe_capture)[::7]
        self.assertAlmostEqual((u1 - u0) / float(t1 - t0), 1000 - 8000 / 280.0)

    def test_residual_statistics(self):
        # Offsets of 0, 0, 0, +8 ms and -8 ms from the true line on five pages 40 ticks apart.
        # By hand: slope 1000 - 320000 / 16000 = 980, line through (1080, 1085000), so the
        # residuals are -1600, -800, 0, +8800 and -6400 µs.
        pages = genuine(TICKS[:5])
        pages[3] = (pages[3][0], pages[3][1] + 8000, 3)
        pages[4] = (pages[4][0], pages[4][1] - 8000, 3)
        estimate = compare.estimate_timebase(*build(pages))
        self.assertEqual((estimate["status"], estimate["pairs_used"]), ("ok", 5))
        self.assertEqual((estimate["us_per_tick"], estimate["offset_us"]), (980.0, 26600.0))
        self.assertEqual(estimate["median_abs_residual_us"], 1600.0)
        self.assertEqual(estimate["p95_abs_residual_us"], 8800.0)
        self.assertEqual(estimate["max_abs_residual_us"], 8800.0)
        self.assertEqual(estimate["rms_residual_us"], round(math.sqrt(121600000 / 5.0), 1))


class ChancePairs(unittest.TestCase):
    def setUp(self):
        pages = genuine(TICKS, jitter_us=4000)
        # Chance pairs at both ends of the text dump, and one in the middle.
        chances = [chance(pages[0], -300), chance(pages[3], 450), chance(pages[7], 300)]
        self.text, self.probe = build(pages + chances)

    def test_injected_pairs_would_bend_an_end_point_line(self):
        pairs = compare.timebase_pairs(self.text, self.probe)
        self.assertEqual(len(pairs), 11)
        self.assertEqual((pairs[0][2], pairs[-1][2]), (1, 1))
        (t0, u0, _), (t1, u1, _) = pairs[0], pairs[-1]
        self.assertGreater(abs((u1 - u0) / float(t1 - t0) - 1000), 100)

    def test_chance_pairs_are_rejected_and_reported(self):
        estimate = compare.estimate_timebase(self.text, self.probe)
        self.assertEqual(estimate["status"], "ok")
        self.assertEqual((estimate["pairs"], estimate["pairs_used"], estimate["pairs_rejected"]), (11, 8, 3))
        self.assertEqual((estimate["us_per_tick"], estimate["offset_us"]), (1000.0, 5000.0))
        self.assertEqual(estimate["max_abs_residual_us"], 4000.0)
        self.assertEqual(estimate["rejected_min_abs_residual_us"], 300000.0)
        self.assertEqual(estimate["rejected_max_abs_residual_us"], 450000.0)

    def test_genuine_single_shot_pages_are_also_rejected(self):
        # Known limit: a page shown for one scan and dumped on time is dropped too, so
        # pairs_rejected bounds the chance matches from above; the residual range tells them apart.
        pages = genuine(TICKS, jitter_us=4000)
        on_time = chance(pages[2], 0)
        estimate = compare.estimate_timebase(*build(pages + [on_time, chance(pages[5], 300)]))
        self.assertEqual((estimate["pairs_used"], estimate["pairs_rejected"]), (8, 2))
        self.assertEqual((estimate["us_per_tick"], estimate["offset_us"]), (1000.0, 5000.0))
        self.assertEqual(estimate["rejected_min_abs_residual_us"], 0.0)
        self.assertEqual(estimate["rejected_max_abs_residual_us"], 300000.0)

    def test_two_shot_runs_are_kept(self):
        pages = genuine(TICKS, shots=2)
        estimate = compare.estimate_timebase(*build(pages))
        self.assertEqual((estimate["pairs_used"], estimate["pairs_rejected"]), (8, 0))

    def test_cli_reports_the_new_fields(self):
        tmp = tempfile.mkdtemp()
        try:
            pages = genuine(TICKS)
            text_path, probe_path = os.path.join(tmp, "run.txt"), os.path.join(tmp, "probe.bin")
            for path, body in zip((text_path, probe_path), render(pages + [chance(pages[2], 200)])):
                with open(path, "wb") as handle:
                    handle.write(body)
            code, data, _ = run("capture", "compare-packing", text_path, probe_path)
        finally:
            shutil.rmtree(tmp)
        self.assertEqual(code, 0)
        estimate = data["timebase_estimate"]
        self.assertEqual((estimate["pairs"], estimate["pairs_used"], estimate["pairs_rejected"]), (9, 8, 1))
        self.assertEqual((estimate["us_per_tick"], estimate["max_abs_residual_us"]), (1000.0, 0.0))
        self.assertEqual(estimate["rejected_max_abs_residual_us"], 200000.0)


class TooFewPairs(unittest.TestCase):
    def assert_unfitted(self, estimate):
        self.assertEqual(estimate["status"], "too-few-pairs")
        for field in ("us_per_tick", "offset_us", "median_abs_residual_us", "p95_abs_residual_us",
                      "max_abs_residual_us", "rms_residual_us", "rejected_min_abs_residual_us",
                      "rejected_max_abs_residual_us"):
            self.assertIsNone(estimate[field], field)

    def test_no_matches(self):
        estimate = compare.estimate_timebase(*build([], text_only=[100, 200], probe_only=[50000, 90000]))
        self.assert_unfitted(estimate)
        self.assertEqual((estimate["pairs"], estimate["pairs_used"], estimate["pairs_rejected"]), (0, 0, 0))

    def test_one_reliable_pair_and_chance_pairs(self):
        page = genuine(TICKS[:1])[0]
        estimate = compare.estimate_timebase(*build([page, chance(page, 250), chance(page, -250, 30000)]))
        self.assert_unfitted(estimate)
        self.assertEqual((estimate["pairs"], estimate["pairs_used"], estimate["pairs_rejected"]), (3, 1, 2))

    def test_only_chance_pairs(self):
        pages = [(tick, SLOPE * tick + OFFSET, 1) for tick in TICKS]
        estimate = compare.estimate_timebase(*build(pages))
        self.assert_unfitted(estimate)
        self.assertEqual((estimate["pairs"], estimate["pairs_used"], estimate["pairs_rejected"]), (8, 0, 8))

    def test_two_reliable_pairs_are_enough(self):
        estimate = compare.estimate_timebase(*build(genuine(TICKS[:2])))
        self.assertEqual((estimate["status"], estimate["pairs_used"], estimate["us_per_tick"]), ("ok", 2, 1000.0))

    def test_one_tick_is_undetermined(self):
        self.assertIsNone(compare._least_squares([(7, 1000), (7, 9000)]))
        self.assertIsNone(compare._least_squares([(7, 1000)]))


class Candidates(unittest.TestCase):
    def test_ambiguous_matches_are_not_candidates(self):
        a, b = geo.pack_pixels(pixels(0)), geo.pack_pixels(pixels(1))
        # Page a is shown in two separate runs; page b once, for three shots.
        shots = [(SHOT_US * (i + 1), 0, 0, 32, plane, plane) for i, plane in enumerate([a, a, b, b, b, a, a])]
        rows_a = [["0"] * 128 for _ in range(32)]
        rows_a[1][0] = "2"
        rows_b = [["0"] * 128 for _ in range(32)]
        rows_b[1][1] = "2"
        blank = ["0" * 128] * 32
        text_frames = [(3, blank), (10, ["".join(r) for r in rows_a]), (20, ["".join(r) for r in rows_b]),
                       (30, ["".join(r) for r in rows_b])]
        text = txt.parse(txt.render(text_frames).encode("ascii"), "t")
        probe_capture = probe.parse(probe.render(shots), "probe.bin")
        self.assertEqual(compare.timebase_pairs(text, probe_capture), [])
        text_frames.pop()
        text = txt.parse(txt.render(text_frames).encode("ascii"), "t")
        self.assertEqual(compare.timebase_pairs(text, probe_capture), [(20, 3 * SHOT_US, 3)])


if __name__ == "__main__":
    unittest.main()
