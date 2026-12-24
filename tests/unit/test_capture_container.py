"""wpc-capture/0.1 container: round trip, gaps and every integrity failure."""
import json
import os
import tempfile
import unittest

from wpcmask import capture
from wpcmask.capture import container, pinmame_txt
from tests.synthetic import factory as fx
from tests.unit import minischema

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PLANES = [fx.plane([(i, i % 32)]) for i in range(6)]


def lines_of(text):
    return text.split("\n")[:-1]


def join(lines):
    return "\n".join(lines) + "\n"


def edit_frame(text, index, mutate):
    """Return container text with frame ``index`` re-serialised after ``mutate(obj)``."""
    lines = lines_of(text)
    obj = json.loads(lines[1 + index])
    mutate(obj)
    lines[1 + index] = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    return join(lines)


def issues(text):
    return container.read_text(text, "t").integrity


class RoundTrip(unittest.TestCase):
    def test_round_trip(self):
        cap = fx.capture(PLANES)
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertEqual(cap.integrity["segments"], [[0, 6]])
        self.assertEqual([f.planes["binary"] for f in cap.frames], PLANES)
        self.assertEqual([f.t for f in cap.frames], [1000, 1100, 1200, 1300, 1400, 1500])
        self.assertEqual(cap.integrity["checks"], {"digest": "passed", "end-marker": "passed",
                                                   "frame-count": "passed"})
        self.assertEqual(cap.header["revision_id"], "fixture-v1")

    def test_rendering_is_deterministic_and_reserialises(self):
        text = fx.capture_text(PLANES)
        self.assertEqual(text, fx.capture_text(PLANES))
        self.assertEqual(container.capture_to_text(container.read_text(text)), text)
        self.assertTrue(text.endswith("\n"))
        self.assertNotIn("\r", text)

    def test_file_reader_and_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "c.jsonl")
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(fx.capture_text(PLANES))
            self.assertEqual(capture.detect_format(path), "wpc-capture")
            cap = capture.load(path)
            self.assertEqual(cap.integrity["source"], "c.jsonl")
            self.assertEqual(len(cap.frames), 6)
            with self.assertRaises(ValueError):
                capture.load(path, "mystery")


class Gaps(unittest.TestCase):
    def test_sequence_gap_is_a_segment_boundary(self):
        cap = fx.capture(PLANES, seqs=[0, 1, 2, 7, 8, 9])
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertEqual(cap.integrity["segments"], [[0, 3], [3, 6]])
        self.assertEqual(cap.integrity["gaps"], [{"before_position": 3, "kind": "seq-gap", "missing": 4,
                                                  "reason": None}])

    def test_declared_gap(self):
        cap = fx.capture(PLANES, gaps_before=[2, 5])
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertEqual(cap.integrity["segments"], [[0, 2], [2, 5], [5, 6]])
        self.assertEqual([g["kind"] for g in cap.integrity["gaps"]], ["declared-gap", "declared-gap"])
        self.assertEqual(container.capture_to_text(cap), fx.capture_text(PLANES, gaps_before=[2, 5]))

    def test_null_plane_is_an_incomplete_window(self):
        fields = [{"a": p, "b": p} for p in PLANES]
        fields[4] = {"a": PLANES[4], "b": None}
        cap = fx.capture(fields, plane_ids=("a", "b"))
        self.assertEqual(cap.integrity["status"], "accepted")
        self.assertEqual(cap.integrity["incomplete_windows"],
                         [{"kind": "plane-unavailable", "position": 4, "plane": "b", "note": "plane recorded as null"}])
        self.assertIsNone(cap.frames[4].planes["b"])


