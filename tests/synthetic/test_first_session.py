"""BRIEF section 9, "First work session" step 3, on original synthetic scenes.

* the reference example through the library (not the handover helper);
* one deliberately unsafe detector, caught as a false activation on a labelled negative;
* a negative that differs only outside the mask, reported as indistinguishable-under-mask;
* a last-row change, which repairs the unsafe detector;
* both bit orders: keys never transfer silently between targets.
"""
import unittest

from wpcmask import matcher, metrics, records
from wpcmask import targets as tg
from tests.synthetic import factory as fx

TWO_DOTS = fx.FIXTURE["geometry"]
REPAIRED = {"width": 128, "height": 32, "keep_spans": [[0, 0, 1], [0, 7, 8], [31, 127, 128]]}
INDICATOR = fx.plane([(0, 0), (7, 0)])
# The confusing scene: same two dots, plus a dot in the bottom-right corner (last row).
ALARM = fx.plane([(0, 0), (7, 0), (127, 31)])
BLANK = fx.plane()


def labels_for(capture_id="synthetic.test"):
    return {
        "schema": "wpc-labels/0.1", "capture_id": capture_id, "representation": "synthetic/binary",
        "labeller": "tester-a", "reviewed_by": "tester-b",
        "episodes": [{"episode_id": "ind-1", "scene_id": "fixture.indicator", "layout_id": "two-dots",
                      "entry_field": 1, "first_safe_field": 1, "last_acceptable_start_field": 2,
                      "exit_field": 4, "confidence": "high", "eligible": True, "variation": {}}],
        "negatives": [{"episode_id": "alarm-1", "actual_scene_id": "fixture.alarm", "start_field": 5,
                       "end_field": 8, "confusable_with": ["fixture.indicator"]}],
        "unknown": [],
    }


FIELDS = [BLANK, INDICATOR, INDICATOR, INDICATOR, BLANK, ALARM, ALARM, ALARM, BLANK]


class ReferenceExample(unittest.TestCase):
    def test_fixture_through_the_library(self):
        self.assertEqual(records.check_record(fx.record())["status"], "valid")
        fields = [fx.first_byte(b) for b in (0x81, 0xff, 0x01, 0x80, 0x00)]
        result = matcher.run(fx.capture(fields), [fx.record()])
        self.assertEqual(result["records"]["fixture.two-dots.v1"]["raw_hits"], [[0, 2]])
        target = tg.get(fx.LSB0)
        mask = target.mask_bytes(TWO_DOTS)
        self.assertEqual([target.key(f, mask) for f in fields],
                         ["f688171d", "f688171d", "a2d8ae50", "e6facc35", "b2aa7578"])


class UnsafeDetector(unittest.TestCase):
    def evaluate(self, record):
        cap = fx.capture(FIELDS)
        match = matcher.run(cap, [record])
        return metrics.evaluate(match, labels_for(), cap)

    def test_unsafe_detector_fires_on_the_confusable_negative(self):
        unsafe = fx.record()
        report = self.evaluate(unsafe)
        self.assertEqual(report["timely_recall"]["value"], 1.0)
        self.assertEqual(report["false_activations"]["by_cause"], {"wrong-scene": 1})
        self.assertEqual(report["false_activations"]["negative_episodes_with_false_activation"], 1)
        self.assertEqual(report["precision"], {"numerator": 1, "denominator": 2, "value": 0.5, "status": "ok"})

    def test_negative_differing_only_outside_the_mask_is_indistinguishable(self):
        result = matcher.classify_negatives(TWO_DOTS, fx.LSB0, [INDICATOR], [ALARM])
        self.assertEqual(result["negatives"][0]["class"], "indistinguishable-under-mask")
        self.assertEqual(result["negatives"][0]["key"], "f688171d")

    def test_last_row_change_repairs_it(self):
        positive_key = fx.key(INDICATOR, REPAIRED)
        self.assertNotEqual(positive_key, fx.key(ALARM, REPAIRED))
        self.assertEqual(matcher.classify_negatives(REPAIRED, fx.LSB0, [INDICATOR], [ALARM])["negatives"][0]["class"],
                         "distinct")
        repaired = fx.record(id="fixture.two-dots-corner.v1", geometry=REPAIRED, keys_hex=[positive_key])
        report = self.evaluate(repaired)
        self.assertEqual(report["timely_recall"]["value"], 1.0)
        self.assertEqual(report["false_activations"]["count"], 0)
        self.assertEqual(report["precision"]["value"], 1.0)

    def test_last_row_only_change(self):
        last_row = {"width": 128, "height": 32, "keep_spans": [[31, 0, 128]]}
        no_last_row = {"width": 128, "height": 32, "keep_spans": [[0, 0, 128], [30, 0, 128]]}
        before, after = fx.plane([(3, 0)]), fx.plane([(3, 0), (64, 31)])
        for tid in tg.ids():
            self.assertNotEqual(fx.key(before, last_row, tid), fx.key(after, last_row, tid))
            self.assertEqual(fx.key(before, no_last_row, tid), fx.key(after, no_last_row, tid))


