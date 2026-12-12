"""
recommend.py
二手書循環站的推薦代理。

1. mine_association_rules()  資料探勘：從購買紀錄找出「買 A 的人也買 B」（第 15 章）
2. RecommendAgent             推薦代理：感知 → 思考 → 行動（第 20 章）
     - 知識表述：用 IF-THEN 規則表示學長姐的經驗
     - 搜尋空間：所有販售中的書
     - 啟發式打分數：符合的規則越多，分數越高
"""

import sqlite3
from itertools import permutations


# =========================================================
# 1. 資料探勘：關聯規則（Association Rules）
# =========================================================

def mine_association_rules(db_file, min_confidence=0.5):
    """
    把每位買家買過的書當成一個「購物籃」，計算每一對書 A → B 的：
      支持度 support    = 同時買 A 和 B 的人數 ÷ 全部買家人數
      信賴度 confidence = 同時買 A 和 B 的人數 ÷ 買了 A 的人數
    只留下信賴度 >= min_confidence 的規則。
    回傳清單，每一項是 dict：{"A", "B", "support", "confidence", "count"}
    """
    with sqlite3.connect(db_file) as conn:
        rows = conn.execute("""
            SELECT o.buyer_id, l.isbn
            FROM orders o JOIN listings l ON o.listing_id = l.listing_id
        """).fetchall()

    # 整理成購物籃：{買家: {買過的書}}
    baskets = {}
    for buyer, isbn in rows:
        baskets.setdefault(buyer, set()).add(isbn)
    total_buyers = len(baskets)

    # 計算每本書被幾個人買、每一對書被幾個人一起買
    single = {}
    pair = {}
    for books in baskets.values():
        for a in books:
            single[a] = single.get(a, 0) + 1
        for a, b in permutations(books, 2):
            pair[(a, b)] = pair.get((a, b), 0) + 1

    rules = []
    for (a, b), both in pair.items():
        confidence = both / single[a]
        if confidence >= min_confidence:
            rules.append({
                "A": a,
                "B": b,
                "count": both,
                "support": both / total_buyers,
                "confidence": confidence,
            })
    rules.sort(key=lambda r: (-r["confidence"], -r["count"]))
    return rules


# =========================================================
# 2. 推薦代理（Software Agent）
# =========================================================

class RecommendAgent:
    """
    知識庫（Knowledge Base）裡的規則：
      規則 1：IF 使用者下學期要修課程 X        THEN 推薦 X 的指定用書        （+5 分）
      規則 2：IF 使用者買過書 A，且 A → B 的信賴度夠高
              THEN 推薦書 B                                               （+4 × 信賴度）
      規則 3：IF 課程 X 是使用者「同系（或通識）、同年級」常修的課
              THEN 推薦 X 的指定用書                                       （+2 分）
      規則 4：IF 使用者已經買過這本書          THEN 不推薦
      加分：  價格越便宜，加一點點分數（最多 +1 分），用來在分數相同時排先後
    """

    def __init__(self, db_file):
        self.db_file = db_file
        self.rules = mine_association_rules(db_file)

    def _query(self, sql, params=()):
        with sqlite3.connect(self.db_file) as conn:
            return conn.execute(sql, params).fetchall()

    # ---------------- 感知 Perceive ----------------
    def perceive(self, user_id, next_courses):
        """收集使用者的資訊，整理成一份「使用者檔案」。"""
        name, department, year = self._query(
            "SELECT name, department, year FROM users WHERE user_id = ?", (user_id,)
        )[0]
        bought = {
            isbn for (isbn,) in self._query("""
                SELECT l.isbn FROM orders o JOIN listings l ON o.listing_id = l.listing_id
                WHERE o.buyer_id = ?
            """, (user_id,))
        }
        return {
            "user_id": user_id,
            "name": name,
            "department": department,
            "year": year,
            "bought": bought,
            "next_courses": list(next_courses),
        }

    # ---------------- 思考 Reason ----------------
    def reason(self, profile, top_n=5):
        """在搜尋空間裡，用規則幫每本書打分數。"""
        # 搜尋空間：所有販售中的書（同一本書取最低價）
        space = self._query("""
            SELECT b.isbn, b.title, b.category, MIN(l.price)
            FROM listings l JOIN books b ON l.isbn = b.isbn
            WHERE l.status = '販售中'
            GROUP BY b.isbn
        """)
        title_of = dict(self._query("SELECT isbn, title FROM books"))

        # 下學期課程的指定用書：{isbn: [課程名稱, ...]}
        course_books = {}
        if profile["next_courses"]:
            marks = ",".join("?" * len(profile["next_courses"]))
            for isbn, course in self._query(f"""
                SELECT cb.isbn, c.course_name
                FROM course_books cb JOIN courses c ON cb.course_id = c.course_id
                WHERE c.course_name IN ({marks})
            """, tuple(profile["next_courses"])):
                course_books.setdefault(isbn, []).append(course)

        # 同系（或通識）、同年級常修課程的用書：{isbn: [課程名稱, ...]}
        same_year_books = {}
        for isbn, course in self._query("""
            SELECT cb.isbn, c.course_name
            FROM course_books cb JOIN courses c ON cb.course_id = c.course_id
            WHERE c.department IN (?, '通識教育中心') AND c.year = ?
        """, (profile["department"], profile["year"])):
            same_year_books.setdefault(isbn, []).append(course)

        candidates = []
        for isbn, title, category, price in space:
            # 規則 4：買過的書不推薦（先刪掉，縮小搜尋空間）
            if isbn in profile["bought"]:
                continue

            score = 0.0
            reasons = []

            # 規則 1：下學期課程的指定用書
            if isbn in course_books:
                score += 5
                reasons.append(f"你下學期要修〈{'、'.join(course_books[isbn])}〉，這是指定用書")

            # 規則 2：關聯規則（資料探勘的結果）
            for rule in self.rules:
                if rule["B"] == isbn and rule["A"] in profile["bought"]:
                    score += 4 * rule["confidence"]
                    reasons.append(
                        f"買《{title_of[rule['A']]}》的同學，"
                        f"有 {rule['confidence']:.0%} 也買了這本"
                    )

            # 規則 3：同系（或通識）、同年級常修課程的用書
            if isbn in same_year_books:
                score += 2
                reasons.append(
                    f"你是 {profile['year']} 年級，同年級的同學"
                    f"常修〈{'、'.join(same_year_books[isbn])}〉，會用到這本"
                )

            # 沒有符合任何規則的書，不推薦
            if not reasons:
                continue

            # 價格加分：越便宜加越多（最多 1 分）
            score += max(0, (500 - price) / 500)

            candidates.append({
                "isbn": isbn,
                "書名": title,
                "最低價": price,
                "分數": round(score, 2),
                "推薦原因": reasons,
            })

        candidates.sort(key=lambda c: -c["分數"])
        return candidates[:top_n], len(space)

    # ---------------- 行動 Act ----------------
    def act(self, user_id, next_courses, top_n=5):
        """完整跑一次：感知 → 思考 → 回傳推薦結果。"""
        profile = self.perceive(user_id, next_courses)
        recommendations, space_size = self.reason(profile, top_n)
        return profile, recommendations, space_size
