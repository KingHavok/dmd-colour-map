"""Synthetic example for the handover. Only the reference binary target is modelled."""
import json
from pathlib import Path
import unittest
import zlib


def pack(spans):
    result = bytearray(512)
    previous = None
    for y, start, end in spans:
        if any(type(v) is not int for v in (y, start, end)):
            raise ValueError("integer coordinates required")
        if not (0 <= y < 32 and 0 <= start < end <= 128):
            raise ValueError("out of bounds or empty span")
        if previous is not None and (y, start) < previous:
            raise ValueError("unordered or overlapping spans")
        previous = (y, end)
        for x in range(start, end):
            result[y * 16 + x // 8] |= 1 << (x % 8)
    if previous is None:
        raise ValueError("empty mask")
    return bytes(result)


def lookup(field, mask):
    if len(field) != 512 or len(mask) != 512:
        raise ValueError("expected 512 bytes")
    selected = bytes(a & b for a, b in zip(field, mask))
    return f"{zlib.crc32(selected):08x}"


class ReferenceExample(unittest.TestCase):
    def setUp(self):
        data = json.loads(Path(__file__).with_name("fixture.json").read_text())
        self.assertEqual(data["kind"], "synthetic")
        self.assertEqual(data["target"], "reference-binary-lsb0-crc32-v1")
        geometry = data["geometry"]
        self.assertEqual((geometry["width"], geometry["height"]), (128, 32))
        self.mask = pack(geometry["keep_spans"])
        self.keys = data["keys_hex"]

    def test_stability_and_missing_dots(self):
        for first, expected in [(0x81, "f688171d"), (0xff, "f688171d"),
                                (1, "a2d8ae50"), (128, "e6facc35"), (0, "b2aa7578")]:
            actual = lookup(bytes([first]) + bytes(511), self.mask)
            self.assertEqual(actual, expected)
            self.assertEqual(actual in self.keys, first in (0x81, 0xff))

    def test_unsafe_mask_and_repair(self):
        # A second scene adds a bottom-right dot. The two-dot mask ignores it.
        positive = self.mask
        confuser = positive[:-1] + bytes([0x80])
        self.assertEqual(lookup(positive, self.mask), lookup(confuser, self.mask))
        # Requiring that corner to remain unlit distinguishes this pair only.
        stricter = pack([[0, 0, 1], [0, 7, 8], [31, 127, 128]])
        self.assertEqual(lookup(positive, stricter), self.keys[0])
        self.assertNotIn(lookup(confuser, stricter), self.keys)

    def test_orientation(self):
        field = pack([[0, 0, 1], [0, 7, 9], [1, 0, 1], [31, 127, 128]])
        self.assertEqual(field[:2], bytes([0x81, 1]))
        self.assertEqual(field[16], 1)
        self.assertEqual(field[-1], 0x80)

    def test_invalid_inputs(self):
        for spans in ([], [[0, 0, 0]], [[0, 0, 129]], [[32, 0, 1]],
                      [[0, 0, 2], [0, 1, 3]], [[1, 0, 1], [0, 0, 1]]):
            with self.assertRaises(ValueError):
                pack(spans)
        with self.assertRaises(ValueError):
            lookup(bytes(511), self.mask)


if __name__ == "__main__":
    unittest.main()
