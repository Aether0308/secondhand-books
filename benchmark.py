"""第 9 章：使用手寫排序及搜尋演算法進行效率實驗。"""

import argparse
import csv
import random
import time

from search import HashTable, next_prime, merge_sort


SIZES = [1000, 5000, 10000, 50000, 100000]
QUICK_SIZES = [1000, 5000, 10000]
QUERIES = 500


def linear_search(items, target):
    steps = 0

    for i, value in enumerate(items):
        steps += 1

        if value == target:
            return i, steps

    return -1, steps


def binary_search(sorted_items, target):
    low = 0
    high = len(sorted_items) - 1
    steps = 0

    while low <= high:
        middle = (low + high) // 2
        steps += 1

        if sorted_items[middle] == target:
            return middle, steps

        if sorted_items[middle] < target:
            low = middle + 1
        else:
            high = middle - 1

    return -1, steps


def measure(sizes=None, queries=QUERIES, seed=42):
    sizes = SIZES if sizes is None else list(sizes)

    if not sizes:
        raise ValueError("至少需要一種資料量")

    if type(queries) is not int or queries <= 0:
        raise ValueError("查詢次數須為正整數")

    rng = random.Random(seed)
    results = []

    for n in sizes:
        if type(n) is not int or not 1 <= n <= 100000:
            raise ValueError("資料量須為 1～100000 的整數")

        values = [
            str(value) for value in rng.sample(
                range(9780000000000, 9790000000000), n
            )
        ]

        started = time.perf_counter_ns()
        ordered, sort_steps = merge_sort(values)
        sort_time = time.perf_counter_ns() - started

        if any(
            ordered[i - 1] > ordered[i]
            for i in range(1, len(ordered))
        ):
            raise RuntimeError("合併排序結果不正確")

        started = time.perf_counter_ns()

        capacity = next_prime((10 * n + 6) // 7)
        table = HashTable(capacity, "chain")

        for isbn in values:
            table.put(isbn, True)

        hash_time = time.perf_counter_ns() - started
        targets = rng.sample(values, min(queries, n))

        for method, build, comparisons in (
            ("線性搜尋", 0, 0),
            ("二分搜尋", sort_time, sort_steps),
            ("雜湊", hash_time, 0),
        ):
            total = 0
            started = time.perf_counter_ns()

            for target in targets:
                if method == "線性搜尋":
                    pos, steps = linear_search(values, target)
                    valid = pos >= 0 and values[pos] == target

                elif method == "二分搜尋":
                    pos, steps = binary_search(ordered, target)
                    valid = pos >= 0 and ordered[pos] == target

                else:
                    value, route = table.get(target)
                    steps = len(route)
                    valid = value is True

                if not valid:
                    raise RuntimeError("搜尋結果驗證失敗")

                total += steps

            elapsed = time.perf_counter_ns() - started

            results.append({
                "資料量": n,
                "方法": method,
                "平均比較次數": round(total / len(targets), 3),
                "平均時間（微秒）": max(
                    0.001,
                    round(elapsed / len(targets) / 1000, 3),
                ),
                "建表時間（毫秒）": round(build / 1000000, 3),
                "排序比較次數": comparisons,
                "查詢次數": len(targets),
                "正確查詢數": len(targets),
                "雜湊容量": table.size if method == "雜湊" else 0,
                "雜湊碰撞筆數": (
                    table.collisions if method == "雜湊" else 0
                ),
            })

    return results


def run(filename="new_results.csv", apply=False, quick=False):
    sizes = QUICK_SIZES if quick else SIZES

    if not apply:
        print("預演，不執行實驗及寫入檔案")
        print("資料量", sizes)
        print("輸出檔案", filename)
        return []

    rows = measure(sizes)

    with open(
        filename,
        "x",
        newline="",
        encoding="utf-8-sig",
    ) as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--apply", action="store_true")
    flags.add_argument("--dry-run", action="store_true")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--output", default="new_results.csv")
    args = parser.parse_args()

    try:
        data = run(args.output, args.apply, args.quick)

        if data:
            print(f"完成 {len(data)} 組量測")

    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))