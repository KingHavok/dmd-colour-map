"""Baseline matcher: hits, activations, gaps, conflicts, wrong planes, priority, scope, ambiguity."""
import unittest

from wpcmask import matcher
from wpcmask import records as rec
from wpcmask import synth
from tests.synthetic import factory as fx

TWO_DOTS = fx.FIXTURE["geometry"]
BOTH = fx.plane([(0, 0), (7, 0)])
LEFT = fx.plane([(0, 0)])
BLANK = fx.plane()
CORNER = fx.plane([(0, 0), (7, 0), (127, 31)])
WIDE = {"width": 128, "height": 32, "keep_spans": [[0, 0, 1], [0, 7, 8], [31, 127, 128]]}


def indicator(**extra):
    return fx.record(**extra)


class HitsAndActivations(unittest.TestCase):
    def test_raw_hits_and_grouping(self):
        cap = fx.capture([BLANK, BOTH, BOTH, BLANK, BOTH, LEFT, BOTH, BOTH])
        result = matcher.run(cap, [indicator()])
        self.assertEqual(result["status"], "evaluated")
        info = result["records"]["fixture.two-dots.v1"]
        self.assertEqual(info["raw_hits"], [[1, 3], [4, 5], [6, 8]])
        self.assertEqual(info["raw_hit_fields"], 5)
        self.assertEqual([(a["start"], a["end"], a["hits"]) for a in result["activations"]],
                         [(1, 3, 2), (4, 5, 1), (6, 8, 2)])
        self.assertEqual(result["activations"][0]["t_start"], 1100)
        self.assertEqual(result["counts"]["activations"], 3)

    def test_merge_gap(self):
        cap = fx.capture([BLANK, BOTH, BOTH, BLANK, BOTH, LEFT, LEFT, BOTH])
        result = matcher.run(cap, [indicator()], merge_gap=1)
        self.assertEqual([(a["start"], a["end"], a["hits"]) for a in result["activations"]], [(1, 5, 3), (7, 8, 1)])
        with self.assertRaises(ValueError):
            matcher.run(cap, [indicator()], merge_gap=-1)
        with self.assertRaises(ValueError):
            matcher.run(cap, [indicator()], default_retrigger="sometimes")

    def test_gaps_split_activations_and_reset_history(self):
        fields = [BOTH, BOTH, BOTH, BOTH, BOTH, BOTH]
        for kwargs in (dict(gaps_before=[3]), dict(seqs=[0, 1, 2, 10, 11, 12])):
            with self.subTest(kwargs=kwargs):
                cap = fx.capture(fields, **kwargs)
                self.assertEqual(cap.integrity["segments"], [[0, 3], [3, 6]])
                result = matcher.run(cap, [indicator(retrigger="forbidden")], merge_gap=5)
                acts = result["activations"]
                self.assertEqual([(a["start"], a["end"], a["segment"]) for a in acts], [(0, 3, 0), (3, 6, 1)])
                self.assertEqual([a["retrigger"] for a in acts], [False, False])

    def test_retrigger_flags(self):
        cap = fx.capture([BOTH, BLANK, BOTH, BLANK, CORNER, BLANK, BOTH])
        other = fx.detector("other.corner", "fixture.other", WIDE, [fx.key(CORNER, WIDE)])
        result = matcher.run(cap, [indicator(retrigger="forbidden"), other])
        flags = [(a["record_id"], a["start"], a["retrigger"]) for a in result["activations"]]
        self.assertEqual(flags, [("fixture.two-dots.v1", 0, False), ("fixture.two-dots.v1", 2, True),
                                 ("fixture.two-dots.v1", 4, True), ("other.corner", 4, False),
                                 ("fixture.two-dots.v1", 6, False)])
        allowed = matcher.run(cap, [indicator(), other])
        self.assertFalse(any(a["retrigger"] for a in allowed["activations"]))
        strict_default = matcher.run(cap, [indicator()], default_retrigger="forbidden")
        self.assertEqual(sum(a["retrigger"] for a in strict_default["activations"]), 3)


