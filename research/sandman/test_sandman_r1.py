"""Tests on short authentic excerpts provided by user; no synthetic training corpus."""
import unittest
from sandman_r1 import analyze

class TestSandman(unittest.TestCase):
    def test_request_is_not_observation(self):
        result = analyze("Mr. Sandman, bring me a dream")
        self.assertTrue(result["epistemic"]["wish_or_imagined"])
        self.assertFalse(result["epistemic"]["verified_real_world_event"])
        self.assertFalse(result["training_allowed"])
    def test_lone_and_activation(self):
        result = analyze("Sandman, I'm so alone\nPlease turn on your magic beam")
        self.assertIn("LONELINESS", result["labels"])
        self.assertIn("ACTIVATION", result["labels"])
    def test_collective_shift(self):
        self.assertIn("COLLECTIVE_SHIFT", analyze("Mr. Sandman, bring us a dream")["labels"])
    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            analyze(" ")
    def test_repeat_deduplicated(self):
        self.assertEqual(analyze("Mr. Sandman, bring me a dream\nMr. Sandman, bring me a dream")["repeated_line_types"], 1)

if __name__ == "__main__":
    unittest.main()
