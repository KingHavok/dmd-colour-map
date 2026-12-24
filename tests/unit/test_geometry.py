"""Canonical spans, packing orientation and stable mask IDs."""
import hashlib
import random
import unittest

from wpcmask import geometry as geo


def g(spans, width=128, height=32, **extra):
    out = {"width": width, "height": height, "keep_spans": spans}
    out.update(extra)
    return out


class Validation(unittest.TestCase):
    def codes(self, geometry):
        return [e.code for e in geo.geometry_errors(geometry)]

    def test_fixture_geometry_is_canonical(self):
        self.assertEqual(self.codes(g([[0, 0, 1], [0, 7, 8]])), [])
        self.assertEqual(geo.validate_geometry(g([[0, 0, 1], [0, 7, 8]]))[2], ((0, 0, 1), (0, 7, 8)))

    def test_rejections(self):
        cases = [
            ([], "empty-mask"),
            ([[0, 0, 0]], "empty-span"),
            ([[0, 5, 3]], "reversed-span"),
            ([[0, 0, 129]], "out-of-bounds"),
            ([[32, 0, 1]], "out-of-bounds"),
            ([[-1, 0, 1]], "out-of-bounds"),
            ([[0, -1, 1]], "out-of-bounds"),
            ([[0, 128, 129]], "out-of-bounds"),
            ([[0, 0, 2], [0, 1, 3]], "overlap"),
            ([[1, 0, 1], [0, 0, 1]], "unsorted"),
            ([[0, 4, 6], [0, 0, 2]], "unsorted"),
            ([[0, 0, 1], [0, 0, 1]], "duplicate"),
            ([[0, 0, 2], [0, 2, 4]], "adjacent"),
            ([[0, 0.0, 1]], "non-integer"),
            ([[0, "0", 1]], "non-integer"),
            ([[0, True, 1]], "non-integer"),
            ([[False, 0, 1]], "non-integer"),
            ([[0, None, 1]], "non-integer"),
            ([[0, 0]], "bad-span"),
            ([[0, 0, 1, 2]], "bad-span"),
            ([(0, 0, 1)], "bad-span"),
            ("0,0,1", "not-list"),
        ]
        for spans, code in cases:
            with self.subTest(spans=spans):
                self.assertIn(code, self.codes(g(spans)))
                with self.assertRaises(geo.GeometryError):
                    geo.validate_geometry(g(spans))

    def test_object_level_rejections(self):
        self.assertEqual(self.codes([1]), ["not-object"])
        self.assertEqual(self.codes(g([[0, 0, 1]], origin="bottom-left")), ["unknown-key"])
        self.assertEqual(self.codes({"width": 128, "keep_spans": [[0, 0, 1]]}), ["missing-key"])
        self.assertEqual(self.codes(g([[0, 0, 1]], convention="x-y-inclusive")), ["unknown-convention"])
        self.assertEqual(self.codes(g([[0, 0, 1]], convention=geo.CONVENTION)), [])
        self.assertEqual(self.codes(g([[0, 0, 1]], width=0)), ["bad-dimension"])
        self.assertEqual(self.codes(g([[0, 0, 1]], width=True)), ["bad-dimension"])
        self.assertEqual(self.codes(g([[0, 0, 1]], height=32.0)), ["bad-dimension"])

    def test_every_problem_is_listed(self):
        codes = self.codes(g([[0, 0, 0], [0, 5, 3], [40, 0, 1]]))
        self.assertEqual(codes, ["empty-span", "reversed-span", "out-of-bounds"])


class AdjacentSpans(unittest.TestCase):
    def test_adjacent_spans_are_not_canonical(self):
        errors = geo.geometry_errors(g([[0, 0, 2], [0, 2, 4]]))
        self.assertEqual([e.code for e in errors], ["adjacent"])
        self.assertIn("[0, 0, 4]", errors[0].message)

    def test_spans_on_different_rows_may_touch_columns(self):
        self.assertEqual(geo.geometry_errors(g([[0, 0, 2], [1, 2, 4]])), [])

    def test_merge_gives_the_single_canonical_encoding(self):
        merged = geo.merge_adjacent(g([[0, 0, 2], [0, 2, 4], [0, 4, 5], [3, 1, 2]]))
        self.assertEqual(merged["keep_spans"], [[0, 0, 5], [3, 1, 2]])
        self.assertEqual(geo.mask_id(merged), geo.mask_id(g([[0, 0, 5], [3, 1, 2]])))
        self.assertNotIn("convention", geo.merge_adjacent(g([[0, 0, 1]], convention=geo.CONVENTION)))

    def test_merge_does_not_repair_other_problems(self):
        for spans in ([[0, 0, 3], [0, 2, 4]], [[1, 0, 1], [0, 0, 1]], [[0, 0, 1], [0, 0, 1]]):
            with self.assertRaises(geo.GeometryError):
                geo.merge_adjacent(g(spans))