class Conflicts(unittest.TestCase):
    def test_two_scenes_on_one_field(self):
        cap = fx.capture([BOTH, CORNER, BLANK])
        loose = indicator()
        corner = fx.detector("fixture.corner", "fixture.corner-scene", WIDE, [fx.key(CORNER, WIDE)])
        result = matcher.run(cap, [loose, corner])
        self.assertEqual(result["conflicts"]["fields"], 1)
        self.assertEqual(result["conflicts"]["ranges"],
                         [{"start": 1, "end": 2, "scenes": ["fixture.corner-scene", "fixture.indicator"]}])

    def test_same_scene_twice_is_not_a_conflict(self):
        cap = fx.capture([BOTH])
        second = fx.detector("fixture.two-dots.v2", "fixture.indicator", WIDE, [fx.key(BOTH, WIDE)])
        result = matcher.run(cap, [indicator(), second])
        self.assertEqual(result["conflicts"]["fields"], 0)
        self.assertEqual(result["counts"]["raw_hits"], 2)

    def test_wrong_plane_matches(self):
        fields = [{"lit": BOTH, "bit1": BLANK}, {"lit": LEFT, "bit1": BOTH}, {"lit": BLANK, "bit1": None}]
        cap = fx.capture(fields, plane_ids=("lit", "bit1"))
        record = indicator(plane="binary")
        result = matcher.run(cap, [record], plane_map={"binary": "lit"})
        self.assertEqual(result["records"][record["id"]]["raw_hits"], [[0, 1]])
        self.assertEqual(result["wrong_plane"], [{"record_id": record["id"], "plane": "bit1", "fields": 1,
                                                  "ranges": [[1, 2]]}])
        self.assertEqual(result["counts"]["wrong_plane_fields"], 1)

    def test_unavailable_plane_counts_as_unevaluable(self):
        fields = [{"lit": BOTH, "bit1": BLANK}, {"lit": BOTH, "bit1": None}]
        cap = fx.capture(fields, plane_ids=("lit", "bit1"))
        result = matcher.run(cap, [indicator()], plane_map={"binary": "bit1"})
        self.assertEqual(result["records"]["fixture.two-dots.v1"]["unevaluable_fields"], 1)
        self.assertEqual(result["records"]["fixture.two-dots.v1"]["raw_hit_fields"], 0)


class Priority(unittest.TestCase):
    def setUp(self):
        self.cap = fx.capture([BOTH, CORNER, CORNER, BLANK])
        self.loose = indicator()
        self.strict = fx.detector("fixture.corner", "fixture.corner-scene", WIDE, [fx.key(CORNER, WIDE)])

    def test_earlier_rule_hides_a_good_detector(self):
        result = matcher.run(self.cap, [self.loose, self.strict], priority="bank-order-first-match")
        self.assertEqual(result["options"]["priority"], "bank-order-first-match")
        self.assertEqual(result["priority"]["hidden"], [{"hidden_record": "fixture.corner", "by_record": "fixture.two-dots.v1",
                                                         "fields": 2, "ranges": [[1, 3]], "different_scene": True}])
        self.assertEqual([a["record_id"] for a in result["activations"]], ["fixture.two-dots.v1"])
        self.assertEqual(result["records"]["fixture.corner"]["raw_hit_fields"], 2)
        self.assertEqual(result["records"]["fixture.corner"]["winning_hit_fields"], 0)
        self.assertEqual(result["counts"]["hidden_matches"], 2)

    def test_reordering_the_bank(self):
        result = matcher.run(self.cap, [self.strict, self.loose], priority="bank-order-first-match")
        self.assertEqual(result["priority"]["hidden"][0]["hidden_record"], "fixture.two-dots.v1")
        self.assertEqual(sorted((a["record_id"], a["start"]) for a in result["activations"]),
                         [("fixture.corner", 1), ("fixture.two-dots.v1", 0)])

    def test_priority_is_off_by_default_and_per_target(self):
        result = matcher.run(self.cap, [self.loose, self.strict])
        self.assertEqual(result["priority"], {"model": "not-emulated", "hidden": []})
        msb = fx.detector("fixture.corner-msb0", "fixture.corner-scene", WIDE, [fx.key(CORNER, WIDE, fx.MSB0)],
                          target_id=fx.MSB0)
        separate = matcher.run(self.cap, [self.loose, msb], priority="bank-order-first-match")
        self.assertEqual(separate["priority"]["hidden"], [])
        with self.assertRaises(ValueError):
            matcher.run(self.cap, [self.loose], priority="last-match")


