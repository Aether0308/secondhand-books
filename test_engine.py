import tempfile
import unittest
from pathlib import Path

import market
from engine import (
    SearchEngine, RecommendAgent, rules_from_rows, to_items,
    association_bonus, wishlist_candidates
)
from search import next_prime


class EngineTests(unittest.TestCase):
    def test_price(self):
        rows = [
            {"listing_id": str(i), "price": p}
            for i, p in enumerate([300, 100, 100, 200, 500])
        ]
        engine = SearchEngine([], rows)
        found, steps, start, end = engine.price_range(100, 200)
        self.assertEqual([x["price"] for x in found], [100, 100, 200])
        self.assertEqual((start, end), (0, 3))
        self.assertGreater(steps, 0)
        self.assertGreater(engine.sort_comparisons, 0)
        self.assertEqual(engine.price_range(501, 600)[0], [])
        with self.assertRaises(ValueError):
            engine.price_range(10, 0)

    def test_keyword_and_hash(self):
        books = [
            {"isbn": "100", "title": "資料結構"},
            {"isbn": "197", "title": "資料庫系統"},
            {"isbn": "294", "title": "Python 入門"},
        ]
        for method in ("open", "chain"):
            engine = SearchEngine(books, [], method)
            self.assertEqual(engine.keyword("資料")[0], {"100", "197"})
            self.assertEqual(engine.keyword("資料結構")[0], {"100"})
            self.assertEqual(engine.keyword("PYTHON")[0], {"294"})
            self.assertEqual(engine.keyword("不存在")[0], set())
            self.assertEqual(engine.table.get("197")[0]["title"], "資料庫系統")
            self.assertIsNone(engine.table.get("391")[0])

    def test_shelf_combination(self):
        books = [
            {"isbn": "9780306406157", "title": "資料結構", "author": "陳老師"},
            {"isbn": "9780131103627", "title": "資料庫", "author": "林老師"},
        ]
        rows = [
            {"listing_id": "a", "isbn": books[0]["isbn"],
             "category": "資訊", "price": 200},
            {"listing_id": "b", "isbn": books[1]["isbn"],
             "category": "資訊", "price": 300},
        ]
        engine = SearchEngine(books, rows)
        found, detail = engine.search(
            "陳老師", books[0]["isbn"], 150, 250, "資訊"
        )
        self.assertEqual(found, [rows[0]])
        self.assertGreater(detail["binary"], 0)
        self.assertGreater(len(detail["route"]), 0)
        self.assertGreater(len(detail["tokens"]), 0)
        self.assertEqual(engine.search("資料", "", 0, 199)[0], [])
        self.assertEqual(engine.search("資料", books[1]["isbn"])[0], [rows[1]])
        with self.assertRaises(ValueError):
            engine.search(isbn="bad")

    def test_growth(self):
        books = [
            {"isbn": str(i), "title": f"書{i}"} for i in range(250)
        ]
        engine = SearchEngine(books, [])
        self.assertGreater(engine.table.size, 250)
        self.assertEqual(engine.table.size, next_prime(engine.table.size))
        self.assertGreater(engine.table.resizes, 0)
        self.assertEqual(engine.table.get("249")[0]["title"], "書249")

    def test_rules(self):
        rows = [
            {"buyer_id": buyer, "isbn": isbn}
            for buyer, basket in [
                ("1", "ab"), ("2", "ab"), ("3", "a"), ("4", "c")
            ]
            for isbn in basket
        ]
        rules = rules_from_rows(rows)
        found = next(r for r in rules if r["A"] == "a" and r["B"] == "b")
        self.assertAlmostEqual(found["confidence"], 2 / 3)
        self.assertAlmostEqual(found["support"], 0.5)
        self.assertGreater(found["lift"], 1)
        self.assertEqual(rules_from_rows([]), [])

    def test_round_half_up(self):
        self.assertEqual(association_bonus(3, 4), 23)
        self.assertEqual(association_bonus(1, 2), 15)
        self.assertEqual(association_bonus(0, 1), 0)
        self.assertEqual(association_bonus(4, 4), 30)
        with self.assertRaises(ValueError):
            association_bonus(1, 0)

        rows = [
            {"buyer_id": buyer, "isbn": isbn}
            for buyer, basket in [
                ("1", "ab"), ("2", "ab"), ("3", "ab"),
                ("4", "a"), ("5", "c")
            ]
            for isbn in basket
        ]
        rule = next(
            r for r in rules_from_rows(rows)
            if r["A"] == "a" and r["B"] == "b"
        )
        self.assertEqual(rule["bonus"], 23)

    def test_agent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.db"
            market.initialize(path)
            with market.connection(path, True) as db:
                db.execute(
                    "INSERT INTO users VALUES(?,?,?,?,?,?,?)",
                    ("u", "test", "甲", "資訊", 1, "aa", "bb")
                )
                db.execute(
                    "INSERT INTO books VALUES(?,?,?,?,?)",
                    ("1", "書", "作者", "資訊", 500)
                )
                db.execute(
                    "INSERT INTO courses VALUES(?,?,?,?)",
                    ("c", "課程", "資訊", 1)
                )
                db.execute("INSERT INTO course_books VALUES('c','1')")
            listings = [
                {"listing_id": "1", "isbn": "1", "seller_id": "v",
                 "price": 100, "title": "書"},
                {"listing_id": "2", "isbn": "1", "seller_id": "u",
                 "price": 50, "title": "書"}
            ]
            agent = RecommendAgent(path)
            profile, result = agent.act("u", ["c"], listings)
            self.assertEqual(profile["name"], "甲")
            self.assertEqual(result[0]["value"], 70)
            self.assertEqual(to_items(result)[0].price, 100)
            wished = wishlist_candidates(result, listings, profile, ["1"])
            self.assertEqual(wished["1"]["value"], 100)
            self.assertEqual(result[0]["value"], 70)

    def test_pending_exclusion(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pending.db"
            market.initialize(path)
            seller = market.register(
                path, "seller", "examplepass01", "甲", "資訊", 1
            )
            buyer = market.register(
                path, "buyer", "examplepass02", "乙", "資訊", 1
            )
            isbn = "9780306406157"
            lid = market.publish(
                path, seller, isbn, "測試書", "作者", "資訊",
                500, 200, "全新"
            )
            oid = market.purchase(path, buyer, [lid])[0]
            agent = RecommendAgent(path)
            profile = agent.perceive(buyer, [])
            self.assertIn(isbn, profile["pending"])
            self.assertNotIn(isbn, profile["bought"])
            self.assertEqual(profile["rules"], [])
            rows = [{
                "listing_id": "other", "isbn": isbn,
                "seller_id": seller, "price": 150, "title": "測試書"
            }]
            self.assertEqual(
                wishlist_candidates([], rows, profile, [isbn]), {}
            )
            market.update_order(path, buyer, oid, "取消")
            self.assertNotIn(isbn, agent.perceive(buyer, [])["excluded"])


if __name__ == "__main__":
    unittest.main()