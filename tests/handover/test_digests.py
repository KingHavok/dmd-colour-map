"""The handover copies must stay byte-identical to the digests recorded in PROVENANCE.md."""
import hashlib
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class HandoverCopies(unittest.TestCase):
    def test_digests_match_provenance(self):
        with open(os.path.join(HERE, "PROVENANCE.md"), encoding="utf-8") as handle:
            recorded = dict(re.findall(r"\| `([^`]+)` \| `([0-9a-f]{64})` \|", handle.read()))
        self.assertEqual(sorted(recorded), ["fixture.json", "test_reference.py"])
        for name, digest in recorded.items():
            with open(os.path.join(HERE, name), "rb") as handle:
                self.assertEqual(hashlib.sha256(handle.read()).hexdigest(), digest, name)


if __name__ == "__main__":
    unittest.main()
