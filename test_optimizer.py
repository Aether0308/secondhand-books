import random
import unittest

from optimizer import (
    Item,
    optimize,
    greedy,
    exhaustive,
    prepare,
    price_scale,
    display_columns,
)


class OptimizerTests(unittest.TestCase):
    def setUp(self):
        self.items = [
            Item("1", "a", "A", 100, 60),
            Item("2", "b", "B", 200, 100),
            Item("3", "c", "C", 300, 120),
        ]

    def test_greedy_counterexample(self):
        result = optimize(self.items, 500)

        self.assertEqual(result["value"], 220)
        self.assertEqual(result["cost"], 500)
        self.assertEqual(greedy(self.items, 500)["value"], 160)

        self.assertEqual(
            [item.isbn for item in result["items"]],
            ["b", "c"],
        )

    def test_zero_and_empty(self):
        self.assertEqual(optimize([], 500)["value"], 0)
        self.assertEqual(optimize(self.items, 0)["items"], [])
        self.assertEqual(optimize(self.items, 99)["cost"], 0)

        result = optimize([], 0)

        self.assertEqual(result["states_after"], 0)
        self.assertEqual(result["reduction"], 0)
        self.assertEqual(result["scale"], 1)

    def test_duplicate_isbn(self):
        rows = self.items + [Item("4", "a", "A", 50, 60)]

        result = optimize(rows, 1000)

        self.assertEqual(result["cost"], 550)
        self.assertEqual(len(result["items"]), 3)

        self.assertEqual(
            next(x for x in result["items"] if x.isbn == "a").price,
            50,
        )

    def test_inconsistent_duplicate_value(self):
        rows = self.items + [Item("4", "a", "A", 50, 61)]

        with self.assertRaises(ValueError):
            optimize(rows, 1000)

    def test_tie(self):
        rows = [
            Item("a", "1", "A", 90, 10),
            Item("b", "2", "B", 80, 10),
        ]

        self.assertEqual(optimize(rows, 100)["cost"], 80)

    def test_invalid(self):
        for budget in (-1, 100001, 1.5, True):
            with self.assertRaises(ValueError):
                optimize(self.items, budget)

        with self.assertRaises(ValueError):
            optimize([Item("x", "x", "X", 0, 5)], 100)

        with self.assertRaises(ValueError):
            optimize(self.items + [self.items[0]], 100)

        with self.assertRaises(ValueError):
            exhaustive([
                Item(str(i), str(i), "A", 1, 1)
                for i in range(17)
            ], 20)

        with self.assertRaises(ValueError):
            optimize(self.items, 500, scaling=1)

        with self.assertRaises(ValueError):
            optimize(self.items, 500, show_matrix="yes")

    def test_scale(self):
        self.assertEqual(price_scale(self.items), 100)
        self.assertEqual(price_scale([]), 1)

        result = optimize(self.items, 500)

        self.assertEqual(result["capacity"], 500)
        self.assertEqual(result["scaled_capacity"], 5)
        self.assertEqual(result["scale"], 100)
        self.assertEqual(result["states_before"], 1503)
        self.assertEqual(result["states_after"], 18)
        self.assertEqual(result["states_saved"], 1485)
        self.assertEqual(result["transitions"], 12)

        self.assertAlmostEqual(
            result["reduction"],
            1485 / 1503,
        )

    def test_budget_not_divisible(self):
        result = optimize(self.items, 550)

        self.assertEqual(result["scaled_capacity"], 5)
        self.assertEqual(result["cost"], 500)
        self.assertEqual(result["remaining"], 50)
        self.assertEqual(result["value"], 220)

    def test_no_common_divisor(self):
        items = [
            Item("1", "a", "A", 101, 30),
            Item("2", "b", "B", 200, 40),
        ]

        result = optimize(items, 250)

        self.assertEqual(result["scale"], 1)
        self.assertEqual(
            result["states_before"],
            result["states_after"],
        )

    def test_matrix_values(self):
        result = optimize(self.items, 500)

        self.assertTrue(result["matrix_complete"])

        self.assertEqual(
            result["matrix_columns"],
            [0, 100, 200, 300, 400, 500],
        )

        actual = [
            [cell["value"] for cell in row["cells"]]
            for row in result["matrix"]
        ]

        expected = [
            [0, 0, 0, 0, 0, 0],
            [0, 60, 60, 60, 60, 60],
            [0, 60, 100, 160, 160, 160],
            [0, 60, 100, 160, 180, 220],
        ]

        self.assertEqual(actual, expected)

    def test_backtrack_path(self):
        result = optimize(self.items, 500)

        self.assertEqual(
            [
                (row["index"], row["capacity"], row["take"])
                for row in result["path"]
            ],
            [
                (3, 500, True),
                (2, 200, True),
                (1, 0, False),
                (0, 0, False),
            ],
        )

    def test_display_columns(self):
        self.assertEqual(display_columns(0), [0])
        self.assertEqual(display_columns(2), [0, 1, 2])

        columns = display_columns(100000)

        self.assertEqual(columns[0], 0)
        self.assertEqual(columns[-1], 100000)
        self.assertLessEqual(len(columns), 31)
        self.assertEqual(columns, sorted(set(columns)))

        with self.assertRaises(ValueError):
            display_columns(-1)

        with self.assertRaises(ValueError):
            display_columns(100, 1)

    def test_disable_matrix(self):
        result = optimize(
            self.items,
            500,
            show_matrix=False,
        )

        self.assertEqual(result["matrix"], [])
        self.assertFalse(result["matrix_complete"])
        self.assertEqual(result["value"], 220)

    def test_zero_value(self):
        items = self.items + [
            Item("4", "d", "D", 1, 0),
        ]

        self.assertEqual(len(prepare(items, 500)), 3)

    def test_single_item(self):
        item = Item("1", "a", "A", 125, 70)

        result = optimize([item], 500)

        self.assertEqual(result["value"], 70)
        self.assertEqual(result["cost"], 125)
        self.assertEqual(len(result["items"]), 1)

    def test_exhaustive_random(self):
        rng = random.Random(2026)

        for _ in range(100):
            multiplier = rng.choice([1, 5, 10, 20])

            rows = [
                Item(
                    str(i),
                    str(i),
                    str(i),
                    rng.randint(1, 30) * multiplier,
                    rng.randint(1, 100),
                )
                for i in range(rng.randint(0, 9))
            ]

            budget = rng.randint(0, 80) * multiplier
            budget += rng.randint(0, multiplier - 1)

            scaled = optimize(rows, budget)
            original = optimize(
                rows,
                budget,
                scaling=False,
            )
            proof = exhaustive(rows, budget)

            self.assertEqual(
                (scaled["value"], scaled["cost"]),
                (proof["value"], proof["cost"]),
            )

            self.assertEqual(
                (scaled["value"], scaled["cost"]),
                (original["value"], original["cost"]),
            )

            self.assertEqual(scaled["items"], original["items"])
            self.assertLessEqual(scaled["cost"], budget)

            self.assertEqual(
                sum(item.value for item in scaled["items"]),
                scaled["value"],
            )

            self.assertEqual(
                sum(item.price for item in scaled["items"]),
                scaled["cost"],
            )

            self.assertLessEqual(
                scaled["states_after"],
                scaled["states_before"],
            )


if __name__ == "__main__":
    unittest.main()