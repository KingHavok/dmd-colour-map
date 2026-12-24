"""Metrics on small hand-computed label sets, including undefined denominators.

Scenario A (24 fields, ms clock, t = 1000 + 100 * position). Bank:
  R1 "score.two-dots" (scene s.score, two-dot mask, retrigger allowed): hits wherever both dots
     are lit (BOTH or CORNER fields).
  R2 "bonus.corner" (scene s.bonus, two dots + bottom-right corner, retrigger forbidden): hits on
     CORNER fields only.

  pos  0  1  2  3  4  5  6  7  8  9 10 11 12 13 14 15 16 17 18 19 20 21 22 23
  fld  .  B  .  B  .  B  .  C  .  C  .  B  .  .  .  .  .  .  B  .  B  .  B  .
  e1 s.score  entry 1, safe 2, last 4, exit 6
  e2 s.bonus  entry 7, safe 7, last 7, exit 10
  n1 actual s.attract 10..13 (confusable with s.score)
  e3 s.score  entry 13, safe 13, last 15, exit 18 (no activation: a miss)
  u1 unknown 18..20; position 20-21 unlabelled
  e4 s.score  entry 22, safe 22, last 22, exit 24, not eligible

Hand adjudication:
  R1@1 early (first activation of e1, before the window)       false
  R1@3 timely (in window; latency 1 field = 100 ms)             correct
  R1@5 repeat (retrigger allowed, e1 already recalled)          correct
  R1@7, R1@9 inside e2 (s.bonus)                               false wrong-scene (both stale)
  R1@11 inside n1                                               false wrong-scene
  R1@18 unknown interval                                        unknown (stale)
  R1@20 unlabelled                                              unknown (stale)
  R1@22 ineligible episode                                      unknown
  R2@7 timely (latency 0)                                       correct
  R2@9 second activation in e2, retrigger forbidden             false forbidden-retrigger
Totals: correct 3, false 5, unknown 3; precision 3/8; timely recall 2/3 (e3 missed).
"""
import unittest

from wpcmask import evidence, matcher, metrics
from wpcmask.capture import identity, pinmame_txt, probe
from tests.synthetic import factory as fx

B = fx.plane([(0, 0), (7, 0)])
C = fx.plane([(0, 0), (7, 0), (127, 31)])
O = fx.plane()
WIDE = {"width": 128, "height": 32, "keep_spans": [[0, 0, 1], [0, 7, 8], [31, 127, 128]]}
FIELDS = [O, B, O, B, O, B, O, C, O, C, O, B, O, O, O, O, O, O, B, O, B, O, B, O]
R1 = fx.detector("score.two-dots", "s.score", fx.FIXTURE["geometry"], ["f688171d"], retrigger="allowed")
R2 = fx.detector("bonus.corner", "s.bonus", WIDE, [fx.key(C, WIDE)], retrigger="forbidden")


def episode(eid, scene, entry, safe, last, exit_, eligible=True):
    return {"episode_id": eid, "scene_id": scene, "layout_id": None, "entry_field": entry,
            "first_safe_field": safe, "last_acceptable_start_field": last, "exit_field": exit_,
            "confidence": "high", "eligible": eligible, "variation": {}}


def labels(episodes=(), negatives=(), unknown=(), capture_id="synthetic.test"):
    return {"schema": "wpc-labels/0.1", "capture_id": capture_id, "representation": "synthetic/binary",
            "labeller": "tester-a", "reviewed_by": "tester-b", "episodes": list(episodes),
            "negatives": list(negatives), "unknown": list(unknown)}


SCENARIO_A = labels(
    [episode("e1", "s.score", 1, 2, 4, 6), episode("e2", "s.bonus", 7, 7, 7, 10),
     episode("e3", "s.score", 13, 13, 15, 18), episode("e4", "s.score", 22, 22, 22, 24, eligible=False)],
    [{"episode_id": "n1", "actual_scene_id": "s.attract", "start_field": 10, "end_field": 13,
      "confusable_with": ["s.score"]}],
    [{"start_field": 18, "end_field": 20, "note": "operator walked away"}])


