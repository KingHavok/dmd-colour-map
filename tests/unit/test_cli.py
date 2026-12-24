"""Command-line behaviour: return codes, usage errors and the remaining commands."""
import os
import shutil
import tempfile
import unittest

from wpcmask import jsonio
from wpcmask import cli
from wpcmask.capture import pinmame_txt, probe
from wpcmask import geometry as geo
from tests.synthetic import factory as fx
from tests.synthetic.test_milestone1_exit import HANDOVER_FIXTURE, run


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def path(self, name):
        return os.path.join(self.tmp, name)

    def test_top_level(self):
        self.assertEqual(run()[0], 2)
        code, text, _ = run("--help")
        self.assertEqual(code, 0)
        for command in ("capture", "inventory", "key", "mask", "match", "metrics", "synth"):
            self.assertIn(command, text)
        code, _, err = run("paint")
        self.assertEqual(code, 2)
        self.assertIn("unknown command", err)

    def test_inventory_is_still_delegated(self):
        self.assertIn("inventory", cli.COMMANDS)
        self.assertIs(cli.COMMANDS["inventory"], cli._inventory)

    def test_usage_errors_return_2(self):
        bad_json = self.path("bad.json")
        jsonio.write_text(bad_json, "{")
        for argv in (["mask", "validate"], ["mask", "frobnicate", HANDOVER_FIXTURE],
                     ["mask", "validate", self.path("missing.json")], ["mask", "validate", bad_json],
                     ["key", "--mask", HANDOVER_FIXTURE], ["key", "--mask", HANDOVER_FIXTURE, "--field-hex", "zz"],
                     ["match", "--capture", "x"], ["synth", "interop"], ["capture", "check", self.path("none")]):
            with self.subTest(argv=argv):
                self.assertEqual(run(*argv)[0], 2)

    def test_mask_commands(self):
        self.assertEqual(run("mask", "id", HANDOVER_FIXTURE)[1].strip(), "mask-v1-da55a8ca5d16aaf3")
        bad = self.path("bad-geometry.json")
        jsonio.write_json(bad, {"width": 128, "height": 32, "keep_spans": [[0, 2, 1]]})
        code, _, err = run("mask", "id", bad)
        self.assertEqual(code, 1)
        self.assertIn("reversed-span", err)
        code, data, _ = run("mask", "validate", bad)
        self.assertEqual(data["errors"][0]["code"], "reversed-span")

    def test_record_and_labels_and_targets(self):
        both = self.path("records.json")
        jsonio.write_json(both, [fx.record(), fx.record(fx.REAL)])
        code, data, _ = run("record", "validate", both)
        self.assertEqual((code, [r["status"] for r in data]), (0, ["valid", "valid"]))
        view = self.path("view.json")
        jsonio.write_json(view, ["fixture-v1"])
        code, data, _ = run("record", "validate", both, "--revisions", view)
        self.assertEqual((code, [r["status"] for r in data]), (1, ["valid", "unknown"]))
        jsonio.write_json(view, {"revision_ids": "fixture-v1"})
        self.assertEqual(run("record", "validate", both, "--revisions", view)[0], 2)
        code, data, _ = run("targets")
        self.assertEqual([t["id"] for t in data], [fx.LSB0, fx.MSB0])
        capture = self.path("c.jsonl")
        jsonio.write_text(capture, fx.capture_text([fx.plane()] * 3))
        labels = self.path("labels.json")
        doc = {"schema": "wpc-labels/0.1", "capture_id": "synthetic.test", "representation": "synthetic/binary",
               "labeller": "a", "reviewed_by": None, "episodes": [], "negatives": [],
               "unknown": [{"start_field": 0, "end_field": 4, "note": "too long"}]}
        jsonio.write_json(labels, doc)
        self.assertEqual(run("labels", "validate", labels)[0], 0)
        self.assertEqual(run("labels", "validate", labels, "--capture", capture)[0], 1)

    def test_key_errors(self):
        code, data, _ = run("key", "--mask", HANDOVER_FIXTURE, "--target", "nope", "--field-hex", "00")
        self.assertEqual((code, data["status"]), (1, "unknown-target"))
        code, data, _ = run("key", "--mask", HANDOVER_FIXTURE, "--field-hex", "00" * 511)
        self.assertEqual((code, data["status"]), (1, "invalid-field"))
        code, data, _ = run("key", "--mask", HANDOVER_FIXTURE, "--field-hex", "81" + "00" * 511,
                            "--target", fx.MSB0)
        self.assertEqual((code, data["key"]), (0, "f688171d"))
        capture = self.path("c.jsonl")
        jsonio.write_text(capture, fx.capture_text([fx.plane()]))
        code, data, _ = run("key", "--mask", HANDOVER_FIXTURE, "--capture", capture, "--position", "4",
                            "--plane", "binary")
        self.assertEqual((code, data["status"]), (1, "invalid-position"))
        code, data, _ = run("key", "--mask", HANDOVER_FIXTURE, "--capture", capture, "--position", "0",
                            "--plane", "lit")
        self.assertEqual((code, data["status"]), (1, "plane-unavailable"))

    def test_capture_convert_and_compare_packing(self):
        rows = [["0"] * 128 for _ in range(32)]
        rows[0][0], rows[31][127] = "3", "1"
        text_rows = ["".join(r) for r in rows]
        dump = self.path("run.txt")
        jsonio.write_text(dump, pinmame_txt.render([(5, text_rows)]))
        out = self.path("run.jsonl")
        code, data, _ = run("capture", "check", dump, "--convert", out)
        self.assertEqual((code, data["status"]), (0, "accepted"))
        code, data, _ = run("capture", "check", out, "--summary")
        # The summary names the reader (container format); the representation stays the source's.
        self.assertEqual((code, data["reader_format"], data["frames"]), (0, "wpc-capture/0.1", 1))
        self.assertEqual(data["capture"]["representation"], "pinmame-dmd-txt/v1")
        self.assertNotIn("representation", data)
        page = geo.pack_pixels([(0, 0), (127, 31)])
        probe_path = self.path("probe.bin")
        with open(probe_path, "wb") as handle:
            handle.write(probe.render([(1000, 1, 0, 32, page, page), (2000, 2, 0, 32, page, page)]))
        code, data, _ = run("capture", "compare-packing", dump, probe_path)
        self.assertEqual(code, 0)
        self.assertEqual(data["packing"]["planes"]["page"]["best"], "lsb0")
        self.assertEqual(data["probe"]["frames"], 2)
        broken = self.path("broken.txt")
        jsonio.write_text(broken, "0x0000000g\n")
        missing = self.path("never.jsonl")
        code, data, _ = run("capture", "check", broken, "--convert", missing)
        self.assertEqual((code, data["status"]), (1, "rejected"))
        self.assertFalse(os.path.exists(missing))

    def test_match_and_metrics_options(self):
        capture = self.path("c.jsonl")
        jsonio.write_text(capture, fx.capture_text([{"lit": fx.plane([(0, 0), (7, 0)])}], plane_ids=("lit",)))
        code, data, _ = run("match", "--bank", HANDOVER_FIXTURE, "--capture", capture)
        self.assertEqual(data["bank"][0]["status"], "plane-unavailable")
        code, data, _ = run("match", "--bank", HANDOVER_FIXTURE, "--capture", capture, "--plane-map", "binary=lit")
        self.assertEqual((code, data["activations"]), (0, 1))
        self.assertEqual(run("match", "--bank", HANDOVER_FIXTURE, "--capture", capture, "--plane-map", "binary")[0], 2)
        self.assertEqual(run("match", "--bank", HANDOVER_FIXTURE, "--capture", capture, "--merge-gap", "-1")[0], 2)
        bank = self.path("bank.json")
        jsonio.write_json(bank, {"records": [fx.record()]})
        labels = self.path("labels.json")
        jsonio.write_json(labels, {"schema": "wpc-labels/0.1", "capture_id": "synthetic.test",
                                   "representation": "synthetic/binary", "labeller": "a", "reviewed_by": None,
                                   "episodes": [], "negatives": [], "unknown": []})
        code, data, _ = run("metrics", "--bank", bank, "--capture", capture, "--labels", labels,
                            "--plane-map", "binary=lit", "--full")
        self.assertEqual((code, data["precision"]["status"]), (0, "unavailable"))
        self.assertEqual(data["adjudication"][0]["cause"], "unlabelled")
        self.assertEqual(run("metrics", "--bank", bank, "--capture", capture, "--labels", labels,
                             "--report-id", "r1")[0], 2)


    def dump_file(self, name="tz_92.txt", dots=((0, 0), (7, 0))):
        rows = [["0"] * 128 for _ in range(32)]
        for x, y in dots:
            rows[y][x] = "2"
        path = self.path(name)
        jsonio.write_text(path, pinmame_txt.render([(1, ["0" * 128] * 32), (2, ["".join(r) for r in rows])]))
        return path

    def tz_bank(self, **changes):
        record = fx.record(fx.REAL, id="tz.indicator.v1", title_id="twilight-zone",
                           revision_ids=["twilight-zone@9.2"], romset_ids=["pinmame:tz_92"],
                           scene_id="tz.indicator", geometry=fx.FIXTURE["geometry"], keys_hex=["f688171d"])
        record.update(changes)
        path = self.path("tz-bank.json")
        jsonio.write_json(path, [record])
        return path

    def test_identity_options_on_adapter_captures(self):
        dump = self.dump_file()
        code, data, _ = run("capture", "check", dump, "--summary")
        self.assertEqual(code, 0)
        self.assertTrue(data["capture"]["capture_id"].startswith("sha256:"))
        self.assertEqual((data["capture"]["revision_id"], data["capture"]["evidence_kind"]), (None, "emulated"))
        bank = self.tz_bank()
        code, data, _ = run("match", "--bank", bank, "--capture", dump, "--plane-map", "binary=lit")
        self.assertEqual((code, data["status"], data["bank"][0]["status"], data["counts"]["raw_hits"]),
                         (1, "no-records-evaluated", "capture-revision-unknown", 0))
        code, data, _ = run("match", "--bank", bank, "--capture", dump, "--plane-map", "binary=lit",
                            "--revision-id", "twilight-zone@9.4h", "--romset-id", "pinmame:tz_94h")
        self.assertEqual(data["bank"][0]["status"], "out-of-scope")
        self.assertEqual(data["capture"]["declared_outside_capture"], ["revision_id", "romset_id"])
        code, data, _ = run("match", "--bank", bank, "--capture", dump, "--plane-map", "binary=lit",
                            "--revision-id", "twilight-zone@9.4h", "--transfer")
        self.assertEqual((data["bank"][0]["transfer"], data["counts"]["raw_hits"]), (True, 1))
        code, data, _ = run("match", "--bank", bank, "--capture", dump, "--plane-map", "binary=lit",
                            "--revision-id", "twilight-zone@9.2")
        self.assertEqual((code, data["bank"][0]["status"], data["counts"]["raw_hits"]), (0, "valid", 1))
        self.assertEqual(run("match", "--bank", bank, "--capture", dump, "--revision-id", "Twilight Zone 9.2")[0], 2)
        self.assertEqual(run("match", "--bank", bank, "--capture", dump, "--title-id", "twilight-zone",
                             "--revision-id", "other@1.0")[0], 2)

    def test_synthetic_records_and_representations_on_a_text_dump(self):
        dump = self.dump_file()
        code, data, _ = run("match", "--bank", HANDOVER_FIXTURE, "--capture", dump, "--plane-map", "binary=lit",
                            "--revision-id", "fixture-v1")
        self.assertEqual(data["bank"][0]["status"], "synthetic-record-on-non-synthetic-capture")
        # An adapter capture (here a text dump) can never be declared synthetic.
        code, _, err = run("match", "--bank", HANDOVER_FIXTURE, "--capture", dump, "--plane-map", "binary=lit",
                           "--revision-id", "fixture-v1", "--capture-kind", "synthetic")
        self.assertEqual(code, 2)
        self.assertIn("cannot be declared synthetic", err)
        out = self.path("synthetic-dump.jsonl")
        self.assertEqual(run("capture", "check", dump, "--capture-kind", "synthetic", "--convert", out)[0], 2)
        self.assertFalse(os.path.exists(out))
        probe_bank = self.tz_bank(capture_representation="wpc-lab-probe/v1")
        args = ("match", "--bank", probe_bank, "--capture", dump, "--plane-map", "binary=lit",
                "--revision-id", "twilight-zone@9.2")
        self.assertEqual(run(*args)[1]["bank"][0]["status"], "representation-mismatch")
        code, data, _ = run(*(args + ("--cross-representation",)))
        self.assertEqual((data["bank"][0]["cross_representation"], data["options"]["cross_representation"]),
                         (True, True))

    def test_container_identity_cannot_be_overridden(self):
        capture = self.path("c.jsonl")
        jsonio.write_text(capture, fx.capture_text([fx.plane([(0, 0), (7, 0)])]))
        code, _, err = run("match", "--bank", HANDOVER_FIXTURE, "--capture", capture, "--revision-id", "fixture-v2")
        self.assertEqual(code, 2)
        self.assertIn("already declares", err)
        self.assertEqual(run("match", "--bank", HANDOVER_FIXTURE, "--capture", capture,
                             "--capture-kind", "emulated")[0], 2)

    def test_convert_seals_declarations(self):
        dump = self.dump_file()
        out = self.path("tz.jsonl")
        code, _, _ = run("capture", "check", dump, "--convert", out, "--title-id", "twilight-zone",
                         "--revision-id", "twilight-zone@9.2", "--romset-id", "pinmame:tz_92")
        self.assertEqual(code, 0)
        code, data, _ = run("capture", "check", out, "--summary")
        self.assertEqual((code, data["capture"]["revision_id"], data["capture"]["romset_id"]),
                         (0, "twilight-zone@9.2", "pinmame:tz_92"))
        self.assertEqual(data["capture"]["declared_outside_capture"], ["revision_id", "romset_id", "title_id"])
        self.assertEqual(run("capture", "check", out, "--revision-id", "twilight-zone@9.4h")[0], 2)

    def test_labels_and_report_kind_follow_the_capture(self):
        dump = self.dump_file()
        _, summary, _ = run("capture", "check", dump, "--summary")
        labels = self.path("tz-labels.json")
        doc = {"schema": "wpc-labels/0.1", "capture_id": summary["capture"]["capture_id"],
               "representation": "pinmame-dmd-txt/v1", "labeller": "a", "reviewed_by": None,
               "episodes": [{"episode_id": "e1", "scene_id": "tz.indicator", "layout_id": None, "entry_field": 1,
                             "first_safe_field": 1, "last_acceptable_start_field": 1, "exit_field": 2,
                             "confidence": "high", "eligible": True, "variation": {}}],
               "negatives": [], "unknown": []}
        jsonio.write_json(labels, doc)
        self.assertEqual(run("labels", "validate", labels, "--capture", dump)[0], 0)
        base = ("metrics", "--bank", self.tz_bank(), "--capture", dump, "--labels", labels,
                "--plane-map", "binary=lit", "--revision-id", "twilight-zone@9.2")
        code, data, _ = run(*base)
        self.assertEqual((code, data["timely_recall"]["value"]), (0, 1.0))
        code, data, _ = run(*(base + ("--report-id", "r1", "--date", "2026-12-21")))
        self.assertEqual((code, data["kind"]), (0, "emulated"))
        # The default report is redactable: no content-bound capture ID or source digest anywhere.
        digest = summary["capture"]["capture_id"][len("sha256:"):]
        text = jsonio.dumps(data)
        self.assertNotIn(digest, text)
        self.assertEqual((data["inputs"]["identities"], data["inputs"]["captures"][0]["capture_id"],
                          data["inputs"]["labels"][0]["capture_id"], data["results"][0]["capture_id"]),
                         ("pseudonymous", "capture-1", "capture-1", "capture-1"))
        self.assertNotIn("source_sha256", data["inputs"]["captures"][0])
        code, data, _ = run(*(base + ("--report-id", "r1", "--date", "2026-12-21", "--private-identities")))
        self.assertEqual((code, data["inputs"]["identities"]), (0, "content-bound"))
        self.assertEqual(data["inputs"]["captures"][0]["capture_id"], summary["capture"]["capture_id"])
        self.assertEqual(data["inputs"]["captures"][0]["source_sha256"], digest)
        self.assertEqual(run(*(base + ("--report-id", "r1", "--date", "2026-12-21", "--kind", "synthetic")))[0], 2)
        # A different run saved under the same file name is a different capture.
        other_dir = os.path.join(self.tmp, "other")
        os.mkdir(other_dir)
        other = os.path.join(other_dir, "tz_92.txt")
        shutil.copy(self.dump_file("tmp.txt", dots=((0, 0), (7, 0), (3, 3))), other)
        code, data, _ = run("metrics", "--bank", self.tz_bank(), "--capture", other, "--labels", labels,
                            "--plane-map", "binary=lit", "--revision-id", "twilight-zone@9.2")
        self.assertEqual((code, data["status"]), (1, "capture-mismatch"))
        self.assertEqual(run("labels", "validate", labels, "--capture", other)[0], 1)
        jsonio.write_json(labels, dict(doc, representation="wpc-lab-probe/v1"))
        code, data, _ = run(*base)
        self.assertEqual((code, data["status"]), (1, "representation-mismatch"))
        self.assertEqual(run("labels", "validate", labels, "--capture", dump)[0], 1)

    def test_unknown_capture_kind_needs_a_declaration_for_reports(self):
        capture = self.path("unkinded.jsonl")
        jsonio.write_text(capture, fx.capture_text([fx.plane([(0, 0), (7, 0)])], kind=None))
        labels = self.path("labels.json")
        jsonio.write_json(labels, {"schema": "wpc-labels/0.1", "capture_id": "synthetic.test",
                                   "representation": "synthetic/binary", "labeller": "a", "reviewed_by": None,
                                   "episodes": [], "negatives": [], "unknown": []})
        base = ("metrics", "--bank", HANDOVER_FIXTURE, "--capture", capture, "--labels", labels,
                "--report-id", "r1", "--date", "2026-12-21")
        code, _, err = run(*base)
        self.assertEqual(code, 2)
        self.assertIn("--capture-kind", err)
        code, data, _ = run(*(base + ("--capture-kind", "synthetic")))
        self.assertEqual((code, data["kind"]), (0, "synthetic"))

    def test_full_catalogue_view(self):
        view = self.path("view.json")
        jsonio.write_json(view, {"revisions": [
            {"revision_id": "twilight-zone@9.2", "title_id": "twilight-zone", "romset_ids": ["pinmame:tz_92"]}]})
        record = self.path("r.json")
        jsonio.write_json(record, fx.record(fx.REAL, title_id="twilight-zone", revision_ids=["twilight-zone@9.2"],
                                            romset_ids=["pinmame:tz_94h"]))
        code, data, _ = run("record", "validate", record, "--revisions", view)
        self.assertEqual((code, data["status"]), (1, "invalid"))
        self.assertEqual([e["code"] for e in data["errors"]], ["romset-revision-mismatch"])
        self.assertEqual([u["code"] for u in data["unknown"]], ["unknown-romset"])
        jsonio.write_json(view, {"revisions": [{"revision_id": "twilight-zone@9.2", "colour": "red"}]})
        self.assertEqual(run("record", "validate", record, "--revisions", view)[0], 2)


if __name__ == "__main__":
    unittest.main()
