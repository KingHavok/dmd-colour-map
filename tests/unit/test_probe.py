"""wpc-lab-probe/v1 adapter and the packing comparison, on original synthetic probe files."""
import os
import struct
import tempfile
import unittest

from wpcmask import capture
from wpcmask import geometry as geo
from wpcmask.capture import compare
from wpcmask.capture import pinmame_txt as txt
from wpcmask.capture import probe

PAGES = [geo.pack_pixels([(i * 9 % 128, i % 32), (0, 0)]) for i in range(5)]
SHOTS = [(1000 * (i + 1), 50000 + i, i % 16, 32, PAGES[i], PAGES[i]) for i in range(5)]
EVENTS = [(1500, 3, 1, 0, 0), (2500, 5, 7, 7, 0)]
GOOD = probe.render(SHOTS, EVENTS)


def parse(data):
    return probe.parse(data, "probe.bin")


class Layout(unittest.TestCase):
    def test_record_sizes(self):
        self.assertEqual(probe.SHOT.size, 1432)
        self.assertEqual(probe.EVENT.size, 24)
        self.assertEqual(len(GOOD), 16 + 1432 * 5 + 24 * 2)

    def test_round_trip(self):
        cap = parse(GOOD)
        self.assertEqual(cap.integrity["status"], "accepted", cap.integrity["counts"])
        self.assertEqual([f.t for f in cap.frames], [1000, 2000, 3000, 4000, 5000])
        self.assertEqual([f.planes["page"] for f in cap.frames], PAGES)
        self.assertEqual([f.planes["shadow"] for f in cap.frames], PAGES)
        self.assertEqual(cap.integrity["facts"]["event_kinds"], {"3": 1, "5": 1})
        self.assertEqual(cap.integrity["checks"]["exact-length"], "passed")
        self.assertEqual(cap.integrity["checks"]["lost-counters"], "passed")
        self.assertTrue(cap.header["repeats_preserved"])
        self.assertEqual(cap.header["timebase"]["unit"], "us")

    def test_capture_id_is_content_bound(self):
        import hashlib
        cap = parse(GOOD)
        self.assertEqual(cap.header["capture_id"], "sha256:" + hashlib.sha256(GOOD).hexdigest())
        self.assertEqual(cap.header["provenance"]["kind"], "emulated")
        changed = bytearray(GOOD)
        changed[16 + 1432 - 1] = 0x55
        self.assertNotEqual(parse(bytes(changed)).header["capture_id"], cap.header["capture_id"])

    def test_ram_is_ignored(self):
        data = bytearray(GOOD)
        data[16 + 1432 - 1] = 0xAA
        self.assertEqual(parse(bytes(data)).integrity["status"], "accepted")

    def test_file_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "probe.bin")
            with open(path, "wb") as handle:
                handle.write(GOOD)
            self.assertEqual(capture.detect_format(path), "wpc-lab-probe")
            self.assertEqual(len(capture.load(path).frames), 5)


