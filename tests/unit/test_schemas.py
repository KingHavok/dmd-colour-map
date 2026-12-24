"""The JSON Schemas in schemas/ must agree with the Python validators.

Required-field lists are compared with the validator constants, and the same examples are
run through both the schema (via a small checker) and the Python validator.
"""
import copy
import json
import os
import unittest

from wpcmask import evidence, labels, matcher, metrics, records, synth
from wpcmask import targets as tg
from wpcmask.capture import container
from tests.synthetic import factory as fx
from tests.unit import minischema
from tests.unit.test_labels import LABELS

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MINE = ("capture-container", "detection-record", "evidence-report", "labels", "target")


def schema(name):
    with open(os.path.join(ROOT, "schemas", name + ".schema.json"), encoding="utf-8") as handle:
        return json.load(handle)


class SchemaFiles(unittest.TestCase):
    def test_parse_and_use_only_checked_keywords(self):
        for name in MINE:
            with self.subTest(name=name):
                doc = schema(name)
                self.assertEqual(doc["$schema"], "https://json-schema.org/draft/2020-12/schema")
                self.assertEqual(minischema.unknown_keywords(doc), [])

    def test_files_are_canonical_json(self):
        for name in MINE:
            path = os.path.join(ROOT, "schemas", name + ".schema.json")
            with open(path, "rb") as handle:
                raw = handle.read()
            self.assertEqual(raw, (json.dumps(json.loads(raw.decode("utf-8")), sort_keys=True, indent=2,
                                              ensure_ascii=False) + "\n").encode("utf-8"), name)


class RequiredFieldsAgree(unittest.TestCase):
    def test_detection_record(self):
        doc = schema("detection-record")
        self.assertEqual(sorted(doc["required"]), sorted(records.SYNTHETIC_REQUIRED))
        self.assertEqual(sorted(doc["allOf"][0]["else"]["required"]), sorted(records.REAL_EXTRA_REQUIRED))
        self.assertEqual(sorted(doc["properties"]), sorted(records.ALLOWED_KEYS))
        evidence_def = doc["$defs"]["evidence"]
        self.assertEqual(sorted(evidence_def["required"]), sorted(records.EVIDENCE_SYNTHETIC_REQUIRED))
        self.assertEqual(sorted(doc["allOf"][0]["else"]["properties"]["evidence"]["required"]),
                         sorted(records.EVIDENCE_REAL_REQUIRED))
        self.assertEqual(sorted(evidence_def["properties"]["tests"]["properties"]), sorted(records.TEST_COLUMNS))

    def test_labels(self):
        doc = schema("labels")
        self.assertEqual(sorted(doc["required"]), sorted(labels.REQUIRED))
        self.assertEqual(sorted(doc["$defs"]["episode"]["required"]), sorted(labels.EPISODE_REQUIRED))
        self.assertEqual(sorted(doc["$defs"]["negative"]["required"]), sorted(labels.NEGATIVE_REQUIRED))
        self.assertEqual(sorted(doc["$defs"]["unknown"]["required"]), sorted(labels.UNKNOWN_REQUIRED))

    def test_capture_container(self):
        defs = schema("capture-container")["$defs"]
        self.assertEqual(sorted(defs["header"]["required"]), sorted(container.HEADER_REQUIRED))
        self.assertEqual(sorted(defs["header"]["properties"]),
                         sorted(container.HEADER_REQUIRED + container.HEADER_OPTIONAL))
        self.assertEqual(sorted(defs["frame"]["required"]), sorted(container.FRAME_KEYS))
        self.assertEqual(sorted(defs["gap"]["required"]), sorted(container.GAP_KEYS))
        self.assertEqual(sorted(defs["end"]["required"]), sorted(container.END_KEYS))

    def test_evidence_report(self):
        self.assertEqual(sorted(schema("evidence-report")["required"]), sorted(evidence.REQUIRED))

    def test_target(self):
        doc = schema("target")
        described = set(tg.get(fx.LSB0).describe()) - {"summary"}
        self.assertTrue(described <= set(doc["required"]), described - set(doc["required"]))