def evaluate(fields, bank, label_doc, priority=None, **capture_kwargs):
    cap = fx.capture(fields, **capture_kwargs)
    match = matcher.run(cap, bank, priority=priority)
    return metrics.evaluate(match, label_doc, cap)


class Helpers(unittest.TestCase):
    def test_ratio(self):
        self.assertEqual(metrics.ratio(3, 8), {"numerator": 3, "denominator": 8, "value": 0.375, "status": "ok"})
        self.assertEqual(metrics.ratio(0, 0), {"numerator": 0, "denominator": 0, "value": None,
                                               "status": "unavailable"})
        self.assertEqual(metrics.ratio(0, 4)["value"], 0.0)

    def test_stats(self):
        self.assertEqual(metrics.stats([]), {"n": 0, "median": None, "p95": None, "max": None})
        self.assertEqual(metrics.stats([5]), {"n": 1, "median": 5, "p95": 5, "max": 5})
        self.assertEqual(metrics.stats([4, 1, 3, 2]), {"n": 4, "median": 2.5, "p95": 4, "max": 4})
        self.assertEqual(metrics.stats(list(range(1, 21)))["p95"], 19)


class ScenarioA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = evaluate(FIELDS, [R1, R2], SCENARIO_A)

    def test_status(self):
        self.assertEqual(self.report["status"], "ok", self.report.get("errors"))

    def test_adjudication(self):
        got = [(r["record_id"], r["start"], r["outcome"], r["cause"]) for r in self.report["adjudication"]]
        self.assertEqual(got, [
            ("score.two-dots", 1, "false", "early"),
            ("score.two-dots", 3, "correct", "timely"),
            ("score.two-dots", 5, "correct", "repeat"),
            ("score.two-dots", 7, "false", "wrong-scene"),
            ("bonus.corner", 7, "correct", "timely"),
            ("score.two-dots", 9, "false", "wrong-scene"),
            ("bonus.corner", 9, "false", "forbidden-retrigger"),
            ("score.two-dots", 11, "false", "wrong-scene"),
            ("score.two-dots", 18, "unknown", "unknown-label"),
            ("score.two-dots", 20, "unknown", "unlabelled"),
            ("score.two-dots", 22, "unknown", "ineligible-episode"),
        ])

    def test_recall_and_precision(self):
        self.assertEqual(self.report["timely_recall"], {"numerator": 2, "denominator": 3, "value": 0.666667,
                                                        "status": "ok"})
        self.assertEqual(self.report["precision"], {"numerator": 3, "denominator": 8, "value": 0.375,
                                                    "status": "ok"})
        self.assertEqual(self.report["activations"], {
            "total": 11, "correct": 3, "false": 5, "unknown": 3, "excluded": 0,
            "unknown_by_reason": {"ineligible-episode": 1, "unknown-label": 1, "unlabelled": 1}})
        self.assertEqual(self.report["episodes"], {"total": 4, "eligible_complete": 3, "eligible_incomplete": 0,
                                                   "ineligible": 1, "missed": ["e3"]})

    def test_false_activations(self):
        false = self.report["false_activations"]
        self.assertEqual(false["count"], 5)
        self.assertEqual(false["by_cause"], {"early": 1, "forbidden-retrigger": 1, "wrong-scene": 3})
        self.assertEqual(false["distinct_causes"], 4)
        self.assertEqual(false["negative_episodes_tested"], 1)
        self.assertEqual(false["negative_episodes_with_false_activation"], 1)
        self.assertEqual(false["observed_negative_hours"], round(300 / 3600000.0, 9))
        self.assertEqual(false["observed_negative_hours_status"], "ok")

    def test_latency(self):
        latency = self.report["latency"]
        self.assertEqual(latency["fields"], {"n": 2, "median": 0.5, "p95": 1, "max": 1})
        self.assertEqual(latency["ms"], {"n": 2, "median": 50.0, "p95": 100.0, "max": 100.0})
        self.assertEqual(latency["misses"], 1)

    def test_conflicts_coverage_cost(self):
        self.assertEqual(self.report["conflicts"], {"multi_scene_fields": 2, "stale_activations_after_exit": 4,
                                                    "priority_losses": "not-evaluated", "wrong_plane_fields": 0})
        coverage = self.report["coverage"]
        self.assertEqual((coverage["fields"], coverage["direct_hit_fields"], coverage["fields_without_direct_hit"]),
                         (24, 9, 15))
        self.assertEqual((coverage["unknown_label_fields"], coverage["unlabelled_fields"]), (2, 4))
        # Retained colour is not modelled, so the uncoloured count is unknown, not 15.
        self.assertEqual(coverage["retained_colour_fields"], "unavailable")
        self.assertEqual(coverage["uncoloured_fields"], "unavailable")
        self.assertEqual(coverage["field_unit"], "captured fields (repeats preserved)")
        self.assertEqual(self.report["field_basis"], {"repeats_preserved": True,
                                                      "unit": "captured fields (repeats preserved)"})
        self.assertEqual(coverage["revision_id"], "fixture-v1")
        self.assertEqual(self.report["cost"], {
            "records": 2, "distinct_masks": 2, "distinct_target_plane_masks": 2, "distinct_keys": 2,
            "worst_case_mask_evaluations_per_field": 2, "worst_case_key_comparisons_per_field": 2,
            "memory": "unavailable", "timing": "unavailable"})


