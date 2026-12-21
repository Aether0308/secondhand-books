import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backup
import market


class BackupCompatibilityTests(unittest.TestCase):
    def test_without_hard_links(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.db"
            target = root / "copy.db"
            market.initialize(source)

            with patch(
                "backup.os.link",
                side_effect=OSError("no hard link support"),
            ):
                backup.transfer(source, target, apply=True)

            self.assertTrue(target.exists())
            self.assertEqual(
                backup.validate(source),
                backup.validate(target),
            )

    def test_destination_created_during_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.db"
            target = root / "copy.db"
            market.initialize(source)

            def interrupted_link(*args):
                target.write_bytes(b"existing")
                raise OSError("unsupported")

            with patch(
                "backup.os.link",
                side_effect=interrupted_link,
            ):
                with self.assertRaises(ValueError):
                    backup.transfer(source, target, apply=True)

            self.assertEqual(target.read_bytes(), b"existing")


if __name__ == "__main__":
    unittest.main()