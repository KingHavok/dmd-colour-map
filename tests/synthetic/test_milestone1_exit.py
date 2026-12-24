"""Milestone 1 exit tests, end to end through ``python3 -m wpcmask`` (BRIEF section 9).

Example, orientation, edge, gap, corruption, conflict, false-match and unknown-revision, each
on original synthetic files written to a temporary directory.
"""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest

from wpcmask import cli, jsonio
from tests.synthetic import factory as fx

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HANDOVER_FIXTURE = os.path.join(ROOT, "tests", "handover", "fixture.json")
BOTH = fx.plane([(0, 0), (7, 0)])
CORNER = fx.plane([(0, 0), (7, 0), (127, 31)])
BLANK = fx.plane()
WIDE = {"width": 128, "height": 32, "keep_spans": [[0, 0, 1], [0, 7, 8], [31, 127, 128]]}


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    text = out.getvalue()
    try:
        data = json.loads(text)
    except ValueError:
        data = text
    return code, data, err.getvalue()


class ExitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, name, obj):
        path = os.path.join(self.tmp, name)
        if isinstance(obj, str):
            jsonio.write_text(path, obj)
        else:
            jsonio.write_json(path, obj)
        return path

    def test_example(self):
        for first, key in ((0x81, "f688171d"), (0xff, "f688171d"), (0x01, "a2d8ae50"), (0x80, "e6facc35"),
                           (0x00, "b2aa7578")):
            code, data, _ = run("key", "--mask", HANDOVER_FIXTURE, "--field-hex", fx.first_byte(first).hex())
            self.assertEqual(code, 0)
            self.assertEqual(data["key"], key)
        code, data, _ = run("record", "validate", HANDOVER_FIXTURE)
        self.assertEqual((code, data["status"]), (0, "valid"))

    def test_orientation(self):
        corners = [fx.plane([(0, 0)]), fx.plane([(127, 0)]), fx.plane([(0, 31)]), fx.plane([(127, 31)])]
        cap = self.write("corners.jsonl", fx.capture_text(corners))
        mask = self.write("mask.json", {"width": 128, "height": 32, "keep_spans": [[0, 0, 1]]})
        keys = [run("key", "--mask", mask, "--capture", cap, "--position", str(i), "--plane", "binary", "--lab")[1]
                for i in range(4)]
        self.assertEqual(keys[0]["selected_hex"][:2], "01")
        self.assertEqual(len({k["key"] for k in keys}), 2)
        self.assertEqual(keys[1]["key"], keys[2]["key"])
        last = self.write("last.json", {"width": 128, "height": 32, "keep_spans": [[31, 127, 128]]})
        code, data, _ = run("key", "--mask", last, "--capture", cap, "--position", "3", "--plane", "binary", "--lab")
        self.assertEqual(code, 0)
        self.assertEqual(data["selected_hex"][-2:], "80")

    def test_edges(self):
        for spans in ([], [[0, 0, 0]], [[0, 0, 129]], [[32, 0, 1]], [[0, 0, 2], [0, 1, 3]],
                      [[1, 0, 1], [0, 0, 1]], [[0, 0, 2], [0, 2, 4]], [[0, True, 1]]):
            path = self.write("edge.json", {"width": 128, "height": 32, "keep_spans": spans})
            code, data, _ = run("mask", "validate", path)
            self.assertEqual((code, data["valid"]), (1, False), spans)
        path = self.write("adjacent.json", {"width": 128, "height": 32, "keep_spans": [[0, 0, 2], [0, 2, 4]]})
        code, data, _ = run("mask", "validate", path, "--merge-adjacent")
        self.assertEqual((code, data["canonical"]["keep_spans"]), (0, [[0, 0, 4]]))

    def test_gap(self):
        cap = self.write("gap.jsonl", fx.capture_text([BOTH] * 6, seqs=[0, 1, 2, 9, 10, 11]))
        code, data, _ = run("capture", "check", cap, "--summary")
        self.assertEqual((code, data["status"], data["segments"], data["gaps"]), (0, "accepted", 2, 1))
        code, data, _ = run("match", "--bank", HANDOVER_FIXTURE, "--capture", cap, "--merge-gap", "3", "--full")
        self.assertEqual(code, 0)
        self.assertEqual([(a["start"], a["end"]) for a in data["activations"]], [(0, 3), (3, 6)])

    def test_corruption(self):
        good = fx.capture_text([BOTH, BLANK, BOTH])
        cases = {
            "digest": good.replace('"t":1100', '"t":1150'),
            "truncated": good[:-60],
            "no-end": "\n".join(good.split("\n")[:-2]) + "\n",
        }
        for name, text in cases.items():
            path = self.write(name + ".jsonl", text)
            code, data, _ = run("capture", "check", path)
            self.assertEqual((code, data["status"]), (1, "rejected"), name)
            code, data, _ = run("match", "--bank", HANDOVER_FIXTURE, "--capture", path)
            self.assertEqual((code, data["status"]), (1, "rejected-capture"), name)

    def test_conflict(self):
        cap = self.write("conflict.jsonl", fx.capture_text([BOTH, CORNER]))
        corner = fx.detector("fixture.corner", "fixture.corner-scene", WIDE, [fx.key(CORNER, WIDE)])
        bank = self.write("bank.json", [fx.record(), corner])
        code, data, _ = run("match", "--bank", bank, "--capture", cap)
        self.assertEqual(code, 0)
        self.assertEqual(data["conflicts"]["fields"], 1)
        code, data, _ = run("match", "--bank", bank, "--capture", cap, "--priority", "bank-order-first-match")
        self.assertEqual(data["counts"]["hidden_matches"], 1)

    def test_false_match(self):
        cap = self.write("false.jsonl", fx.capture_text([BOTH, BLANK, CORNER]))
        labels = self.write("labels.json", {
            "schema": "wpc-labels/0.1", "capture_id": "synthetic.test", "representation": "synthetic/binary",
            "labeller": "tester-a", "reviewed_by": None,
            "episodes": [{"episode_id": "e1", "scene_id": "fixture.indicator", "layout_id": None,
                          "entry_field": 0, "first_safe_field": 0, "last_acceptable_start_field": 0,
                          "exit_field": 1, "confidence": "high", "eligible": True, "variation": {}}],
            "negatives": [{"episode_id": "n1", "actual_scene_id": "fixture.alarm", "start_field": 2,
                           "end_field": 3, "confusable_with": ["fixture.indicator"]}],
            "unknown": []})
        code, data, _ = run("metrics", "--bank", HANDOVER_FIXTURE, "--capture", cap, "--labels", labels)
        self.assertEqual(code, 0)
        self.assertEqual(data["false_activations"]["by_cause"], {"wrong-scene": 1})
        self.assertEqual(data["timely_recall"]["value"], 1.0)
        code, data, _ = run("metrics", "--bank", HANDOVER_FIXTURE, "--capture", cap, "--labels", labels,
                            "--report-id", "exit-false-match", "--date", "2026-12-21")
        self.assertEqual((code, data["schema"], data["date"]), (0, "wpc-evidence-report/0.1", "2026-12-21"))

    def test_unknown_revision(self):
        cap = self.write("v9.jsonl", fx.capture_text([BOTH], revision_id="fixture-v9"))
        catalogue = self.write("catalogue-view.json", {"revision_ids": ["fixture-v1"]})
        code, data, _ = run("match", "--bank", HANDOVER_FIXTURE, "--capture", cap, "--revisions", catalogue,
                            "--transfer")
        self.assertEqual((code, data["status"], data["counts"]["raw_hits"]), (1, "unknown-revision", 0))
        record = self.write("rec.json", fx.record(revision_ids=["fixture-v9"]))
        known = self.write("known.jsonl", fx.capture_text([BOTH]))
        code, data, _ = run("match", "--bank", record, "--capture", known, "--revisions", catalogue)
        self.assertEqual(data["bank"][0]["status"], "unknown")
        self.assertEqual(data["counts"]["raw_hits"], 0)
        target = self.write("target.json", fx.record(target="reference-binary-lsb0-crc32-v9"))
        code, data, _ = run("match", "--bank", target, "--capture", known)
        self.assertEqual((data["bank"][0]["status"], data["counts"]["raw_hits"]), ("unknown", 0))
        code, data, _ = run("record", "validate", target)
        self.assertEqual((code, data["status"]), (1, "unknown"))


if __name__ == "__main__":
    unittest.main()
