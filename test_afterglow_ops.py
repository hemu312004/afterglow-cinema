"""Recovery drill using a freshly initialized disposable real Afterglow database."""
import contextlib, json, os, pathlib, shutil, sqlite3, tempfile, unittest
import afterglow_ops as ops
from master_server import Store
from pathlib import Path
MASTER=Path(__import__("master_server").__file__).resolve().parent
class OpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.temp.name);cls.db=cls.root/"source.sqlite";cls.assets=MASTER/"web"/"assets"
        cls.store=Store(cls.db)
        cls.token,cls.session=cls.store.signup("ops-drill-user","Synthetic!DrillPassword992")
        cls.tid=cls.store.catalog(cls.token)["titles"][0]["id"] if False else "mile-79"
        cls.pid=cls.session["active_profile"]
        cls.store.watchlist(cls.token,cls.tid,True,cls.pid)
        cls.store.progress(cls.token,cls.tid,3200,False,cls.pid)
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def test_01_audit_real_schema(self):
        report,rows=ops.audit(self.db,self.assets)
        self.assertTrue(report["ok"],report);self.assertGreater(len(rows),30)
        self.assertNotIn("ops-drill-user",json.dumps(report))
    def test_02_backup_restore_relogin_drill(self):
        bundle=self.root/"bundle"; restored=self.root/"recovered"
        result=ops.backup(self.db,self.assets,bundle);self.assertTrue(result["ok"])
        self.assertTrue((bundle/"manifest.json").is_file())
        self.assertEqual(ops.verify_bundle(bundle)[0],bundle)
        with self.assertRaises(ops.OpsError):ops.restore(bundle,restored,"wrong")
        self.assertFalse(restored.exists())
        self.assertTrue(ops.restore(bundle,restored,str(restored))["ok"])
        # Store opens already seeded catalog; recover DB in fresh local file and reauthenticate.
        recovered=Store(restored/"database.sqlite")
        token,data=recovered.login("ops-drill-user","Synthetic!DrillPassword992")
        with recovered.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM ag_watchlist WHERE title_id=?",(self.tid,)).fetchone()[0],1)
            self.assertEqual(c.execute("SELECT position_ms FROM ag_progress WHERE title_id=?",(self.tid,)).fetchone()[0],3200)
        self.assertEqual(data["username"],"ops-drill-user")
        self.assertTrue(ops.audit(restored/"database.sqlite",restored/"assets")[0]["ok"])
        with self.assertRaises(ops.OpsError):ops.restore(bundle,restored,str(restored))
        with self.assertRaises(ops.OpsError):ops.backup(self.db,self.assets,bundle)
    def test_03_tampered_media_detected(self):
        bundle=self.root/"tamper";ops.backup(self.db,self.assets,bundle)
        m=json.loads((bundle/"manifest.json").read_text());r=m["assets"][0]
        asset=bundle/"assets"/r["path"]
        with asset.open("ab") as f:f.write(b"tamper")
        self.assertFalse(ops.audit(bundle/"database.sqlite",bundle/"assets")[0]["ok"])
        with self.assertRaises(ops.OpsError):ops.verify_bundle(bundle)
        out=self.root/"tamper-restore"
        with self.assertRaises(ops.OpsError):ops.restore(bundle,out,str(out))
        self.assertFalse(out.exists())
    def test_04_reject_unknown_db_and_path_escape(self):
        db=self.root/"wrong.sqlite"
        with sqlite3.connect(db) as c:c.execute("CREATE TABLE test(x)")
        with self.assertRaises(ops.OpsError):ops.audit(db,self.assets)
        with self.assertRaises(ops.OpsError):ops.asset_path(self.assets,"../../outside.jpg","posters")
        with self.assertRaises(ops.OpsError):ops.backup(self.db,self.assets,self.assets/"ops-do-not-write")
    def test_05_online_backup_includes_committed_wal(self):
        db=self.root/"wal.sqlite";dest=self.root/"wal-backup.sqlite"
        with contextlib.closing(sqlite3.connect(db)) as c:
            c.execute("PRAGMA journal_mode=WAL");c.execute("CREATE TABLE a (n)");c.execute("INSERT INTO a VALUES (37)");c.commit()
            self.assertTrue(Path(str(db)+"-wal").exists())
            ops.sqlite_copy(db,dest)
            with sqlite3.connect(dest) as d:self.assertEqual(d.execute("SELECT n FROM a").fetchone()[0],37)
if __name__=="__main__":unittest.main()
