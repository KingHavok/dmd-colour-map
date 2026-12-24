"""wpc-labels/0.1 validation (contract C4)."""
import copy
import unittest

from wpcmask import labels as lab

LABELS = {
    "schema": "wpc-labels/0.1",
    "capture_id": "synthetic.test",
    "representation": "synthetic/binary",
    "labeller": "tester-a",
    "reviewed_by": None,
    "episodes": [{
        "episode_id": "e1", "scene_id": "s.score", "layout_id": None, "entry_field": 2,
        "first_safe_field": 3, "last_acceptable_start_field": 5, "exit_field": 9,
        "confidence": "high", "eligible": True, "variation": {"players": "1"},
    }],
    "negatives": [{"episode_id": "n1", "actual_scene_id": "s.bonus", "start_field": 10,
                   "end_field": 12, "confusable_with": ["s.score"]}],
    "unknown": [{"start_field": 12, "end_field": 14, "note": "transition"}],
}


def changed(path, value):
    out = copy.deepcopy(LABELS)
    target = out
    for part in path[:-1]:
        target = target[part]
    if value is KeyError:
        del target[path[-1]]
    else:
        target[path[-1]] = value
    return out


class Labels(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(lab.check_labels(LABELS), {"valid": True, "errors": []})
        self.assertTrue(lab.check_labels(LABELS, field_count=14)["valid"])

    def test_window_ordering(self):
        for field, value in (("first_safe_field", 1), ("last_acceptable_start_field", 2),
                             ("exit_field", 5), ("last_acceptable_start_field", 9)):
            with self.subTest(field=field, value=value):
                self.assertFalse(lab.check_labels(changed(["episodes", 0, field], value))["valid"])
        self.assertTrue(lab.check_labels(changed(["episodes", 0, "first_safe_field"], 2))["valid"])

    def test_rejections(self):
        cases = [
            (["schema"], "wpc-labels/0.2"),
            (["reviewed_by"], ""),
            (["labeller"], ""),
            (["extra"], 1),
            (["episodes", 0, "confidence"], "certain"),
            (["episodes", 0, "eligible"], 1),
            (["episodes", 0, "variation"], []),
            (["episodes", 0, "entry_field"], -1),
            (["episodes", 0, "entry_field"], 2.0),
            (["episodes", 0, "colour"], "red"),
            (["episodes", 0, "layout_id"], KeyError),
            (["negatives", 0, "end_field"], 10),
            (["negatives", 0, "episode_id"], "e1"),
            (["negatives", 0, "confusable_with"], "s.score"),
            (["unknown", 0, "note"], None),
            (["unknown", 0, "start_field"], 14),
            (["episodes"], {}),
        ]
        for path, value in cases:
            with self.subTest(path=path, value=value):
                self.assertFalse(lab.check_labels(changed(path, value))["valid"])

    def test_capture_length(self):
        self.assertFalse(lab.check_labels(LABELS, field_count=13)["valid"])
        self.assertFalse(lab.check_labels(changed(["episodes", 0, "exit_field"], 20), field_count=14)["valid"])

    def test_not_an_object(self):
        self.assertFalse(lab.check_labels([LABELS])["valid"])


if __name__ == "__main__":
    unittest.main()
