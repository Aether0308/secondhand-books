"""封裝及 ZIP 檢查工具測試，僅使用暫存目錄及模擬檔案。"""

import tempfile
import unittest
from pathlib import Path
import zipfile

import build_release


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.base = Path(self.temp.name)
        self.root = self.base / "project"
        self.root.mkdir()
        self.output = self.base / "output.zip"

        for name in build_release.REQUIRED:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)

            if name in build_release.MARKERS:
                path.write_text(
                    "# " + build_release.MARKERS[name] + "\n",
                    encoding="utf-8",
                )
            elif name.endswith(".py"):
                path.write_text("x = 1\n", encoding="utf-8")
            else:
                path.write_bytes(b"fake-data")

        (self.root / ".env").write_bytes(b"fake-secret")
        (self.root / "market.db").write_bytes(b"fake-live")
        (self.root / "other.db").write_bytes(b"fake-other")

    def make_zip(self, filename, prefix="", skip=(), extra=None):
        """依模擬專案手動建立 ZIP，模擬其他工具的封裝方式。"""
        target = self.base / filename

        with zipfile.ZipFile(target, "w") as archive:
            for name in build_release.REQUIRED:
                if name in skip:
                    continue
                archive.writestr(
                    prefix + name, (self.root / name).read_bytes()
                )
            for name, content in (extra or {}).items():
                archive.writestr(prefix + name, content)

        return target

    def test_preview(self):
        names = build_release.package(self.root, self.output)

        self.assertIn("books.db", names)
        self.assertIn("test_core_upgrade.py", names)
        self.assertNotIn(".env", names)
        self.assertNotIn("market.db", names)
        self.assertNotIn("other.db", names)
        self.assertFalse(self.output.exists())

    def test_archive(self):
        build_release.package(self.root, self.output, True)

        with zipfile.ZipFile(self.output) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(
                archive.read("secondhand-books/books.db"),
                b"fake-data",
            )
            self.assertIn(
                "secondhand-books/.streamlit/config.toml",
                archive.namelist(),
            )

    def test_no_overwrite(self):
        self.output.write_bytes(b"existing")

        with self.assertRaises(FileExistsError):
            build_release.package(self.root, self.output, True)

        self.assertEqual(self.output.read_bytes(), b"existing")

    def test_missing_file(self):
        (self.root / "books.db").unlink()

        with self.assertRaises(ValueError):
            build_release.package(self.root, self.output, True)

        self.assertFalse(self.output.exists())

    def test_old_version(self):
        (self.root / "engine.py").write_text("x = 1\n", encoding="utf-8")

        with self.assertRaises(ValueError):
            build_release.package(self.root, self.output, True)

        self.assertFalse(self.output.exists())

    def test_required_list(self):
        required = set(build_release.REQUIRED)

        self.assertEqual(len(required), len(build_release.REQUIRED))
        self.assertTrue({
            "books.db",
            "results.csv",
            "CHANGES.md",
            "RUN.md",
            "README.md",
            "HANDOFF.md",
            "docs/規格書.md",
            "docs/成果展示講稿.md",
            "docs/專題大綱.md",
            "docs/正式資料匯入說明.md",
        } <= required)
        self.assertEqual(
            sum(n.startswith("docs/images/") for n in required), 6
        )
        self.assertEqual(
            sum(n.startswith("test_") for n in required), 19
        )
        self.assertTrue({"test_reading.py","reading.py","pu_books.py"} <= required)
        self.assertTrue(set(build_release.MARKERS) <= required)


class VerifyTests(PackageTests):
    def test_verify_built_archive(self):
        build_release.package(self.root, self.output, True)
        report = build_release.verify(self.output)

        self.assertTrue(report["ok"])
        self.assertEqual(report["prefix"], "secondhand-books/")
        self.assertEqual(report["missing"], [])
        self.assertEqual(report["sensitive"], [])

    def test_verify_without_prefix(self):
        target = self.make_zip("flat.zip")
        report = build_release.verify(target)

        self.assertTrue(report["ok"])
        self.assertEqual(report["prefix"], "")

    def test_verify_missing(self):
        target = self.make_zip(
            "missing.zip",
            "project/",
            skip=("books.db", "docs/images/ui4_hash.png"),
        )
        report = build_release.verify(target)

        self.assertFalse(report["ok"])
        self.assertEqual(
            report["missing"],
            ["books.db", "docs/images/ui4_hash.png"],
        )

    def test_verify_old_version(self):
        target = self.make_zip("old.zip")

        with zipfile.ZipFile(target) as archive:
            contents = {
                n: archive.read(n) for n in archive.namelist()
            }
        contents["engine.py"] = b"x = 1\n"

        rebuilt = self.base / "old2.zip"
        with zipfile.ZipFile(rebuilt, "w") as archive:
            for name, content in contents.items():
                archive.writestr(name, content)

        report = build_release.verify(rebuilt)

        self.assertFalse(report["ok"])
        self.assertEqual(report["old_version"], ["engine.py"])

    def test_verify_sensitive(self):
        target = self.make_zip(
            "private.zip",
            extra={"market.db": b"fake-live", ".env": b"fake"},
        )
        report = build_release.verify(target)

        self.assertFalse(report["ok"])
        self.assertEqual(report["sensitive"], [".env", "market.db"])

    def test_verify_invalid_file(self):
        bad = self.base / "bad.zip"
        bad.write_bytes(b"not a zip")

        with self.assertRaises(ValueError):
            build_release.verify(bad)

        with self.assertRaises(ValueError):
            build_release.verify(self.base / "missing.zip")

        empty = self.base / "empty.zip"
        with zipfile.ZipFile(empty, "w") as archive:
            archive.writestr("readme.txt", b"x")

        with self.assertRaises(ValueError):
            build_release.verify(empty)


if __name__ == "__main__":
    unittest.main()
