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

class BaselineReview(unittest.TestCase):
    def setUp(self):
        self.known = {
            "registry_snapshots": [{"id":"ipeds-hd2025-a", "source_year":2025, "record_count":2, "original_sha256":"a"}],
            "registry_records": [
                {"snapshot_id":"ipeds-hd2025-a","source_key":"123456","source_name":"Example College","city":"Dallas","zip":"75001","institution_id":"example"},
                {"snapshot_id":"ipeds-hd2025-a","source_key":"234567","source_name":"Other College","city":"Austin","zip":"73301","institution_id":"other"},
                {"snapshot_id":"thecb-ppi-2026","state":"TX","institution_id":"example","source_name":"Example College","registry_status":"texas_authorized_address"}],
            "federal_completion_snapshots":[{"id":"c2025","directory_snapshot_id":"ipeds-hd2025-a","original_sha256":"b","detailed_rows":2}],
            "federal_completion_records":[
                {"snapshot_id":"c2025","unitid":"123456","cip_code":"01.0101","award_level":5,"major_number":1,"completion_count":8,"reporting_flag":"R"},
                {"snapshot_id":"c2025","unitid":"234567","cip_code":"01.0101","award_level":5,"major_number":1,"completion_count":2,"reporting_flag":"R"}],
        }
        self.directory={"123456":{"INSTNM":"Example College","CITY":"Dallas","ZIP":"75002"},
                        "345678":{"INSTNM":"New College","CITY":"Houston","ZIP":"77001"}}
        self.rows=[{"UNITID":"123456","CIPCODE":"01.0101","AWLEVEL":"5","MAJORNUM":"1","CTOTALT":"9","XCTOTALT":"R"},
                   {"UNITID":"345678","CIPCODE":"01.0101","AWLEVEL":"5","MAJORNUM":"1","CTOTALT":"3","XCTOTALT":"R"},
                   {"UNITID":"123456","CIPCODE":"99","AWLEVEL":"5","MAJORNUM":"1","CTOTALT":"9","XCTOTALT":"R"}]
    def review(self, year=2025):
        return sync.review_baseline(self.known,self.directory,self.rows,year,{"directory_sha256":"a","completion_sha256":"different"})
    def test_release_discovery_falls_back_only_on_not_found(self):
        from urllib.error import HTTPError
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:z.writestr("test.csv","x")
        archive=buf.getvalue()
        def fetch(url):
            if "2026" in url:raise HTTPError(url,404,"not found",{},None)
            return archive
        self.assertEqual(sync.discover_release(2025,2026,fetch)[0],2025)
        def unavailable(url):raise HTTPError(url,503,"unavailable",{},None)
        with self.assertRaises(HTTPError):sync.discover_release(2025,2026,unavailable)
        with self.assertRaisesRegex(ValueError,"non-ZIP"):sync.discover_release(2025,2026,lambda url:b"<html>")
    def test_same_release_comparison(self):
        review=self.review()
        self.assertEqual(review["comparison_kind"],"same_release_revision")
        self.assertEqual(review["archive_hash_matches"],{"directory":True,"completions":False})
        self.assertEqual(review["counts"]["identity_issues"],3)
        self.assertEqual(review["counts"]["changed_canonical_keys"],1)
        self.assertEqual(review["counts"]["missing_canonical_keys"],1)
        self.assertEqual(review["counts"]["additional_raw_keys"],1)
        change=review["identity_review"][0]
        self.assertEqual(change["type"],"identity_change")
        self.assertEqual(change["prior_state_evidence"][0]["snapshot"],"thecb-ppi-2026")
        self.assertEqual(review["completion_review"]["changed_canonical_keys"][0]["incoming"],(9,"R"))
    def test_cross_year_does_not_claim_hash_mismatch(self):
        review=self.review(2026)
        self.assertEqual(review["comparison_kind"],"cross_year_change")
        self.assertEqual(review["archive_hash_matches"],{"directory":None,"completions":None})
    def test_count_mismatch_rejected(self):
        self.known["federal_completion_snapshots"][0]["detailed_rows"]=3
        with self.assertRaisesRegex(ValueError,"Baseline completion count mismatch"):self.review()
    def test_ambiguous_baseline_rejected(self):
        self.known["registry_snapshots"].append(dict(self.known["registry_snapshots"][0]))
        with self.assertRaisesRegex(ValueError,"Ambiguous"):self.review()
    def test_duplicate_key_rejected(self):
        self.known["federal_completion_records"].append(self.known["federal_completion_records"][0])
        with self.assertRaisesRegex(ValueError,"Duplicate baseline completion"):self.review()

if __name__=="__main__":unittest.main()
