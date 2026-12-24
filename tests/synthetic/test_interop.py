"""The BRIEF section 6 interoperability recording, generated as original synthetic content.

Checks determinism, the committed golden keys (interop-expected.json), agreement between the
wpc-capture/0.1 and pinmame-dmd-txt/v1 forms, and the orientation, inclusion, ignored-bit,
plane and bit-order properties the recording is designed to expose.
"""
import contextlib
import io
import json
import os
import tempfile
import unittest

from wpcmask import capture, cli, synth
from wpcmask import geometry as geo
from wpcmask import targets as tg
from wpcmask.capture import container, pinmame_txt
from tests.synthetic import factory as fx

HERE = os.path.dirname(os.path.abspath(__file__))


class Interop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.capture_text, cls.dump_text, cls.expected = synth.build_interop()
        cls.fields = {f["label"]: f for f in cls.expected["fields"]}

    def lit(self, label, target=fx.LSB0, plane="lit"):
        return self.fields[label]["keys"][target][plane]

    def test_deterministic_and_matches_golden(self):
        again = synth.build_interop()
        self.assertEqual(again, (self.capture_text, self.dump_text, self.expected))
        with open(os.path.join(HERE, "interop-expected.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), json.loads(json.dumps(self.expected)))

    def test_cli_writes_the_same_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "interop")
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(cli.main(["synth", "interop", "--out", out]), 0)
            self.assertEqual(stdout.getvalue().split(), sorted([synth.CAPTURE_NAME, synth.EXPECTED_NAME, synth.TEXT_NAME]))
            with open(os.path.join(out, synth.CAPTURE_NAME), encoding="utf-8") as handle:
                self.assertEqual(handle.read(), self.capture_text)
            with open(os.path.join(out, synth.TEXT_NAME), "rb") as handle:
                self.assertEqual(handle.read(), self.dump_text.encode("ascii"))
            with open(os.path.join(out, synth.EXPECTED_NAME), "rb") as handle:
                raw = handle.read()
            self.assertTrue(raw.endswith(b"}\n"))
            self.assertEqual(json.loads(raw.decode("utf-8")), json.loads(json.dumps(self.expected)))
            self.assertEqual(capture.load(os.path.join(out, synth.CAPTURE_NAME)).integrity["status"], "accepted")

    def test_both_forms_agree(self):
        boxed = container.read_text(self.capture_text)
        dump = pinmame_txt.parse(self.dump_text.encode("ascii"))
        self.assertEqual(boxed.integrity["status"], "accepted")
        self.assertEqual(dump.integrity["status"], "accepted")
        self.assertEqual(len(boxed.frames), 45)
        self.assertEqual(len(dump.frames), 44)
        self.assertEqual(self.expected["text_dump_frames"], 44)
        for item, frame in zip(self.expected["fields"], boxed.frames):
            self.assertEqual(frame.t, item["t"])
            if item["text_dump_frame"] is not None:
                twin = dump.frames[item["text_dump_frame"]]
                self.assertEqual(twin.planes, frame.planes, item["label"])
                self.assertEqual(twin.t, frame.t)
            for tid in tg.ids():
                mask = tg.get(tid).mask_bytes(synth.INTEROP_MASK)
                for pid, plane in frame.planes.items():
                    self.assertEqual(tg.get(tid).key(plane, mask), item["keys"][tid][pid])
        repeated = [f["label"] for f in self.expected["fields"] if f["text_dump_frame"] is None]
        self.assertEqual(repeated, ["repeat-of-counter-012"])

    def test_documented_mask(self):
        self.assertEqual(self.expected["mask"]["mask_id"], geo.mask_id(synth.INTEROP_MASK))
        self.assertEqual(geo.geometry_errors(synth.INTEROP_MASK), [])

    def test_corners_byte_boundaries_and_last_row_change_the_key(self):
        base = self.lit("base")
        changed = ["corner-tl", "corner-tr", "corner-bl", "corner-br"]
        changed += ["top-boundary-x%d" % x for x in synth.BOUNDARY_X]
        changed += ["last-row-boundary-x%d" % x for x in synth.BOUNDARY_X]
        for label in changed:
            self.assertNotEqual(self.lit(label), base, label)
            self.assertEqual(self.fields[label]["changes_from_reference"]["included_pixels"], 1)
        distinct = {self.lit(label) for label in changed if not label.endswith("x127")}
        self.assertEqual(len(distinct), len(changed) - 2)
        # (127, 0) and (127, 31) are both corners and byte-boundary dots: same content, same key.
        self.assertEqual(self.lit("corner-tr"), self.lit("top-boundary-x127"))
        self.assertEqual(self.lit("corner-br"), self.lit("last-row-boundary-x127"))

    def test_excluded_dots_and_counter_are_ignored(self):
        base = self.lit("base")
        for x in synth.BOUNDARY_X:
            self.assertEqual(self.lit("excluded-boundary-x%d" % x), base)
        for n in range(1, 13):
            label = "counter-%03d" % n
            self.assertEqual(self.lit(label), base)
            self.assertEqual(self.fields[label]["changes_from_reference"]["included_pixels"], 0)
            self.assertGreater(self.fields[label]["changes_from_reference"]["excluded_pixels"], 0)

    def test_one_included_and_one_excluded_dot(self):
        included = self.fields["included-dot"]["changes_from_reference"]
        excluded = self.fields["excluded-dot"]["changes_from_reference"]
        self.assertEqual((included["included_pixels"], included["excluded_pixels"]), (1, 0))
        self.assertEqual((excluded["included_pixels"], excluded["excluded_pixels"]), (0, 1))
        self.assertNotEqual(self.lit("included-dot"), self.lit("patch-level-1"))
        self.assertEqual(self.lit("excluded-dot"), self.lit("patch-level-1"))
        for tid in tg.ids():
            self.assertTrue(self.fields["excluded-dot"]["same_key_as_base"][tid]["lit"])
            self.assertFalse(self.fields["included-dot"]["same_key_as_base"][tid]["lit"])

    def test_independent_plane_changes(self):
        steps = {"patch-level-3": "bit1", "patch-level-2": "bit0", "patch-level-0": "bit1",
                 "patch-level-1": "bit0"}
        for label, plane in steps.items():
            change = self.fields[label]["changes_from_reference"]
            other = "bit0" if plane == "bit1" else "bit1"
            self.assertEqual(change[plane], 16, label)
            self.assertEqual(change[other], 0, label)
            reference = self.fields[self.fields[label]["reference"]]["keys"][fx.LSB0]
            keys = self.fields[label]["keys"][fx.LSB0]
            self.assertNotEqual(keys[plane], reference[plane], label)
            self.assertEqual(keys[other], reference[other], label)
        self.assertEqual(self.lit("patch-level-3"), self.lit("base"))
        self.assertNotEqual(self.lit("patch-level-0"), self.lit("base"))

    def test_bit_orders_never_share_keys_for_asymmetric_content(self):
        for item in self.expected["fields"]:
            self.assertNotEqual(item["keys"][fx.LSB0]["lit"], item["keys"][fx.MSB0]["lit"], item["label"])

    def test_glyphs_are_distinct(self):
        shapes = {tuple(g) for g in synth.GLYPHS.values()}
        self.assertEqual(len(shapes), 10)
        for glyph in synth.GLYPHS.values():
            self.assertEqual([len(r) for r in glyph], [4] * 6)

    def test_refuses_a_file_as_output_directory(self):
        with tempfile.NamedTemporaryFile() as handle:
            with self.assertRaises(ValueError):
                synth.write_interop(handle.name)


if __name__ == "__main__":
    unittest.main()
