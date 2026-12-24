"""pinmame-dmd-txt/v1 adapter on original synthetic dumps generated here."""
import os
import tempfile
import unittest

from wpcmask import capture
from wpcmask import geometry as geo
from wpcmask.capture import pinmame_txt as txt


def levels(points):
    rows = [["0"] * 128 for _ in range(32)]
    for (x, y), level in points.items():
        rows[y][x] = str(level)
    return ["".join(r) for r in rows]


FRAMES = [
    (0x10, levels({(0, 0): 3, (127, 0): 1})),
    (0x20, levels({(7, 0): 2, (8, 0): 3, (0, 31): 1})),
    (0x30, levels({(127, 31): 3, (15, 5): 1, (16, 5): 2})),
]
GOOD = txt.render(FRAMES).encode("ascii")


def parse(data):
    return txt.parse(data, "dump.txt")


def codes(data):
    return parse(data).integrity["counts"]["issues_by_code"]


class Planes(unittest.TestCase):
    def test_round_trip_and_planes(self):
        cap = parse(GOOD)
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertEqual(len(cap.frames), 3)
        self.assertEqual([f.t for f in cap.frames], [0x10, 0x20, 0x30])
        first = cap.frames[0].planes
        self.assertEqual(first["lit"], geo.pack_pixels([(0, 0), (127, 0)]))
        self.assertEqual(first["bit0"], geo.pack_pixels([(0, 0), (127, 0)]))
        self.assertEqual(first["bit1"], geo.pack_pixels([(0, 0)]))
        second = cap.frames[1].planes
        self.assertEqual(second["lit"], geo.pack_pixels([(7, 0), (8, 0), (0, 31)]))
        self.assertEqual(second["bit0"], geo.pack_pixels([(8, 0), (0, 31)]))
        self.assertEqual(second["bit1"], geo.pack_pixels([(7, 0), (8, 0)]))
        third = cap.frames[2].planes
        self.assertEqual(third["lit"][511], 0x80)
        self.assertEqual(third["lit"][16 * 5 + 1], 0x80 | 0x00)
        self.assertEqual(third["lit"][16 * 5 + 2], 0x01)

    def test_header_describes_the_representation(self):
        cap = parse(GOOD)
        self.assertEqual(cap.header["representation"], "pinmame-dmd-txt/v1")
        self.assertFalse(cap.header["repeats_preserved"])
        self.assertEqual(cap.header["timebase"]["unit"], "opaque-tick")
        self.assertEqual(cap.plane_ids(), ["lit", "bit0", "bit1"])
        self.assertEqual(cap.integrity["checks"]["end-marker"], "not-applicable")
        self.assertEqual(cap.integrity["facts"]["levels_seen"], [0, 1, 2, 3])

    def test_levels_helper_inverts_planes(self):
        frame = parse(GOOD).frames[1].planes
        self.assertEqual(txt.planes_to_levels(frame["bit0"], frame["bit1"]), FRAMES[1][1])

    def test_file_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.txt")
            with open(path, "wb") as handle:
                handle.write(GOOD)
            self.assertEqual(capture.detect_format(path), "pinmame-dmd-txt")
            self.assertEqual(len(capture.load(path).frames), 3)

    def test_render_refuses_bad_frames(self):
        with self.assertRaises(ValueError):
            txt.render([(0, levels({})[:31])])
        with self.assertRaises(ValueError):
            txt.render([(1 << 32, levels({}))])