class UndefinedAndIncomplete(unittest.TestCase):
    def test_gap_makes_episode_incomplete_and_ratios_unavailable(self):
        doc = labels([episode("e1", "s.score", 2, 2, 3, 5)])
        report = evaluate([B] * 6, [R1], doc, gaps_before=[3])
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["episodes"]["eligible_complete"], 0)
        self.assertEqual(report["episodes"]["eligible_incomplete"], 1)
        self.assertEqual(report["timely_recall"]["value"], None)
        self.assertEqual(report["timely_recall"]["status"], "unavailable")
        self.assertEqual(report["precision"], {"numerator": 0, "denominator": 0, "value": None,
                                               "status": "unavailable"})
        self.assertEqual([(r["start"], r["outcome"], r["cause"]) for r in report["adjudication"]],
                         [(0, "unknown", "unlabelled"), (3, "excluded", "incomplete-episode")])
        self.assertEqual(report["latency"]["fields"], {"n": 0, "median": None, "p95": None, "max": None})
        self.assertEqual(report["false_activations"]["observed_negative_hours"], None)
        self.assertEqual(report["false_activations"]["observed_negative_hours_status"], "unavailable")

    def test_episode_beyond_a_null_plane_is_incomplete(self):
        fields = [{"binary": B}, {"binary": None}, {"binary": B}]
        doc = labels([episode("e1", "s.score", 0, 0, 1, 3)])
        report = evaluate(fields, [R1], doc)
        self.assertEqual(report["episodes"]["eligible_incomplete"], 1)

    def test_zero_recall_is_a_value_not_unavailable(self):
        doc = labels([episode("e1", "s.score", 0, 0, 1, 3)])
        report = evaluate([O, O, O], [R1], doc)
        self.assertEqual(report["timely_recall"], {"numerator": 0, "denominator": 1, "value": 0.0, "status": "ok"})
        self.assertEqual(report["precision"]["status"], "unavailable")
        self.assertEqual(report["latency"]["misses"], 1)

    def test_late_activation(self):
        doc = labels([episode("e1", "s.score", 0, 0, 1, 5)])
        report = evaluate([O, O, O, B, O], [R1], doc)
        self.assertEqual([(r["start"], r["cause"]) for r in report["adjudication"]], [(3, "late")])
        self.assertEqual(report["false_activations"]["by_cause"], {"late": 1})

    def test_opaque_timebase_has_no_milliseconds(self):
        doc = labels([episode("e1", "s.score", 0, 0, 1, 3)],
                     [{"episode_id": "n1", "actual_scene_id": "s.other", "start_field": 3, "end_field": 4,
                       "confusable_with": []}])
        report = evaluate([O, B, O, O], [R1], doc, unit="opaque-tick")
        self.assertEqual(report["latency"]["fields"]["n"], 1)
        self.assertEqual(report["latency"]["ms"]["status"], "unavailable")
        self.assertIsNone(report["latency"]["ms"]["median"])
        self.assertIsNone(report["false_activations"]["observed_negative_hours"])

    def test_label_conflict(self):
        doc = labels(negatives=[{"episode_id": "n1", "actual_scene_id": "s.score", "start_field": 0,
                                 "end_field": 2, "confusable_with": []}])
        report = evaluate([B, O], [R1], doc)
        self.assertEqual(report["adjudication"][0]["cause"], "label-conflict")


