import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import market


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "test.db"
        market.initialize(self.path)
        self.seller = market.register(
            self.path, "seller", "samplepass01", "甲", "資訊", 1
        )
        self.buyer = market.register(
            self.path, "buyer", "samplepass02", "乙", "資訊", 2
        )
        self.other = market.register(
            self.path, "other", "samplepass03", "丙", "數學", 3
        )

    def listing(self):
        return market.publish(
            self.path, self.seller, "9780306406157",
            "測試書", "作者", "資訊", 500, 250, "九成新"
        )

    def test_auth(self):
        self.assertEqual(
            market.login(self.path, "SELLER", "samplepass01"),
            self.seller
        )
        self.assertIsNone(market.login(self.path, "seller", "wrong"))
        with self.assertRaises(ValueError):
            market.register(self.path, "seller", "samplepass55", "甲", "資訊", 1)
        with self.assertRaises(ValueError):
            market.register(self.path, "aaa", "short", "", "", 0)

    def test_isbn(self):
        self.assertTrue(market.valid_isbn("9780306406157"))
        self.assertFalse(market.valid_isbn("9780306406158"))
        self.assertFalse(market.valid_isbn("abc"))

    def test_purchase_and_complete(self):
        lid = self.listing()
        oid = market.purchase(self.path, self.buyer, [lid])[0]
        with self.assertRaises(ValueError):
            market.purchase(self.path, self.other, [lid])
        with self.assertRaises(ValueError):
            market.update_order(self.path, self.other, oid, "確認")
        market.update_order(self.path, self.buyer, oid, "確認")
        market.update_order(self.path, self.seller, oid, "確認")
        self.assertEqual(
            market.query(self.path, "SELECT state FROM orders")[0]["state"],
            "已完成"
        )

    def test_atomic_rollback(self):
        lid = self.listing()
        with self.assertRaises(ValueError):
            market.purchase(self.path, self.buyer, [lid, "missing"])
        self.assertEqual(market.query(self.path, "SELECT * FROM orders"), [])
        self.assertEqual(
            market.query(self.path, "SELECT status FROM listings")[0]["status"],
            "販售中"
        )
        with self.assertRaises(ValueError):
            market.purchase(self.path, self.buyer, [lid], 249)
        with self.assertRaises(ValueError):
            market.purchase(self.path, self.seller, [lid])

    def test_cancel_and_relist(self):
        lid = self.listing()
        oid = market.purchase(self.path, self.buyer, [lid])[0]
        market.update_order(self.path, self.buyer, oid, "取消")
        rows = market.query(
            self.path, "SELECT * FROM listings WHERE status='販售中'"
        )
        self.assertEqual(len(rows), 1)
        self.assertNotEqual(rows[0]["listing_id"], lid)
        market.purchase(self.path, self.other, [rows[0]["listing_id"]])

    def test_withdraw(self):
        lid = self.listing()
        with self.assertRaises(ValueError):
            market.withdraw(self.path, self.buyer, lid)
        market.withdraw(self.path, self.seller, lid)
        with self.assertRaises(ValueError):
            market.purchase(self.path, self.buyer, [lid])

    def test_concurrent_buyers(self):
        lid = self.listing()

        def buy(uid):
            try:
                market.purchase(self.path, uid, [lid])
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(buy, [self.buyer, self.other]))
        self.assertEqual(sum(results), 1)
        self.assertEqual(
            len(market.query(self.path, "SELECT * FROM orders")), 1
        )


if __name__ == "__main__":
    unittest.main()