class ExamplesAgree(unittest.TestCase):
    def both(self, name, instance, python_ok):
        schema_errors = minischema.errors(instance, schema(name))
        self.assertEqual(not schema_errors, python_ok, schema_errors)

    def test_records(self):
        cases = [
            (fx.record(), True),
            (fx.record(fx.REAL), True),
            (fx.record(schema="wpc-detection/9"), False),
            (fx.record(kind="real"), False),
            (fx.record(extra=1), False),
            (fx.record(conditions=["coin"]), False),
            (fx.record(evidence={"status": "synthetic-only"}), False),
            (fx.record(layout_id=None), True),
            (fx.record(id="fixture.two-dots.v1\n"), False),
            (fx.record(romset_ids=42), False),
            (fx.record(review_status="banana"), False),
            (fx.record(supersedes=7), False),
            (fx.record(record_version="x"), False),
            (fx.record(dependencies="none"), False),
            (fx.record(romset_ids=["pinmame:fixture"], record_version=1), True),
            (fx.record(fx.REAL, romset_ids=["pinmame:example_10\n"]), False),
        ]
        for key in records.REAL_EXTRA_REQUIRED:
            cases.append((fx.record(fx.REAL, **{key: fx.DELETE}), False))
        for key in records.SYNTHETIC_REQUIRED:
            cases.append((fx.record(**{key: fx.DELETE}), False))
        for instance, expected in cases:
            with self.subTest(instance=instance):
                self.assertEqual(records.check_record(instance)["status"] == "valid", expected)
                self.both("detection-record", instance, expected)

    def test_target_documents(self):
        for tid in tg.ids():
            with open(os.path.join(ROOT, "targets", tid + ".json"), encoding="utf-8") as handle:
                self.both("target", json.load(handle), True)

    def test_labels(self):
        self.both("labels", LABELS, True)
        self.assertTrue(labels.check_labels(LABELS)["valid"])
        for key in labels.REQUIRED:
            broken = copy.deepcopy(LABELS)
            del broken[key]
            self.assertFalse(labels.check_labels(broken)["valid"])
            self.both("labels", broken, False)

    def test_capture_lines(self):
        capture_text, _dump, _expected = synth.build_interop()
        gapped = fx.capture_text([fx.plane(), fx.plane([(1, 1)])], gaps_before=[1])
        doc = schema("capture-container")
        for text in (capture_text, gapped):
            for line in text.splitlines():
                self.assertEqual(minischema.errors(json.loads(line), doc), [])
        self.assertNotEqual(minischema.errors({"type": "frame", "seq": 0, "t": 0}, doc), [])
        self.assertNotEqual(minischema.errors({"type": "end", "frames": 1}, doc), [])

    def test_evidence_report(self):
        cap = fx.capture([fx.plane([(0, 0), (7, 0)])])
        match = matcher.run(cap, [fx.record()])
        doc = {"schema": "wpc-labels/0.1", "capture_id": "synthetic.test", "representation": "synthetic/binary",
               "labeller": "a", "reviewed_by": None, "episodes": [], "negatives": [], "unknown": []}
        result = metrics.evaluate(match, doc, cap)
        report = evidence.build("r-1", "1", "2026-12-21", "synthetic", [(cap, match, doc, result)], match["options"])
        self.both("evidence-report", report, True)
        self.assertEqual(evidence.check(report), [])
        broken = dict(report, date="21/12/2026")
        self.assertNotEqual(evidence.check(broken), [])
        self.both("evidence-report", broken, False)
        with self.assertRaises(ValueError):
            evidence.build("r-1", "1", "today", "synthetic", [(cap, match, doc, result)], {})
        with self.assertRaises(ValueError):
            evidence.build("r-1", "1", "2026-12-21", "emulated", [(cap, match, doc, result)], match["options"])
        unknown = fx.capture([fx.plane([(0, 0), (7, 0)])], kind=None)
        with self.assertRaises(ValueError):
            evidence.build("r-1", "1", "2026-12-21", "synthetic", [(unknown, match, doc, result)], match["options"])
        self.assertEqual(report["inputs"]["captures"][0]["evidence_kind"], "synthetic")
        self.assertEqual(report["inputs"]["identities"], "pseudonymous")
        leaked = copy.deepcopy(report)
        leaked["inputs"]["captures"][0]["capture_id"] = "sha256:" + "ab" * 32
        self.assertNotEqual(evidence.check(leaked), [])
        private = evidence.build("r-1", "1", "2026-12-21", "synthetic", [(cap, match, doc, result)],
                                 match["options"], identities="content-bound")
        self.assertEqual(evidence.check(private), [])
        self.assertEqual(private["inputs"]["captures"][0]["capture_id"], "synthetic.test")
        with self.assertRaises(ValueError):
            evidence.build("r-1", "1", "2026-12-21", "synthetic", [(cap, match, doc, result)], {}, identities="open")
        self.assertNotEqual(evidence.check(dict(report, date="2026-12-21\n")), [])
        self.both("evidence-report", dict(report, date="2026-12-21\n"), False)

    def test_one_revision_id_grammar(self):
        with open(os.path.join(ROOT, "schemas", "catalogue.schema.json"), encoding="utf-8") as handle:
            catalogue = json.load(handle)
        self.assertEqual(catalogue["$defs"]["revision_id"]["pattern"], records.REVISION_PATTERN)
        real = schema("detection-record")["allOf"][0]["else"]["properties"]["revision_ids"]["items"]
        self.assertEqual(real["pattern"], records.REVISION_PATTERN)
        header_pattern = schema("capture-container")["$defs"]["header"]["properties"]["revision_id"]
        for revision, is_catalogue_id in (("twilight-zone@9.2", True), ("some-title@1.0~st_10", True),
                                          ("twilight-zone@9.4h", True), ("fixture-v1", False),
                                          ("twilight-zone@9.2\n", False), ("x@1.0~", False), ("x@1.0~A", False),
                                          ("x@-1", False), ("Twilight Zone 9.2", False)):
            with self.subTest(revision=revision):
                self.assertEqual(bool(records.REVISION_RE.match(revision)), is_catalogue_id)
                self.assertEqual(minischema.errors(revision, catalogue["$defs"]["revision_id"]) == [], is_catalogue_id)
                synthetic_ok = bool(records.ID_RE.match(revision))
                self.assertEqual(minischema.errors(revision, header_pattern) == [], is_catalogue_id or synthetic_ok)
                record = fx.record(fx.REAL, title_id=revision.split("@")[0] if "@" in revision else "fixture",
                                   revision_ids=[revision])
                python_ok = records.check_record(record)["status"] == "valid"
                if records.SLUG_RE.match(record["title_id"]):
                    self.assertEqual(python_ok, is_catalogue_id)
                    self.both("detection-record", record, is_catalogue_id)

    def test_minischema_pattern_is_anchored_like_ecma(self):
        self.assertEqual(minischema.errors("ab\n", {"type": "string", "pattern": "^[a-z]+$"}),
                         ["$: pattern mismatch"])
        self.assertEqual(minischema.errors("ab", {"type": "string", "pattern": "^[a-z]+$"}), [])


if __name__ == "__main__":
    unittest.main()