class Scope(unittest.TestCase):
    def test_unknown_capture_revision_is_never_matched(self):
        cap = fx.capture([BOTH, BOTH], revision_id="fixture-v9")
        result = matcher.run(cap, [indicator(revision_ids=["fixture-v1", "fixture-v9"])],
                             known_revisions={"fixture-v1"})
        self.assertEqual(result["status"], "unknown-revision")
        self.assertEqual(result["activations"], [])
        self.assertEqual(result["counts"]["raw_hits"], 0)
        self.assertEqual(result["counts"]["records_not_evaluated"], 1)
        self.assertFalse(any(row["evaluated"] for row in result["bank"]))

    def test_unknown_record_revision_and_target(self):
        cap = fx.capture([BOTH, BOTH])
        bank = [indicator(id="a.unknown-rev", revision_ids=["fixture-v1", "fixture-v9"]),
                indicator(id="b.unknown-target", target="pin2dmd-guess-v0"),
                indicator(id="c.invalid", keys_hex=["F688171D"]),
                indicator(id="d.good")]
        result = matcher.run(cap, bank, known_revisions={"fixture-v1"})
        statuses = {row["record_id"]: (row["status"], row["evaluated"]) for row in result["bank"]}
        self.assertEqual(statuses, {"a.unknown-rev": ("unknown", False), "b.unknown-target": ("unknown", False),
                                    "c.invalid": ("invalid", False), "d.good": ("valid", True)})
        self.assertEqual(sorted(result["records"]), ["d.good"])
        self.assertEqual({a["record_id"] for a in result["activations"]}, {"d.good"})

    def test_out_of_scope_and_transfer(self):
        cap = fx.capture([BOTH], revision_id="fixture-v2")
        result = matcher.run(cap, [indicator()])
        self.assertEqual(result["bank"][0]["status"], "out-of-scope")
        self.assertEqual(result["activations"], [])
        transfer = matcher.run(cap, [indicator()], transfer=True)
        self.assertTrue(transfer["bank"][0]["transfer"])
        self.assertEqual(len(transfer["activations"]), 1)
        unscoped_cap = fx.capture([BOTH], revision_id=None)
        unscoped = matcher.run(unscoped_cap, [indicator()])
        self.assertEqual((unscoped["bank"][0]["status"], unscoped["bank"][0]["evaluated"]),
                         ("capture-revision-unknown", False))
        self.assertEqual(unscoped["activations"], [])
        forced = matcher.run(unscoped_cap, [indicator()], transfer=True)
        self.assertEqual((forced["bank"][0]["transfer"], forced["bank"][0]["reasons"]),
                         (True, ["capture-revision-unknown"]))
        self.assertEqual(len(forced["activations"]), 1)

    def test_plane_mapping_is_explicit(self):
        cap = fx.capture([{"lit": BOTH}], plane_ids=("lit",))
        result = matcher.run(cap, [indicator()])
        self.assertEqual(result["bank"][0]["status"], "plane-unavailable")
        mapped = matcher.run(cap, [indicator()], plane_map={"binary": "lit"})
        self.assertEqual(len(mapped["activations"]), 1)

    def test_rejected_capture_is_not_matched(self):
        text = fx.capture_text([BOTH, BOTH]).replace('"t":1100', '"t":900')
        from wpcmask.capture import container
        cap = container.read_text(text)
        self.assertEqual(cap.integrity["status"], "rejected")
        self.assertEqual(matcher.run(cap, [indicator()])["status"], "rejected-capture")

    def test_duplicate_record_ids(self):
        result = matcher.run(fx.capture([BOTH]), [indicator(), indicator()])
        self.assertEqual([row["status"] for row in result["bank"]], ["valid", "invalid"])
        self.assertEqual(result["counts"]["records_evaluated"], 1)



