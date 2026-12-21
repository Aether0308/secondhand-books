import tempfile
import unittest
from pathlib import Path

import market
import market_extensions as service


class MarketExtensionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "test.db"

        service.initialize(self.path)
        self.seller = market.register(
            self.path, "seller", "examplepass01", "甲", "資訊", 1
        )
        self.buyer = market.register(
            self.path, "buyer", "examplepass02", "乙", "資訊", 2
        )

        self.lid = market.publish(
            self.path, self.seller, "9780306406157",
            "測試書", "作者", "資訊", 500, 200, "全新",
            "圖書館", "中午", "測試聯絡方式",
        )

    def edit(self, uid, price=250):
        return service.edit_listing(
            self.path, uid, self.lid, price,
            "九成新", "大門", "下午", "新聯絡方式",
        )

    def test_edit(self):
        self.assertTrue(self.edit(self.seller))

        row = market.query(
            self.path, "SELECT * FROM listings"
        )[0]

        self.assertEqual(row["price"], 250)
        self.assertEqual(row["meeting_place"], "大門")

    def test_edit_permission(self):
        with self.assertRaises(ValueError):
            self.edit(self.buyer)

        with self.assertRaises(ValueError):
            self.edit(self.seller, 0)

        market.purchase(self.path, self.buyer, [self.lid])

        with self.assertRaises(ValueError):
            self.edit(self.seller)

    def test_password(self):
        with self.assertRaises(ValueError):
            service.change_password(
                self.path, self.seller, "incorrect", "newpassword01"
            )

        service.change_password(
            self.path, self.seller, "examplepass01", "newpassword01"
        )

        self.assertIsNone(
            market.login(self.path, "seller", "examplepass01")
        )

        self.assertEqual(
            market.login(self.path, "seller", "newpassword01"),
            self.seller,
        )

    def test_price_change(self):
        self.edit(self.seller)

        with self.assertRaises(ValueError):
            service.checkout(
                self.path, self.buyer, {self.lid: 200}
            )

        self.assertEqual(
            market.query(self.path, "SELECT * FROM orders"), []
        )

        ids = service.checkout(
            self.path, self.buyer, {self.lid: 250}, 250
        )

        self.assertEqual(len(ids), 1)

    def test_missing_table(self):
        with market.connection(self.path, True) as db:
            db.execute("DROP TABLE course_books")
            db.execute("DROP TABLE courses")

        plan = service.migration_plan(self.path)

        self.assertTrue(any("courses" in item for item in plan))

        service.initialize(self.path)

        self.assertEqual(service.migration_plan(self.path), [])

    def test_empty_catalog(self):
        self.assertEqual(
            market.query(self.path, "SELECT * FROM courses"), []
        )

    def test_missing_contact(self):
        lid = market.publish(
            self.path, self.seller, "9780131103627",
            "測試乙", "作者", "資訊", 500, 100, "全新",
        )

        with self.assertRaises(ValueError):
            service.checkout(self.path, self.buyer, {lid: 100})

    def test_budget(self):
        with self.assertRaises(ValueError):
            service.checkout(
                self.path, self.buyer, {self.lid: 200}, 199
            )

        self.assertEqual(
            market.query(self.path, "SELECT * FROM orders"), []
        )


if __name__ == "__main__":
    unittest.main()