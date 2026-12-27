import base64
import json
import unittest

from tools.conductor_receipt_archive_relay import validate_ocean_pair

CANDIDATE = "02fac827d51efabaa5849ed14e37ab67ba982cf3ff8af1588feb70e6d0f5b685"


def pair():
    ocean = {
        "schema": "janus.ocean.existing_receipt_confluence.r1",
        "status": "OBSERVATION_ONLY", "source_count": 1,
        "training_authorized": False, "promotion_authority": False,
        "new_scheduler": False, "independent_exam": False,
        "sources": [{"role": "native_anchor", "source_schema": "janus.g68.independent_survive_maat_entry.r1",
                     "candidate_sha256": CANDIDATE, "bytes_sha256": "a" * 64,
                     "survive_status": "HOLD", "maat_status": "HOLD",
                     "reported_status": "HOLD"}]
    }
    back = {"schema": "janus.ocean.r3.confluence_return_witness.r1",
            "status": "OBSERVED_HOLD", "candidate_sha256": CANDIDATE,
            "consumer": "experiments/ocean_transformer/ocean_r3_registry_bridge.py",
            "survive_status": "HOLD", "maat_status": "HOLD",
            "registry_chronology_changed": False,
            "training_authorized": False, "promotion_authority": False}
    return ocean, back


def validate(o, b):
    return validate_ocean_pair(json.dumps(o).encode(), json.dumps(b).encode())


class OceanRelayContract(unittest.TestCase):
    def test_valid_hold(self):
        self.assertEqual(validate(*pair()), CANDIDATE)

    def test_reject_changed_gate(self):
        o, b = pair()
        b["maat_status"] = "PASS"
        with self.assertRaisesRegex(ValueError, "OCEAN_INDEPENDENT_GATE_HOLD"):
            validate(o, b)

    def test_reject_candidate_mismatch(self):
        o, b = pair()
        b["candidate_sha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "OCEAN_CANDIDATE_IDENTITY"):
            validate(o, b)

    def test_reject_training_authority(self):
        o, b = pair()
        o["training_authorized"] = True
        with self.assertRaisesRegex(ValueError, "OCEAN_AUTHORITY"):
            validate(o, b)

    def test_reject_extra_source(self):
        o, b = pair()
        o["sources"].append(o["sources"][0].copy())
        with self.assertRaisesRegex(ValueError, "OCEAN_SOURCE_COUNT"):
            validate(o, b)


if __name__ == "__main__":
    unittest.main()