def tz_record(record_id="tz.indicator.v1", revisions=("twilight-zone@9.2",), romsets=("pinmame:tz_92",),
              representation="pinmame-dmd-txt/v1", **extra):
    """A real (candidate) record for the pilot title, on original synthetic content."""
    out = fx.record(fx.REAL, id=record_id, title_id="twilight-zone", revision_ids=list(revisions),
                    romset_ids=list(romsets), scene_id="tz.indicator", geometry=TWO_DOTS,
                    keys_hex=["f688171d"], capture_representation=representation)
    out.update(extra)
    return out


def emulated_capture(fields, **kwargs):
    """Synthetic content in a container that declares itself an emulated text-dump capture."""
    kwargs.setdefault("kind", "emulated")
    kwargs.setdefault("representation", "pinmame-dmd-txt/v1")
    kwargs.setdefault("revision_id", None)
    return fx.capture(fields, **kwargs)


def bank_row(result, index=0):
    row = result["bank"][index]
    return row["status"], row["evaluated"], row["transfer"]


class ScopeByIdentity(unittest.TestCase):
    def test_revision_specific_record_on_a_capture_without_revision(self):
        cap = emulated_capture([BOTH])
        result = matcher.run(cap, [tz_record()])
        # Nothing was tested, so the run is not reported as evaluated.
        self.assertEqual(result["status"], "no-records-evaluated")
        self.assertEqual(result["counts"]["records_evaluated"], 0)
        self.assertEqual(bank_row(result), ("capture-revision-unknown", False, False))
        self.assertEqual(result["counts"]["raw_hits"], 0)
        forced = matcher.run(cap, [tz_record()], transfer=True)
        self.assertEqual(bank_row(forced), ("valid", True, True))
        self.assertIn("capture-revision-unknown", forced["bank"][0]["reasons"])

    def test_9_2_record_on_a_9_4h_capture_is_out_of_scope_or_flagged_transfer(self):
        cap = emulated_capture([BOTH], title_id="twilight-zone", revision_id="twilight-zone@9.4h",
                               romset_id="pinmame:tz_94h")
        result = matcher.run(cap, [tz_record()])
        self.assertEqual(bank_row(result), ("out-of-scope", False, False))
        self.assertEqual(result["capture"]["revision_id"], "twilight-zone@9.4h")
        transfer = matcher.run(cap, [tz_record()], transfer=True)
        self.assertEqual(bank_row(transfer), ("valid", True, True))
        same = emulated_capture([BOTH], title_id="twilight-zone", revision_id="twilight-zone@9.2",
                                romset_id="pinmame:tz_92")
        self.assertEqual(bank_row(matcher.run(same, [tz_record()])), ("valid", True, False))

    def test_romset_outside_the_record_is_out_of_scope(self):
        cap = emulated_capture([BOTH], revision_id="twilight-zone@9.2", romset_id="pinmame:tz_92x")
        result = matcher.run(cap, [tz_record()])
        self.assertEqual(bank_row(result), ("out-of-scope", False, False))
        self.assertIn("capture ROM set pinmame:tz_92x not in record", result["bank"][0]["reasons"])

    def test_other_title_is_never_evaluated(self):
        cap = emulated_capture([BOTH], title_id="example-title", revision_id="twilight-zone@9.2")
        for transfer in (False, True):
            self.assertEqual(bank_row(matcher.run(cap, [tz_record()], transfer=transfer))[:2],
                             ("other-title", False))

    def test_synthetic_record_never_matches_a_non_synthetic_capture(self):
        for kind in ("emulated", "physical", None):
            with self.subTest(kind=kind):
                cap = fx.capture([BOTH], kind=kind)
                for transfer in (False, True):
                    result = matcher.run(cap, [indicator()], transfer=transfer)
                    self.assertEqual(bank_row(result)[:2], ("synthetic-record-on-non-synthetic-capture", False))
                    self.assertEqual(result["counts"]["raw_hits"], 0)

    def test_representation_mismatch(self):
        cap = emulated_capture([BOTH], revision_id="twilight-zone@9.2")
        probe_record = tz_record(representation="wpc-lab-probe/v1")
        result = matcher.run(cap, [probe_record])
        self.assertEqual(bank_row(result), ("representation-mismatch", False, False))
        self.assertEqual(result["options"]["cross_representation"], False)
        crossed = matcher.run(cap, [probe_record], cross_representation=True)
        self.assertEqual(bank_row(crossed), ("valid", True, False))
        self.assertTrue(crossed["bank"][0]["cross_representation"])
        self.assertEqual(crossed["options"]["cross_representation"], True)
        self.assertEqual(crossed["counts"]["raw_hits"], 1)
        native = matcher.run(cap, [tz_record()])
        self.assertEqual(bank_row(native), ("valid", True, False))
        self.assertFalse(native["bank"][0]["cross_representation"])

    def test_malformed_identity_in_a_programmatic_header_is_refused_not_a_crash(self):
        cap = fx.capture([BOTH])
        cap.header["revision_id"] = ["fixture-v1"]
        result = matcher.run(cap, [indicator()], known_revisions={"fixture-v1"})
        self.assertEqual(result["status"], "bad-capture-header")
        self.assertEqual(result["counts"]["raw_hits"], 0)

    def test_catalogue_view_catches_a_capture_romset_of_another_revision(self):
        view = rec.CatalogueView.from_json({"revisions": [
            {"revision_id": "twilight-zone@9.2", "title_id": "twilight-zone", "romset_ids": ["pinmame:tz_92"]},
            {"revision_id": "twilight-zone@9.4h", "title_id": "twilight-zone", "romset_ids": ["pinmame:tz_94h"]}]})
        cap = emulated_capture([BOTH], revision_id="twilight-zone@9.2", romset_id="pinmame:tz_94h")
        result = matcher.run(cap, [tz_record()], known_revisions=view)
        self.assertEqual(result["status"], "capture-identity-mismatch")
        good = emulated_capture([BOTH], revision_id="twilight-zone@9.2", romset_id="pinmame:tz_92")
        self.assertEqual(matcher.run(good, [tz_record()], known_revisions=view)["status"], "evaluated")


