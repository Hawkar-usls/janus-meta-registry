"""Unit contracts only, not empirical model results."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"modules/autonomy_loop"))
from survive_diagnostics import classify,compare

class SurviveContracts(unittest.TestCase):
    def test_policy_is_not_weight_degradation(self):
        r={"repository_snapshot":{"target_commit":"a"*40},"model_preflight":{"status":"SKIPPED_POLICY"}}
        self.assertEqual(classify(r),"SHARED_POLICY_HOLD")
        r["repository_snapshot"]["snapshot_error"]="unavailable"
        self.assertEqual(classify(r),"TARGET_TRANSPORT_OR_EVIDENCE_HOLD")
    def test_quota_separate(self):
        self.assertEqual(classify({"repository_snapshot":{"target_commit":"a"*40},"model_preflight":{"status":"QUOTA_EXHAUSTED"}}),"QUOTA_HOLD")
    def test_rejected_parent_retained(self):
        state={"checkpoint_sha256":"a"*64,"last_training_status":"REJECTED"}
        rec={"parent_checkpoint_sha256":"a"*64,"incumbent_eval_loss":1.0,"candidate_eval_loss":1.1,
             "incumbent_anchor_eval_loss":2.0,"candidate_anchor_eval_loss":2.2,"status":"REJECTED","continuity":{"new_steps":120}}
        x=compare(state,rec)
        self.assertTrue(x["rejected_parent_retained"])
        self.assertAlmostEqual(x["metrics"]["eval"]["relative_regression"],0.1)
        self.assertEqual(x["source_gradient_steps"],120)
