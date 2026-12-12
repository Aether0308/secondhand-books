"""
search.py
二手書循環站的搜尋模組，全部自己實作（不直接用 Python 內建的 dict 查詢）。

1. InvertedIndex  反轉索引：書名關鍵字搜尋        （第 14 章、Web Retrieval）
2. HashTable      雜湊表：ISBN 查詢＋碰撞處置       （第 14 章）
3. binary_search_range  二分搜尋：價格區間查詢    （第 8、9 章）
4. linear_search_range  線性搜尋：用來和二分搜尋比較
"""

import re


# =========================================================
# 1. 反轉索引（Inverted Index）
# =========================================================

def tokenize(text, for_query=False):
    """
    把一段文字切成關鍵字（token）。
    - 英文：一個單字就是一個關鍵字，統一轉成小寫（Python → python）
    - 中文：沒有空格，所以用「每兩個字切一次」（bigram）
        例：「資料結構」→ 資料、料結、結構
      建索引時也存單字（資、料、結、構），讓使用者只打一個字也找得到。
    """
    tokens = []
    # 把文字分成「連續英數字」和「連續中文」兩種片段
    for part in re.findall(r"[A-Za-z0-9]+|[一-鿿]+", text):
        if part.isascii():
            tokens.append(part.lower())
        else:
            bigrams = [part[i:i + 2] for i in range(len(part) - 1)]
            if for_query:
                # 查詢時：兩個字以上用 bigram；只有一個字就用單字
                tokens.extend(bigrams if bigrams else [part])
            else:
                # 建索引時：單字和 bigram 都存
                tokens.extend(list(part))
                tokens.extend(bigrams)
    return tokens


class InvertedIndex:
    """反轉索引：記錄「關鍵字 → 出現在哪些書（ISBN）」。"""

    def __init__(self):
        self.index = {}   # 例：{"資料": {"978...035", "978...059"}, ...}

    def add(self, isbn, title):
        """把一本書的書名切詞，放進索引。"""
        for token in tokenize(title):
            if token not in self.index:
                self.index[token] = set()
            self.index[token].add(isbn)

    def search(self, query):
        """
        搜尋：把查詢切詞，每個詞查出一組 ISBN，再取「交集」。
        例：「資料 結構」→ 資料 {A, C} ∩ 結構 {A} = {A}
        回傳 (找到的 ISBN 集合, 每個詞查到的結果)，第二個用來在網頁上展示過程。
        """
        tokens = tokenize(query, for_query=True)
        if not tokens:
            return set(), {}

        steps = {}
        result = None
        for token in tokens:
            found = self.index.get(token, set())
            steps[token] = found
            result = found.copy() if result is None else result & found
        return result, steps


# =========================================================
# 2. 雜湊表（Hash Table）＋碰撞處置
# =========================================================

class HashTable:
    """
    自己實作的雜湊表，用 ISBN 當鍵。
    雜湊函數：除法（Modulo Division）→ 位置 = ISBN 數字 mod 表的大小
    碰撞處置有兩種可以選：
      - "open"  開放定址（線性探測）：位置被佔了，就往下找下一個空位
      - "chain" 鏈結串列：每個位置放一條串列，同義字接在後面
    """

    def __init__(self, size=97, method="open"):
        self.size = size          # 表的大小，用質數比較不容易碰撞
        self.method = method
        self.collisions = 0       # 有幾本書放的時候發生碰撞
        self.probes = 0           # 開放定址時，總共往下多找了幾格
        if method == "open":
            self.table = [None] * size
        else:
            self.table = [[] for _ in range(size)]

    def hash(self, isbn):
        """雜湊函數：除法。"""
        return int(isbn) % self.size

    def put(self, isbn, value):
        home = self.hash(isbn)    # 原位址（home address）
        if self.method == "open":
            pos = home
            if self.table[pos] is not None:
                self.collisions += 1
            while self.table[pos] is not None:
                self.probes += 1
                pos = (pos + 1) % self.size   # 往下一格找，到底就繞回開頭
                if pos == home:
                    raise ValueError("雜湊表已滿！")
            self.table[pos] = (isbn, value)
        else:
            if self.table[home]:
                self.collisions += 1
            self.table[home].append((isbn, value))

    def get(self, isbn):
        """
        用 ISBN 找資料。
        回傳 (資料, 經過的位置清單)；找不到時資料是 None。
        經過的位置清單用來在網頁上展示「找了幾次」。
        """
        home = self.hash(isbn)
        path = []
        if self.method == "open":
            pos = home
            while self.table[pos] is not None:
                path.append(pos)
                if self.table[pos][0] == isbn:
                    return self.table[pos][1], path
                pos = (pos + 1) % self.size
                if pos == home:
                    break
            if not path:
                path.append(home)
            return None, path
        else:
            for i, (key, value) in enumerate(self.table[home]):
                path.append(f"{home}-{i + 1}")   # 位置-串列第幾個
                if key == isbn:
                    return value, path
            if not path:
                path.append(f"{home}-空")
            return None, path


# =========================================================
# 3. 二分搜尋（Binary Search）：價格區間查詢
# =========================================================

def lower_bound(prices, target):
    """在「已排序」的價格清單中，找第一個 >= target 的位置。回傳 (位置, 比較次數)。"""
    low, high = 0, len(prices)
    steps = 0
    while low < high:
        mid = (low + high) // 2
        steps += 1
        if prices[mid] < target:
            low = mid + 1      # 答案在右半邊
        else:
            high = mid         # 答案在左半邊（包含 mid）
    return low, steps


def binary_search_range(sorted_items, min_price, max_price):
    """
    sorted_items：依價格排好序的清單，每一項是 (價格, 資料)
    用兩次二分搜尋找出區間的開頭和結尾，中間那一段就是答案。
    回傳 (結果清單, 總比較次數)
    """
    prices = [p for p, _ in sorted_items]
    start, s1 = lower_bound(prices, min_price)
    end, s2 = lower_bound(prices, max_price + 1)
    return sorted_items[start:end], s1 + s2


# =========================================================
# 4. 線性搜尋（Linear Search）：用來比較
# =========================================================

def linear_search_range(items, min_price, max_price):
    """一筆一筆檢查。回傳 (結果清單, 比較次數)。"""
    result = []
    steps = 0
    for price, data in items:
        steps += 1
        if min_price <= price <= max_price:
            result.append((price, data))
    return result, steps
