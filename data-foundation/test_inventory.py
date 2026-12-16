import gzip,hashlib,json,sqlite3,shutil,tempfile,unittest
from pathlib import Path
from import_inventory import parse,load,DEFAULT
from data_tool import connect,inventory_search
BASE=Path(__file__).resolve().parent
class InventoryTests(unittest.TestCase):
 def setUp(self):
  self.d=tempfile.TemporaryDirectory();self.p=Path(self.d.name)/'test.sqlite';shutil.copyfile(BASE/'texas_academic.sqlite',self.p);self.db=connect(self.p)
 def tearDown(self):self.db.close();self.d.cleanup()
 def test_full_snapshot(self):
  raw=gzip.decompress(DEFAULT.read_bytes());rows,notes=parse(raw)
  self.assertEqual(len(rows),10521);self.assertEqual(len({r[1] for r in rows}),158);self.assertEqual(len(notes),68)
  self.assertEqual(self.db.execute('select count(*) from inventory_program_listings').fetchone()[0],len(rows))
  self.assertEqual(self.db.execute('select count(*) from inventory_awards').fetchone()[0],15132)
  self.assertEqual(self.db.execute('select sha256 from inventory_snapshots').fetchone()[0],hashlib.sha256(raw).hexdigest())
 def test_no_fabricated_hours(self):
  self.assertEqual(self.db.execute('select count(*) from inventory_program_listings where minimum_credit_hours is not null').fetchone()[0],0)
  self.assertEqual(self.db.execute('select count(*) from program_versions').fetchone()[0],3)
 def test_search(self):
  self.assertTrue(inventory_search(self.db,'DATA SCIENCE','uta','B'))
  self.assertTrue(inventory_search(self.db,'','tccd','A'))
  self.assertTrue(all(r['award_code']=='B' and r['institution_id']=='uta' for r in inventory_search(self.db,'','uta','B')))
 def test_footnotes(self):
  self.assertEqual(self.db.execute('select count(*) from inventory_awards a,json_each(a.footnote_numbers_json) n where n.value not in (select number from inventory_footnotes)').fetchone()[0],0)
 def test_idempotent(self):
  load(self.p);self.assertEqual(self.db.execute('select count(*) from inventory_snapshots').fetchone()[0],1)
  self.assertEqual(self.db.execute('select count(*) from inventory_program_listings').fetchone()[0],10521)
 def test_source_identity(self):
  self.assertEqual(self.db.execute('select count(*) from inventory_institutions where institution_id is null').fetchone()[0],0)
  self.assertEqual(self.db.execute('pragma foreign_key_check').fetchall(),[])
if __name__=='__main__':unittest.main(verbosity=2)
