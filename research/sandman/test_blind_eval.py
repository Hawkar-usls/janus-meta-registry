import hashlib
import unittest
from blind_eval import evaluate, baseline, candidate

class TestBlindEval(unittest.TestCase):
    def test_wish_future_not_forecast(self):
        self.assertEqual(candidate("I hope it will happen"), "DESIRE")
        self.assertEqual(baseline("I hope it will happen"), "MIXED")
    def test_reject_bad_sha(self):
        with self.assertRaises(ValueError):
            evaluate([dict(id="x",text="hello",label="UNCERTAIN",source_uri="https://example.org",source_sha256="bad",license="test",split="holdout",annotator_ids=["a","b"],annotation_agreement=True,source_document_id="doc1")])
    def test_valid_provenance(self):
        t="I hope it will happen"
        row=dict(id="x",text=t,label="DESIRE",source_uri="https://example.org",source_sha256=hashlib.sha256(t.encode()).hexdigest(),license="test",split="holdout",annotator_ids=["annotator_a","annotator_b"],annotation_agreement=True,source_document_id="doc1")
        result = evaluate([row])
        self.assertEqual(result["admission"], "HOLD")
        self.assertIsNone(result["native_model_result"])
        self.assertNotIn("sandman_candidate", result["results"])

if __name__ == "__main__":
    unittest.main()
