"""第 8、9 章：考慮書況的分組背包、支配剪枝與獨立窮舉驗證。"""

from collections import defaultdict
from fractions import Fraction
from itertools import product
from array import array

from optimizer import (
    Item, MAX_BUDGET, MAX_STATES,
    price_scale, display_columns, summary
)


CONDITION_BONUS = {
    "全新": 10,
    "九成新": 5,
    "八成新": 0,
    "有筆記": -10,
    "其他": 0,
}

MAX_COMBINATIONS = 65536


def condition_candidates(base, listings, profile):
    """從完整刊登恢復同 ISBN 的不同書況及價格方案。"""
    result = []

    for row in listings:
        isbn = row["isbn"]

        if isbn not in base:
            continue
        if row["seller_id"] == profile["user_id"]:
            continue
        if isbn in profile["excluded"]:
            continue
        if row.get("status", "販售中") != "販售中":
            continue

        original = base[isbn]
        bonus = CONDITION_BONUS.get(row.get("condition"), 0)

        result.append({
            **row,
            "base_value": original["value"],
            "condition_bonus": bonus,
            "value": max(0, original["value"] + bonus),
            "reasons": [
                *original["reasons"],
                f"書況調整 {bonus:+d} 分",
            ],
        })

    return result


def prepare_groups(items, budget):
    if type(budget) is not int or not 0 <= budget <= MAX_BUDGET:
        raise ValueError("預算須為 0～100000 的整數")

    groups = defaultdict(list)
    ids = set()

    for item in items:
        if not isinstance(item, Item):
            raise ValueError("候選資料必須為 Item")

        if not isinstance(item.isbn, str) or not item.isbn.strip():
            raise ValueError("缺少 ISBN")

        if (
            not isinstance(item.listing_id, str)
            or not item.listing_id.strip()
            or item.listing_id in ids
        ):
            raise ValueError("刊登編號無效或重複")

        ids.add(item.listing_id)

        if type(item.price) is not int or item.price <= 0:
            raise ValueError("價格必須為正整數")

        if type(item.value) is not int or item.value < 0:
            raise ValueError("價值必須為非負整數")

        if item.price <= budget and item.value > 0:
            groups[item.isbn].append(item)

    return [
        sorted(
            groups[key],
            key=lambda x: (x.price, -x.value, x.listing_id),
        )
        for key in sorted(groups)
    ]


def prune_dominated(group):
    """
    刪除同組內被支配的刊登。

    若刊登 A 的價格不高於 B 且價值不低於 B，
    任何含 B 的方案都能把 B 換成 A，價值不降、成本不升，
    因此 B 不可能讓最佳解變得更好。

    依 (價格遞增, 價值遞減, 刊登編號遞增) 排序後，
    只保留價值嚴格高於目前最佳價值的刊登。
    價格及價值都相同時，保留刊登編號最小者。
    時間 O(m log m)，m 為組內刊登數。
    """
    frontier = []

    for option in sorted(
        group, key=lambda x: (x.price, -x.value, x.listing_id)
    ):
        if not frontier or option.value > frontier[-1].value:
            frontier.append(option)

    return frontier


def combination_count(groups):
    count = 1

    for group in groups:
        count *= len(group) + 1

        if count > MAX_COMBINATIONS:
            return MAX_COMBINATIONS + 1

    return count


