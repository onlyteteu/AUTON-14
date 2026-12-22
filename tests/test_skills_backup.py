import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from auton import backup, engine, skills, storage


class SkillBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=storage.ROOT)
        storage.DATA = Path(self.tmp.name)
        storage.init()

    def tearDown(self):
        self.tmp.cleanup()

    def test_candidate_reuse_different_case_and_backup_restore(self):
        from auton import training_policy
        training_policy.set_enabled(False)
        title = "Treinar hipótese fictícia de atendimento"
        gid = engine.create_goal(title)
        for _ in range(8):
            engine.tick(gid)
        with storage.connect() as db:
            approval = db.execute("SELECT id FROM approvals WHERE goal_id=?", (gid,)).fetchone()[0]
        engine.decide(approval, True, "Aprovado apenas como exercício")
        with storage.connect() as db:
            skill = db.execute("SELECT id,status FROM skills WHERE goal_id=?", (gid,)).fetchone()
            version = db.execute("SELECT version,source_goal_id,preconditions,acceptance FROM skill_versions WHERE skill_id=?", (skill["id"],)).fetchone()
            self.assertEqual(skill["status"], "candidate")
            self.assertEqual(version["version"], "0.1")
            self.assertEqual(version["source_goal_id"], gid)
            self.assertIn("fictício", version["preconditions"])
        with self.assertRaises(ValueError):
            skills.rehearse(skill["id"], title)
        run = skills.rehearse(skill["id"], "Treinar hipótese fictícia de agendamento")
        self.assertTrue(run["passed"])
        self.assertEqual(run["version"], "0.1")
        with storage.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM skills WHERE id=?", (skill["id"],)).fetchone()[0], "candidate")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM skill_runs").fetchone()[0], 1)
        path = backup.create_backup()
        self.assertTrue(backup.verify(path))
        restored = storage.DATA / "restored.db"
        self.assertTrue(backup.restore_to(path, restored))
        with closing(sqlite3.connect(restored)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM skill_runs").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM goals").fetchone()[0], 1)
        with self.assertRaises(ValueError):
            backup.restore_to(path, storage.DATA / "auton.db")
        with self.assertRaises(ValueError):
            backup.restore_to(path, storage.ROOT.parent / "outside.db")
        with self.assertRaises(ValueError):
            backup.restore_to(storage.DATA / "token", storage.DATA / "another.db")

    def test_data_dir_cannot_leave_project(self):
        old = storage.DATA
        try:
            storage.DATA = storage.ROOT.parent
            with self.assertRaises(ValueError):
                storage.init()
        finally:
            storage.DATA = old


if __name__ == "__main__":
    unittest.main()