class Integrity(unittest.TestCase):
    def lines(self):
        return GOOD.split(b"\n")

    def rejoin(self, lines):
        return b"\n".join(lines)

    def assertRejected(self, data, code):
        cap = parse(data)
        self.assertEqual(cap.integrity["status"], "rejected")
        self.assertIn(code, cap.integrity["counts"]["issues_by_code"])

    def test_bad_tick_line(self):
        lines = self.lines()
        lines[34] = b"0x0000002"
        self.assertRejected(self.rejoin(lines), "bad-tick-line")
        lines[34] = b"20"
        self.assertRejected(self.rejoin(lines), "bad-tick-line")

    def test_row_length(self):
        lines = self.lines()
        lines[5] = lines[5][:-1]
        self.assertRejected(self.rejoin(lines), "bad-row-length")
        lines = self.lines()
        lines[5] = lines[5] + b"0"
        self.assertRejected(self.rejoin(lines), "bad-row-length")

    def test_row_characters(self):
        lines = self.lines()
        lines[5] = b"x" + lines[5][1:]
        self.assertRejected(self.rejoin(lines), "bad-row-chars")
        lines = self.lines()
        lines[5] = b" " + lines[5][1:]
        self.assertRejected(self.rejoin(lines), "bad-row-chars")
        self.assertRejected(GOOD.replace(b"\n", b"\r\n"), "carriage-return")
        self.assertRejected(GOOD.replace(b"0x00000010", b"0x0000001\xe9"), "non-ascii")

    def test_short_frame_mid_file(self):
        lines = self.lines()
        del lines[10]
        self.assertRejected(self.rejoin(lines), "short-frame")

    def test_missing_separator(self):
        lines = self.lines()
        lines[33] = lines[32]
        self.assertRejected(self.rejoin(lines), "missing-separator")

    def test_ticks_must_not_decrease(self):
        data = txt.render([FRAMES[1], FRAMES[0]]).encode("ascii")
        self.assertRejected(data, "timestamp-backwards")
        repeated = txt.render([FRAMES[0], (0x10, FRAMES[1][1])]).encode("ascii")
        cap = parse(repeated)
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertEqual(cap.integrity["counts"]["issues_by_code"], {"repeated-tick": 1})

    def test_truncated_last_frame_is_excluded_and_counted(self):
        frame_bytes = 11 + 32 * 129 + 1
        self.assertEqual(len(GOOD), 3 * frame_bytes)
        start = 2 * frame_bytes
        for length in (len(GOOD) - 2, len(GOOD) - 20, start + 11 + 129 * 10, start + 11, start + 5):
            with self.subTest(length=length):
                cap = parse(GOOD[:length])
                integrity = cap.integrity
                self.assertEqual(integrity["status"], "accepted", integrity["counts"])
                self.assertEqual(integrity["counts"]["incomplete_windows"], 1)
                self.assertEqual(integrity["incomplete_windows"][0]["kind"], "truncated-last-frame")
                self.assertEqual(integrity["incomplete_windows"][0]["position"], 2)
                self.assertEqual(len(cap.frames), 2)

    def test_missing_final_separator_is_a_warning(self):
        cap = parse(GOOD[:-1])
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertEqual(len(cap.frames), 3)
        self.assertEqual(cap.integrity["counts"]["issues_by_code"], {"missing-final-separator": 1})

    def test_warnings(self):
        repeat = txt.render([FRAMES[0], (0x11, FRAMES[0][1])]).encode("ascii")
        self.assertEqual(codes(repeat), {"unchanged-frame": 1})
        high = txt.render([(1, levels({(3, 3): 7}))]).encode("ascii")
        cap = parse(high)
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertEqual(codes(high), {"unexpected-level": 1})
        self.assertEqual(cap.frames[0].planes["bit1"], geo.pack_pixels([(3, 3)]))

    def test_empty(self):
        self.assertRejected(b"", "empty")

    def test_trailing_data_is_not_a_truncated_frame(self):
        frame_bytes = 11 + 32 * 129 + 1
        start = 2 * frame_bytes
        for junk in (b"hello", b"0y", b"0x12345678z", b"0x0000002g"):
            with self.subTest(junk=junk):
                self.assertRejected(GOOD + junk, "trailing-data")
        partial_row = GOOD[:start + 11 + 129 * 10] + b"12a"
        self.assertRejected(partial_row, "trailing-data")
        too_long = GOOD[:start + 11 + 129 * 10] + b"0" * 129
        self.assertRejected(too_long, "trailing-data")
        bad_complete_row = bytearray(GOOD[:start + 11 + 129 * 10])
        bad_complete_row[start + 11 + 129 * 3] = ord("x")
        self.assertRejected(bytes(bad_complete_row), "bad-row-chars")
        short_complete_row = GOOD[:start + 11] + b"0" * 127 + b"\n"
        self.assertRejected(short_complete_row, "bad-row-length")
        for prefix in (b"0", b"0x", b"0x0000", b"0x0000004"):
            with self.subTest(prefix=prefix):
                cap = parse(GOOD + prefix)
                self.assertEqual(cap.integrity["status"], "accepted")
                self.assertEqual(cap.integrity["counts"]["issues_by_code"], {"truncated-last-frame": 1})
        with_newline = parse(GOOD + b"hello\n")
        self.assertIn("bad-tick-line", with_newline.integrity["counts"]["issues_by_code"])


class Identity(unittest.TestCase):
    def test_capture_id_is_content_bound_and_kind_is_the_format_default(self):
        import hashlib
        cap = parse(GOOD)
        self.assertEqual(cap.header["capture_id"], "sha256:" + hashlib.sha256(GOOD).hexdigest())
        self.assertEqual(cap.header["source"]["sha256"], hashlib.sha256(GOOD).hexdigest())
        self.assertEqual(cap.header["provenance"]["kind"], "emulated")
        self.assertEqual(cap.header["provenance"]["kind_basis"], "format-default")
        for key in ("title_id", "revision_id", "romset_id"):
            self.assertNotIn(key, cap.header)
        other = txt.parse(GOOD[:-1], "dump.txt")
        self.assertNotEqual(other.header["capture_id"], cap.header["capture_id"])
        self.assertEqual(txt.parse(GOOD, "dump.txt", capture_id="named").header["capture_id"], "named")


if __name__ == "__main__":
    unittest.main()
