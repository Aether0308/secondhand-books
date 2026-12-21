import tempfile
import unittest
from pathlib import Path

import catalog
import market


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "test.db"
        market.initialize(self.path)

        self.files = {
            "books": (
                "isbn,title,author,category,original_price\n"
                "9780306406157,測試書籍,測試作者,資訊,500\n"
            ).encode(),
            "courses": (
                "course_id,course_name,department,year\n"
                "C01,測試課程,資訊,2\n"
            ).encode(),
            "course_books": (
                "course_id,isbn\n"
                "C01,9780306406157\n"
            ).encode(),
        }

    def test_preview(self):
        report = catalog.import_catalog(self.path, self.files)
        self.assertEqual(report["books_added"], 1)
        self.assertEqual(report["courses_added"], 1)
        self.assertEqual(report["links_added"], 1)
        self.assertFalse(report["applied"])
        self.assertEqual(market.query(self.path, "SELECT * FROM books"), [])

    def test_apply_and_repeat(self):
        catalog.import_catalog(self.path, self.files, True)
        report = catalog.import_catalog(self.path, self.files, True)

        self.assertEqual(report["books_updated"], 1)
        self.assertEqual(report["links_added"], 0)

        rows = market.query(self.path, """
            SELECT c.course_name,b.title
            FROM courses c
            JOIN course_books cb ON cb.course_id=c.course_id
            JOIN books b ON b.isbn=cb.isbn
        """)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "測試書籍")

    def test_invalid_isbn(self):
        data = self.files["books"].replace(
            b"9780306406157", b"9780306406158"
        )

        with self.assertRaises(ValueError):
            catalog.read_csv(data, "books")

    def test_missing_reference(self):
        files = dict(self.files)
        files["course_books"] = b"course_id,isbn\nX,9780306406157\n"

        with self.assertRaises(ValueError):
            catalog.import_catalog(self.path, files, True)

        self.assertEqual(
            market.query(self.path, "SELECT * FROM books"),
            [],
        )

    def test_duplicate(self):
        data = self.files["courses"] + "C01,重複,資訊,2\n".encode()

        with self.assertRaises(ValueError):
            catalog.read_csv(data, "courses")

    def test_invalid_data(self):
        for data in (
            b"",
            b"wrong\n1\n",
            b"\xff\xfe",
            b"course_id,course_name,department,year\nX,A,B,9\n",
        ):
            with self.assertRaises(ValueError):
                catalog.read_csv(data, "courses")

    def test_templates(self):
        for kind in catalog.HEADERS:
            value = catalog.template(kind).decode("utf-8-sig")
            self.assertEqual(
                value.strip(),
                ",".join(catalog.HEADERS[kind]),
            )

    def test_replace_links(self):
        catalog.import_catalog(self.path, self.files, True)

        files = {
            "books": (
                "isbn,title,author,category,original_price\n"
                "9780131103627,測試乙,作者,資訊,600\n"
            ).encode(),
            "course_books": b"course_id,isbn\nC01,9780131103627\n",
        }

        report = catalog.import_catalog(
            self.path, files, True, True
        )

        self.assertEqual(report["links_removed"], 1)
        self.assertEqual(report["links_added"], 1)

        self.assertEqual(
            market.query(self.path, "SELECT isbn FROM course_books"),
            [{"isbn": "9780131103627"}],
        )


if __name__ == "__main__":
    unittest.main()