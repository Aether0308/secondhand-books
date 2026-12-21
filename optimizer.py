"""
第 8、9 章：預算限制下的最佳購書組合。

使用 0/1 背包動態規劃、最大公因數縮放、
決策紀錄、最佳解回溯、貪婪法及小規模窮舉驗證。
"""

from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from math import gcd


MAX_BUDGET = 100000
MAX_STATES = 12000000
MAX_EXHAUSTIVE = 16


@dataclass(frozen=True)
class Item:
    listing_id: str
    isbn: str
    title: str
    price: int
    value: int


def prepare(items, budget):
    """檢查候選資料，同 ISBN 同價值時保留最低價刊登。"""
    if type(budget) is not int or not 0 <= budget <= MAX_BUDGET:
        raise ValueError("預算須為 0 至 100000 的整數")

    best = {}
    ids = set()

    for item in items:
        if not isinstance(item, Item):
            raise ValueError("候選資料必須為 Item")

        if not isinstance(item.isbn, str) or not item.isbn.strip():
            raise ValueError("缺少 ISBN")

        if (
            not isinstance(item.listing_id, str)
            or not item.listing_id.strip()
        ):
            raise ValueError("缺少刊登編號")

        if item.listing_id in ids:
            raise ValueError("刊登編號重複")

        ids.add(item.listing_id)

        if type(item.price) is not int or item.price <= 0:
            raise ValueError("價格必須是正整數")

        if type(item.value) is not int or item.value < 0:
            raise ValueError("價值必須是非負整數")

        old = best.get(item.isbn)

        if old is not None and old.value != item.value:
            raise ValueError("同一 ISBN 的價值必須一致")

        if old is None or (
            item.price, item.listing_id
        ) < (
            old.price, old.listing_id
        ):
            best[item.isbn] = item

    return sorted(
        (
            item for item in best.values()
            if item.price <= budget and item.value > 0
        ),
        key=lambda item: (item.isbn, item.listing_id),
    )


def summary(items):
    selected = list(items)

    return {
        "items": selected,
        "cost": sum(item.price for item in selected),
        "value": sum(item.value for item in selected),
    }


def price_scale(candidates):
    """
    計算所有候選價格的最大公因數。

    每個可行方案的總成本皆為此公因數的整數倍。
    因此預算除以公因數後向下取整仍可保留全部可行方案。
    """
    scale = 0

    for item in candidates:
        scale = gcd(scale, item.price)

    return max(1, scale)


def display_columns(capacity, maximum=31):
    """選取展示欄位，避免大型預算造成網頁表格過大。"""
    if type(capacity) is not int or capacity < 0:
        raise ValueError("容量必須是非負整數")

    if type(maximum) is not int or maximum < 2:
        raise ValueError("展示欄位數至少為 2")

    if capacity + 1 <= maximum:
        return list(range(capacity + 1))

    return sorted({
        i * capacity // (maximum - 1)
        for i in range(maximum)
    })