class BothBitOrders(unittest.TestCase):
    GEOMETRY = {"width": 128, "height": 32, "keep_spans": [[0, 0, 3], [31, 125, 128]]}
    FIELD = fx.plane([(0, 0), (1, 0), (127, 31)])

    def test_keys_never_transfer_between_targets(self):
        lsb_key = fx.key(self.FIELD, self.GEOMETRY, fx.LSB0)
        msb_key = fx.key(self.FIELD, self.GEOMETRY, fx.MSB0)
        self.assertNotEqual(lsb_key, msb_key)
        cap = fx.capture([self.FIELD])
        good = fx.detector("bits.lsb0", "fixture.bits", self.GEOMETRY, [lsb_key], fx.LSB0)
        relabelled = fx.detector("bits.relabelled", "fixture.bits", self.GEOMETRY, [lsb_key], fx.MSB0)
        native = fx.detector("bits.msb0", "fixture.bits", self.GEOMETRY, [msb_key], fx.MSB0)
        result = matcher.run(cap, [good, relabelled, native])
        hits = {rid: info["raw_hit_fields"] for rid, info in result["records"].items()}
        self.assertEqual(hits, {"bits.lsb0": 1, "bits.relabelled": 0, "bits.msb0": 1})

    def test_symmetric_mask_shows_why_keys_need_a_target_id(self):
        # Under the two-dot mask a field with only the left dot and a field with only the right
        # dot produce the same key string, one under each target.
        left, right = fx.plane([(0, 0)]), fx.plane([(7, 0)])
        self.assertEqual(fx.key(left, TWO_DOTS, fx.LSB0), fx.key(right, TWO_DOTS, fx.MSB0))
        record = fx.record(keys_hex=[fx.key(left, TWO_DOTS, fx.LSB0)])
        result = matcher.run(fx.capture([left, right]), [record])
        self.assertEqual(result["records"][record["id"]]["raw_hits"], [[0, 1]])

    def test_retargeted_record_with_stale_keys_is_only_caught_by_rederivation(self):
        # Documented limitation (targets/reference-binary-msb0-crc32-v1.md): a record whose target
        # is edited while its lsb0 keys are left unchanged still validates, and with a mask that is
        # symmetric within its byte it matches the bit-mirrored content.
        left, right = fx.plane([(0, 0)]), fx.plane([(7, 0)])
        lsb_left_key = fx.key(left, TWO_DOTS, fx.LSB0)
        self.assertEqual(lsb_left_key, "a2d8ae50")
        retargeted = fx.record(id="fixture.left-dot.retargeted", keys_hex=[lsb_left_key], target=fx.MSB0)
        self.assertEqual(records.check_record(retargeted)["status"], "valid")
        result = matcher.run(fx.capture([left, right]), [retargeted])
        self.assertEqual(result["records"][retargeted["id"]]["raw_hits"], [[1, 2]])
        # Re-deriving the keys from the record's positive plane exposes it.
        stale = matcher.verify_keys(retargeted, [left])
        self.assertEqual((stale["status"], stale["not_reproduced"]), ("keys-not-reproduced", ["a2d8ae50"]))
        honest = matcher.verify_keys(fx.record(keys_hex=[lsb_left_key]), [left])
        self.assertEqual((honest["status"], honest["not_reproduced"]), ("all-reproduced", []))
        fixture = matcher.verify_keys(fx.record(), [INDICATOR])
        self.assertEqual(fixture["derived_keys"], ["f688171d"])
        # The handover fixture retargeted to msb0 keeps validating and matching 0x81: the
        # byte is symmetric, so only the documentation and re-derivation protect against it.
        handover_msb = fx.record(target=fx.MSB0)
        self.assertEqual(records.check_record(handover_msb)["status"], "valid")
        self.assertEqual(matcher.verify_keys(handover_msb, [INDICATOR])["status"], "all-reproduced")


if __name__ == "__main__":
    unittest.main()
