"""第 9 章：成功／失敗查詢、碰撞率及索引記憶體效率實驗。"""

import argparse
import csv
import random
import time
import tracemalloc
from threading import Lock

from search import HashTable, next_prime, merge_sort


SIZES = [1000, 5000, 10000, 50000, 100000]
QUICK_SIZES = [1000, 5000, 10000]
QUERIES = 500
LOW_ISBN = 9780000000000
HIGH_ISBN = 9790000000000

TRACE_LOCK = Lock()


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


def measure_build(factory):
    """
    回傳 (結果, 建立時間奈秒, 記憶體淨增量 KB)。

    使用 tracemalloc 量測建立前後所追蹤的 Python 物件淨增量，
    不含完整程序記憶體及作業系統配置成本。1 KB = 1024 位元組。
    """
    with TRACE_LOCK:
        own = not tracemalloc.is_tracing()

        if own:
            tracemalloc.start()

        try:
            before = tracemalloc.get_traced_memory()[0]
            started = time.perf_counter_ns()
            result = factory()
            elapsed = time.perf_counter_ns() - started
            delta = tracemalloc.get_traced_memory()[0] - before
        finally:
            if own:
                tracemalloc.stop()

    return result, elapsed, max(0, delta) / 1024


def make_table(values):
    """預先配置容量，使負載率不超過 0.7，避免實驗中途擴充。"""
    table = HashTable(next_prime((10 * len(values) + 6) // 7), "chain")

    for isbn in values:
        table.put(isbn, True)

    return table


def probe(method, target, values, ordered, table):
    """回傳 (是否找到, 比較或探查次數)。"""
    if method == "線性搜尋":
        pos, steps = linear_search(values, target)
        return pos >= 0 and values[pos] == target, steps

    if method == "二分搜尋":
        pos, steps = binary_search(ordered, target)
        return pos >= 0 and ordered[pos] == target, steps

    value, route = table.get(target)
    return value is True, len(route)


def average_us(elapsed, count):
    return max(0.001, round(elapsed / count / 1000, 3))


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
                range(LOW_ISBN, HIGH_ISBN), n
            )
        ]

        (ordered, sort_steps), sort_time, sort_kb = measure_build(
            lambda: merge_sort(values)
        )

        if any(
            ordered[i - 1] > ordered[i]
            for i in range(1, len(ordered))
        ):
            raise RuntimeError("合併排序結果不正確")

        table, hash_time, hash_kb = measure_build(
            lambda: make_table(values)
        )

        if queries <= n:
            targets = rng.sample(values, queries)
        else:
            targets = [rng.choice(values) for _ in range(queries)]

        existing = set(values)
        missing = []

        while len(missing) < queries:
            code = str(rng.randrange(LOW_ISBN, HIGH_ISBN))
            if code not in existing:
                missing.append(code)

        for method, build, comparisons, memory in (
            ("線性搜尋", 0, 0, 0.0),
            ("二分搜尋", sort_time, sort_steps, sort_kb),
            ("雜湊", hash_time, 0, hash_kb),
        ):
            total = 0
            started = time.perf_counter_ns()

            for target in targets:
                found, steps = probe(method, target, values, ordered, table)

                if not found:
                    raise RuntimeError("搜尋結果驗證失敗")

                total += steps

            elapsed = time.perf_counter_ns() - started

            miss_total = 0
            miss_correct = 0
            started = time.perf_counter_ns()

            for target in missing:
                found, steps = probe(method, target, values, ordered, table)

                if found:
                    raise RuntimeError("不存在的 ISBN 被誤判為命中")

                miss_total += steps
                miss_correct += 1

            miss_elapsed = time.perf_counter_ns() - started
            hashed = method == "雜湊"

            results.append({
                "資料量": n,
                "方法": method,
                "平均比較次數": round(total / len(targets), 3),
                "平均時間（微秒）": average_us(elapsed, len(targets)),
                "失敗平均比較次數": round(miss_total / len(missing), 3),
                "失敗平均時間（微秒）": average_us(
                    miss_elapsed, len(missing)
                ),
                "建表時間（毫秒）": round(build / 1000000, 3),
                "排序比較次數": comparisons,
                "查詢次數": len(targets),
                "正確查詢數": len(targets),
                "失敗查詢數": len(missing),
                "正確未命中數": miss_correct,
                "雜湊容量": table.size if hashed else 0,
                "雜湊碰撞筆數": table.collisions if hashed else 0,
                "負載率": round(table.load_factor, 6) if hashed else None,
                "碰撞率": round(table.collisions / n, 6) if hashed else None,
                "索引記憶體（KB）": round(memory, 3),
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
            print(f"完成 {len(data)} 組量測，已寫入 {args.output}")

    except FileExistsError:
        parser.error("輸出檔已存在，請使用 --output 指定新檔名")
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))