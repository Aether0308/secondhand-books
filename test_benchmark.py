import tempfile
import unittest
from pathlib import Path

from benchmark import linear_search, binary_search, next_prime, measure, run


class BenchmarkTests(unittest.TestCase):
    def test_search(self):
        for function in (linear_search, binary_search):
            self.assertEqual(function([], 3), (-1, 0))
            self.assertEqual(function([1, 2, 3], 2)[0], 1)
            self.assertEqual(function([1, 2, 3], 4)[0], -1)

    def test_prime(self):
        self.assertEqual(next_prime(1), 2)
        self.assertEqual(next_prime(97), 97)
        self.assertEqual(next_prime(98), 101)

    def test_reproducible(self):
        first = measure([10, 100], 10)
        second = measure([10, 100], 10)
        self.assertEqual(len(first), 6)
        self.assertEqual(
            [r["平均比較次數"] for r in first],
            [r["平均比較次數"] for r in second]
        )
        self.assertTrue(all(r["平均時間（微秒）"] > 0 for r in first))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            measure([0], 10)
        with self.assertRaises(ValueError):
            measure([5], 0)

    def test_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            filename = Path(directory) / "result.csv"
            run(filename)
            self.assertFalse(filename.exists())


if __name__ == "__main__":
    unittest.main()