class Priority(unittest.TestCase):
    def test_priority_losses(self):
        strict = fx.detector("fixture.corner", "s.corner", WIDE, [fx.key(C, WIDE)])
        doc = labels([episode("e1", "s.corner", 1, 1, 1, 3)])
        report = evaluate([B, C, C, O], [R1, strict], doc, priority="bank-order-first-match")
        self.assertEqual(report["conflicts"]["priority_losses"], 2)
        self.assertEqual(report["timely_recall"]["value"], 0.0)
        no_priority = evaluate([B, C, C, O], [R1, strict], doc)
        self.assertEqual(no_priority["timely_recall"]["value"], 1.0)
        self.assertEqual(no_priority["conflicts"]["priority_losses"], "not-evaluated")


class Refusals(unittest.TestCase):
    def test_invalid_labels(self):
        doc = labels([episode("e1", "s.score", 3, 2, 3, 5)])
        self.assertEqual(evaluate([O] * 6, [R1], doc)["status"], "invalid-labels")
        too_long = labels([episode("e1", "s.score", 0, 0, 1, 9)])
        self.assertEqual(evaluate([O] * 6, [R1], too_long)["status"], "invalid-labels")

    def test_capture_mismatch(self):
        self.assertEqual(evaluate([O], [R1], labels(capture_id="other"))["status"], "capture-mismatch")

    def test_representation_mismatch(self):
        doc = dict(labels(), representation="wpc-lab-probe/v1")
        report = evaluate([O], [R1], doc)
        self.assertEqual(report["status"], "representation-mismatch")
        self.assertEqual([e["path"] for e in report["errors"]], ["representation"])
        self.assertNotIn("timely_recall", report)

    def test_unknown_revision_is_not_scored(self):
        cap = fx.capture([B], revision_id="fixture-v7")
        match = matcher.run(cap, [R1], known_revisions={"fixture-v1"})
        report = metrics.evaluate(match, labels(), cap)
        self.assertEqual(report["status"], "unknown-revision")
        self.assertNotIn("timely_recall", report)

    def test_no_record_evaluated_is_never_a_result(self):
        # Regression: a bank whose only record cannot be evaluated (plane missing on the capture,
        # or a synthetic record on an emulated capture) used to give status ok, one negative
        # tested and zero false activations.
        negative_only = labels(negatives=[{"episode_id": "n1", "actual_scene_id": "s.attract", "start_field": 0,
                                           "end_field": 2, "confusable_with": ["s.score"]}])
        for cap in (fx.capture([B, O], plane_ids=("lit",)), fx.capture([B, O], kind="emulated")):
            match = matcher.run(cap, [R1])
            self.assertEqual((match["status"], match["counts"]["records_evaluated"]), ("no-records-evaluated", 0))
            report = metrics.evaluate(match, negative_only, cap)
            self.assertEqual(report["status"], "no-records-evaluated")
            self.assertNotIn("false_activations", report)
            with self.assertRaises(ValueError):
                evidence.build("r-noop", "1", "2026-12-21", identity.evidence_kind(cap.header),
                               [(cap, match, negative_only, report)], match["options"])

    def test_negative_counts_as_tested_only_when_a_record_could_fire_on_it(self):
        own_scene = labels(negatives=[{"episode_id": "n1", "actual_scene_id": "s.score", "start_field": 0,
                                       "end_field": 2, "confusable_with": []}])
        report = evaluate([O, O], [R1], own_scene)
        self.assertEqual(report["status"], "ok")
        self.assertEqual((report["false_activations"]["negative_episodes_tested"],
                          report["false_activations"]["negative_episodes_untested"]), (0, 1))
        self.assertEqual(report["false_activations"]["observed_negative_hours_status"], "unavailable")
        other_scene = labels(negatives=[{"episode_id": "n1", "actual_scene_id": "s.attract", "start_field": 0,
                                         "end_field": 2, "confusable_with": ["s.score"]}])
        report = evaluate([O, O], [R1], other_scene)
        self.assertEqual((report["false_activations"]["negative_episodes_tested"],
                          report["false_activations"]["negative_episodes_untested"]), (1, 0))
        # A record whose plane is missing from part of the negative cannot fire there.
        cap = fx.capture([{"binary": O, "lit": O}, {"binary": None, "lit": O}], plane_ids=("binary", "lit"))
        report = metrics.evaluate(matcher.run(cap, [R1]), other_scene, cap)
        self.assertEqual(report["false_activations"]["negative_episodes_tested"], 0)



