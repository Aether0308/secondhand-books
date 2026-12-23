"""動態規劃矩陣、回溯路徑、預算與效率比較視覺化。"""

from html import escape


def money(value):
    return f"NT$ {value:,}"


def matrix_html(result):
    """產生可水平捲動的動態規劃表格。"""
    matrix = result.get("matrix", [])
    columns = result.get("matrix_columns", [])

    if not matrix or not columns:
        return (
            "<p>候選規模較大，請查看逐輪計算紀錄及回溯明細。</p>"
        )

    path = {
        (entry["index"], entry["capacity"])
        for entry in result["path"]
    }

    parts = ["""
<style>
.dp-wrap{
    overflow-x:auto;
    border:1px solid #d9e6dc;
    border-radius:16px;
    background:#fff;
    margin:12px 0;
}
.dp-table{
    width:100%;
    border-collapse:separate;
    border-spacing:4px;
    font-size:14px;
}
.dp-table th{
    color:#244a3d;
    background:#edf3ee;
    padding:12px;
    border-radius:7px;
    white-space:nowrap;
    text-align:center;
}
.dp-table td{
    min-width:74px;
    padding:12px 8px;
    border-radius:9px;
    text-align:center;
    background:#f3f5f3;
    color:#40564c;
}
.dp-table td.dp-take{
    background:#d7eee2;
    color:#11563e;
}
.dp-table td.dp-path{
    background:#174f3d;
    color:white;
    box-shadow:inset 0 0 0 3px #e0b75e;
}
.dp-table td strong{
    display:block;
    font-size:18px;
}
.dp-table td small{
    display:block;
    font-size:11px;
    margin-top:4px;
}
.dp-table .dp-title{
    text-align:left;
    max-width:220px;
    white-space:normal;
    overflow-wrap:anywhere;
}
.dp-legend{
    display:flex;
    flex-wrap:wrap;
    gap:10px;
    margin:8px 0;
}
.dp-legend span{
    padding:7px 11px;
    border-radius:7px;
    font-size:13px;
}
</style>
<div class="dp-legend">
<span style="background:#f3f5f3;color:#40564c">沿用上一輪</span>
<span style="background:#d7eee2;color:#11563e">選取本書</span>
<span style="background:#174f3d;color:white">最佳解回溯路徑</span>
</div>
<div class="dp-wrap">
<table class="dp-table">
<thead><tr><th>候選階段／預算</th>
"""]

    for capacity in columns:
        parts.append(f"<th>{capacity:,} 元</th>")

    parts.append("</tr></thead><tbody>")

    for row in matrix:
        index = row["index"]
        title = escape(str(row["title"]))

        parts.append(
            f'<tr><th class="dp-title">'
            f'D({index}, b)<br>{title}</th>'
        )

        for cell in row["cells"]:
            capacity = cell["capacity"]
            selected = cell["take"]

            css = "dp-take" if selected else "dp-skip"

            if (index, capacity) in path:
                css += " dp-path"

            action = (
                "初始狀態" if index == 0
                else "選取" if selected else "沿用"
            )

            parts.append(
                f'<td class="{css}">'
                f'<strong>{cell["value"]}</strong>'
                f'<small>{action}</small>'
                f'<small>成本 {cell["cost"]:,}</small>'
                f'</td>'
            )

        parts.append("</tr>")

    parts.append("</tbody></table></div>")

    return "".join(parts)


def render_matrix(result):
    import streamlit as st

    st.subheader("動態規劃狀態表 D(i, b)")

    st.caption(
        "每格上方為最佳總價值，下方顯示選取決策及實際成本。"
        "深綠色格子表示由最終答案反向追蹤的狀態。"
    )

    if result["matrix_complete"]:
        st.success("目前顯示完整的動態規劃矩陣。")
    elif result["matrix"]:
        st.info(
            "預算欄位較多，目前等距抽樣顯示。"
            "完整回溯步驟請查看下方表格。"
        )

    st.markdown(
        matrix_html(result),
        unsafe_allow_html=True,
    )

    if result["backtrack"]:
        st.subheader("最佳解回溯")
        st.dataframe(
            result["backtrack"],
            hide_index=True,
            use_container_width=True,
        )