class Corruption(unittest.TestCase):
    def assertRejected(self, text, code):
        integrity = issues(text)
        self.assertEqual(integrity["status"], "rejected")
        self.assertIn(code, integrity["counts"]["issues_by_code"], integrity["counts"])

    def setUp(self):
        self.text = fx.capture_text(PLANES)
        self.lines = lines_of(self.text)

    def test_digest_mismatch(self):
        tampered = self.text.replace('"t":1100', '"t":1101')
        self.assertRejected(tampered, "digest-mismatch")
        integrity = issues(tampered)
        self.assertEqual(integrity["rejected_windows"], [{"code": "digest-mismatch", "where": "line 8"}])
        self.assertEqual(integrity["counts"]["rejected_windows"], 1)

    def test_plane_bit_flip_is_caught_by_digest(self):
        line = self.lines[2]
        index = line.index('"binary":"') + 10
        flipped = line[:index] + ("1" if line[index] == "0" else "0") + line[index + 1:]
        self.assertRejected(join(self.lines[:2] + [flipped] + self.lines[3:]), "digest-mismatch")

    def test_header_tamper(self):
        self.assertRejected(self.text.replace('"unit":"ms"', '"unit":"us"'), "header-digest-mismatch")

    def test_missing_end_marker(self):
        self.assertRejected(join(self.lines[:-1]), "missing-end-marker")

    def test_truncated_last_line(self):
        self.assertRejected("\n".join(self.lines[:-2]) + "\n" + self.lines[-2][:40], "truncated-last-line")

    def test_missing_final_newline(self):
        self.assertRejected(self.text[:-1], "missing-final-newline")

    def test_dropped_frame(self):
        self.assertRejected(join(self.lines[:3] + self.lines[4:]), "digest-mismatch")

    def test_frame_count_mismatch(self):
        end = json.loads(self.lines[-1])
        end["frames"] = 5
        self.assertRejected(join(self.lines[:-1] + [json.dumps(end, sort_keys=True, separators=(",", ":"))]),
                            "frame-count-mismatch")

    def test_gap_count_mismatch(self):
        end = json.loads(self.lines[-1])
        end["gaps"] = 1
        self.assertRejected(join(self.lines[:-1] + [json.dumps(end, sort_keys=True, separators=(",", ":"))]),
                            "gap-count-mismatch")

    def test_content_after_end(self):
        self.assertRejected(self.text + self.lines[1] + "\n", "content-after-end")

    def test_bad_json(self):
        self.assertRejected(join(self.lines[:2] + ["{not json"] + self.lines[2:]), "bad-json")

    def test_bad_plane_length_and_chars(self):
        self.assertRejected(edit_frame(self.text, 0, lambda o: o["planes"].update(binary=o["planes"]["binary"][:-2])),
                            "bad-plane-length")
        self.assertRejected(edit_frame(self.text, 0, lambda o: o["planes"].update(binary="A" * 1024)),
                            "bad-plane-chars")
        self.assertRejected(edit_frame(self.text, 0, lambda o: o["planes"].update(binary="g" * 1024)),
                            "bad-plane-chars")

    def test_planes_must_match_header(self):
        self.assertRejected(edit_frame(self.text, 1, lambda o: o["planes"].update(extra=None)), "bad-frame-planes")

    def test_sequence_must_increase(self):
        self.assertRejected(fx.capture_text(PLANES, seqs=[0, 1, 1, 2, 3, 4]), "seq-not-increasing")
        self.assertRejected(fx.capture_text(PLANES, seqs=[0, 1, 5, 4, 6, 7]), "seq-not-increasing")
        self.assertRejected(edit_frame(self.text, 0, lambda o: o.update(seq=-1)), "bad-seq")
        self.assertRejected(edit_frame(self.text, 0, lambda o: o.update(seq=True)), "bad-seq")

    def test_timestamps_must_not_decrease(self):
        self.assertRejected(fx.capture_text(PLANES, times=[0, 10, 20, 15, 30, 40]), "timestamp-backwards")
        self.assertEqual(issues(fx.capture_text(PLANES, times=[0, 10, 10, 20, 30, 40]))["status"], "accepted")
        self.assertRejected(edit_frame(self.text, 2, lambda o: o.update(t=None)), "missing-timestamp")
        self.assertRejected(edit_frame(self.text, 2, lambda o: o.update(t=1.5)), "bad-timestamp")
        self.assertEqual(issues(fx.capture_text(PLANES, unit="none"))["status"], "accepted")

    def test_header_problems(self):
        header = json.loads(self.lines[0])
        for change, code in ((dict(schema="wpc-capture/0.2"), "unknown-schema"),
                             (dict(colour="red"), "header-unknown-key"),
                             (dict(width=192), "bad-dimensions"),
                             (dict(plane_encoding="hex-msb0"), "unknown-plane-encoding"),
                             (dict(timebase={"unit": "seconds", "note": ""}), "bad-timebase"),
                             (dict(planes=[{"id": "x"}, {"id": "x"}]), "bad-planes"),
                             (dict(repeats_preserved="yes"), "bad-header"),
                             (dict(type="frame"), "missing-header")):
            with self.subTest(change=change):
                bad = dict(header, **change)
                text = join([json.dumps(bad, sort_keys=True, separators=(",", ":"))] + self.lines[1:])
                self.assertRejected(text, code)
        missing = dict(header)
        del missing["timebase"]
        self.assertRejected(join([json.dumps(missing)] + self.lines[1:]), "header-missing-key")

    def test_line_endings_and_encoding(self):
        self.assertRejected(self.text.replace("\n", "\r\n"), "carriage-return")
        self.assertRejected("", "empty")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "c.jsonl")
            with open(path, "wb") as handle:
                handle.write(b"{\xff}\n")
            self.assertEqual(container.read(path).integrity["counts"]["issues_by_code"], {"not-utf8": 1})

    def test_unknown_line_type_and_bad_gap(self):
        self.assertRejected(join(self.lines[:2] + ['{"type":"comment"}'] + self.lines[2:]), "unknown-line-type")
        self.assertRejected(join(self.lines[:2] + ['{"type":"gap"}'] + self.lines[2:]), "bad-gap")