class Ambiguity(unittest.TestCase):
    def test_classes(self):
        positive = BOTH
        outside_only = CORNER
        missing_dot = LEFT
        geometry = {"width": 128, "height": 32, "keep_spans": [[0, 0, 128]]}
        row = fx.plane([(x, 0) for x in range(0, 128, 3)])
        collision = synth.crc_collision(row, geometry, fx.LSB0)
        self.assertNotEqual(collision, row)
        result = matcher.classify_negatives(TWO_DOTS, fx.LSB0, [positive], [outside_only, missing_dot])
        self.assertEqual([n["class"] for n in result["negatives"]], ["indistinguishable-under-mask", "distinct"])
        self.assertEqual(result["positive_keys"], ["f688171d"])
        collided = matcher.classify_negatives(geometry, fx.LSB0, [row], [collision, row])
        self.assertEqual([n["class"] for n in collided["negatives"]],
                         ["checksum-collision", "indistinguishable-under-mask"])
        self.assertEqual(collided["counts"], {"checksum-collision": 1, "distinct": 0,
                                              "indistinguishable-under-mask": 1})

    def test_collision_holds_for_msb0_too(self):
        geometry = {"width": 128, "height": 32, "keep_spans": [[5, 0, 64]]}
        base = fx.plane([(1, 5), (40, 5)])
        collision = synth.crc_collision(base, geometry, fx.MSB0)
        result = matcher.classify_negatives(geometry, fx.MSB0, [base], [collision])
        self.assertEqual(result["negatives"][0]["class"], "checksum-collision")
        with self.assertRaises(ValueError):
            synth.crc_collision(base, TWO_DOTS, fx.LSB0)

    def test_unknown_target(self):
        with self.assertRaises(KeyError):
            matcher.classify_negatives(TWO_DOTS, "nope", [BOTH], [BOTH])


if __name__ == "__main__":
    unittest.main()
