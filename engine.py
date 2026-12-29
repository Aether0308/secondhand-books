"""搜尋索引、關聯規則及可解釋的推薦代理。"""

from collections import Counter, defaultdict
from heapq import merge
from itertools import permutations
import re

from market import query
from optimizer import Item
from search import HashTable, InvertedIndex, lower_bound, merge_sort


def listing_key(row):
    return row["price"], row["listing_id"]


class SearchEngine:
    def __init__(self, books, listings, method="open"):
        self.index = InvertedIndex()
        self.catalog_index = InvertedIndex()
        self.table = HashTable(size=97, method=method)
        self.books = {}

        for book in sorted(books, key=lambda x: x["isbn"]):
            isbn = book["isbn"]
            self.books[isbn] = book
            self.index.add(isbn, book["title"])
            self.catalog_index.add(
                isbn, book["title"] + " " + book.get("author", "")
            )
            self.table.put(isbn, book)

        # 手寫合併排序建立全域價格索引。
        self.items, self.sort_comparisons = merge_sort(
            listings, key=listing_key
        )
        self.prices = [row["price"] for row in self.items]

        # ISBN → 已依 (價格, 刊登編號) 排序的刊登串列。
        # 由排序後的 items 依序加入，因此每個串列天然有序。
        self.by_isbn = defaultdict(list)
        for row in self.items:
            self.by_isbn[row.get("isbn")].append(row)

    def keyword(self, words, include_author=False):
        index = self.catalog_index if include_author else self.index
        return index.search(words)

    def price_range(self, low, high):
        if low > high:
            raise ValueError("最低價不能大於最高價")
        start, first = lower_bound(self.prices, low)
        end, second = lower_bound(self.prices, high + 1)
        return self.items[start:end], first + second, start, end

    def search(self, words="", isbn="", low=0, high=100000,
               category="全部"):
        """
        書架實際使用的複合搜尋。

        - 沒有關鍵字及 ISBN：兩次二分搜尋取得價格區間。
        - 有 ISBN：透過雜湊確認書目，再直接取該 ISBN 的刊登串列。
        - 有關鍵字：反轉索引取得 ISBN 集合，多路合併各刊登串列。

        scanned 為實際檢查的刊登筆數。
        """
        if low > high:
            raise ValueError("最低價不能大於最高價")

        start, first = lower_bound(self.prices, low)
        end, second = lower_bound(self.prices, high + 1)
        steps = first + second

        allowed = None
        tokens = {}
        route = []
        isbn = isbn.replace("-", "").replace(" ", "")

        if words.strip():
            allowed, tokens = self.keyword(words.strip(), True)

        if isbn:
            if not re.fullmatch(r"[0-9]{13}", isbn):
                raise ValueError("請輸入完整的 13 位 ISBN")
            book, route = self.table.get(isbn)
            matched = {isbn} if book else set()
            allowed = matched if allowed is None else allowed & matched

        if allowed is None:
            rows = self.items[start:end]
            strategy = "價格區間二分搜尋"
        elif len(allowed) == 1:
            rows = self.by_isbn.get(next(iter(allowed)), [])
            strategy = "ISBN 刊登索引"
        else:
            rows = merge(
                *(self.by_isbn.get(code, []) for code in sorted(allowed)),
                key=listing_key,
            )
            strategy = "反轉索引多路合併"

        result = []
        scanned = 0

        for row in rows:
            scanned += 1
            if not low <= row["price"] <= high:
                continue
            if category != "全部" and row["category"] != category:
                continue
            result.append(row)

        return result, {
            "sort": self.sort_comparisons,
            "binary": steps,
            "start": start,
            "end": end,
            "tokens": tokens,
            "route": route,
            "scanned": scanned,
            "strategy": strategy,
            "keyword_used": bool(words.strip()),
            "isbn_used": bool(isbn),
        }


def association_bonus(count, antecedent):
    """使用整數運算完成非負數的四捨五入。"""
    if (type(count) is not int or type(antecedent) is not int
            or antecedent <= 0 or not 0 <= count <= antecedent):
        raise ValueError("購買人數不正確")
    return (60 * count + antecedent) // (2 * antecedent)


def rules_from_rows(rows, minimum=2, confidence=0.5):
    baskets = defaultdict(set)
    for row in rows:
        baskets[row["buyer_id"]].add(row["isbn"])

    singles = Counter()
    pairs = Counter()

    for basket in baskets.values():
        singles.update(basket)
        pairs.update(permutations(sorted(basket), 2))

    total = len(baskets)
    result = []
    for (a, b), count in pairs.items():
        conf = count / singles[a]
        lift = conf / (singles[b] / total)
        if count >= minimum and conf >= confidence and lift > 1:
            result.append({
                "A": a,
                "B": b,
                "count": count,
                "antecedent": singles[a],
                "support": count / total,
                "confidence": conf,
                "lift": lift,
                "bonus": association_bonus(count, singles[a]),
            })

    return sorted(
        result,
        key=lambda x: (-x["confidence"], -x["count"], x["A"], x["B"])
    )


