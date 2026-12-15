"""Offline format and HTTP classification checks; no training evidence."""
import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError
from email.message import Message
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"modules/autonomy_loop"))
from pagume_learning import normalize_hint, http_hold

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
