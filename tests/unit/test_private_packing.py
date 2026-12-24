"""Optional check on private evidence: is probe page packing the interchange (lsb0) layout?

Runs only when ``WPC_PRIVATE_ROOT`` points at the private evidence store; public checks and CI
skip it. It looks for directories under ``$WPC_PRIVATE_ROOT/imports`` holding both a
``probe.bin`` and a text dump from the same run, compares the first such pair (sorted) and
asserts on counts only. Nothing from the private files is printed or stored.
"""
import os
import unittest

from wpcmask import capture
from wpcmask.capture import compare

ROOT = os.environ.get("WPC_PRIVATE_ROOT")


def first_pair(root):
    for directory, subdirs, files in os.walk(os.path.join(root, "imports")):
        subdirs.sort()
        texts = sorted(f for f in files if f.endswith(".txt") and f != "README.txt")
        if "probe.bin" in files and texts:
            return os.path.join(directory, texts[0]), os.path.join(directory, "probe.bin")
    return None


@unittest.skipUnless(ROOT and os.path.isdir(ROOT), "WPC_PRIVATE_ROOT not set: private evidence check skipped")
class PrivateProbePacking(unittest.TestCase):
    def test_probe_page_planes_use_the_interchange_layout(self):
        pair = first_pair(ROOT)
        if pair is None:
            self.skipTest("no probe/text pair under imports/")
        text = capture.load(pair[0], "pinmame-dmd-txt")
        probe = capture.load(pair[1], "wpc-lab-probe")
        self.assertEqual(text.integrity["status"], "accepted")
        self.assertEqual(probe.integrity["status"], "accepted")
        result = compare.compare_packing(text, probe)
        for plane in ("page", "shadow"):
            hypotheses = result["planes"][plane]["hypotheses"]
            self.assertEqual(result["planes"][plane]["best"], "lsb0")
            self.assertTrue(result["planes"][plane]["best_is_unique"])
            self.assertGreater(hypotheses["lsb0"]["text_distinct_matched"], 0)
            for other in ("msb0", "lsb0-rows-reversed", "msb0-rows-reversed"):
                self.assertEqual(hypotheses[other]["distinct_matched_only_by_this"], 0)


if __name__ == "__main__":
    unittest.main()
