"""Upgrade a real existing profile UI v1 CHECK constraint without losing prefs."""
import tempfile,unittest
from pathlib import Path
from accounts_advanced import AdvancedAccountStore,APIError
class LocaleMigration(unittest.TestCase):
    def test_add_languages_preserves_old_rows_and_account_state(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"existing.sqlite";s=AdvancedAccountStore(path)
            token,user=s.signup("local_locale_test","TestLocale!Secure2026");pid=user["active_profile"]
            s.discovery_settings(token,pid,"ja",True,False)
            with s.tx() as db:
                db.execute("CREATE TABLE ag_profile_ui_old(profile_id INTEGER PRIMARY KEY REFERENCES ag_profiles(id) ON DELETE CASCADE,ui_language TEXT NOT NULL CHECK(ui_language IN('en','ja','hi','te')),tv_mode INTEGER NOT NULL,hover_preview INTEGER NOT NULL)")
                db.execute("INSERT INTO ag_profile_ui_old SELECT * FROM ag_profile_ui")
                db.execute("DROP TABLE ag_profile_ui");db.execute("ALTER TABLE ag_profile_ui_old RENAME TO ag_profile_ui")
                db.execute("DELETE FROM ag_advanced_migrations WHERE version>1")
            migrated=AdvancedAccountStore(path);me=migrated.me(token)
            profile=me["profiles"][0];self.assertEqual(("ja",True,False),(profile["ui_language"],profile["tv_mode"],profile["hover_preview"]))
            for lang in ("es","ko","fr","de"):
                self.assertEqual(migrated.discovery_settings(token,pid,lang,True,False)["profiles"][0]["ui_language"],lang)
            with self.assertRaises(APIError):migrated.discovery_settings(token,pid,"invalid",True,False)
            with migrated.connect() as c:
                self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])
                self.assertEqual(c.execute("SELECT max(version) FROM ag_advanced_migrations").fetchone()[0],2)
            self.assertEqual(AdvancedAccountStore(path).me(token)["profiles"][0]["ui_language"],"de")
if __name__=="__main__":unittest.main()