class MaskId(unittest.TestCase):
    def test_canonical_string_and_digest(self):
        text = geo.canonical_string(128, 32, [(0, 0, 1), (0, 7, 8)])
        self.assertEqual(text, "wpc-mask/v1\nwidth=128\nheight=32\n0 0 1\n0 7 8\n")
        digest = hashlib.sha256(text.encode("ascii")).hexdigest()
        fixture = g([[0, 0, 1], [0, 7, 8]])
        self.assertEqual(geo.mask_digest(fixture), digest)
        self.assertEqual(geo.mask_id(fixture), "mask-v1-" + digest[:16])
        self.assertEqual(geo.mask_id(fixture), "mask-v1-da55a8ca5d16aaf3")

    def test_id_depends_on_pixels_and_dimensions_only(self):
        base = geo.mask_id(g([[0, 0, 1], [0, 7, 8]]))
        self.assertEqual(base, geo.mask_id(g([[0, 0, 1], [0, 7, 8]], convention=geo.CONVENTION)))
        self.assertNotEqual(base, geo.mask_id(g([[0, 0, 1], [0, 7, 8]], width=256)))
        self.assertNotEqual(base, geo.mask_id(g([[0, 0, 1], [0, 7, 8]], height=64)))
        self.assertNotEqual(base, geo.mask_id(g([[0, 0, 1], [0, 6, 8]])))

    def test_invalid_geometry_has_no_id(self):
        with self.assertRaises(geo.GeometryError):
            geo.mask_id(g([[0, 0, 2], [0, 2, 4]]))


class Packing(unittest.TestCase):
    def test_orientation_lsb0(self):
        data = geo.pack([(0, 0, 1), (0, 7, 9), (1, 0, 1), (31, 127, 128)])
        self.assertEqual(data[:2], bytes([0x81, 0x01]))
        self.assertEqual(data[16], 0x01)
        self.assertEqual(data[511], 0x80)
        self.assertEqual(sum(1 for b in data if b), 4)

    def test_orientation_msb0(self):
        data = geo.pack([(0, 0, 1), (0, 8, 9), (31, 127, 128)], bit_order="msb0")
        self.assertEqual(data[0], 0x80)
        self.assertEqual(data[1], 0x80)
        self.assertEqual(data[511], 0x01)
        self.assertEqual(geo.reverse_bits(data), geo.pack([(0, 0, 1), (0, 8, 9), (31, 127, 128)]))

    def test_byte_boundaries(self):
        for x in (7, 8, 15, 16, 119, 120, 127):
            data = geo.pack_pixels([(x, 0)])
            self.assertEqual(data[x // 8], 1 << (x % 8))
            last = geo.pack_pixels([(x, 31)])
            self.assertEqual(last[16 * 31 + x // 8], 1 << (x % 8))

    def test_round_trip(self):
        rng = random.Random(20261221)
        for _ in range(50):
            pixels = {(rng.randrange(128), rng.randrange(32)) for _ in range(rng.randrange(1, 300))}
            spans = geo.pixels_to_spans(pixels)
            self.assertEqual(geo.geometry_errors(g(spans)), [])
            for order in geo.BIT_ORDERS:
                packed = geo.pack([tuple(s) for s in spans], bit_order=order)
                self.assertEqual(geo.unpack(packed, bit_order=order), spans)
                self.assertEqual(geo.unpack_pixels(packed, bit_order=order), pixels)

    def test_pack_validates(self):
        with self.assertRaises(geo.GeometryError):
            geo.pack([(0, 0, 2), (0, 1, 3)])
        with self.assertRaises(geo.GeometryError):
            geo.pack_pixels([(128, 0)])
        with self.assertRaises(ValueError):
            geo.unpack(bytes(511))

    def test_other_dimensions_use_rounded_stride(self):
        data = geo.pack([(1, 9, 10)], width=10, height=2)
        self.assertEqual(len(data), 4)
        self.assertEqual(data, bytes([0, 0, 0, 0x02]))


if __name__ == "__main__":
    unittest.main()
