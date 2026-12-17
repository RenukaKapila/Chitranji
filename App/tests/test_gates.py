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

class AutomatedRevision(unittest.TestCase):
    def report(self):
        return {"provenance":{"mode":"official_https"},"review":{"comparison_kind":"same_release_revision","archive_hash_matches":{"directory":True,"completions":False},"counts":{"identity_issues":0,"missing_canonical_keys":0,"additional_raw_keys":0,"baseline_detailed_completions":15922},"completion_review":{"changed_canonical_keys":[{"key":["123456","01.0101",5,1],"previous":[12,"R"],"incoming":[13,"R"]}]}}}
    def test_eligible_narrow_count_revision(self):
        self.assertTrue(sync.eligible_revision(self.report())[0])
    def test_local_conflicts_and_cross_year_block(self):
        for kind,value in [("identity_issues",1),("missing_canonical_keys",1),("additional_raw_keys",1)]:
            report=self.report();report["review"]["counts"][kind]=value
            self.assertFalse(sync.eligible_revision(report)[0])
        report=self.report();report["provenance"]["mode"]="local_unverified_files";self.assertFalse(sync.eligible_revision(report)[0])
        report=self.report();report["review"]["comparison_kind"]="cross_year_change";self.assertFalse(sync.eligible_revision(report)[0])
    def test_revision_requires_two_consistent_downloads_and_changes_only_count(self):
        import tempfile,json,hashlib
        from unittest.mock import patch
        directory=b"directory";completion=b"completion"
        dh=hashlib.sha256(directory).hexdigest();ch=hashlib.sha256(completion).hexdigest()
        report=self.report();report.update({"release_year":2025,"hashes":{"directory_sha256":dh,"completion_sha256":ch}})
        report["provenance"]["urls"]=["https://nces.ed.gov/ipeds/complete-data-files/HD2025.zip","https://nces.ed.gov/ipeds/complete-data-files/C2025_A.zip"]
        row={"snapshot_id":"c","unitid":"123456","cip_code":"01.0101","award_level":5,"major_number":1,"completion_count":12,"reporting_flag":"R"}
        obs={"id":1,"source_id":"ipeds_c2025a","content_sha256":"old"}
        snap={"id":"c","directory_snapshot_id":"ipeds-hd2025-a","source_observation_id":1,"original_sha256":"old"}
        known={"registry_snapshots":[{"id":"ipeds-hd2025-a","source_year":2025}],"federal_completion_snapshots":[snap],"source_observations":[obs]}
        with tempfile.TemporaryDirectory() as temp:
            state=Path(temp);(state/"institutions"/"one").mkdir(parents=True);(state/"registry").mkdir()
            def write(path,table,rows):path.write_text(json.dumps({"format_version":1,"tables":{table:rows}}))
            write(state/"state.json","source_observations",[obs]);write(state/"registry"/"metadata.json","federal_completion_snapshots",[snap]);write(state/"institutions"/"one"/"federal-completions.json","federal_completion_records",[row])
            with patch.object(sync,"download",side_effect=[directory,b"wrong"]):
                with self.assertRaisesRegex(ValueError,"Second official retrieval"):sync.apply_revision(state,report)
            with patch.object(sync,"download",side_effect=[directory,completion]),patch.object(sync,"read_state",return_value=known),patch.object(build,"compile_data",return_value={}):
                result=sync.apply_revision(state,report);self.assertTrue(result["proposal_ready"])
            updated=json.loads((state/"institutions"/"one"/"federal-completions.json").read_text())["tables"]["federal_completion_records"][0]
            self.assertEqual(updated,{**row,"completion_count":13})
            self.assertEqual(len(json.loads((state/"state.json").read_text())["tables"]["source_observations"]),2)
    def test_changed_flags_and_large_count_block(self):
        for incoming in [[13,"I"],[800,"R"],[None,"R"]]:
            report=self.report();report["review"]["completion_review"]["changed_canonical_keys"][0]["incoming"]=incoming
            self.assertFalse(sync.eligible_revision(report)[0])
if __name__=="__main__":unittest.main()
