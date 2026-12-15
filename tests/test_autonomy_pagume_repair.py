"""Offline format and HTTP classification checks; no training evidence."""
import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError
from email.message import Message
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"modules/autonomy_loop"))
from pagume_learning import normalize_hint, http_hold, queue_roots, reconcile_control, instant

class PagumeRepairTests(unittest.TestCase):
    def test_legacy_normalization_is_nonmutating(self):
        old={"repository":"Hawkar-usls/Janus-Demiurge",
             "workflow":".github/workflows/janus-demiurge-conductor.yml",
             "control":{"run_id":49481795405,"workflow":".github/workflows/janus-demiurge-conductor.yml"}}
        got=normalize_hint(old)
        self.assertEqual(got["control"]["repository"],old["repository"])
        self.assertNotIn("repository",old["control"])
        self.assertEqual(normalize_hint(got),got)

    def test_explicit_mismatch_rejected(self):
        old={"repository":"Hawkar-usls/Janus-Demiurge","workflow":"x",
             "control":{"repository":"Hawkar-usls/Janus","workflow":"x"}}
        with self.assertRaises(ValueError): normalize_hint(old)
        old["control"]={"workflow":"y"}
        with self.assertRaises(ValueError): normalize_hint(old)

    def test_rate_stop_and_status(self):
        headers=Message()
        headers["X-RateLimit-Remaining"]="0"
        headers["Retry-After"]="60"
        for code in (401,403,429):
            x=http_hold(HTTPError("https://api.github.com",code,"",headers,None))
            self.assertTrue(x["stop_pass"])
            self.assertEqual(x["http_status"],code)
            self.assertEqual(x["rate_remaining"],0)
            self.assertEqual(x["retry_after_seconds"],60)
        self.assertFalse(http_hold(HTTPError("https://api.github.com",404,"",headers,None))["stop_pass"])

    def test_queue_capacity_tracks_upstream_contract(self):
        q={"roots":[{} for _ in range(266)],"candidate_groups":266,
           "candidate_capacity":512,"capacity_remaining":246}
        self.assertEqual(queue_roots(q)[1],512)
        stale={**q,"candidate_capacity":256}
        with self.assertRaises(ValueError): queue_roots(stale)
        corrupt={**q,"capacity_remaining":0}
        with self.assertRaises(ValueError): queue_roots(corrupt)

    def test_late_control_overlay_does_not_mutate_failure(self):
        cutoff=instant("2026-12-15T18:22:41Z")
        hint={"repository":"Hawkar-usls/Janus-Demiurge","run_id":49614896552,
              "run_attempt":1,"workflow":".github/workflows/janus-research-spine.yml",
              "head":"878ae5961489d94e7d6895c0b5ce49284a44eb55",
              "created_at":"2026-12-15T18:26:35Z","source_conclusion":"failure","control":None}
        control={**hint,"run_id":49643061030,"head":"b51f63dbb3fe410c213a04b84176f79aff32dbc4",
                 "created_at":"2026-12-15T20:45:00Z","source_conclusion":"success"}
        control.pop("control")
        result=reconcile_control(hint,[control],cutoff)
        self.assertEqual(result["control"],control)
        self.assertIsNone(hint["control"])
        self.assertIsNone(reconcile_control(hint,[{**control,"head":hint["head"]}],cutoff)["control"])
        self.assertIsNone(reconcile_control(hint,[{**control,"created_at":"2026-12-15T18:00:00Z"}],cutoff)["control"])
        self.assertIsNone(reconcile_control(hint,[{**control,"workflow":"other"}],cutoff)["control"])
