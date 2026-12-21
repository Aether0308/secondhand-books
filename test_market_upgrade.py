import tempfile
import unittest
from pathlib import Path

import market


class MarketUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "market.db"
        market.initialize(self.path)
        self.seller = market.register(
            self.path, "seller", "examplepass01", "甲", "資訊", 1
        )
        self.buyer = market.register(
            self.path, "buyer", "examplepass02", "乙", "資訊", 2
        )
        self.other = market.register(
            self.path, "other", "examplepass03", "丙", "資訊", 2
        )

    def listing(self):
        return market.publish(
            self.path, self.seller, "9780306406157",
            "假資料書籍", "測試作者", "資訊", 500, 200, "全新",
            "圖書館", "週三中午", "測試聯絡資料"
        )

    def test_contact_visibility_and_note(self):
        lid = self.listing()
        oid = market.purchase(
            self.path, self.buyer, [lid], 200, "週三方便"
        )[0]
        self.assertEqual(market.user_orders(self.path, self.other), [])
        for uid in (self.buyer, self.seller):
            order = market.user_orders(self.path, uid)[0]
            self.assertEqual(order["meeting_place"], "圖書館")
            self.assertEqual(order["contact"], "測試聯絡資料")
            self.assertEqual(order["note"], "週三方便")
        market.update_order(self.path, self.seller, oid, "確認")
        market.update_order(self.path, self.buyer, oid, "確認")
        self.assertEqual(
            market.user_orders(self.path, self.buyer)[0]["contact"], ""
        )

    def test_seller_cancel_does_not_relist(self):
        lid = self.listing()
        oid = market.purchase(self.path, self.buyer, [lid])[0]
        market.update_order(self.path, self.seller, oid, "取消")
        rows = market.query(
            self.path, "SELECT * FROM listings WHERE status='販售中'"
        )
        self.assertEqual(rows, [])
        self.assertEqual(
            market.user_orders(self.path, self.buyer)[0]["cancelled_by"],
            "賣家"
        )

    def test_buyer_cancel_preserves_meeting(self):
        lid = self.listing()
        oid = market.purchase(self.path, self.buyer, [lid])[0]
        market.update_order(self.path, self.buyer, oid, "取消")
        rows = market.query(
            self.path, "SELECT * FROM listings WHERE status='販售中'"
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["contact"], "測試聯絡資料")

    def test_duplicate_isbn_rollback(self):
        first, second = self.listing(), self.listing()
        with self.assertRaises(ValueError):
            market.purchase(self.path, self.buyer, [first, second])
        self.assertEqual(market.query(self.path, "SELECT * FROM orders"), [])
        market.purchase(self.path, self.buyer, [first])
        with self.assertRaises(ValueError):
            market.purchase(self.path, self.buyer, [second])

    def test_time(self):
        self.assertEqual(
            market.taipei_time("2026-01-01T18:15:00+00:00"),
            "2026-01-02 02:15"
        )
        self.assertEqual(market.taipei_time("invalid"), "時間未知")

    def test_invalid_fields(self):
        with self.assertRaises(ValueError):
            market.publish(
                self.path, self.seller, "9780306406157",
                "書", "作者", "資訊", 500, 200, "全新",
                "圖書館", "", "聯絡"
            )
        with self.assertRaises(ValueError):
            market.purchase(
                self.path, self.buyer, [self.listing()], 250, "x" * 301
            )

    def test_migration(self):
        old = Path(self.temp.name) / "old.db"
        schema = market.SCHEMA
        schema = schema.replace(
            "created_at TEXT NOT NULL,\n"
            "    meeting_place TEXT NOT NULL DEFAULT '',\n"
            "    meeting_time TEXT NOT NULL DEFAULT '',\n"
            "    contact TEXT NOT NULL DEFAULT ''",
            "created_at TEXT NOT NULL"
        )
        schema = schema.replace(
            "seller_confirmed INTEGER NOT NULL DEFAULT 0,\n"
            "    note TEXT NOT NULL DEFAULT '',\n"
            "    cancelled_by TEXT NOT NULL DEFAULT ''",
            "seller_confirmed INTEGER NOT NULL DEFAULT 0"
        )
        with market.connection(old) as db:
            db.executescript(schema)
            db.execute(
                "INSERT INTO books VALUES(?,?,?,?,?)",
                ("1", "保留資料", "作者", "資訊", 500)
            )
        self.assertEqual(len(market.migration_plan(old)), 5)
        market.initialize(old)
        market.initialize(old)
        self.assertEqual(market.migration_plan(old), [])
        self.assertEqual(
            market.query(old, "SELECT title FROM books")[0]["title"],
            "保留資料"
        )

    def test_protect_demo(self):
        demo = Path(self.temp.name) / "books.db"
        with market.connection(demo) as db:
            db.execute("CREATE TABLE users(user_id TEXT PRIMARY KEY)")
        with self.assertRaises(ValueError):
            market.initialize(demo)
        with self.assertRaises(ValueError):
            market.initialize(self.path, self.path)


if __name__ == "__main__":
    unittest.main()