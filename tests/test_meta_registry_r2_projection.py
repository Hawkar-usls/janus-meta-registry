import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "research/site/janus_meta_registry_r2_projection.py"
spec = importlib.util.spec_from_file_location("registry_r2", PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class IndependentR2Exam(unittest.TestCase):
    def test_real_catalog_has_three_non_promoting_views(self):
        views = module.project("assets/hrain-full-memory")
        self.assertEqual(set(views), {"knowledge", "provenance", "exam"})
        self.assertEqual(len(views["knowledge"]["entries"]), len(views["provenance"]["entries"]))
        self.assertTrue(all(x["admission"] == "HOLD" for x in views["exam"]["entries"]))
        self.assertTrue(all(x["scientific_status"] == "PENDING" for x in views["exam"]["entries"]))

    def test_tampered_shard_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = Path("assets/hrain-full-memory")
            manifest = json.loads((source / "manifest.json").read_bytes())
            manifest["sharding"]["shards"] = manifest["sharding"]["shards"][:1]
            manifest["coverage"]["cataloged_blob_count"] = manifest["sharding"]["shards"][0]["object_count"]
            (root / "shards").mkdir()
            (root / "manifest.json").write_text(json.dumps(manifest))
            (root / "shards/0000.json").write_bytes((source / "shards/0000.json").read_bytes() + b" ")
            with self.assertRaisesRegex(AssertionError, "SHARD_SHA256_MISMATCH"):
                module.project(root)

    def test_duplicate_and_held_paths_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = Path("assets/hrain-full-memory")
            manifest = json.loads((source / "manifest.json").read_bytes())
            manifest["sharding"]["shards"] = manifest["sharding"]["shards"][:1]
            manifest["coverage"]["cataloged_blob_count"] = manifest["sharding"]["shards"][0]["object_count"]
            (root / "shards").mkdir()
            payload = json.loads((source / "shards/0000.json").read_bytes())
            payload["objects"][1]["path"] = payload["objects"][0]["path"]
            raw = module.canonical(payload)
            manifest["sharding"]["shards"][0]["sha256"] = module.sha(raw)
            (root / "manifest.json").write_text(json.dumps(manifest))
            (root / "shards/0000.json").write_bytes(raw)
            with self.assertRaisesRegex(AssertionError, "DUPLICATE_SOURCE_PATH"):
                module.project(root)
            payload["objects"][1]["path"] = manifest["coverage"]["held_reflection_excluded_paths"][0]
            raw = module.canonical(payload)
            manifest["sharding"]["shards"][0]["sha256"] = module.sha(raw)
            (root / "manifest.json").write_text(json.dumps(manifest))
            (root / "shards/0000.json").write_bytes(raw)
            with self.assertRaisesRegex(AssertionError, "EXCLUDED_SOURCE_PATH"):
                module.project(root)

if __name__ == "__main__":
    unittest.main()
