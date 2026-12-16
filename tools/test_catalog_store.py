"""Regression and validation tests for the partitioned Texas data."""
from collections import Counter
import gzip
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from catalog_store import ROOT, TABLES, build_state, collect, export_state

class CatalogStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.temp = Path(cls.tmp.name)
        cls.state = ROOT / "states" / "TX"
        cls.dbfile = cls.temp / "texas.sqlite"
        cls.counts = build_state(cls.state, cls.dbfile)
        cls.db = sqlite3.connect(cls.dbfile)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls.tmp.cleanup()

    def test_all_institutions_have_own_partition(self):
        ids = {r[0] for r in self.db.execute("SELECT id FROM institutions")}
        actual = {p.name for p in (self.state / "institutions").iterdir() if p.is_dir()}
        self.assertEqual(ids, actual)
        for ident in ids:
            self.assertTrue((self.state / "institutions" / ident / "institution.json").is_file())

    def test_inventory_provenance_and_catalog_separation(self):
        for snap, expected in self.db.execute("SELECT id,listing_row_count FROM inventory_snapshots"):
            actual = self.db.execute("SELECT COUNT(*) FROM inventory_program_listings WHERE snapshot_id=?", (snap,)).fetchone()[0]
            self.assertEqual(actual, expected)
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])
        for pid, cid, rev, start, end, inst in self.db.execute("SELECT p.id,v.catalog_id,v.revision,c.start_year,c.end_year,p.institution_id FROM program_versions v JOIN programs p ON p.id=v.program_id JOIN catalog_editions c ON c.id=v.catalog_id"):
            f = self.state / "institutions" / inst / "programs" / pid / "catalogs" / f"{start}-{end}" / cid / f"revision-{rev}.json"
            self.assertTrue(f.is_file(), str(f))

    def test_registry_snapshot_counts_and_location_boundaries(self):
        snapshots=self.db.execute("SELECT id,record_count FROM registry_snapshots").fetchall()
        self.assertGreaterEqual(len(snapshots),3)
        for sid,count in snapshots:
            self.assertEqual(self.db.execute("SELECT COUNT(*) FROM registry_records WHERE snapshot_id=?",(sid,)).fetchone()[0],count)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM registry_records WHERE registry_status IN ('out_of_state','inactive','administrative') AND institution_id IS NOT NULL").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM registry_records WHERE registry_status='active_school' AND institution_id IS NULL").fetchone()[0],0)

    def test_completion_evidence_not_degree_plans(self):
        for sid,count in self.db.execute("SELECT id,detailed_rows FROM federal_completion_snapshots"):
            self.assertEqual(self.db.execute("SELECT COUNT(*) FROM federal_completion_records WHERE snapshot_id=?",(sid,)).fetchone()[0],count)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM federal_completion_records WHERE cip_code='99'").fetchone()[0],0)
        self.assertGreater(self.counts["federal_completion_records"],15000)

    def test_minimum_credit_evidence_and_catalog_queue(self):
        for sid,count in self.db.execute("SELECT id,award_row_count FROM minimum_credit_snapshots"):
            self.assertEqual(self.db.execute("SELECT COUNT(*) FROM minimum_credit_records WHERE snapshot_id=?",(sid,)).fetchone()[0],count)
        self.assertTrue(self.db.execute("SELECT 1 FROM minimum_credit_records WHERE institution_id='uta' AND source_program_name='DATA SCIENCE' AND credential='BS' AND minimum_credit_hours=120").fetchone())
        self.assertTrue(self.db.execute("SELECT 1 FROM minimum_credit_records WHERE institution_id='tccd' AND minimum_credit_hours IS NULL").fetchone())
        self.assertGreaterEqual(self.counts["catalog_page_index"],961)
        self.assertGreaterEqual(self.counts["report_selector_index"],375)

    def test_round_trip(self):
        target = self.temp / "export"
        export_state(self.dbfile, target)
        second = self.temp / "roundtrip.sqlite"
        build_state(target, second)
        with sqlite3.connect(second) as db:
            for t in TABLES:
                self.assertEqual(Counter(self.db.execute("SELECT * FROM "+t)), Counter(db.execute("SELECT * FROM "+t)), t)

    def test_archived_v02_records_preserved(self):
        """The v0.2 inventory snapshot remains represented even after future additions."""
        original = self.temp / "legacy.sqlite"
        with gzip.open(ROOT / "data-foundation" / "texas_academic.sqlite.gz", "rb") as src, original.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        with sqlite3.connect(original) as old:
            for t in ("inventory_snapshots", "inventory_program_listings", "inventory_awards", "inventory_footnotes"):
                before = Counter(old.execute("SELECT * FROM "+t))
                # Original snapshot records should continue to be reproducible after additions.
                after = Counter(self.db.execute("SELECT * FROM "+t))
                self.assertFalse(before - after, t)

if __name__ == "__main__":
    unittest.main()
