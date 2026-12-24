"""Target registry, the C2 reference key, lab mode and bit-order separation."""
import json
import os
import unittest
import zlib

from wpcmask import geometry as geo
from wpcmask import targets as tg
from tests.synthetic import factory as fx

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURE_GEOMETRY = fx.FIXTURE["geometry"]


class Registry(unittest.TestCase):
    def test_known_targets(self):
        self.assertEqual(tg.ids(), [fx.LSB0, fx.MSB0])
        self.assertTrue(tg.is_known(fx.LSB0))
        self.assertFalse(tg.is_known("pin2dmd-anything"))
        self.assertFalse(tg.is_known(None))
        with self.assertRaises(tg.UnknownTargetError):
            tg.get("reference-binary-lsb0-crc32-v2")

    def test_registration_is_unique(self):
        with self.assertRaises(ValueError):
            tg.register(tg.Target(fx.LSB0, "lsb0", False, "duplicate"))

    def test_documentation_matches_registry(self):
        for tid in tg.ids():
            with open(os.path.join(ROOT, "targets", tid + ".json"), encoding="utf-8") as handle:
                doc = json.load(handle)
            target = tg.get(tid)
            self.assertEqual(doc["id"], tid)
            for key, value in target.describe().items():
                if key != "summary":
                    self.assertEqual(doc[key], value, (tid, key))
            self.assertEqual(doc["compatibility_claims"],
                             {"colorprism": "none", "pin2dmd": "none", "other_devices": "none"})
            self.assertTrue(os.path.exists(os.path.join(ROOT, "targets", tid + ".md")))
            for example in doc["examples"]:
                geometry = {"width": 128, "height": 32, "keep_spans": example["mask_spans"]}
                if "first_byte" in example:
                    field = fx.first_byte(int(example["first_byte"], 16))
                else:
                    field = fx.plane([tuple(p) for p in example["lit_pixels"]])
                self.assertEqual(target.key_for_geometry(field, geometry), example["key"])


class ReferenceKey(unittest.TestCase):
    def setUp(self):
        self.target = tg.get(fx.LSB0)
        self.mask = self.target.mask_bytes(FIXTURE_GEOMETRY)

    def test_handover_values(self):
        for first, expected in [(0x81, "f688171d"), (0xff, "f688171d"), (0x01, "a2d8ae50"),
                                (0x80, "e6facc35"), (0x00, "b2aa7578")]:
            self.assertEqual(self.target.key(fx.first_byte(first), self.mask), expected)

    def test_definition(self):
        field = bytes(range(256)) * 2
        selected = bytes(a & b for a, b in zip(field, self.mask))
        self.assertEqual(self.target.key(field, self.mask), "%08x" % zlib.crc32(selected))

    def test_lab_mode_returns_selected_bytes(self):
        lab = self.target.lab(fx.first_byte(0xff), self.mask)
        self.assertEqual(lab["key"], "f688171d")
        self.assertEqual(lab["selected"], fx.first_byte(0x81))

    def test_key_format(self):
        key = self.target.key(bytes(512), self.mask)
        self.assertRegex(key, r"^[0-9a-f]{8}$")
        self.assertTrue(self.target.valid_key("f688171d"))
        for bad in ("F688171D", "f688171", "0xf68817", 0xf688171d):
            self.assertFalse(self.target.valid_key(bad))

    def test_rejects_wrong_sizes_and_dimensions(self):
        with self.assertRaises(ValueError):
            self.target.key(bytes(511), self.mask)
        with self.assertRaises(geo.GeometryError):
            self.target.mask_bytes({"width": 64, "height": 32, "keep_spans": [[0, 0, 1]]})
        with self.assertRaises(geo.GeometryError):
            self.target.mask_bytes({"width": 128, "height": 32, "keep_spans": [[0, 0, 2], [0, 2, 3]]})


class BitOrders(unittest.TestCase):
    def test_symmetric_mask_gives_equal_key_strings_for_different_content(self):
        # The fixture mask is 0x81 in both layouts, so a bare key string can coincide across
        # targets while describing different pixels. Keys therefore live under a target ID.
        lsb, msb = tg.get(fx.LSB0), tg.get(fx.MSB0)
        left_only = fx.plane([(0, 0)])
        self.assertEqual(lsb.key_for_geometry(left_only, FIXTURE_GEOMETRY), "a2d8ae50")
        self.assertEqual(msb.key_for_geometry(left_only, FIXTURE_GEOMETRY), "e6facc35")
        self.assertEqual(msb.key_for_geometry(fx.plane([(7, 0)]), FIXTURE_GEOMETRY), "a2d8ae50")

    def test_asymmetric_mask_changes_keys(self):
        geometry = {"width": 128, "height": 32, "keep_spans": [[0, 0, 3], [31, 120, 128]]}
        field = fx.plane([(0, 0), (1, 0), (127, 31)])
        keys = {tid: tg.get(tid).key_for_geometry(field, geometry) for tid in tg.ids()}
        self.assertNotEqual(keys[fx.LSB0], keys[fx.MSB0])
        self.assertEqual(tg.get(fx.MSB0).mask_bytes(geometry), geo.reverse_bits(tg.get(fx.LSB0).mask_bytes(geometry)))

    def test_msb0_selected_bytes_are_mirrored(self):
        geometry = {"width": 128, "height": 32, "keep_spans": [[0, 0, 3]]}
        field = fx.plane([(0, 0), (2, 0)])
        lsb = tg.get(fx.LSB0).lab(field, tg.get(fx.LSB0).mask_bytes(geometry))
        msb = tg.get(fx.MSB0).lab(field, tg.get(fx.MSB0).mask_bytes(geometry))
        self.assertEqual(lsb["selected"][0], 0b00000101)
        self.assertEqual(msb["selected"][0], 0b10100000)


if __name__ == "__main__":
    unittest.main()
