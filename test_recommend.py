import tempfile
import unittest
from pathlib import Path

import engine
import market
import recommend


class RecommendationEntryTests(unittest.TestCase):
    def test_single_implementation(self):
        self.assertIs(
            recommend.RecommendAgent,
            engine.RecommendAgent,
        )
        self.assertIs(
            recommend.rules_from_rows,
            engine.rules_from_rows,
        )

    def test_scoring(self):
        self.assertEqual(recommend.association_bonus(3, 4), 23)
        self.assertEqual(recommend.association_bonus(1, 2), 15)
        self.assertEqual(recommend.association_bonus(1, 1), 30)

    def test_empty_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            market.initialize(path)

            self.assertEqual(
                recommend.mine_association_rules(path), []
            )

            with self.assertRaises(ValueError):
                recommend.mine_association_rules(
                    path, min_confidence=1.1
                )

            with self.assertRaises(ValueError):
                recommend.mine_association_rules(
                    path, minimum=0
                )

    def test_rules(self):
        rows = [
            {"buyer_id": buyer, "isbn": isbn}
            for buyer, books in [
                ("1", "ab"),
                ("2", "ab"),
                ("3", "ab"),
                ("4", "a"),
                ("5", "c"),
            ]
            for isbn in books
        ]

        rule = next(
            item for item in recommend.rules_from_rows(rows)
            if item["A"] == "a" and item["B"] == "b"
        )

        self.assertEqual(rule["count"], 3)
        self.assertEqual(rule["bonus"], 23)
        self.assertAlmostEqual(rule["confidence"], 0.75)


if __name__ == "__main__":
    unittest.main()