import random
import unittest

from optimizer import Item
from grouped_optimizer import (
    grouped_optimize,
    grouped_exhaustive,
    grouped_greedy,
    prepare_groups,
    condition_candidates,
)


class GroupedOptimizerTests(unittest.TestCase):
    def setUp(self):
        self.items = [
            Item("a1", "a", "甲", 100, 50),
            Item("a2", "a", "甲", 130, 60),
            Item("b1", "b", "乙", 100, 50),
        ]

    def test_one_per_group(self):
        result = grouped_optimize(self.items, 500)

        self.assertEqual(result["value"], 110)
        self.assertEqual(result["cost"], 230)
        self.assertEqual(len(result["items"]), 2)

    def test_budget_changes_selection(self):
        result = grouped_optimize(self.items, 200)

        self.assertEqual(result["value"], 100)
        self.assertEqual(result["cost"], 200)
        self.assertEqual(
            [x.listing_id for x in result["items"]],
            ["a1", "b1"],
        )

    def test_more_expensive_copy(self):
        result = grouped_optimize(self.items, 130)

        self.assertEqual(result["value"], 60)
        self.assertEqual(result["items"][0].listing_id, "a2")

    def test_empty(self):
        self.assertEqual(grouped_optimize([], 100)["items"], [])
        self.assertEqual(grouped_optimize(self.items, 0)["value"], 0)
        self.assertEqual(grouped_exhaustive([], 100)["cost"], 0)

    def test_tie(self):
        rows = [
            Item("x", "a", "甲", 150, 60),
            Item("y", "a", "甲", 100, 60),
        ]

        self.assertEqual(grouped_optimize(rows, 150)["cost"], 100)

    def test_invalid(self):
        for budget in (-1, 100001, True, 2.5):
            with self.assertRaises(ValueError):
                grouped_optimize(self.items, budget)

        with self.assertRaises(ValueError):
            grouped_optimize(self.items + self.items, 500)

        with self.assertRaises(ValueError):
            grouped_optimize([Item("x", "a", "甲", 0, 50)], 100)

        with self.assertRaises(ValueError):
            grouped_optimize(self.items, 500, scaling=1)

    def test_exhaustive_limit(self):
        rows = [
            Item(str(i), str(i), "書", 1, 5)
            for i in range(17)
        ]

        with self.assertRaises(ValueError):
            grouped_exhaustive(rows, 100)

    def test_matrix(self):
        result = grouped_optimize(self.items, 200)

        self.assertEqual(len(result["matrix"]), 3)
        self.assertEqual(len(result["path"]), 3)
        self.assertEqual(result["matrix"][-1]["cells"][-1]["value"], 100)

    def test_scale(self):
        result = grouped_optimize(self.items, 205)

        self.assertEqual(result["scale"], 10)
        self.assertEqual(result["scaled_capacity"], 20)
        self.assertEqual(result["remaining"], 5)

    def test_greedy(self):
        result = grouped_greedy(self.items, 500)

        self.assertEqual(
            len({x.isbn for x in result["items"]}),
            len(result["items"]),
        )

    def test_condition_candidates(self):
        base = {
            "a": {"value": 50, "reasons": ["指定用書 +50"]}
        }

        listings = [
            {
                "isbn": "a",
                "seller_id": "s",
                "condition": condition,
                "listing_id": str(i),
                "price": 100,
                "title": "甲",
            }
            for i, condition in enumerate(
                ["全新", "九成新", "八成新", "有筆記", "其他"]
            )
        ]

        profile = {"user_id": "u", "excluded": set()}
        result = condition_candidates(base, listings, profile)

        self.assertEqual(
            [r["value"] for r in result],
            [60, 55, 50, 40, 50],
        )

        self.assertEqual(len(base["a"]["reasons"]), 1)

        profile["excluded"] = {"a"}
        self.assertEqual(
            condition_candidates(base, listings, profile), []
        )

    def test_random_against_exhaustive(self):
        rng = random.Random(20261221)

        for _ in range(100):
            rows = []
            multiplier = rng.choice([1, 5, 10])

            for i in range(rng.randint(0, 6)):
                for j in range(rng.randint(1, 3)):
                    rows.append(Item(
                        f"{i}-{j}",
                        str(i),
                        f"書{i}",
                        rng.randint(1, 30) * multiplier,
                        rng.randint(0, 100),
                    ))

            budget = rng.randint(0, 60) * multiplier
            budget += rng.randrange(multiplier)

            optimized = grouped_optimize(rows, budget)
            original = grouped_optimize(
                rows, budget, scaling=False
            )
            proof = grouped_exhaustive(rows, budget)

            target = (proof["value"], proof["cost"])

            for result in (optimized, original):
                self.assertEqual(
                    (result["value"], result["cost"]),
                    target,
                )

                self.assertLessEqual(result["cost"], budget)

                self.assertEqual(
                    len({x.isbn for x in result["items"]}),
                    len(result["items"]),
                )

                self.assertEqual(
                    sum(x.value for x in result["items"]),
                    result["value"],
                )

            self.assertEqual(optimized["items"], original["items"])

    def test_groups(self):
        self.assertEqual(len(prepare_groups(self.items, 500)), 2)


if __name__ == "__main__":
    unittest.main()