def render_efficiency(result):
    import streamlit as st

    st.subheader("最大公因數縮放最佳化")

    a, b, c = st.columns(3)

    a.metric(
        "縮放前決策格數",
        f'{result["states_before"]:,}',
    )

    b.metric(
        "縮放後決策格數",
        f'{result["states_after"]:,}',
    )

    c.metric(
        "減少比例",
        f'{result["reduction"]:.1%}',
    )

    st.progress(
        min(1.0, max(0.0, result["reduction"]))
    )

    st.write(
        f'價格最大公因數為 {result["scale"]:,} 元，'
        f'有效容量由 {result["capacity"]:,} 元'
        f'縮放為 {result["scaled_capacity"]:,} 個單位。'
    )

    st.caption(
        f'實際執行 {result["transitions"]:,} 次選取比較。'
        "決策格數為候選書數量乘以容量欄位數，"
        "不包含初始狀態列。"
    )

    with st.expander("為什麼縮放後仍能保證最佳解？"):
        st.latex(
            r"g=\gcd(p_1,p_2,\ldots,p_n)"
        )

        st.latex(
            r"p'_i=p_i/g,\quad B'=\lfloor B/g\rfloor"
        )

        st.markdown("""
所有候選價格都是最大公因數的整數倍，因此任何購書組合的總價也必定是它的整數倍。

例如所有書價都是 100 元的倍數，預算為 550 元，任何可行組合最多只能使用 500 元。

將每本書的價格除以 100，預算向下取整為 5，不會移除任何原本可行的組合。

推薦價值保持原值，成本仍以實際新台幣記錄，因此最佳方案與同分時的最低成本判定皆保持一致。
""")

        st.latex(
            r"O(nB)\rightarrow O(n\lfloor B/g\rfloor)"
        )

        st.caption(
            "當最大公因數等於 1 時，縮放無法減少狀態數。"
            "狀態減少比例不等於實際執行時間減少比例。"
        )


def render_comparison(result, baseline, budget):
    import streamlit as st
    import pandas as pd
    import altair as alt

    st.subheader("購書方案比較")

    used = result["cost"]
    ratio = used / budget if budget else 0.0

    st.progress(min(1.0, max(0.0, ratio)))

    st.caption(
        f"預算使用率 {ratio:.1%} · "
        f"已使用 {money(used)} · "
        f"剩餘 {money(result['remaining'])}"
    )

    rows = [
        {
            "演算法": "動態規劃",
            "推薦總價值": result["value"],
            "總成本": result["cost"],
            "書籍數量": len(result["items"]),
        },
        {
            "演算法": "貪婪法",
            "推薦總價值": baseline["value"],
            "總成本": baseline["cost"],
            "書籍數量": len(baseline["items"]),
        },
    ]

    data = pd.DataFrame(rows)

    chart = alt.Chart(data).mark_bar(
        cornerRadiusTopLeft=8,
        cornerRadiusTopRight=8,
        size=80,
    ).encode(
        x=alt.X("演算法:N", title=None),
        y=alt.Y("推薦總價值:Q", title="推薦總價值"),
        color=alt.Color(
            "演算法:N",
            scale=alt.Scale(
                domain=["動態規劃", "貪婪法"],
                range=["#17624D", "#D3A74B"],
            ),
            legend=None,
        ),
        tooltip=[
            "演算法",
            "推薦總價值",
            "總成本",
            "書籍數量",
        ],
    ).properties(height=260)

    st.altair_chart(chart, use_container_width=True)

    st.dataframe(
        data,
        hide_index=True,
        use_container_width=True,
    )

    difference = result["value"] - baseline["value"]

    if difference > 0:
        st.success(f"動態規劃比貪婪法多取得 {difference} 分。")
    elif result["cost"] < baseline["cost"]:
        st.success(
            f"兩者價值相同，動態規劃節省 "
            f"{money(baseline['cost'] - result['cost'])}。"
        )
    else:
        st.info("本次兩種方法取得相同的總價值及成本。")


def render_example():
    import streamlit as st

    from optimizer import Item, optimize, greedy, exhaustive

    items = [
        Item("A", "A", "書 A", 100, 60),
        Item("B", "B", "書 B", 200, 100),
        Item("C", "C", "書 C", 300, 120),
    ]

    budget = 500
    result = optimize(items, budget)
    baseline = greedy(items, budget)
    proof = exhaustive(items, budget)

    st.subheader("教學案例｜500 元可以買哪些書？")

    st.dataframe(
        [
            {
                "書籍": item.title,
                "售價": item.price,
                "價值": item.value,
                "價值價格比": round(item.value / item.price, 2),
            }
            for item in items
        ],
        hide_index=True,
        use_container_width=True,
    )

    render_comparison(result, baseline, budget)
    render_efficiency(result)
    render_matrix(result)

    st.markdown("""
#### 逐步推理

1. 第一輪加入 A，預算達 100 元時可以取得 60 分。
2. 第二輪加入 B，預算達 300 元時可選 A 與 B，共 160 分。
3. 第三輪加入 C，預算為 500 元時，比較沿用 160 分與選取 C 後的結果。
4. 選取 C 後還有 200 元，前兩本書在 200 元下的最佳結果為 B 的 100 分。
5. 因此最終選擇 B 與 C，共 220 分，花費 500 元。
""")

    st.latex(
        r"D(3,500)=\max(160,100+120)=220"
    )

    if (
        proof["value"], proof["cost"]
    ) == (
        result["value"], result["cost"]
    ):
        st.success(
            "窮舉全部 8 種子集合，最佳價值及最低成本與動態規劃一致。"
        )
    else:
        st.error("窮舉驗證失敗，請檢查演算法。")