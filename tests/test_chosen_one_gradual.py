import copy
import json
from pathlib import Path
import unittest
from modules.chosen_one.gradual_curriculum import curriculum, SOURCE

class TestGradualCurriculum(unittest.TestCase):
    def setUp(self):
        self.source = json.loads(Path(SOURCE).read_bytes())
    def test_stage_zero_only(self):
        result = curriculum(0, self.source)
        self.assertEqual(result["stage"]["name"], "NOTICE_THE_FRAME")
        self.assertEqual(result["promotion"], "HOLD")
        self.assertEqual(result["mode"], "READ_ONLY_RESEARCH")
        self.assertEqual(result["previous_stages"], [])
    def test_rejects_locked_or_invalid_stage(self):
        for i in (-1, 1, 2, 3, 4, True, 0.0, "0"):
            with self.subTest(stage=i), self.assertRaisesRegex(ValueError, "STAGE_LOCKED"):
                curriculum(i, self.source)
    def test_tampering(self):
        for key in ("founding_thesis", "safety_and_dignity_firewall", "integrity"):
            altered = copy.deepcopy(self.source)
            altered[key] = {}
            with self.subTest(key=key), self.assertRaises(ValueError):
                curriculum(0, altered)
    def test_no_future_prompt(self):
        raw = json.dumps(curriculum(0, self.source))
        for name in ("REFUSE_FALSE_BINARY", "ACT_HERE", "KEEP_KINDNESS"):
            self.assertNotIn(name, raw)
if __name__ == "__main__":
    unittest.main()
