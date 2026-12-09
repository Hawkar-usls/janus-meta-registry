import json,unittest,sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"tools"))
from spawnch_archive_ingest import extract,path_for
class ArchiveTests(unittest.TestCase):
    def test_known_marker(self):
        self.assertEqual(extract('step 2026-12-09T10:00:00Z SPAWNCH_R17_WORLD {"n":4}'),[{"marker":"SPAWNCH_R17_WORLD","data":{"n":4}}])
    def test_unknown_marker(self):self.assertEqual(extract('SECRET {"token":"x"}'),[])
    def test_malformed(self):self.assertEqual(extract('SPAWNCH_R17_WORLD {bad}'),[])
    def test_path_attempt(self):
        self.assertNotEqual(path_for("Hawkar-usls/Demi_Head",10,1),path_for("Hawkar-usls/Demi_Head",10,2))
    def test_order(self):
        self.assertLess(path_for("Hawkar-usls/Demi_Head",9,1),path_for("Hawkar-usls/Demi_Head",10,1))
    def test_route(self):
        with self.assertRaises(ValueError):path_for("other/repo",10,1)
    def test_bad_id(self):
        with self.assertRaises(ValueError):path_for("Hawkar-usls/Demi_Head",-1,1)
    def test_array(self):self.assertEqual(extract('SPAWNCH_R17_MODULES [{"n":1}]')[0]["data"],[{"n":1}])
if __name__=="__main__":unittest.main()