def optimize(items, budget, *, scaling=True, show_matrix=True):
    """
    計算最佳購書組合。

    dp[b] = (最佳總價值, 負總成本)

    價值相同時優先選擇成本較低的方案。
    容量由大到小更新，避免同一本書被重複選取。

    scaling=False 可用於比較未縮放的演算法。
    """
    if type(scaling) is not bool:
        raise ValueError("縮放設定必須為布林值")

    if type(show_matrix) is not bool:
        raise ValueError("矩陣設定必須為布林值")

    candidates = prepare(items, budget)
    n = len(candidates)

    capacity = min(
        budget,
        sum(item.price for item in candidates),
    )

    scale = price_scale(candidates) if scaling else 1
    scaled_capacity = capacity // scale

    states_before = n * (capacity + 1)
    states_after = n * (scaled_capacity + 1)

    if states_after > MAX_STATES:
        raise ValueError(
            "縮放後計算規模仍過大，請縮小候選範圍或預算"
        )

    dp = [(0, 0)] * (scaled_capacity + 1)
    decisions = []
    trace = []
    transitions = 0

    matrix_enabled = show_matrix and n <= 100

    columns = (
        display_columns(scaled_capacity)
        if matrix_enabled else []
    )

    matrix = []

    if matrix_enabled:
        matrix.append({
            "index": 0,
            "title": "尚未加入書籍",
            "cells": [
                {
                    "capacity": column * scale,
                    "value": 0,
                    "cost": 0,
                    "take": False,
                }
                for column in columns
            ],
        })

    for index, item in enumerate(candidates, start=1):
        weight = item.price // scale
        take = bytearray(scaled_capacity + 1)
        changes = 0

        for b in range(scaled_capacity, weight - 1, -1):
            previous = dp[b - weight]

            choice = (
                previous[0] + item.value,
                previous[1] - item.price,
            )

            transitions += 1

            if choice > dp[b]:
                dp[b] = choice
                take[b] = 1
                changes += 1

        decisions.append(take)

        trace.append({
            "階段": index,
            "加入候選書": item.title,
            "價格": item.price,
            "縮放後價格": weight,
            "價值": item.value,
            "改善狀態數": changes,
            "目前最佳價值": dp[scaled_capacity][0],
            "目前最佳成本": -dp[scaled_capacity][1],
        })

        if matrix_enabled:
            matrix.append({
                "index": index,
                "title": item.title,
                "cells": [
                    {
                        "capacity": column * scale,
                        "value": dp[column][0],
                        "cost": -dp[column][1],
                        "take": bool(take[column]),
                    }
                    for column in columns
                ],
            })

    b = scaled_capacity
    selected = []
    backtrack = []
    path = []

    for i in range(n - 1, -1, -1):
        item = candidates[i]
        chosen = bool(decisions[i][b])
        before = b

        path.append({
            "index": i + 1,
            "capacity": before * scale,
            "take": chosen,
        })

        if chosen:
            selected.append(item)
            b -= item.price // scale

        backtrack.append({
            "階段": i + 1,
            "書名": item.title,
            "回溯前容量": before * scale,
            "是否選取": "選取" if chosen else "略過",
            "剩餘容量": b * scale,
        })

    path.append({
        "index": 0,
        "capacity": b * scale,
        "take": False,
    })

    selected.reverse()
    result = summary(selected)

    if (
        result["value"],
        -result["cost"],
    ) != dp[scaled_capacity]:
        raise RuntimeError("回溯結果與最佳狀態不一致")

    if result["cost"] > budget:
        raise RuntimeError("最佳解超過預算")

    if len({item.isbn for item in selected}) != len(selected):
        raise RuntimeError("最佳解包含重複 ISBN")

    result.update({
        "trace": trace,
        "backtrack": backtrack,
        "transitions": transitions,
        "capacity": capacity,
        "scaled_capacity": scaled_capacity,
        "candidate_count": n,
        "remaining": budget - result["cost"],
        "scale": scale,
        "states_before": states_before,
        "states_after": states_after,
        "states_saved": states_before - states_after,
        "reduction": (
            (states_before - states_after) / states_before
            if states_before else 0.0
        ),
        "matrix": matrix,
        "matrix_columns": [column * scale for column in columns],
        "matrix_complete": (
            matrix_enabled
            and len(columns) == scaled_capacity + 1
        ),
        "path": path,
    })

    return result


def greedy(items, budget):
    """依價值價格比排序，作為比較基準。"""
    candidates = prepare(items, budget)

    candidates.sort(
        key=lambda item: (
            -Fraction(item.value, item.price),
            item.price,
            item.isbn,
            item.listing_id,
        )
    )

    chosen = []
    remaining = budget

    for item in candidates:
        if item.price <= remaining:
            chosen.append(item)
            remaining -= item.price

    return summary(chosen)


def exhaustive(items, budget):
    """枚舉所有有效候選子集合，驗證小規模最佳解。"""
    candidates = prepare(items, budget)

    if len(candidates) > MAX_EXHAUSTIVE:
        raise ValueError("窮舉驗證最多允許 16 本候選書")

    best = summary([])

    for size in range(1, len(candidates) + 1):
        for group in combinations(candidates, size):
            result = summary(group)

            if result["cost"] > budget:
                continue

            if (
                result["value"],
                -result["cost"],
            ) > (
                best["value"],
                -best["cost"],
            ):
                best = result

    return best