class Integrity(unittest.TestCase):
    def assertRejected(self, data, code):
        cap = parse(data)
        self.assertEqual(cap.integrity["status"], "rejected")
        self.assertIn(code, cap.integrity["counts"]["issues_by_code"])
        return cap

    def test_exact_length(self):
        self.assertRejected(GOOD + b"\0", "length-mismatch")
        cap = self.assertRejected(GOOD[:-1], "length-mismatch")
        self.assertEqual(cap.integrity["checks"]["exact-length"], "failed")
        self.assertRejected(GOOD[:16 + 1432 * 2 + 100], "truncated-shots")
        self.assertRejected(GOOD[:10], "truncated-header")

    def test_lost_counters(self):
        self.assertRejected(probe.render(SHOTS, EVENTS, lost_shots=1), "lost-records")
        self.assertRejected(probe.render(SHOTS, EVENTS, lost_events=3), "lost-records")

    def test_capacity(self):
        header = struct.pack("<4I", 12001, 0, 0, 0)
        self.assertRejected(header, "over-capacity")

    def test_capacity_is_a_build_property(self):
        # Default: the previous lab's build. A larger build states its capacity.
        self.assertEqual(parse(GOOD).integrity["facts"]["capacity"], 12000)
        cap = probe.parse(GOOD, "probe.bin", capacity=262144)
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertEqual(cap.integrity["facts"]["capacity"], 262144)
        cap = probe.parse(GOOD, "probe.bin", capacity=4)
        self.assertEqual(cap.integrity["status"], "rejected")
        self.assertIn("over-capacity", cap.integrity["counts"]["issues_by_code"])
        for bad in (0, -1, True, "12000", None):
            with self.assertRaises(ValueError):
                probe.parse(GOOD, "probe.bin", capacity=bad)

    def test_at_capacity_is_a_warning(self):
        cap = probe.parse(GOOD, "probe.bin", capacity=5)
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertIn("at-capacity", cap.integrity["counts"]["issues_by_code"])
        self.assertNotIn("at-capacity", parse(GOOD).integrity["counts"]["issues_by_code"])

    def test_load_passes_capacity_to_probes_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "probe.bin")
            with open(path, "wb") as handle:
                handle.write(GOOD)
            self.assertEqual(capture.load(path, probe_capacity=4).integrity["status"], "rejected")
            self.assertEqual(capture.load(path, probe_capacity=262144).integrity["facts"]["capacity"], 262144)
            text = os.path.join(tmp, "x.txt")
            with open(text, "w") as handle:
                handle.write("0x00000001\n" + ("0" * 128 + "\n") * 32 + "\n")
            with self.assertRaises(ValueError):
                capture.load(text, probe_capacity=262144)

    def test_header_counts_must_match(self):
        self.assertRejected(probe.render(SHOTS, EVENTS, n_shots=6), "length-mismatch")
        self.assertRejected(probe.render(SHOTS, EVENTS, n_events=1), "length-mismatch")

    def test_bad_fields(self):
        shots = list(SHOTS)
        shots[2] = (3000, 50002, 16, 32, PAGES[2], PAGES[2])
        self.assertRejected(probe.render(shots, EVENTS), "bad-page")
        shots[2] = (3000, 50002, 2, 33, PAGES[2], PAGES[2])
        self.assertRejected(probe.render(shots, EVENTS), "bad-rows")
        shots[2] = (1500, 50002, 2, 32, PAGES[2], PAGES[2])
        self.assertRejected(probe.render(shots, EVENTS), "timestamp-backwards")

    def test_partial_shadow_is_an_incomplete_window(self):
        shots = list(SHOTS)
        shots[4] = (5000, 50004, 4, 12, PAGES[4], PAGES[4])
        cap = parse(probe.render(shots, EVENTS))
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertIsNone(cap.frames[4].planes["shadow"])
        self.assertEqual(cap.frames[4].planes["page"], PAGES[4])
        self.assertEqual(cap.integrity["incomplete_windows"][0]["kind"], "incomplete-shadow")
        self.assertEqual(cap.integrity["facts"]["shots_with_partial_shadow"], 1)

    def test_warnings(self):
        shots = list(SHOTS)
        shots[1] = (1000, 40000, 1, 32, PAGES[1], PAGES[1])
        cap = parse(probe.render(shots, [(10, 1, 0, 0, 0), (5, 1, 0, 0, 0)]))
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertEqual(cap.integrity["counts"]["issues_by_code"],
                         {"event-time-backwards": 1, "host-clock-backwards": 1, "repeated-timestamp": 1})


class PackingComparison(unittest.TestCase):
    """compare_packing must pick whichever packing the synthetic probe really used."""

    def make(self, bit_order, flip_rows=False):
        rows_by_frame = []
        probe_shots = []
        for i in range(6):
            pixels = {(3 + i, 1): 1, (100 - i, 30): 3, (i * 20 % 128, 9): 2}
            rows = [["0"] * 128 for _ in range(32)]
            for (x, y), level in pixels.items():
                rows[y][x] = str(level)
            rows_by_frame.append((10 * (i + 1), ["".join(r) for r in rows]))
            page = geo.pack_pixels(list(pixels), bit_order=bit_order)
            if flip_rows:
                page = b"".join(page[16 * y:16 * y + 16] for y in range(31, -1, -1))
            for repeat in range(3):
                us = 10000 * (i + 1) + 1000 * repeat
                probe_shots.append((us, us, 0, 32, page, page))
        text = txt.parse(txt.render(rows_by_frame).encode("ascii"), "t")
        return text, parse(probe.render(probe_shots))

    def test_detects_lsb0(self):
        result = compare.compare_packing(*self.make("lsb0"))
        self.assertEqual(result["planes"]["page"]["best"], "lsb0")
        self.assertTrue(result["planes"]["page"]["best_is_unique"])
        self.assertEqual(result["planes"]["page"]["hypotheses"]["lsb0"]["text_frames_matched"], 6)
        self.assertEqual(result["planes"]["page"]["hypotheses"]["msb0"]["text_frames_matched"], 0)

    def test_detects_msb0_and_row_order(self):
        self.assertEqual(compare.compare_packing(*self.make("msb0"))["planes"]["page"]["best"], "msb0")
        flipped = compare.compare_packing(*self.make("lsb0", flip_rows=True))
        self.assertEqual(flipped["planes"]["shadow"]["best"], "lsb0-rows-reversed")

    def test_timebase_estimate(self):
        estimate = compare.estimate_timebase(*self.make("lsb0"))
        self.assertEqual(estimate["pairs"], 6)
        self.assertEqual(estimate["us_per_tick"], 1000.0)
        self.assertEqual(estimate["max_abs_residual_us"], 0.0)
        empty = compare.estimate_timebase(*self.make("msb0"))
        self.assertEqual(empty["pairs"], 0)
        self.assertIsNone(empty["us_per_tick"])


if __name__ == "__main__":
    unittest.main()
