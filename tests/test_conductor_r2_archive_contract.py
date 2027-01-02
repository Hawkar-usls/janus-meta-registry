import json
import unittest
from tools.conductor_receipt_archive_relay import validate_r2_candidate

RUN = 12345678
ARTIFACT = "conductor-r2-organism-observation-" + str(RUN)
GOOD = {"schema":"janus.conductor.r2.registry_custody_candidate.v1",
        "source_repository":"Hawkar-usls/Janus-Demiurge",
        "source_run_id":RUN,"source_run_attempt":1,
        "source_head_sha":"a"*40,"source_artifact_name":ARTIFACT,
        "source_receipt_sha256":"b"*64,
        "registry_repository":"Hawkar-usls/janus-meta-registry",
        "registry_workflow":".github/workflows/conductor-receipt-archive.yml",
        "registry_admission":"HOLD_PENDING_REGISTRY_SCHEMA_AND_REMOTE_READBACK",
        "survive":"NOT_EXAMINED","maat":"NOT_EXAMINED",
        "promotion_authority":False,"dispatch_authority":False}

def encode(x):
    return json.dumps(x,sort_keys=True).encode()

class R2ArchiveContract(unittest.TestCase):
    def test_valid_hold_candidate(self):
        self.assertEqual(validate_r2_candidate(encode(GOOD),RUN,ARTIFACT,source_head_sha="a"*40)["maat"],"NOT_EXAMINED")
    def test_reject_cross_run_stale_head_and_fake_pass(self):
        cases=[{**GOOD,"source_run_id":RUN+1},{**GOOD,"source_head_sha":"c"*40},
               {**GOOD,"maat":"PASS"},{**GOOD,"promotion_authority":True},
               {**GOOD,"registry_admission":"PASS"},
               {**GOOD,"schema":"janus.conductor.registry_receipt.v1"}]
        for case in cases:
            with self.subTest(case=case):
                with self.assertRaises(ValueError):
                    validate_r2_candidate(encode(case),RUN,ARTIFACT,source_head_sha="a"*40)
    def test_wrong_artifact(self):
        with self.assertRaises(ValueError):
            validate_r2_candidate(encode(GOOD),RUN,"wrong")
if __name__=="__main__":
    unittest.main()
