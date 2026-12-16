import unittest, tempfile, shutil, sqlite3, json
from pathlib import Path
from data_tool import connect, directory, institution, program, stage_snapshot
BASE=Path(__file__).resolve().parent

class SeedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'test.sqlite';shutil.copyfile(BASE/'texas_academic.sqlite',self.path);self.db=connect(self.path)
    def tearDown(self):self.db.close();self.tmp.cleanup()
    def test_roster(self):
        self.assertEqual(len(directory(self.db)),165)
        self.assertEqual(directory(self.db,'UTA')[0]['id'],'uta') if len(directory(self.db,'UTA'))==1 else self.assertIn('uta',[x['id'] for x in directory(self.db,'UTA')])
        self.assertIn('tccd',[x['id'] for x in directory(self.db,'Tarrant County')]);self.assertEqual(len(directory(self.db,'Houston Community College')),1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM institutions WHERE state!='TX'").fetchone()[0],0)
    def test_program_hours(self):
        for rec in self.db.execute('SELECT id,total_credits FROM program_versions'):
            p=program(self.db,rec['id']);self.assertEqual(sum(g['required_credits'] for g in p['requirement_groups'] if g['additive']),rec['total_credits'])
            self.assertNotEqual(p['coverage'],'audit_validated')
    def test_coverage(self):
        self.assertEqual(institution(self.db,'the-university-of-texas-at-austin')['programs'],[])
        self.assertEqual(len(institution(self.db,'uta')['programs']),2)
        self.assertEqual(self.db.execute('SELECT count(*) FROM transfer_equivalencies').fetchone()[0],0)
        self.assertEqual(self.db.execute('SELECT count(*) FROM course_offerings').fetchone()[0],0)
    def test_integrity(self):
        self.assertEqual(self.db.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(),[])
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE program_versions SET catalog_id='tccd-2026-2027' WHERE id='uta-bs-data-science-math-2026-r1'")
    def test_grading(self):
        self.assertEqual(self.db.execute("SELECT points FROM grade_values WHERE symbol='A'").fetchone()[0],4)
        self.assertEqual(self.db.execute("SELECT counts_in_gpa FROM grade_values WHERE symbol='P'").fetchone()[0],0)
        self.assertIsNone(self.db.execute("SELECT counts_in_gpa FROM grade_values WHERE symbol='R'").fetchone()[0])
    def test_snapshot_review(self):
        file=Path(self.tmp.name)/'source.html';file.write_text('sample test snapshot')
        before=self.db.execute('SELECT count(*) FROM program_versions').fetchone()[0]
        r=stage_snapshot(self.db,'uta_ds_math',file,self.path);self.assertTrue(r['changed']);self.assertEqual(r['status'],'pending_review')
        self.assertFalse(stage_snapshot(self.db,'uta_ds_math',file,self.path)['changed'])
        file.write_text('changed sample test snapshot');self.assertTrue(stage_snapshot(self.db,'uta_ds_math',file,self.path)['changed'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM program_versions').fetchone()[0],before)

if __name__=='__main__':unittest.main(verbosity=2)
