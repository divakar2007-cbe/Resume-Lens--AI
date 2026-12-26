"""Tests for services.auth and the additive user-scoped history features."""
import pathlib
import tempfile
import unittest

import services.database as database
from services import auth
from services.auth import AuthError, authenticate, register_user


class AuthTestCase(unittest.TestCase):
    def setUp(self):
        self._original_db = database.DB
        self._tmp = tempfile.TemporaryDirectory()
        database.DB = pathlib.Path(self._tmp.name) / "auth_test.db"

    def tearDown(self):
        database.DB = self._original_db
        self._tmp.cleanup()


class TestAuth(AuthTestCase):
    def test_register_and_authenticate(self):
        user = register_user("alice_01", "correct-horse", role="recruiter")
        self.assertEqual(user["role"], "recruiter")
        self.assertEqual(authenticate("alice_01", "correct-horse")["username"], "alice_01")

    def test_wrong_password_and_unknown_user_return_none(self):
        register_user("alice_01", "correct-horse")
        self.assertIsNone(authenticate("alice_01", "wrong-password"))
        self.assertIsNone(authenticate("nobody", "correct-horse"))

    def test_password_is_not_stored_in_plain_text(self):
        register_user("alice_01", "correct-horse")
        conn = database.connect()
        stored = conn.execute("SELECT password_hash, salt FROM users").fetchone()
        conn.close()
        self.assertNotIn("correct-horse", stored[0])
        self.assertTrue(len(stored[1]) >= 32)

    def test_same_password_gets_different_hashes(self):
        register_user("user_one", "same-password")
        register_user("user_two", "same-password")
        conn = database.connect()
        hashes = [r[0] for r in conn.execute("SELECT password_hash FROM users")]
        conn.close()
        self.assertNotEqual(hashes[0], hashes[1])

    def test_duplicate_username_rejected(self):
        register_user("alice_01", "correct-horse")
        with self.assertRaises(AuthError):
            register_user("alice_01", "another-password")

    def test_short_password_and_bad_username_rejected(self):
        with self.assertRaises(AuthError):
            register_user("alice_01", "short")
        with self.assertRaises(AuthError):
            register_user("a b", "correct-horse")

    def test_invalid_role_rejected(self):
        with self.assertRaises(AuthError):
            register_user("alice_01", "correct-horse", role="superuser")


class TestUserScopedHistory(AuthTestCase):
    def _save(self, name, user_id, gaps):
        database.save_analysis(
            {"name": name, "filename": f"{name}.pdf"},
            {"match_score": 60, "ats_score": 80, "matched_skills": ["python"], "missing_skills": gaps},
            user_id=user_id,
        )

    def test_history_is_isolated_per_user(self):
        a = register_user("user_a", "password-a1")["id"]
        b = register_user("user_b", "password-b1")["id"]
        self._save("Ann", a, ["docker"])
        self._save("Bob", b, ["sql"])
        self.assertEqual([r["Candidate"] for r in database.get_history(a)], ["Ann"])
        self.assertEqual([r["Candidate"] for r in database.get_history(b)], ["Bob"])

    def test_anonymous_history_read_and_delete_are_denied(self):
        self._save("Ann", 1, [])
        self._save("Bob", 2, [])
        rows = {r["Candidate"]: r["ID"] for user_id in (1, 2)
                for r in database.get_history(user_id)}
        self.assertEqual(database.get_history(), [])
        self.assertEqual(database.clear_history(), 0)
        self.assertFalse(database.delete_record(rows["Ann"]))
        self.assertEqual([r["Candidate"] for r in database.get_history(1)], ["Ann"])
        self.assertEqual([r["Candidate"] for r in database.get_history(2)], ["Bob"])

    def test_stats_and_top_gaps(self):
        self._save("Ann", 1, ["docker", "sql"])
        self._save("Bob", 1, ["docker"])
        stats = database.get_stats(1)
        self.assertEqual(stats["count"], 2)
        self.assertEqual(stats["top_gaps"][0], ("docker", 2))

    def test_stats_empty(self):
        self.assertEqual(database.get_stats()["count"], 0)

    def test_clear_history_only_removes_that_users_rows(self):
        self._save("Ann", 1, [])
        self._save("Bob", 2, [])
        self.assertEqual(database.clear_history(1), 1)
        self.assertEqual(database.get_history(1), [])
        self.assertEqual([r["Candidate"] for r in database.get_history(2)], ["Bob"])

    def test_history_rows_expose_an_id_and_single_records_can_be_deleted(self):
        self._save("Ann", 1, [])
        self._save("Bob", 2, [])
        rows = {r["Candidate"]: r["ID"] for user_id in (1, 2)
                for r in database.get_history(user_id)}
        self.assertFalse(database.delete_record(rows["Ann"], user_id=2))     # not Bob's record
        self.assertEqual(len(database.get_history(1)) + len(database.get_history(2)), 2)
        self.assertTrue(database.delete_record(rows["Ann"], user_id=1))
        self.assertEqual([r["Candidate"] for r in database.get_history(2)], ["Bob"])
        self.assertFalse(database.delete_record(99999))

    def test_old_database_without_user_id_column_is_migrated(self):
        import sqlite3
        conn = sqlite3.connect(database.DB)
        conn.execute("""CREATE TABLE analyses(id INTEGER PRIMARY KEY AUTOINCREMENT, analyzed_at TEXT,
            candidate TEXT, filename TEXT, match_score INTEGER, ats_score INTEGER, matched TEXT, gaps TEXT)""")
        conn.execute("INSERT INTO analyses(analyzed_at,candidate,filename,match_score,ats_score,matched,gaps)"
                     " VALUES('2026-01-01','Old','old.pdf',50,50,'','')")
        conn.commit(); conn.close()
        self.assertEqual(database.get_history(), [])
        self.assertEqual(database.get_history(3), [])
        self._save("New", 3, [])
        records = database.get_history(3)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["Candidate"], "New")


if __name__ == "__main__":
    unittest.main()
