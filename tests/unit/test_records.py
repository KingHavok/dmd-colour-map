"""wpc-detection/0.1 validation: synthetic fixture, real-record evidence and unknown references."""
import unittest

from wpcmask import records as rec
from tests.synthetic import factory as fx


def status(record, **kwargs):
    return rec.check_record(record, **kwargs)["status"]


def codes(record, **kwargs):
    result = rec.check_record(record, **kwargs)
    return [e["code"] for e in result["errors"]] + [u["code"] for u in result["unknown"]]


class Synthetic(unittest.TestCase):
    def test_fixture_is_valid(self):
        result = rec.check_record(fx.record())
        self.assertEqual(result["status"], "valid", result)
        self.assertEqual(result["mask_id"], "mask-v1-da55a8ca5d16aaf3")

    def test_unknown_schema_and_kind(self):
        self.assertEqual(codes(fx.record(schema="wpc-detection/0.2")), ["unknown-schema"])
        self.assertEqual(codes(fx.record(schema=None)), ["unknown-schema"])
        self.assertEqual(codes(fx.record(kind="real")), ["unknown-kind"])
        self.assertEqual(status([fx.record()]), "invalid")

    def test_unknown_and_missing_keys(self):
        self.assertIn("unknown-key", codes(fx.record(colour="red")))
        for key in rec.SYNTHETIC_REQUIRED:
            with self.subTest(key=key):
                self.assertEqual(status(fx.record(**{key: fx.DELETE})), "invalid")

    def test_synthetic_markers_are_required(self):
        self.assertIn("bad-conditions", codes(fx.record(conditions=["coin-play"])))
        self.assertIn("bad-evidence-status", codes(fx.record(evidence={"status": "verified", "report_id": "x"})))
        self.assertIn("missing-evidence", codes(fx.record(evidence={"status": "synthetic-only"})))
        self.assertIn("missing-evidence", codes(fx.record(evidence=None)))

    def test_bad_fields(self):
        cases = [
            (dict(id="Fixture Two"), "bad-id"),
            (dict(title_id="Fixture"), "bad-id"),
            (dict(scene_id=""), "bad-id"),
            (dict(layout_id=7), "bad-id"),
            (dict(revision_ids=[]), "bad-list"),
            (dict(revision_ids=["a", "a"]), "duplicate"),
            (dict(keys_hex=[]), "bad-keys"),
            (dict(keys_hex=["F688171D"]), "bad-key"),
            (dict(keys_hex=["f688171"]), "bad-key"),
            (dict(keys_hex=["f688171d", "f688171d"]), "duplicate"),
            (dict(plane="bit3"), "bad-plane"),
            (dict(geometry={"width": 128, "height": 32, "keep_spans": [[0, 0, 2], [0, 2, 4]]}), "geometry-adjacent"),
            (dict(geometry={"width": 64, "height": 32, "keep_spans": [[0, 0, 1]]}), "dimension-mismatch"),
            (dict(retrigger="sometimes"), "bad-enum"),
        ]
        for change, code in cases:
            with self.subTest(change=change):
                self.assertIn(code, codes(fx.record(**change)))
                self.assertEqual(status(fx.record(**change)), "invalid")
        self.assertEqual(status(fx.record(layout_id=None)), "valid")
        self.assertEqual(status(fx.record(retrigger="forbidden")), "valid")

    def test_unknown_target_is_unknown_not_valid(self):
        result = rec.check_record(fx.record(target="pin2dmd-unverified-v0"))
        self.assertEqual(result["status"], "unknown")
        self.assertEqual([u["code"] for u in result["unknown"]], ["unknown-target"])

    def test_unknown_revision_needs_a_catalogue_view(self):
        self.assertEqual(status(fx.record()), "valid")
        self.assertEqual(status(fx.record(), known_revisions={"fixture-v1"}), "valid")
        result = rec.check_record(fx.record(), known_revisions={"fixture-v2"})
        self.assertEqual(result["status"], "unknown")
        self.assertEqual([u["code"] for u in result["unknown"]], ["unknown-revision"])

    def test_errors_win_over_unknowns(self):
        self.assertEqual(status(fx.record(target="nope", keys_hex=[])), "invalid")


