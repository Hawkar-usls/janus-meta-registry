"""Fail-closed tests for the registry CONDUCTOR receipt relay."""
import base64
import hashlib
import json
import unittest
from tools.conductor_receipt_archive_relay import validate, SOURCE, PREFIX

RUN = 51603980952
ARTIFACT = PREFIX + str(RUN)


def sample(outcome="FAIL"):
    original = json.dumps({"status": outcome, "run_id": RUN, "repository": SOURCE}, separators=(",", ":")).encode()
    return {
        "schema": "janus.conductor.registry_receipt.v1",
        "source": {"repository": SOURCE, "run_id": str(RUN), "run_attempt": "1",
                   "artifact_name": "conductor-r2-organism-observation-" + str(RUN)},
        "original_sha256": hashlib.sha256(original).hexdigest(),
        "original_size_bytes": len(original),
        "original_base64": base64.b64encode(original).decode(),
        "authority": "ARCHIVE_CANDIDATE_ONLY",
        "training_admission": "HOLD_PENDING_SOURCE_AND_EXAM_ISOLATION",
        "independent_maat": False,
    }


class RelayContractTests(unittest.TestCase):
    def test_preserves_negative_outcome(self):
        receipt = sample("FAIL")
        self.assertEqual(validate(json.dumps(receipt).encode(), RUN, ARTIFACT)["original_sha256"],
                         receipt["original_sha256"])

    def test_rejects_tampered_bytes(self):
        receipt = sample()
        receipt["original_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            validate(json.dumps(receipt).encode(), RUN, ARTIFACT)

    def test_rejects_cross_run(self):
        with self.assertRaises(ValueError):
            validate(json.dumps(sample()).encode(), RUN + 1, ARTIFACT)

    def test_rejects_training_admission(self):
        receipt = sample()
        receipt["training_admission"] = "PASS"
        with self.assertRaises(ValueError):
            validate(json.dumps(receipt).encode(), RUN, ARTIFACT)

    def test_rejects_claimed_independent_maat(self):
        receipt = sample()
        receipt["independent_maat"] = True
        with self.assertRaises(ValueError):
            validate(json.dumps(receipt).encode(), RUN, ARTIFACT)


if __name__ == "__main__":
    unittest.main()
