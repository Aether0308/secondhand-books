"""
第 15、20 章：購買關聯分析及智慧推薦代理。

網站與課程作業統一使用此模組作為推薦功能入口。
核心實作由 engine.py 提供，避免維護兩套不同評分規則。

評分規則：
1. 所選課程指定用書：50 分。
2. 同系或通識同年級：20 分。
3. 最強購買關聯：信賴度乘以 30，四捨五入。
4. 個人想買清單：最佳化時額外加 30 分。

排除自己刊登、已購、待面交及無效庫存。
"""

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


__all__ = [
    "RecommendAgent",
    "association_bonus",
    "rules_from_rows",
    "mine_association_rules",
    "wishlist_candidates",
    "to_items",
]