class Real(unittest.TestCase):
    def test_complete_real_record_is_valid(self):
        result = rec.check_record(fx.record(fx.REAL))
        self.assertEqual(result["status"], "valid", result)

    def test_missing_mandatory_evidence(self):
        for key in rec.REAL_EXTRA_REQUIRED:
            with self.subTest(key=key):
                result = rec.check_record(fx.record(fx.REAL, **{key: fx.DELETE}))
                self.assertEqual(result["status"], "invalid")
                self.assertEqual([e["code"] for e in result["errors"]], ["missing-evidence"])
        for key in rec.EVIDENCE_REAL_REQUIRED:
            with self.subTest(evidence=key):
                evidence = dict(fx.REAL["evidence"])
                del evidence[key]
                self.assertIn("missing-evidence", codes(fx.record(fx.REAL, evidence=evidence)))

    def test_real_rules(self):
        cases = [
            (dict(revision_ids=["example-title-9.2"]), "bad-id"),
            (dict(revision_ids=["other-title@1.0"]), "bad-id"),
            (dict(romset_ids=["example_10"]), "bad-id"),
            (dict(conditions=["synthetic-only"]), "bad-conditions"),
            (dict(retrigger=None), "bad-enum"),
            (dict(review_status="approved"), "bad-enum"),
            (dict(kind="recommendation"), "unreviewed-recommendation"),
            (dict(record_version=0), "bad-version"),
            (dict(record_version=True), "bad-version"),
            (dict(supersedes=""), "bad-id"),
            (dict(trigger_role=""), "missing-field"),
            (dict(dependencies=[{"kind": "timing"}]), "bad-dependency"),
            (dict(dependencies=None), "bad-list"),
            (dict(confusers=[{"scene_id": "x", "result": "fine"}]), "bad-confuser"),
            (dict(evidence={"status": "synthetic-only", "report_id": "r", "report_version": "1"}), "bad-evidence-status"),
            (dict(evidence={"status": "experimental", "report_id": "r", "report_version": "1",
                            "tests": {"replay": "verified"}}), "bad-test-value"),
            (dict(evidence={"status": "experimental", "report_id": "r", "report_version": "1",
                            "tests": {"arcade": "passed"}}), "unknown-key"),
        ]
        for change, code in cases:
            with self.subTest(change=change):
                self.assertIn(code, codes(fx.record(fx.REAL, **change)))
        reviewed = fx.record(fx.REAL, kind="recommendation", review_status="reviewed",
                             dependencies=[{"kind": "priority", "description": "must precede bonus rules"}])
        self.assertEqual(status(reviewed), "valid")

    def test_unknown_representation_is_unknown(self):
        result = rec.check_record(fx.record(fx.REAL, capture_representation="ribbon-capture/v9"))
        self.assertEqual(result["status"], "unknown")

    def test_the_container_format_is_not_a_representation(self):
        # A converted text dump keeps "pinmame-dmd-txt/v1"; no capture's representation is the container's name.
        result = rec.check_record(fx.record(fx.REAL, capture_representation="wpc-capture/0.1"))
        self.assertEqual((result["status"], [u["code"] for u in result["unknown"]]),
                         ("unknown", ["unknown-representation"]))
        for representation in ("pinmame-dmd-txt/v1", "wpc-lab-probe/v1"):
            self.assertEqual(status(fx.record(fx.REAL, capture_representation=representation)), "valid")

    def test_absent_test_result_means_unknown(self):
        self.assertEqual(rec.test_results(fx.record(fx.REAL)),
                         {"device": "unknown", "editor": "unknown", "replay": "unknown"})
        evidence = dict(fx.REAL["evidence"], tests={"replay": "passed", "device": "untested"})
        result = rec.check_record(fx.record(fx.REAL, evidence=evidence))
        self.assertEqual(result["status"], "valid")
        self.assertEqual(result["tests"], {"device": "untested", "editor": "unknown",
                                           "replay": "passed"})