def grouped_optimize(items, budget, *, scaling=True, show_matrix=True):
    """
    每組最多選一筆刊登。

    先刪除組內被支配的刊登，再執行分組背包。
    每輪只讀取上一組的狀態，避免同 ISBN 被重複選取。
    狀態依序最大化推薦價值、最小化實際成本。
    """
    if type(scaling) is not bool or type(show_matrix) is not bool:
        raise ValueError("設定須為布林值")

    original_groups = prepare_groups(items, budget)
    groups = [prune_dominated(group) for group in original_groups]
    flat = [item for group in groups for item in group]
    listing_before = sum(len(group) for group in original_groups)

    capacity = min(
        budget,
        sum(max(x.price for x in group) for group in groups),
    )

    scale = price_scale(flat) if scaling else 1
    limit = capacity // scale
    group_count = len(groups)
    before = group_count * (capacity + 1)
    after = group_count * (limit + 1)

    if len(flat) * (limit + 1) > MAX_STATES:
        raise ValueError("計算規模過大，請縮小候選範圍或預算")

    previous = [(0, 0)] * (limit + 1)
    decisions = []
    trace = []
    transitions = 0

    columns = (
        display_columns(limit)
        if show_matrix and group_count <= 100
        else []
    )

    matrix = []

    def record(index, title, state, selected):
        if not columns:
            return

        matrix.append({
            "index": index,
            "title": title,
            "cells": [
                {
                    "capacity": b * scale,
                    "value": state[b][0],
                    "cost": -state[b][1],
                    "take": bool(selected[b]) if selected is not None else False,
                }
                for b in columns
            ],
        })

    record(0, "尚未加入書籍", previous, None)

    for index, group in enumerate(groups, 1):
        current = previous.copy()
        selected = array("I", [0]) * (limit + 1)

        for choice, item in enumerate(group, 1):
            weight = item.price // scale

            for b in range(weight, limit + 1):
                old = previous[b - weight]
                candidate = (
                    old[0] + item.value,
                    old[1] - item.price,
                )
                transitions += 1

                if candidate > current[b]:
                    current[b] = candidate
                    selected[b] = choice

        decisions.append(selected)
        original_size = len(original_groups[index - 1])

        trace.append({
            "階段": index,
            "書名": group[0].title,
            "ISBN": group[0].isbn,
            "剪枝前刊登": original_size,
            "剪枝後刊登": len(group),
            "改善狀態數": sum(bool(x) for x in selected),
            "目前最佳價值": current[limit][0],
            "目前最佳成本": -current[limit][1],
        })

        record(
            index,
            f"{group[0].title}（有效 {len(group)}／原 {original_size} 筆）",
            current,
            selected,
        )

        previous = current

    b = limit
    selected_items = []
    path = []
    backtrack = []

    for i in range(group_count - 1, -1, -1):
        choice = decisions[i][b]
        original = b
        item = groups[i][choice - 1] if choice else None

        path.append({
            "index": i + 1,
            "capacity": b * scale,
            "take": bool(choice),
        })

        if item:
            selected_items.append(item)
            b -= item.price // scale

        backtrack.append({
            "階段": i + 1,
            "書名": groups[i][0].title,
            "ISBN": groups[i][0].isbn,
            "選取刊登": item.listing_id if item else "略過",
            "回溯前容量": original * scale,
            "剩餘容量": b * scale,
        })

    path.append({
        "index": 0,
        "capacity": b * scale,
        "take": False,
    })

    selected_items.reverse()
    result = summary(selected_items)

    if (result["value"], -result["cost"]) != previous[limit]:
        raise RuntimeError("回溯結果與最佳解不一致")

    if len({x.isbn for x in selected_items}) != len(selected_items):
        raise RuntimeError("同一 ISBN 被重複選取")

    if result["cost"] > budget:
        raise RuntimeError("最佳解超過預算")

    result.update({
        "candidate_count": group_count,
        "listing_count": listing_before,
        "listing_before": listing_before,
        "listing_after": len(flat),
        "pruned": listing_before - len(flat),
        "capacity": capacity,
        "scaled_capacity": limit,
        "remaining": budget - result["cost"],
        "scale": scale,
        "trace": trace,
        "backtrack": backtrack,
        "path": path,
        "matrix": matrix,
        "matrix_columns": [x * scale for x in columns],
        "matrix_complete": bool(columns) and len(columns) == limit + 1,
        "states_before": before,
        "states_after": after,
        "states_saved": before - after,
        "reduction": (before - after) / before if before else 0.0,
        "transitions": transitions,
        # 窮舉驗證使用剪枝前候選，組合數亦依原始候選計算。
        "combinations": combination_count(original_groups),
    })

    return result


def grouped_greedy(items, budget):
    groups = prepare_groups(items, budget)

    candidates = sorted(
        (x for group in groups for x in group),
        key=lambda x: (
            -Fraction(x.value, x.price),
            x.price,
            x.isbn,
            x.listing_id,
        ),
    )

    selected = []
    used = set()
    remaining = budget

    for item in candidates:
        if item.isbn not in used and item.price <= remaining:
            selected.append(item)
            used.add(item.isbn)
            remaining -= item.price

    return summary(selected)


def grouped_exhaustive(items, budget):
    """逐組枚舉不選或選其中一筆，使用剪枝前候選，不使用 DP 轉移。"""
    groups = prepare_groups(items, budget)

    if combination_count(groups) > MAX_COMBINATIONS:
        raise ValueError("窮舉組合數超過 65536")

    best = summary([])

    choices = [[None, *group] for group in groups]

    for combination in product(*choices):
        selected = [x for x in combination if x is not None]
        result = summary(selected)

        if result["cost"] > budget:
            continue

        if (result["value"], -result["cost"]) > (
            best["value"], -best["cost"]
        ):
            best = result

    return best