def dump_rows(points):
    rows = [["0"] * 128 for _ in range(32)]
    for x, y in points:
        rows[y][x] = "3"
    return ["".join(r) for r in rows]


def tz_real(plane="binary", representation="pinmame-dmd-txt/v1"):
    return fx.record(fx.REAL, id="tz.indicator.v1", title_id="twilight-zone", revision_ids=["twilight-zone@9.2"],
                     romset_ids=["pinmame:tz_92"], scene_id="s.score", geometry=fx.FIXTURE["geometry"],
                     keys_hex=["f688171d"], capture_representation=representation, plane=plane)


class AdapterCaptures(unittest.TestCase):
    """Labels are bound to capture content, and adapter field units are stated."""

    def dump(self, frames):
        cap = pinmame_txt.parse(pinmame_txt.render(frames).encode("ascii"), "tz_92.txt")
        identity.declare(cap, revision_id="twilight-zone@9.2")
        return cap

    def test_same_file_name_different_content_is_a_capture_mismatch(self):
        first = self.dump([(1, dump_rows([])), (2, dump_rows([(0, 0), (7, 0)])), (3, dump_rows([]))])
        second = self.dump([(1, dump_rows([(5, 5)])), (2, dump_rows([(0, 0), (7, 0)])), (3, dump_rows([]))])
        self.assertTrue(first.header["capture_id"].startswith("sha256:"))
        self.assertNotEqual(first.header["capture_id"], second.header["capture_id"])
        doc = labels([episode("e1", "s.score", 1, 1, 1, 2)], capture_id=first.header["capture_id"])
        doc["representation"] = "pinmame-dmd-txt/v1"
        bank = [tz_real()]
        ok = metrics.evaluate(matcher.run(first, bank, plane_map={"binary": "lit"}), doc, first)
        self.assertEqual(ok["status"], "ok")
        self.assertEqual(ok["timely_recall"]["value"], 1.0)
        other = metrics.evaluate(matcher.run(second, bank, plane_map={"binary": "lit"}), doc, second)
        self.assertEqual(other["status"], "capture-mismatch")

    def test_text_dump_latency_is_in_written_frames(self):
        cap = self.dump([(1, dump_rows([])), (2, dump_rows([(9, 9)])), (3, dump_rows([(0, 0), (7, 0)]))])
        doc = labels([episode("e1", "s.score", 0, 1, 2, 3)], capture_id=cap.header["capture_id"])
        doc["representation"] = "pinmame-dmd-txt/v1"
        report = metrics.evaluate(matcher.run(cap, [tz_real()], plane_map={"binary": "lit"}), doc, cap)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["field_basis"], {"repeats_preserved": False,
                                                 "unit": "written frames (repeats not preserved)"})
        self.assertEqual(report["latency"]["fields_unit"], "written frames (repeats not preserved)")
        self.assertEqual(report["coverage"]["field_unit"], "written frames (repeats not preserved)")
        self.assertEqual(report["latency"]["fields"]["max"], 1)

    def test_partial_probe_shadow_spoils_only_shadow_episodes(self):
        both = fx.plane([(0, 0), (7, 0)])
        blank = fx.plane()
        shots = ([(1000, 0, 0, 32, blank, blank)] + [(1000 * (i + 1), i, 0, 32, both, both) for i in range(1, 5)]
                 + [(6000, 5, 0, 10, both, both)])
        cap = probe.parse(probe.render(shots), "probe.bin")
        identity.declare(cap, revision_id="twilight-zone@9.2")
        self.assertEqual(cap.integrity["incomplete_windows"][0]["plane"], "shadow")
        doc = labels([episode("e1", "s.score", 1, 1, 2, 6)], capture_id=cap.header["capture_id"])
        doc["representation"] = "wpc-lab-probe/v1"
        page = metrics.evaluate(matcher.run(cap, [tz_real(representation="wpc-lab-probe/v1")],
                                            plane_map={"binary": "page"}), doc, cap)
        self.assertEqual(page["status"], "ok")
        self.assertEqual((page["episodes"]["eligible_complete"], page["episodes"]["eligible_incomplete"]), (1, 0))
        self.assertEqual(page["timely_recall"]["value"], 1.0)
        shadow = metrics.evaluate(matcher.run(cap, [tz_real(representation="wpc-lab-probe/v1")],
                                              plane_map={"binary": "shadow"}), doc, cap)
        self.assertEqual((shadow["episodes"]["eligible_complete"], shadow["episodes"]["eligible_incomplete"]), (0, 1))
        self.assertEqual(shadow["timely_recall"]["status"], "unavailable")
        self.assertEqual(page["field_basis"]["repeats_preserved"], True)

    def test_window_on_an_unread_plane_does_not_spoil_a_container_episode(self):
        fields = [{"page": B, "shadow": B}, {"page": B, "shadow": None}, {"page": O, "shadow": O}]
        doc = labels([episode("e1", "s.score", 0, 0, 1, 3)])
        cap = fx.capture(fields, plane_ids=("page", "shadow"))
        on_shadow = metrics.evaluate(matcher.run(cap, [R1], plane_map={"binary": "shadow"}), doc, cap)
        self.assertEqual((on_shadow["episodes"]["eligible_complete"], on_shadow["episodes"]["eligible_incomplete"]),
                         (0, 1))
        on_page = metrics.evaluate(matcher.run(cap, [R1], plane_map={"binary": "page"}), doc, cap)
        self.assertEqual((on_page["episodes"]["eligible_complete"], on_page["timely_recall"]["value"]), (1, 1.0))


class Aggregate(unittest.TestCase):
    def test_sums_numerators_and_denominators(self):
        first = evaluate(FIELDS, [R1, R2], SCENARIO_A)
        second = evaluate([O, O, O], [R1], labels([episode("e1", "s.score", 0, 0, 1, 3)]))
        bad = {"status": "invalid-labels"}
        out = metrics.aggregate([first, second, bad])
        self.assertEqual(out["all"]["timely_recall"], {"numerator": 2, "denominator": 4, "value": 0.5, "status": "ok"})
        self.assertEqual(out["all"]["precision"], {"numerator": 3, "denominator": 8, "value": 0.375, "status": "ok"})
        self.assertEqual(out["all"]["worst_capture_recall"], 0.0)
        self.assertEqual(out["not-evaluated"]["captures"], 1)
        grouped = metrics.aggregate([first, second], group_by="revision_id")
        self.assertEqual(sorted(grouped), ["fixture-v1"])


if __name__ == "__main__":
    unittest.main()
