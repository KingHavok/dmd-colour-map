"""Capture identity: evidence kind and declarations made outside the capture file."""
import unittest

from wpcmask.capture import identity, pinmame_txt
from tests.synthetic import factory as fx


def dump():
    rows = ["0" * 128] * 32
    return pinmame_txt.parse(pinmame_txt.render([(1, rows)]).encode("ascii"), "run.txt")


class EvidenceKind(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(identity.evidence_kind(fx.capture([fx.plane()]).header), "synthetic")
        self.assertEqual(identity.evidence_kind(fx.capture([fx.plane()], kind=None).header), "unknown")
        self.assertEqual(identity.evidence_kind(dump().header), "emulated")
        self.assertEqual(identity.evidence_kind({}), "unknown")
        self.assertEqual(identity.evidence_kind({"provenance": {"kind": "imagined"}}), "unknown")


class Declare(unittest.TestCase):
    def test_adapter_capture_takes_title_revision_romset_and_kind(self):
        cap = dump()
        changed = identity.declare(cap, title_id="twilight-zone", revision_id="twilight-zone@9.2",
                                   romset_id="pinmame:tz_92", kind="physical")
        self.assertEqual(changed, ["kind", "revision_id", "romset_id", "title_id"])
        described = identity.describe(cap.header)
        self.assertEqual((described["revision_id"], described["romset_id"], described["evidence_kind"]),
                         ("twilight-zone@9.2", "pinmame:tz_92", "physical"))
        self.assertEqual(described["declared_outside_capture"], ["kind", "revision_id", "romset_id", "title_id"])
        # Repeating the same declaration changes nothing; a contradiction is refused.
        self.assertEqual(identity.declare(cap, revision_id="twilight-zone@9.2"), [])
        with self.assertRaises(ValueError):
            identity.declare(cap, revision_id="twilight-zone@9.4h")
        with self.assertRaises(ValueError):
            identity.declare(cap, kind="emulated")

    def test_an_adapter_capture_is_never_declared_synthetic(self):
        cap = dump()
        with self.assertRaises(ValueError) as caught:
            identity.declare(cap, revision_id="fixture-v1", kind="synthetic")
        self.assertIn("synthetic", str(caught.exception))
        self.assertEqual(identity.evidence_kind(cap.header), "emulated")
        self.assertIsNone(cap.header.get("revision_id"))
        # A container that states no kind may still be declared synthetic.
        unkinded = fx.capture([fx.plane()], kind=None)
        self.assertEqual(identity.declare(unkinded, kind="synthetic"), ["kind"])

    def test_forms_are_checked(self):
        for kwargs in (dict(title_id="Twilight Zone"), dict(revision_id="twilight-zone@9.2\n"),
                       dict(romset_id="tz_92"), dict(kind="real"),
                       dict(title_id="twilight-zone", revision_id="other@1.0")):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    identity.declare(dump(), **kwargs)

    def test_container_headers_are_sealed(self):
        cap = fx.capture([fx.plane()])
        with self.assertRaises(ValueError):
            identity.declare(cap, revision_id="fixture-v2")
        with self.assertRaises(ValueError):
            identity.declare(cap, kind="emulated")
        self.assertEqual(identity.declare(cap, title_id="fixture"), ["title_id"])
        unkinded = fx.capture([fx.plane()], kind=None)
        self.assertEqual(identity.declare(unkinded, kind="physical"), ["kind"])
        self.assertEqual(identity.evidence_kind(unkinded.header), "physical")


if __name__ == "__main__":
    unittest.main()
