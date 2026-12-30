import unittest
from modules.chosen_one.gradual_curriculum import curriculum
SOURCE = {"artifact_uuid":"JANUS-HOLY-CRINGE-CHOSEN-ONE-COUNTER-BINARY-PROTOCOL-V1.0","safety_and_dignity_firewall":{"symbolic_only":True}}
class TestGradualCurriculum(unittest.TestCase):
    def test_stages_are_incremental(self):
        for i in range(4):
            result=curriculum(i,SOURCE)
            self.assertEqual(result["previous_stages"],list(range(i)))
            self.assertEqual(result["promotion"],"HOLD")
            self.assertEqual(result["mode"],"READ_ONLY_RESEARCH")
    def test_rejects_invalid_stage(self):
        for i in (-1,4,True):
            with self.assertRaises(ValueError): curriculum(i,SOURCE)
    def test_rejects_untrusted_source(self):
        with self.assertRaises(ValueError): curriculum(0,{"artifact_uuid":"fake"})
        with self.assertRaises(ValueError): curriculum(0,{"artifact_uuid":SOURCE["artifact_uuid"]})
if __name__=="__main__": unittest.main()
