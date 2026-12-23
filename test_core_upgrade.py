"""核心演算法驗證，全部使用自行產生的模擬資料及暫存目錄。"""

import random
import sqlite3
import tempfile
import unittest
from pathlib import Path

import benchmark
from engine import SearchEngine
from optimizer import Item
from grouped_optimizer import (
    grouped_optimize,
    grouped_exhaustive,
    prune_dominated,
)
import recommend


def make_engine(seed=13):
    rng = random.Random(seed)
    codes = [str(9780000000000 + i) for i in range(12)]
    books = [
        dict(isbn=code, title="甲乙" if i % 2 else "甲丙")
        for i, code in enumerate(codes)
    ]
    rows = [
        dict(
            isbn=rng.choice(codes),
            listing_id=f"{i:03d}",
            category=rng.choice("文理"),
            price=rng.randrange(1, 6),
        )
        for i in range(80)
    ]
    return rng, codes, books, rows


class SearchIndexTests(unittest.TestCase):
    def test_random_against_scan(self):
        rng, codes, books, rows = make_engine()
        engine = SearchEngine(books, rows)

        for _ in range(200):
            word = rng.choice(["", "甲", "乙", "丁"])
            code = rng.choice(["", "", rng.choice(codes), "0" * 13])
            cat = rng.choice(["全部", "文", "理"])
            lo, hi = sorted(rng.choices(range(7), k=2))

            valid = {b["isbn"] for b in books if word in b["title"]}

            expected = sorted(
                (
                    r for r in rows
                    if r["isbn"] in valid
                    and (not code or code == r["isbn"])
                    and lo <= r["price"] <= hi
                    and cat in ("全部", r["category"])
                ),
                key=lambda r: (r["price"], r["listing_id"]),
            )

            actual, detail = engine.search(word, code, lo, hi, cat)
            self.assertEqual(actual, expected)

            if code:
                self.assertEqual(
                    detail["scanned"],
                    sum(
                        r["isbn"] == code and code in valid
                        for r in rows
                    ),
                )

    def test_scanned_is_not_full_range(self):
        _, codes, books, rows = make_engine()
        engine = SearchEngine(books, rows)
        target = codes[0]

        found, detail = engine.search(isbn=target, low=0, high=100)

        self.assertEqual(detail["strategy"], "ISBN 刊登索引")
        self.assertEqual(
            detail["scanned"],
            sum(r["isbn"] == target for r in rows),
        )
        self.assertLess(detail["scanned"], len(rows))
        self.assertEqual(len(found), detail["scanned"])

    def test_keyword_merge_order(self):
        _, _, books, rows = make_engine()
        engine = SearchEngine(books, rows)
        found, detail = engine.search("乙")

        self.assertEqual(detail["strategy"], "反轉索引多路合併")
        self.assertEqual(
            [(r["price"], r["listing_id"]) for r in found],
            sorted((r["price"], r["listing_id"]) for r in found),
        )

    def test_boundaries(self):
        self.assertEqual(SearchEngine([], []).search()[0], [])

        _, _, books, rows = make_engine()
        same = SearchEngine(books, [dict(r, price=1) for r in rows])

        self.assertEqual(len(same.search(low=1, high=1)[0]), len(rows))
        self.assertEqual(same.search(isbn="0" * 13)[1]["scanned"], 0)
        self.assertEqual(same.search("丁")[1]["scanned"], 0)

        with self.assertRaises(ValueError):
            same.search(low=5, high=1)


