import copy, io, sys, unittest, zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import build
import sync_official as sync
STATE=build.ROOT.parent/"Database"/"Texas"

class Gates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.data=build.read_state(STATE)
    def test_approved_provenance(self):self.assertGreaterEqual(len(build.verify_provenance(self.data,STATE)),7)
    def test_reject_external_domain(self):
        d=copy.deepcopy(self.data);d["sources"][0]["url"]="https://example.com/official"
        with self.assertRaisesRegex(ValueError,"Unapproved source"):build.verify_provenance(d,STATE)
    def test_reject_pending_observation(self):
        d=copy.deepcopy(self.data);d["source_observations"][0]["review_status"]="pending"
        with self.assertRaisesRegex(ValueError,"Unreviewed"):build.verify_provenance(d,STATE)
    def test_reject_changed_hash(self):
        d=copy.deepcopy(self.data);next(r for r in d["source_observations"] if r["id"]==12)["content_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"fingerprint"):build.verify_provenance(d,STATE)
    def test_reject_identity_conflict(self):
        d=copy.deepcopy(self.data);d["federal_completion_records"][0]["unitid"]="999999"
        with self.assertRaisesRegex(ValueError,"identity conflict"):build.verify_provenance(d,STATE)
    def test_download_boundary(self):
        self.assertTrue(sync.official(sync.ORIGIN+"HD2025.zip"))
        for u in ["http://nces.ed.gov/ipeds/complete-data-files/HD2025.zip","https://nces.ed.gov.evil.example/ipeds/complete-data-files/a.zip","https://nces.ed.gov/other","https://foo@nces.ed.gov/ipeds/complete-data-files/a.zip"]:self.assertFalse(sync.official(u))
    def test_archive_schema_gate(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:z.writestr("test.csv","WRONG,HEADER\n1,2\n")
        with self.assertRaisesRegex(ValueError,"CSV schema"):list(sync.archive_rows(buf.getvalue(),sync.HD_FIELDS))
    def test_bad_archive_rejected(self):
        with self.assertRaises(zipfile.BadZipFile):list(sync.archive_rows(b"not zip",sync.HD_FIELDS))
if __name__=="__main__":unittest.main()
