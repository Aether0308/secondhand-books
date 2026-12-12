"""
benchmark.py
效率實驗：比較線性搜尋、二分搜尋、雜湊在不同資料量下的表現。（第 8、9 章：Big-O）
執行方式：python benchmark.py
執行後會產生 results.csv，網頁的「📈 效率實驗」分頁會讀這個檔案畫圖。
"""

import csv
import random
import time

from search import HashTable

SIZES = [1_000, 5_000, 10_000, 50_000, 100_000]   # 測試的資料量
QUERIES = 500                                      # 每種資料量隨機查幾次
random.seed(42)                                    # 固定亂數，每次結果都一樣


def linear_search(items, target):
    """一個一個比對。回傳 (位置, 比較次數)。"""
    steps = 0
    for i, value in enumerate(items):
        steps += 1
        if value == target:
            return i, steps
    return -1, steps


def binary_search(sorted_items, target):
    """在排好序的清單中，每次砍一半。回傳 (位置, 比較次數)。"""
    low, high = 0, len(sorted_items) - 1
    steps = 0
    while low <= high:
        mid = (low + high) // 2
        steps += 1
        if sorted_items[mid] == target:
            return mid, steps
        elif sorted_items[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return -1, steps


def next_prime(n):
    """找出 >= n 的最小質數，當作雜湊表的大小。"""
    def is_prime(x):
        if x < 2:
            return False
        i = 2
        while i * i <= x:
            if x % i == 0:
                return False
            i += 1
        return True
    while not is_prime(n):
        n += 1
    return n


def run():
    results = []
    for n in SIZES:
        print(f"測試資料量 {n:,} 筆……")

        # 產生 n 個不重複的假 ISBN（13 位數）
        isbns = [str(x) for x in random.sample(range(9_780_000_000_000, 9_790_000_000_000), n)]
        sorted_isbns = sorted(isbns)

        # 建雜湊表（鏈結串列處理碰撞）
        table = HashTable(size=next_prime(n), method="chain")
        for isbn in isbns:
            table.put(isbn, True)

        targets = random.sample(isbns, QUERIES)

        for method in ["線性搜尋", "二分搜尋", "雜湊"]:
            total_steps = 0
            start = time.perf_counter()
            for t in targets:
                if method == "線性搜尋":
                    _, steps = linear_search(isbns, t)
                elif method == "二分搜尋":
                    _, steps = binary_search(sorted_isbns, t)
                else:
                    _, path = table.get(t)
                    steps = len(path)
                total_steps += steps
            elapsed = time.perf_counter() - start

            results.append({
                "資料量": n,
                "方法": method,
                "平均比較次數": round(total_steps / QUERIES, 2),
                "平均時間（微秒）": round(elapsed / QUERIES * 1_000_000, 2),
            })

    with open("results.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

    print("\n實驗完成！結果已存到 results.csv")
    print(f"{'資料量':>8} {'方法':<6} {'平均比較次數':>10} {'平均時間（微秒）':>12}")
    for r in results:
        print(f"{r['資料量']:>10,} {r['方法']:<6} {r['平均比較次數']:>12} {r['平均時間（微秒）']:>14}")


if __name__ == "__main__":
    run()