class TrailingNewlines(unittest.TestCase):
    """``$`` also matches before a trailing newline; every pattern must refuse it."""

    def test_synthetic_fields(self):
        cases = [
            (dict(keys_hex=["f688171d\n"]), "bad-key"),
            (dict(id="fixture.two-dots.v1\n"), "bad-id"),
            (dict(title_id="fixture\n"), "bad-id"),
            (dict(scene_id="fixture.indicator\n"), "bad-id"),
            (dict(layout_id="two-dots\n"), "bad-id"),
        ]
        for change, code in cases:
            with self.subTest(change=change):
                self.assertIn(code, codes(fx.record(**change)))
                self.assertEqual(status(fx.record(**change)), "invalid")

    def test_real_fields(self):
        cases = [
            (dict(revision_ids=["example-title@1.0\n"]), "bad-id"),
            (dict(romset_ids=["pinmame:example_10\n"]), "bad-id"),
            (dict(alternatives=["other.v1\n"]), "bad-id"),
            (dict(supersedes="example-title.score.v0\n"), "bad-id"),
        ]
        for change, code in cases:
            with self.subTest(change=change):
                self.assertIn(code, codes(fx.record(fx.REAL, **change)))

    def test_a_newline_key_would_never_match(self):
        from wpcmask import targets as tg
        self.assertFalse(tg.get(fx.LSB0).valid_key("f688171d\n"))
        self.assertTrue(tg.get(fx.LSB0).valid_key("f688171d"))


class SyntheticOnlyTarget(unittest.TestCase):
    def test_real_records_cannot_name_a_synthetic_only_target(self):
        for kind, review in (("candidate", "unreviewed"), ("recommendation", "reviewed")):
            with self.subTest(kind=kind):
                record = fx.record(fx.REAL, kind=kind, review_status=review, target=fx.MSB0)
                self.assertEqual(codes(record), ["synthetic-only-target"])
                self.assertEqual(status(record), "invalid")
        self.assertEqual(status(fx.record(target=fx.MSB0)), "valid")


class Consistency(unittest.TestCase):
    def test_self_supersession(self):
        self.assertIn("self-supersession", codes(fx.record(fx.REAL, supersedes=fx.REAL["id"])))
        self.assertEqual(status(fx.record(fx.REAL, supersedes="example-title.score.v0")), "valid")

    def test_condition_both_supported_and_excluded(self):
        record = fx.record(fx.REAL, conditions=["coin-play"], excluded_conditions=["coin-play"])
        self.assertIn("condition-conflict", codes(record))

    def test_synthetic_records_type_check_real_fields_when_present(self):
        cases = [
            (dict(romset_ids=42), "bad-list"),
            (dict(romset_ids=["tz_92"]), "bad-id"),
            (dict(review_status="banana"), "bad-enum"),
            (dict(supersedes=7), "bad-id"),
            (dict(supersedes=fx.FIXTURE["id"]), "self-supersession"),
            (dict(record_version="x"), "bad-version"),
            (dict(dependencies="none"), "bad-list"),
            (dict(confusers={}), "bad-list"),
            (dict(alternatives="x"), "bad-list"),
            (dict(excluded_conditions=["synthetic-only"]), "condition-conflict"),
            (dict(trigger_role=""), "missing-field"),
            (dict(capture_representation=""), "missing-field"),
        ]
        for change, code in cases:
            with self.subTest(change=change):
                self.assertIn(code, codes(fx.record(**change)))
                self.assertEqual(status(fx.record(**change)), "invalid")
        well_formed = fx.record(romset_ids=["pinmame:fixture"], review_status="unreviewed", supersedes=None,
                                record_version=2, dependencies=[], confusers=[])
        self.assertEqual(status(well_formed), "valid")


TZ = {"revisions": [
    {"revision_id": "twilight-zone@9.2", "title_id": "twilight-zone", "romset_ids": ["pinmame:tz_92"]},
    {"revision_id": "twilight-zone@9.4h", "title_id": "twilight-zone", "romset_ids": ["pinmame:tz_94h"]},
]}