def _reseal(header, frame_lines):
    """Container text for ``header`` (dict) and raw frame lines, with a correct end marker."""
    import hashlib
    head = json.dumps(header, sort_keys=True, separators=(",", ":"))
    body = "".join(line + "\n" for line in frame_lines)
    end = {"type": "end", "frames": len(frame_lines), "gaps": 0,
           "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
           "header_sha256": hashlib.sha256((head + "\n").encode("utf-8")).hexdigest()}
    return head + "\n" + body + json.dumps(end, sort_keys=True, separators=(",", ":")) + "\n"


class HeaderTypes(unittest.TestCase):
    """Every header type the schema constrains is checked by the reader (fatal ``bad-header``)."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "schemas", "capture-container.schema.json"), encoding="utf-8") as handle:
            cls.schema = json.load(handle)
        text = fx.capture_text(PLANES[:2])
        cls.header = json.loads(text.split("\n")[0])
        cls.frames = text.split("\n")[1:3]

    def header_schema_errors(self, header):
        return minischema.errors(header, {"$ref": "#/$defs/header", "$defs": self.schema["$defs"]})

    def test_schema_negative_cases_are_rejected_by_the_reader(self):
        cases = [
            dict(revision_id=["fixture-v1"]), dict(capture_id=7), dict(capture_id=""), dict(title_id=""),
            dict(title_id=3), dict(romset_id=5), dict(representation=None), dict(conditions={"pricing": 1}),
            dict(conditions=["coin"]), dict(source="x"), dict(provenance=[]), dict(conversions=[1]),
            dict(conversions={}), dict(timebase={"unit": "ms", "note": 5}),
            dict(planes=[{"id": "binary", "description": 5}]), dict(provenance={"kind": "imagined"}),
            dict(revision_id="Twilight Zone 9.2"), dict(revision_id="twilight-zone@9.2~"),
            dict(revision_id="twilight-zone@9.2\n"),
        ]
        for change in cases:
            with self.subTest(change=change):
                header = dict(self.header, **change)
                self.assertNotEqual(self.header_schema_errors(header), [])
                integrity = container.read_text(_reseal(header, self.frames), "t").integrity
                self.assertEqual(integrity["status"], "rejected")
                self.assertIn("bad-header", integrity["counts"]["issues_by_code"])

    def test_valid_header_passes_both(self):
        header = dict(self.header, title_id="fixture", romset_id="pinmame:fixture", conditions={"pricing": "coin"})
        self.assertEqual(self.header_schema_errors(header), [])
        self.assertEqual(container.read_text(_reseal(header, self.frames)).integrity["status"], "accepted")
        for revision in ("twilight-zone@9.2", "some-title@1.0~st_10", "fixture-v2"):
            with self.subTest(revision=revision):
                header = dict(self.header, revision_id=revision)
                self.assertEqual(self.header_schema_errors(header), [])
                self.assertEqual(container.read_text(_reseal(header, self.frames)).integrity["status"], "accepted")

    def test_content_bound_id_and_kind(self):
        bound = dict(self.header, capture_id="sha256:" + "ab" * 32, source={"sha256": "ab" * 32})
        self.assertEqual(container.read_text(_reseal(bound, self.frames)).integrity["status"], "accepted")
        for change in (dict(capture_id="sha256:" + "ab" * 32, source={"sha256": "cd" * 32}),
                       dict(capture_id="sha256:" + "ab" * 32), dict(provenance={"kind": "imagined"})):
            with self.subTest(change=change):
                integrity = container.read_text(_reseal(dict(self.header, **change), self.frames)).integrity
                self.assertIn("bad-header", integrity["counts"]["issues_by_code"])

    def test_plane_with_trailing_newline_is_rejected_not_a_crash(self):
        frame = json.loads(self.frames[0])
        frame["planes"]["binary"] = frame["planes"]["binary"][:-1] + "\n"
        lines = [json.dumps(frame, sort_keys=True, separators=(",", ":")), self.frames[1]]
        integrity = container.read_text(_reseal(self.header, lines)).integrity
        self.assertEqual(integrity["status"], "rejected")
        self.assertIn("bad-plane-chars", integrity["counts"]["issues_by_code"])


class Conversion(unittest.TestCase):
    def rows(self, x):
        rows = ["0" * 128] * 32
        rows[0] = "0" * x + "1" + "0" * (127 - x)
        return rows

    def test_truncated_source_frame_survives_conversion(self):
        dump = pinmame_txt.render([(1, self.rows(0)), (2, self.rows(1)), (3, self.rows(2))]).encode("ascii")
        source = pinmame_txt.parse(dump[:-200], "trunc.txt")
        self.assertEqual(source.integrity["counts"]["incomplete_windows"], 1)
        text = container.capture_to_text(source)
        header = json.loads(text.split("\n")[0])
        info = header["provenance"]["source_integrity"]
        self.assertEqual((info["reader"], info["frames"], info["excluded"]), ("pinmame-dmd-txt/v1", 2, 1))
        self.assertEqual(info["windows_not_in_frames"][0]["kind"], "truncated-last-frame")
        converted = container.read_text(text)
        self.assertEqual(converted.integrity["status"], "accepted")
        self.assertEqual(len(converted.frames), 2)
        self.assertEqual(converted.integrity["counts"]["incomplete_windows"], 1)
        self.assertEqual(converted.integrity["incomplete_windows"][0]["kind"], "truncated-last-frame")
        self.assertEqual(converted.integrity["incomplete_windows"][0]["position"], 2)
        self.assertEqual(converted.header["capture_id"], source.header["capture_id"])
        # Re-converting a container keeps the record and adds nothing new.
        self.assertEqual(container.capture_to_text(converted), text)

    def test_clean_source_records_an_empty_exclusion_list(self):
        source = pinmame_txt.parse(pinmame_txt.render([(1, self.rows(0))]).encode("ascii"), "clean.txt")
        converted = container.read_text(container.capture_to_text(source))
        self.assertEqual(converted.integrity["counts"]["incomplete_windows"], 0)
        self.assertEqual(converted.header["provenance"]["source_integrity"]["windows_not_in_frames"], [])


if __name__ == "__main__":
    unittest.main()