class RecommendAgent:
    def __init__(self, path, demo=False):
        self.path = path
        self.demo = demo

    def perceive(self, uid, courses):
        users = query(
            self.path,
            "SELECT user_id,name,department,year FROM users WHERE user_id=?",
            (uid,)
        )
        if not users:
            raise ValueError("找不到使用者")

        profile = users[0]
        condition = "" if self.demo else "WHERE o.state='已完成'"
        history = query(self.path, f"""
            SELECT o.buyer_id,l.isbn
            FROM orders o
            JOIN listings l ON l.listing_id=o.listing_id
            {condition}
        """)
        profile["bought"] = {
            row["isbn"] for row in history if row["buyer_id"] == uid
        }
        profile["pending"] = set()
        if not self.demo:
            profile["pending"] = {
                row["isbn"] for row in query(self.path, """
                    SELECT l.isbn FROM orders o
                    JOIN listings l ON l.listing_id=o.listing_id
                    WHERE o.buyer_id=? AND o.state='待面交'
                """, (uid,))
            }

        profile["excluded"] = profile["bought"] | profile["pending"]
        profile["courses"] = set(courses)
        profile["rules"] = rules_from_rows(history)
        return profile

    def reason(self, profile, listings):
        links = query(self.path, """
            SELECT c.course_id,c.course_name,c.department,c.year,cb.isbn
            FROM courses c
            JOIN course_books cb ON c.course_id=cb.course_id
        """)
        required = defaultdict(list)
        related = defaultdict(list)

        for link in links:
            isbn = link["isbn"]
            if link["course_id"] in profile["courses"]:
                required[isbn].append(link["course_name"])
            if (link["department"] in (
                    profile["department"], "通識教育中心")
                    and link["year"] == profile["year"]):
                related[isbn].append(link["course_name"])

        associations = {}
        for rule in profile["rules"]:
            if rule["A"] in profile["bought"]:
                associations.setdefault(rule["B"], rule)

        cheapest = {}
        for listing in listings:
            isbn = listing["isbn"]
            if listing["seller_id"] == profile["user_id"]:
                continue
            if isbn in profile["excluded"]:
                continue
            if listing.get("status", "販售中") != "販售中":
                continue
            old = cheapest.get(isbn)
            if old is None or (
                listing["price"], listing["listing_id"]
            ) < (old["price"], old["listing_id"]):
                cheapest[isbn] = listing

        result = []
        for isbn, listing in cheapest.items():
            reasons = []
            points = 0
            if isbn in required:
                points += 50
                reasons.append(("課綱用書 +50｜" if any("靜宜 " in x for x in required[isbn]) else "指定用書 +50｜") + "、".join(required[isbn]))
            if isbn in related:
                points += 20
                reasons.append("同系或通識同年級 +20")
            if isbn in associations:
                rule = associations[isbn]
                bonus = rule["bonus"]
                points += bonus
                reasons.append(
                    f"購買關聯 +{bonus}｜信賴度 "
                    f"{rule['count']}/{rule['antecedent']}"
                    f"（{rule['confidence']:.1%}）"
                )
            if points:
                result.append({
                    **listing, "value": points, "reasons": reasons
                })

        return sorted(
            result,
            key=lambda row: (-row["value"], row["price"], row["isbn"])
        )

    def act(self, uid, courses, listings):
        profile = self.perceive(uid, courses)
        return profile, self.reason(profile, listings)


def wishlist_candidates(candidates, listings, profile, wishes):
    """整合想買清單，排除待面交、已購及自己的刊登。"""
    wishes = set(wishes)
    result = {
        row["isbn"]: {**row, "reasons": list(row["reasons"])}
        for row in candidates
    }

    for row in listings:
        isbn = row["isbn"]
        if (isbn not in wishes or isbn in profile["excluded"]
                or row["seller_id"] == profile["user_id"]
                or row.get("status", "販售中") != "販售中"):
            continue

        old = result.get(isbn)
        if old is None:
            result[isbn] = {**row, "value": 0, "reasons": []}
        elif (row["price"], row["listing_id"]) < (
            old["price"], old["listing_id"]
        ):
            result[isbn] = {
                **row, "value": old["value"],
                "reasons": old["reasons"]
            }

    for isbn in wishes:
        if isbn in result:
            result[isbn]["value"] += 30
            result[isbn]["reasons"].append("個人想買 +30")
    return result


def to_items(candidates):
    return [
        Item(
            row["listing_id"], row["isbn"], row["title"],
            row["price"], row["value"]
        )
        for row in candidates
    ]
