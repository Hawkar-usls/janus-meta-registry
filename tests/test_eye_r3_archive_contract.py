import io
import json
import unittest
import zipfile
from unittest.mock import patch
from tools import conductor_receipt_archive_relay as relay


class EyeR3NegativeContract(unittest.TestCase):
    def test_requires_registry_main(self):
        with patch.dict("os.environ", {"GITHUB_REPOSITORY": relay.REGISTRY,
                                       "GITHUB_REF": "refs/heads/not-main", "GITHUB_TOKEN": "test",
                                       "EYE_R3_ARCHIVE": "1"}):
            with self.assertRaisesRegex(ValueError, "REGISTRY_MAIN_ONLY"):
                relay.main()

    def test_rejects_malformed_artifact_digest(self):
        run = {"id": 12345678, "status": "completed", "conclusion": "success",
               "event": "push", "head_repository": {"full_name": relay.REGISTRY},
               "head_sha": "a" * 40, "run_attempt": 1}
        artifact = {"id": 9, "name": "eye-r3-hidden-machine-12345678",
                    "expired": False, "digest": "sha256:" + "0" * 64}
        def fake_request(path, token, *args, **kwargs):
            if path.endswith("/runs?per_page=20"):
                return {"workflow_runs": [run]}
            if path.endswith("/12345678/artifacts?per_page=100"):
                return {"artifacts": [artifact]}
            raise AssertionError(path)
        with patch.object(relay, "request", side_effect=fake_request), patch.object(
                relay, "download_artifact_zip", return_value=b"not-the-artifact"):
            with self.assertRaisesRegex(ValueError, "EYE_ARTIFACT_DIGEST"):
                relay.archive_eye_r3("test")

    def test_rejects_unexpected_zip_layout(self):
        run = {"id": 12345678, "status": "completed", "conclusion": "success",
               "event": "push", "head_repository": {"full_name": relay.REGISTRY},
               "head_sha": "a" * 40, "run_attempt": 1}
        with io.BytesIO() as buf:
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("unexpected.json", json.dumps({"status": "HOLD"}))
            payload = buf.getvalue()
        artifact = {"id": 9, "name": "eye-r3-hidden-machine-12345678",
                    "expired": False, "digest": "sha256:" + relay.digest(payload)}
        def fake_request(path, token, *args, **kwargs):
            if path.endswith("/runs?per_page=20"):
                return {"workflow_runs": [run]}
            if path.endswith("/12345678/artifacts?per_page=100"):
                return {"artifacts": [artifact]}
            raise AssertionError(path)
        with patch.object(relay, "request", side_effect=fake_request), patch.object(
                relay, "download_artifact_zip", return_value=payload):
            with self.assertRaisesRegex(ValueError, "EYE_ARTIFACT_LAYOUT"):
                relay.archive_eye_r3("test")


if __name__ == "__main__":
    unittest.main()