def tz(**changes):
    base = dict(title_id="twilight-zone", revision_ids=["twilight-zone@9.2"], romset_ids=["pinmame:tz_92"])
    base.update(changes)
    return fx.record(fx.REAL, **base)


class CatalogueViews(unittest.TestCase):
    def setUp(self):
        self.view = rec.CatalogueView.from_json(TZ)

    def test_consistent_record_is_valid(self):
        self.assertEqual(status(tz(), known_revisions=self.view), "valid")
        both = tz(revision_ids=["twilight-zone@9.2", "twilight-zone@9.4h"],
                  romset_ids=["pinmame:tz_92", "pinmame:tz_94h"])
        self.assertEqual(status(both, known_revisions=self.view), "valid")

    def test_romset_contradicting_revision(self):
        self.assertIn("romset-revision-mismatch", codes(tz(romset_ids=["pinmame:tz_94h"]), known_revisions=self.view))
        missing = tz(revision_ids=["twilight-zone@9.2", "twilight-zone@9.4h"], romset_ids=["pinmame:tz_92"])
        self.assertEqual(codes(missing, known_revisions=self.view), ["romset-revision-mismatch"])
        # Without a view there is nothing to check the ROM sets against.
        self.assertEqual(status(tz(romset_ids=["pinmame:tz_94h"])), "valid")

    def test_unknown_romset_and_title(self):
        result = rec.check_record(tz(romset_ids=["pinmame:tz_92", "pinmame:tz_99"]), known_revisions=self.view)
        self.assertEqual((result["status"], [u["code"] for u in result["unknown"]]), ("unknown", ["unknown-romset"]))
        view = rec.CatalogueView.from_json({"revisions": [{"revision_id": "twilight-zone@9.2", "title_id": "tz"}]})
        self.assertIn("title-mismatch", codes(tz(), known_revisions=view))

    def test_label_collision_suffix(self):
        # Decision log D-012: '~<set>' is appended when two sets of one title share a label.
        view = rec.CatalogueView.from_json({"revisions": [
            {"revision_id": "some-title@1.0~st_10", "title_id": "some-title", "romset_ids": ["pinmame:st_10"]},
            {"revision_id": "some-title@1.0~st_20", "title_id": "some-title", "romset_ids": ["pinmame:st_20"]}]})
        record = tz(title_id="some-title", revision_ids=["some-title@1.0~st_10"], romset_ids=["pinmame:st_10"])
        self.assertEqual(status(record), "valid")
        self.assertEqual(status(record, known_revisions=view), "valid")
        self.assertIn("romset-revision-mismatch", codes(dict(record, romset_ids=["pinmame:st_20"]),
                                                       known_revisions=view))
        self.assertIn("bad-id", codes(dict(record, title_id="other-title")))
        for bad in ("some-title@1.0~", "some-title@1.0~ST_10", "some-title@1.0~st-10", "some-title@~st_10"):
            with self.subTest(revision=bad):
                self.assertIn("bad-id", codes(dict(record, revision_ids=[bad])))

    def test_plain_views_still_work(self):
        for data in (["twilight-zone@9.2"], {"revision_ids": ["twilight-zone@9.2"]}):
            view = rec.CatalogueView.from_json(data)
            self.assertIn("twilight-zone@9.2", view)
            self.assertNotIn(["twilight-zone@9.2"], view)
            self.assertEqual(status(tz(romset_ids=["pinmame:tz_94h"]), known_revisions=view), "valid")

    def test_malformed_views(self):
        for data in ({"revision_ids": "x"}, {"revisions": [{"revision_id": "a", "colour": 1}]},
                     {"revisions": [{"revision_id": "a"}, {"revision_id": "a"}]}, {"revision_ids": [], "revisions": []},
                     {"revisions": [{"revision_id": "a", "romset_ids": "pinmame:a"}]}, [1], "x"):
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    rec.CatalogueView.from_json(data)


if __name__ == "__main__":
    unittest.main()
