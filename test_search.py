import random
import unittest

from search import (
    HashTable, merge_sort, next_prime, lower_bound,
    binary_search_range, linear_search_range, InvertedIndex
)


class SearchTests(unittest.TestCase):
    def test_merge_sort_random(self):
        rng = random.Random(2026)
        for n in range(100):
            values = [rng.randint(-20, 20) for _ in range(n)]
            original = values.copy()
            result, comparisons = merge_sort(values)
            self.assertEqual(result, sorted(values))
            self.assertEqual(values, original)
            self.assertGreaterEqual(comparisons, 0)

    def test_merge_sort_stable(self):
        rows = [(2, "a"), (1, "b"), (2, "c")]
        result, _ = merge_sort(rows, key=lambda x: x[0])
        self.assertEqual(result, [(1, "b"), (2, "a"), (2, "c")])
        self.assertEqual(merge_sort([]), ([], 0))
        self.assertEqual(merge_sort([1]), ([1], 0))

    def test_prime_growth_and_update(self):
        for method in ("open", "chain"):
            table = HashTable(97, method)
            for i in range(300):
                table.put(str(i), i)
                self.assertLessEqual(table.load_factor, 0.7)
            self.assertGreater(table.resizes, 0)
            self.assertEqual(table.size, next_prime(table.size))
            self.assertEqual(table.resize_history[0], (97, 197))
            for i in range(300):
                self.assertEqual(table.get(str(i))[0], i)
            table.put("12", "updated")
            self.assertEqual(table.get("12")[0], "updated")
            self.assertEqual(table.count, 300)

    def test_collision_path(self):
        table = HashTable()
        table.put("100", "a")
        table.put("197", "b")
        self.assertEqual(table.get("197"), ("b", [3, 4]))
        self.assertEqual(table.get("294"), (None, [3, 4, 5]))
        self.assertEqual(table.collisions, 1)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            HashTable(1)
        with self.assertRaises(ValueError):
            HashTable(97, "bad")
        with self.assertRaises(ValueError):
            HashTable().get("aaa")
        with self.assertRaises(ValueError):
            binary_search_range([], 5, 1)

    def test_binary_against_linear(self):
        rng = random.Random(10)
        rows = sorted((rng.randint(1, 100), i) for i in range(100))
        for _ in range(100):
            low, high = sorted([rng.randint(0, 110) for _ in range(2)])
            self.assertEqual(
                binary_search_range(rows, low, high)[0],
                linear_search_range(rows, low, high)[0]
            )
        self.assertEqual(lower_bound([], 3), (0, 0))
        self.assertEqual(lower_bound([1, 2, 2, 3], 2)[0], 1)

    def test_index(self):
        index = InvertedIndex()
        index.add("1", "資料結構")
        index.add("2", "資料庫")
        self.assertEqual(index.search("資料")[0], {"1", "2"})
        self.assertEqual(index.search("資料 結構")[0], {"1"})
        self.assertEqual(index.search("")[0], set())


if __name__ == "__main__":
    unittest.main()