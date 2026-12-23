"""
第 15、20 章：購買關聯分析、智慧推薦代理及留一法驗證。

網站與課程作業統一使用此模組作為推薦功能入口。
核心實作由 engine.py 提供，避免維護兩套不同評分規則。

評分規則：
1. 所選課程指定用書：50 分。
2. 同系或通識同年級：20 分。
3. 最強購買關聯：信賴度乘以 30，四捨五入。
4. 個人想買清單：最佳化時額外加 30 分。

排除自己刊登、已購、待面交及無效庫存。

命令列驗證（唯讀）：
    python recommend.py books.db
"""

import argparse
from collections import Counter
from pathlib import Path
import sqlite3

from engine import (
    RecommendAgent,
    association_bonus,
    rules_from_rows,
    wishlist_candidates,
    to_items,
)
from market import query


def mine_association_rules(
    db_file,
    min_confidence=0.5,
    minimum=2,
    demo=False,
):
    """從購買紀錄建立關聯規則。"""
    if type(minimum) is not int or minimum < 1:
        raise ValueError("最低共同購買人數必須為正整數")

    if (
        isinstance(min_confidence, bool)
        or not isinstance(min_confidence, (int, float))
        or not 0 <= min_confidence <= 1
    ):
        raise ValueError("信賴度必須介於 0 與 1")

    condition = "" if demo else "WHERE o.state='已完成'"

    rows = query(db_file, f"""
        SELECT o.buyer_id,l.isbn
        FROM orders o
        JOIN listings l ON o.listing_id=l.listing_id
        {condition}
    """)

    return rules_from_rows(
        rows,
        minimum=minimum,
        confidence=min_confidence,
    )


def leave_one_out(rows):
    """
    留一法驗證購買關聯推薦。

    樣本為不重複的 (買家, ISBN) 關係。
    只納入至少購買兩本不同書籍的買家。
    每輪隱藏一項關係，用其餘資料重新產生關聯規則，
    再以該買家其餘已購書籍預測被隱藏的書。

    排序與 RecommendAgent 一致：每本候選取最強規則的關聯加分，
    依加分遞減、ISBN 遞增排列。

    另以「熱門書」作為對照基準：依其餘資料的購買人數排序，
    排除該買家已購書籍。若關聯推薦不優於熱門基準，
    表示關聯規則在此資料上沒有額外價值。

    只評估購買關聯部分，不含選課、書況、價格及即時庫存。
    """
    pairs = {(row["buyer_id"], row["isbn"]) for row in rows}
    baskets = {}

    for user, book in pairs:
        baskets.setdefault(user, set()).add(book)

    samples = hit3 = hit5 = predicted = 0
    base3 = base5 = 0

    for user, target in sorted(pairs, key=lambda p: (str(p[0]), p[1])):
        if len(baskets[user]) < 2:
            continue

        known = baskets[user] - {target}
        training = [
            {"buyer_id": u, "isbn": b}
            for u, b in pairs
            if (u, b) != (user, target)
        ]

        scores = {}
        for rule in rules_from_rows(training):
            if rule["A"] in known and rule["B"] not in known:
                scores.setdefault(rule["B"], rule["bonus"])

        ranked = sorted(scores, key=lambda b: (-scores[b], b))

        popularity = Counter(row["isbn"] for row in training)
        popular = sorted(
            (b for b in popularity if b not in known),
            key=lambda b: (-popularity[b], b),
        )

        samples += 1
        predicted += bool(ranked)
        hit3 += target in ranked[:3]
        hit5 += target in ranked[:5]
        base3 += target in popular[:3]
        base5 += target in popular[:5]

    def rate(value):
        return value / samples if samples else None

    return {
        "樣本數": samples,
        "有推薦結果樣本數": predicted,
        "Hit@3": rate(hit3),
        "Hit@5": rate(hit5),
        "熱門基準 Hit@3": rate(base3),
        "熱門基準 Hit@5": rate(base5),
    }


def purchase_rows(db_file):
    """讀取購買紀錄。交易庫只取已完成訂單，教學庫取全部訂單。"""
    path = Path(db_file)

    if not path.is_file():
        raise ValueError("找不到資料庫檔案")

    columns = {
        row["name"] for row in query(path, "PRAGMA table_info(orders)")
    }

    if not columns:
        raise ValueError("資料庫缺少 orders 資料表")

    condition = "WHERE o.state='已完成'" if "state" in columns else ""

    return query(path, f"""
        SELECT o.buyer_id,l.isbn
        FROM orders o
        JOIN listings l ON o.listing_id=l.listing_id
        {condition}
    """)


def validate_database(db_file):
    """對指定資料庫執行留一法，只讀取不寫入。"""
    rows = purchase_rows(db_file)
    result = leave_one_out(rows)
    result["購買紀錄筆數"] = len(rows)
    result["買家數"] = len({row["buyer_id"] for row in rows})
    return result


def main():
    parser = argparse.ArgumentParser(
        description="購買關聯推薦留一法驗證（唯讀）"
    )
    parser.add_argument("database", help="例如 books.db")
    args = parser.parse_args()

    try:
        result = validate_database(args.database)
    except (ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))

    print("購買關聯推薦留一法驗證")

    for key, value in result.items():
        if isinstance(value, float):
            print(f"{key}：{value:.1%}")
        elif value is None:
            print(f"{key}：無有效樣本")
        else:
            print(f"{key}：{value}")

    print("說明：教學資料為模擬購買紀錄，結果不代表真實使用者行為。")


__all__ = [
    "RecommendAgent",
    "association_bonus",
    "rules_from_rows",
    "mine_association_rules",
    "wishlist_candidates",
    "to_items",
    "leave_one_out",
    "purchase_rows",
    "validate_database",
]


if __name__ == "__main__":
    main()