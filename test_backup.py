import sqlite3
import tempfile
import unittest
from pathlib import Path

import market
from backup import transfer, validate


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "market.db"
        market.initialize(self.source)
        market.register(
            self.source, "sample", "fakepassword01", "測試", "資訊", 1
        )

    def test_preview(self):
        target = self.root / "backup.db"
        counts = transfer(self.source, target)
        self.assertEqual(counts["users"], 1)
        self.assertFalse(target.exists())

    def test_backup_and_restore(self):
        backup = self.root / "backup.db"
        restored = self.root / "restored.db"
        transfer(self.source, backup, apply=True)
        transfer(backup, restored, apply=True, restore=True)
        self.assertEqual(validate(restored), validate(self.source))
        self.assertIsNotNone(
            market.login(restored, "sample", "fakepassword01")
        )

    def test_refuse_overwrite(self):
        with self.assertRaises(ValueError):
            transfer(self.source, self.source, apply=True)
        with self.assertRaises(ValueError):
            transfer(self.source, self.root / "books.db", apply=True)

        target = self.root / "existing.db"
        target.write_bytes(b"original")
        with self.assertRaises(ValueError):
            transfer(self.source, target, apply=True)
        self.assertEqual(target.read_bytes(), b"original")

    def test_invalid_database(self):
        invalid = self.root / "invalid.db"
        db = sqlite3.connect(invalid)
        db.close()
        with self.assertRaises(ValueError):
            validate(invalid)
        with self.assertRaises(ValueError):
            validate(self.root / "missing.db")


if __name__ == "__main__":
    unittest.main()