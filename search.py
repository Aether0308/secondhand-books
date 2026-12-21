"""第 8、9、14 章：排序、搜尋、反轉索引及雜湊表。"""

import re


def tokenize(text, for_query=False):
    tokens = []
    for part in re.findall(r"[A-Za-z0-9]+|[一-鿿]+", text):
        if part.isascii():
            tokens.append(part.lower())
        elif for_query:
            if len(part) == 1:
                tokens.append(part)
            else:
                tokens.extend(
                    part[i:i + 2] for i in range(len(part) - 1)
                )
        else:
            tokens.extend(part)
            tokens.extend(
                part[i:i + 2] for i in range(len(part) - 1)
            )
    return tokens


class InvertedIndex:
    """將關鍵字對應至 ISBN 集合。"""

    def __init__(self):
        self.index = {}

    def add(self, isbn, title):
        for token in set(tokenize(title)):
            self.index.setdefault(token, set()).add(isbn)

    def search(self, query):
        tokens = list(dict.fromkeys(tokenize(query, True)))
        if not tokens:
            return set(), {}

        steps = {
            token: self.index.get(token, set())
            for token in tokens
        }
        groups = sorted(steps.values(), key=len)
        result = groups[0].copy()
        for group in groups[1:]:
            result.intersection_update(group)
            if not result:
                break
        return result, steps


def next_prime(n):
    """取得大於或等於 n 的最小質數。"""
    if type(n) is not int:
        raise ValueError("容量必須為整數")

    def prime(value):
        if value < 2:
            return False
        if value == 2:
            return True
        if value % 2 == 0:
            return False
        divisor = 3
        while divisor * divisor <= value:
            if value % divisor == 0:
                return False
            divisor += 2
        return True

    n = max(2, n)
    while not prime(n):
        n += 1
    return n


class HashTable:
    """支援線性探測、鏈結法及自動擴充的雜湊表。"""

    def __init__(self, size=97, method="open", max_load=0.7):
        if type(size) is not int or size < 2:
            raise ValueError("雜湊表容量至少為 2")
        if method not in ("open", "chain"):
            raise ValueError("未知的碰撞處置方法")
        if not 0 < max_load <= 1:
            raise ValueError("負載率上限須介於 0 與 1 之間")
        self.method = method
        self.max_load = max_load
        self.size = next_prime(size)
        self.initial_size = self.size
        self.resizes = 0
        self.resize_history = []
        self._reset()

    def _reset(self):
        self.count = 0
        self.collisions = 0
        self.probes = 0
        if self.method == "open":
            self.table = [None] * self.size
        else:
            self.table = [[] for _ in range(self.size)]

    @property
    def load_factor(self):
        return self.count / self.size

    def hash(self, isbn):
        if not isinstance(isbn, str) or not re.fullmatch(
            r"[0-9]{1,32}", isbn
        ):
            raise ValueError("ISBN 必須為數字字串")
        return int(isbn) % self.size

    def _entries(self):
        if self.method == "open":
            return [cell for cell in self.table if cell is not None]
        return [entry for bucket in self.table for entry in bucket]

    def _grow(self):
        old = self.size
        entries = self._entries()
        self.size = next_prime(old * 2)
        self.resizes += 1
        self.resize_history.append((old, self.size))
        self._reset()
        for key, value in entries:
            self._insert(key, value)

    def _insert(self, isbn, value):
        home = self.hash(isbn)
        if self.method == "open":
            pos = home
            if self.table[pos] is not None:
                self.collisions += 1
            while self.table[pos] is not None:
                self.probes += 1
                pos = (pos + 1) % self.size
                if pos == home:
                    raise ValueError("雜湊表已滿")
            self.table[pos] = (isbn, value)
        else:
            if self.table[home]:
                self.collisions += 1
            self.table[home].append((isbn, value))
        self.count += 1

    def put(self, isbn, value):
        home = self.hash(isbn)

        if self.method == "open":
            for offset in range(self.size):
                pos = (home + offset) % self.size
                cell = self.table[pos]
                if cell is None:
                    break
                if cell[0] == isbn:
                    self.table[pos] = (isbn, value)
                    return
        else:
            for i, (key, _) in enumerate(self.table[home]):
                if key == isbn:
                    self.table[home][i] = (isbn, value)
                    return

        while (self.count + 1) / self.size > self.max_load:
            self._grow()
        self._insert(isbn, value)

    def get(self, isbn):
        home = self.hash(isbn)
        path = []
        if self.method == "open":
            for offset in range(self.size):
                pos = (home + offset) % self.size
                path.append(pos)
                cell = self.table[pos]
                if cell is None:
                    return None, path
                if cell[0] == isbn:
                    return cell[1], path
        else:
            for i, (key, value) in enumerate(self.table[home]):
                path.append(f"{home}-{i + 1}")
                if key == isbn:
                    return value, path
            if not path:
                path.append(f"{home}-空")
        return None, path


def merge_sort(items, key=None):
    """遞迴合併排序，回傳排序結果及鍵值比較次數。"""
    key = key or (lambda value: value)
    data = list(items)
    buffer = [None] * len(data)
    comparisons = 0

    def divide(left, right):
        nonlocal comparisons
        if right - left <= 1:
            return
        middle = (left + right) // 2
        divide(left, middle)
        divide(middle, right)

        i, j = left, middle
        for position in range(left, right):
            if i >= middle:
                buffer[position] = data[j]
                j += 1
            elif j >= right:
                buffer[position] = data[i]
                i += 1
            else:
                comparisons += 1
                if key(data[i]) <= key(data[j]):
                    buffer[position] = data[i]
                    i += 1
                else:
                    buffer[position] = data[j]
                    j += 1
        for position in range(left, right):
            data[position] = buffer[position]

    divide(0, len(data))
    return data, comparisons


def lower_bound(prices, target):
    """尋找第一個大於或等於目標值的位置。"""
    low, high = 0, len(prices)
    steps = 0
    while low < high:
        mid = (low + high) // 2
        steps += 1
        if prices[mid] < target:
            low = mid + 1
        else:
            high = mid
    return low, steps


def binary_search_range(sorted_items, min_price, max_price):
    """在排序後的 (價格, 資料) 序列上直接搜尋兩個邊界。"""
    if min_price > max_price:
        raise ValueError("最低價不能大於最高價")

    def boundary(target):
        low, high = 0, len(sorted_items)
        steps = 0
        while low < high:
            mid = (low + high) // 2
            steps += 1
            if sorted_items[mid][0] < target:
                low = mid + 1
            else:
                high = mid
        return low, steps

    start, first = boundary(min_price)
    end, second = boundary(max_price + 1)
    return sorted_items[start:end], first + second


def linear_search_range(items, min_price, max_price):
    if min_price > max_price:
        raise ValueError("最低價不能大於最高價")
    result = []
    steps = 0
    for price, data in items:
        steps += 1
        if min_price <= price <= max_price:
            result.append((price, data))
    return result, steps