class PruneTests(unittest.TestCase):
    def test_prune_function(self):
        group = [
            Item("c", "x", "書", 2, 5),
            Item("b", "x", "書", 1, 3),
            Item("a", "x", "書", 1, 5),
            Item("d", "x", "書", 3, 8),
            Item("e", "x", "書", 3, 8),
        ]

        self.assertEqual(
            [x.listing_id for x in prune_dominated(group)],
            ["a", "d"],
        )
        self.assertEqual(prune_dominated([]), [])

    def test_random_against_exhaustive(self):
        rng = random.Random(15)

        for _ in range(100):
            items = [
                Item(
                    str(i), str(i // 3), "書",
                    rng.randint(1, 8),
                    rng.randint(1, 6),
                )
                for i in range(12)
            ]

            budget = rng.randint(0, 20)
            result = grouped_optimize(items, budget)
            plain = grouped_optimize(items, budget, scaling=False)
            proof = grouped_exhaustive(items, budget)

            self.assertEqual(
                (result["value"], result["cost"]),
                (proof["value"], proof["cost"]),
            )
            self.assertEqual(result["items"], plain["items"])
            self.assertLessEqual(
                result["listing_after"], result["listing_before"]
            )

    def test_counts(self):
        result = grouped_optimize(
            [Item(i, "a", "書", 2, 3) for i in "ba"],
            4,
        )

        self.assertEqual(
            (
                result["listing_before"],
                result["listing_after"],
                result["pruned"],
                result["items"][0].listing_id,
            ),
            (2, 1, 1, "a"),
        )
        self.assertEqual(result["combinations"], 3)
        self.assertEqual(result["trace"][0]["剪枝前刊登"], 2)
        self.assertEqual(result["trace"][0]["剪枝後刊登"], 1)


class BenchmarkUpgradeTests(unittest.TestCase):
    def test_misses_reproducible(self):
        first, second = [benchmark.measure([30], 50) for _ in range(2)]

        for x, y in zip(first, second):
            for key in ("平均比較次數", "失敗平均比較次數"):
                self.assertEqual(x[key], y[key])

            self.assertEqual(x["正確未命中數"], 50)
            self.assertEqual(x["失敗查詢數"], 50)

        self.assertEqual(first[0]["失敗平均比較次數"], 30)

    def test_new_columns(self):
        rows = {r["方法"]: r for r in benchmark.measure([50], 20)}

        hashed = rows["雜湊"]
        self.assertLessEqual(hashed["負載率"], 0.7)
        self.assertGreater(hashed["負載率"], 0)
        self.assertGreaterEqual(hashed["碰撞率"], 0)
        self.assertLessEqual(hashed["碰撞率"], 1)
        self.assertGreaterEqual(hashed["索引記憶體（KB）"], 0)

        self.assertIsNone(rows["線性搜尋"]["負載率"])
        self.assertEqual(rows["線性搜尋"]["索引記憶體（KB）"], 0)
        self.assertGreater(rows["二分搜尋"]["排序比較次數"], 0)

    def test_measure_build(self):
        result, elapsed, kb = benchmark.measure_build(
            lambda: [0] * 10000
        )
        self.assertEqual(len(result), 10000)
        self.assertGreaterEqual(elapsed, 0)
        self.assertGreater(kb, 0)


class HoldoutTests(unittest.TestCase):
    def test_empty(self):
        result = recommend.leave_one_out([])
        self.assertEqual(result["樣本數"], 0)
        self.assertIsNone(result["Hit@3"])
        self.assertIsNone(result["熱門基準 Hit@5"])

    def test_known_results(self):
        for n in (2, 3):
            rows = [
                dict(buyer_id=i, isbn=b)
                for i in range(n)
                for b in "ab"
            ]
            rows += [rows[0], dict(buyer_id=9, isbn="c")]

            result = recommend.leave_one_out(rows)

            self.assertEqual(result["樣本數"], 2 * n)
            self.assertEqual(result["Hit@3"], n - 2)
            self.assertEqual(result["Hit@5"], n - 2)
            self.assertEqual(result["熱門基準 Hit@3"], 1)

    def make_db(self, path, with_state):
        """
        三名買家各買 a、b，另一名買家只買 c。

        只買 c 的買家讓總購物籃數為 4，
        隱藏一筆後 a→b 的提升度為 (2/3)÷(2/4) > 1，
        符合原有關聯規則門檻。
        """
        db = sqlite3.connect(path)
        try:
            state = ",state TEXT" if with_state else ""
            db.execute(
                "CREATE TABLE listings(listing_id TEXT PRIMARY KEY,isbn TEXT)"
            )
            db.execute(
                "CREATE TABLE orders(order_id TEXT PRIMARY KEY,"
                f"listing_id TEXT,buyer_id TEXT{state})"
            )

            purchases = [
                (buyer, isbn)
                for buyer in ("u1", "u2", "u3")
                for isbn in "ab"
            ]
            purchases.append(("u4", "c"))

            for number, (buyer, isbn) in enumerate(purchases, 1):
                lid = f"L{number}"
                db.execute(
                    "INSERT INTO listings VALUES(?,?)", (lid, isbn)
                )
                values = (f"O{number}", lid, buyer)
                if with_state:
                    values += ("已完成",)
                db.execute(
                    "INSERT INTO orders VALUES("
                    + ",".join("?" * len(values)) + ")",
                    values,
                )

            if with_state:
                db.execute("INSERT INTO listings VALUES('X','c')")
                db.execute(
                    "INSERT INTO orders VALUES('OX','X','u1','已取消')"
                )

            db.commit()
        finally:
            db.close()

    def test_validate_database(self):
        with tempfile.TemporaryDirectory() as directory:
            for with_state in (False, True):
                path = Path(directory) / f"demo{with_state}.db"
                self.make_db(path, with_state)

                result = recommend.validate_database(path)

                self.assertEqual(result["購買紀錄筆數"], 7)
                self.assertEqual(result["買家數"], 4)
                self.assertEqual(result["樣本數"], 6)
                self.assertEqual(result["有推薦結果樣本數"], 6)
                self.assertEqual(result["Hit@3"], 1)
                self.assertEqual(result["Hit@5"], 1)

    def test_missing_database(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.db"

            with self.assertRaises(ValueError):
                recommend.validate_database(missing)

            self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()