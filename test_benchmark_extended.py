import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import benchmark
import search


class ExtendedBenchmarkTests(unittest.TestCase):
    def test_shared_prime_function(self):
        self.assertIs(benchmark.next_prime, search.next_prime)

    def test_handwritten_sort(self):
        with patch(
            "benchmark.merge_sort",
            wraps=search.merge_sort,
        ) as sorting:
            rows = benchmark.measure([20, 50], 10)

        self.assertEqual(sorting.call_count, 2)
        self.assertEqual(len(rows), 6)

        for row in rows:
            self.assertEqual(
                row["正確查詢數"], row["查詢次數"]
            )

            if row["方法"] == "二分搜尋":
                self.assertGreater(row["排序比較次數"], 0)

    def test_invalid_size(self):
        for sizes in ([], [-1], [100001]):
            with self.assertRaises(ValueError):
                benchmark.measure(sizes, 5)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "result.csv"
            target.write_bytes(b"original")

            with patch(
                "benchmark.measure",
                return_value=[{"value": 1}],
            ):
                with self.assertRaises(FileExistsError):
                    benchmark.run(target, apply=True)

            self.assertEqual(target.read_bytes(), b"original")


if __name__ == "__main__":
    unittest.main()