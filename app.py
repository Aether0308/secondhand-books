"""
app.py
二手書循環站的網頁介面（Streamlit）。
執行方式：python -m streamlit run app.py
"""

import html
import os
import sqlite3

import altair as alt
import pandas as pd
import streamlit as st

import benchmark
from recommend import RecommendAgent
from search import (
    HashTable,
    InvertedIndex,
    binary_search_range,
    linear_search_range,
)

DB_FILE = "books.db"

# 每個類別的封面顏色
CATEGORY_COLORS = {
    "資訊": "#3B6E8F",
    "數學": "#B07D2B",
    "商管": "#8C5A3C",
    "語言": "#6A4C93",
    "文學": "#A23B48",
    "觀光": "#2E8B7A",
    "自然科學": "#5B7F3A",
}


def run_sql(sql, params=()):
    """執行一段 SQL 查詢，回傳表格（DataFrame）。"""
    with sqlite3.connect(DB_FILE) as conn:
        return pd.read_sql_query(sql, conn, params=params)


# =========================================================
# 外觀：書香主題（字型與卡片樣式）
# =========================================================
st.set_page_config(page_title="二手書循環站", page_icon="📚", layout="wide")

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Noto+Serif+TC:wght@400;600;700&display=swap');

    html, body, [class*="css"], .stMarkdown, .stTabs, h1, h2, h3, h4 {
        font-family: 'Noto Serif TC', serif;
    }

    /* 首頁橫幅 */
    .hero {
        background: linear-gradient(120deg, #2F5D50 0%, #3F7A68 60%, #B07D2B 140%);
        color: #FAF6EE;
        padding: 2.2rem 2.4rem;
        border-radius: 18px;
        margin-bottom: 1.2rem;
        box-shadow: 0 6px 18px rgba(47, 93, 80, 0.18);
    }
    .hero h1 { color: #FAF6EE; font-size: 2.4rem; margin: 0 0 .3rem 0; }
    .hero p  { color: #F1E8D2; font-size: 1.1rem; margin: 0; letter-spacing: .05em; }

    /* 書本卡片 */
    .book-card {
        background: #FFFDF8;
        border: 1px solid #E6DCC6;
        border-radius: 14px;
        overflow: hidden;
        margin-bottom: 1rem;
        box-shadow: 0 2px 8px rgba(43, 38, 32, 0.06);
        transition: transform .15s ease, box-shadow .15s ease;
    }
    .book-card:hover {
        transform: translateY(-3px);
        box-shadow: 0 8px 18px rgba(43, 38, 32, 0.12);
    }
    .cover {
        position: relative;
        height: 170px;
        padding: 1rem 1rem 1rem 1.6rem;
        color: #FFFFFF;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    .cover::before {               /* 書背的那一條線 */
        content: "";
        position: absolute;
        left: 0; top: 0; bottom: 0;
        width: 10px;
        background: rgba(0, 0, 0, 0.18);
    }
    .cover-cat    { font-size: .75rem; opacity: .85; letter-spacing: .15em; }
    .cover-title  { font-size: 1.25rem; font-weight: 700; line-height: 1.35; }
    .cover-author { font-size: .8rem; opacity: .9; }
    .info { padding: .8rem 1rem 1rem 1rem; }
    .price { font-size: 1.35rem; font-weight: 700; color: #2F5D50; white-space: nowrap; }
    .orig  { font-size: .85rem; color: #9A8F7E; text-decoration: line-through;
             margin-left: .4rem; white-space: nowrap; display: inline-block; }
    .save  { font-size: .85rem; color: #B04A2E; margin-top: .1rem; }
    .meta  { font-size: .85rem; color: #6B6255; margin-top: .3rem; }
    .reason {
        font-size: .85rem;
        color: #3D3529;
        background: #F5EEDD;
        border-left: 3px solid #B07D2B;
        padding: .35rem .6rem;
        margin-top: .45rem;
        border-radius: 4px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def darker(hex_color, factor=0.7):
    """把顏色調暗，用來做封面的漸層。"""
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return f"#{int(r * factor):02X}{int(g * factor):02X}{int(b * factor):02X}"


def book_card(title, author, category, price, original, meta="", reasons=()):
    """產生一張書本卡片的 HTML。"""
    color = CATEGORY_COLORS.get(category, "#555555")
    save = round((1 - price / original) * 100) if original else 0
    reasons_html = "".join(f'<div class="reason">💡 {html.escape(r)}</div>' for r in reasons)
    return f"""
    <div class="book-card">
      <div class="cover" style="background: linear-gradient(140deg, {color}, {darker(color)});">
        <div class="cover-cat">{html.escape(category)}</div>
        <div class="cover-title">{html.escape(title)}</div>
        <div class="cover-author">{html.escape(author)} 著</div>
      </div>
      <div class="info">
        <div class="price">NT$ {price}<span class="orig">NT$ {original}</span></div>
        <div class="save">比新書省 {save}%</div>
        <div class="meta">{html.escape(meta)}</div>
        {reasons_html}
      </div>
    </div>
    """


def show_cards(cards, per_row=4):
    """把很多張卡片排成一格一格的書牆。"""
    for start in range(0, len(cards), per_row):
        cols = st.columns(per_row)
        for col, card in zip(cols, cards[start:start + per_row]):
            col.markdown(card, unsafe_allow_html=True)


# =========================================================
# 建立搜尋用的資料結構（只在網頁第一次開啟時建立一次）
# =========================================================
@st.cache_resource
def build_search_structures(hash_method):
    books = run_sql("SELECT isbn, title, author, category FROM books")

    # 反轉索引：書名 → ISBN
    inverted = InvertedIndex()
    for row in books.itertuples():
        inverted.add(row.isbn, row.title)

    # 雜湊表：ISBN → 書的資料
    table = HashTable(size=97, method=hash_method)
    for row in books.itertuples():
        table.put(row.isbn, {"書名": row.title, "作者": row.author, "類別": row.category})

    # 依價格排序的販售中刊登（給二分搜尋用）
    listings = run_sql("""
        SELECT l.price, b.title, l.condition
        FROM listings l JOIN books b ON l.isbn = b.isbn
        WHERE l.status = '販售中'
    """)
    items = [(r.price, {"書名": r.title, "書況": r.condition}) for r in listings.itertuples()]
    items.sort(key=lambda x: x[0])   # 先排序，二分搜尋才能用

    return books, inverted, table, items


@st.cache_resource
def get_agent():
    return RecommendAgent(DB_FILE)


def cards_for_isbns(isbns):
    """把一組 ISBN 變成卡片（每本書顯示最低價和在賣幾筆）。"""
    if not isbns:
        return []
    marks = ",".join("?" * len(isbns))
    df = run_sql(f"""
        SELECT b.title, b.author, b.category, b.original_price,
               MIN(l.price) AS price, COUNT(l.listing_id) AS n
        FROM books b
        JOIN listings l ON b.isbn = l.isbn AND l.status = '販售中'
        WHERE b.isbn IN ({marks})
        GROUP BY b.isbn
        ORDER BY price
    """, tuple(isbns))
    return [
        book_card(r.title, r.author, r.category, r.price, r.original_price,
                  meta=f"共 {r.n} 位同學在賣，這是最低價")
        for r in df.itertuples()
    ]


# =========================================================
# 首頁看板（橫幅＋數字）
# =========================================================
st.markdown(
    """
    <div class="hero">
      <h1>📚 二手書循環站</h1>
      <p>讓每一本書，找到下一位主人。校園二手書交易＋推薦平台</p>
    </div>
    """,
    unsafe_allow_html=True,
)

stats = run_sql("""
    SELECT
      (SELECT COUNT(*) FROM listings WHERE status = '販售中')        AS on_sale,
      (SELECT COUNT(DISTINCT department) FROM courses)               AS depts,
      (SELECT ROUND(AVG(1.0 - l.price * 1.0 / b.original_price) * 100)
         FROM listings l JOIN books b ON l.isbn = b.isbn
        WHERE l.status = '販售中')                                   AS avg_save,
      (SELECT COUNT(DISTINCT buyer_id) FROM orders)                  AS buyers
""").iloc[0]

c1, c2, c3, c4 = st.columns(4)
c1.metric("📖 正在販售", f"{int(stats.on_sale)} 本")
c2.metric("🏫 涵蓋系所", f"{int(stats.depts)} 個")
c3.metric("💰 平均比新書省", f"{int(stats.avg_save)}%")
c4.metric("🤝 已幫助同學", f"{int(stats.buyers)} 位")

st.write("")

tab_rec, tab_search, tab_shelf, tab_course, tab_bench = st.tabs(
    ["✨ 為你推薦", "🔍 搜尋", "📚 逛書架", "🎓 依課程找書", "📈 效率實驗"]
)

# =========================================================
# 分頁：為你推薦（第 20 章：推薦代理；第 15 章：資料探勘）
# =========================================================
with tab_rec:
    agent = get_agent()
    users = run_sql("SELECT user_id, name, department, year FROM users")
    labels = [f"{r.name}（{r.department} {r.year} 年級）" for r in users.itertuples()]
    title_of = dict(run_sql("SELECT isbn, title FROM books").values)

    left, right = st.columns([1, 2])
    with left:
        st.write("假裝你是其中一位同學，看看推薦代理會推薦什麼：")
        who = st.selectbox("我是：", labels, index=7)   # 預設：劉佳穎
        user_id = users.user_id[labels.index(who)]
        all_courses = run_sql("SELECT course_name FROM courses")["course_name"].tolist()
        next_courses = st.multiselect("下學期要修的課：", all_courses, placeholder="選擇課程（可以多選）")

    profile, recs, space_size = agent.act(user_id, next_courses)

    with right:
        # ① 感知
        with st.expander("① 感知：代理收集到的資訊"):
            bought = "、".join(f"《{title_of[i]}》" for i in profile["bought"]) or "（還沒買過書）"
            st.write(f"- 系所／年級：{profile['department']} {profile['year']} 年級")
            st.write(f"- 買過的書：{bought}")
            st.write(f"- 下學期要修：{'、'.join(profile['next_courses']) or '（還沒選）'}")

        # ② 思考
        with st.expander("② 思考：在搜尋空間裡套用規則打分數"):
            st.write(f"搜尋空間：目前販售中的 **{space_size}** 種書。")
            st.markdown(
                """
                | 規則 | IF（條件） | THEN（結果） |
                | --- | --- | --- |
                | 1 | 下學期要修課程 X | 推薦 X 的指定用書（+5 分） |
                | 2 | 買過書 A，且 A → B 信賴度 ≥ 50% | 推薦書 B（+4 × 信賴度） |
                | 3 | 課程 X 是同系（或通識）、同年級常修的課 | 推薦 X 的指定用書（+2 分） |
                | 4 | 已經買過這本書 | 不推薦 |
                | 加分 | 價格越便宜 | 最多 +1 分 |
                """
            )

        # 資料探勘結果
        with st.expander("⛏️ 資料探勘：從購買紀錄找出的關聯規則"):
            rows = [
                {
                    "買了這本（A）": title_of[r["A"]],
                    "也買了這本（B）": title_of[r["B"]],
                    "一起買的人數": r["count"],
                    "支持度": f"{r['support']:.0%}",
                    "信賴度": f"{r['confidence']:.0%}",
                }
                for r in agent.rules
            ]
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            st.caption("支持度 = 同時買 A 和 B 的人 ÷ 全部買家；信賴度 = 同時買 A 和 B 的人 ÷ 買了 A 的人")

    # ③ 行動
    st.subheader("③ 為你推薦")
    if not recs:
        st.info("目前沒有適合推薦的書，試試看選幾門下學期要修的課！")
    else:
        info = run_sql("SELECT isbn, author, category, original_price FROM books").set_index("isbn")
        cards = [
            book_card(r["書名"], info.loc[r["isbn"], "author"], info.loc[r["isbn"], "category"],
                      r["最低價"], int(info.loc[r["isbn"], "original_price"]),
                      meta=f"推薦分數 {r['分數']}", reasons=r["推薦原因"])
            for r in recs
        ]
        show_cards(cards, per_row=4)

# =========================================================
# 分頁：搜尋（第 14 章、第 8、9 章）
# =========================================================
with tab_search:
    mode = st.radio(
        "搜尋方式：",
        ["書名關鍵字（反轉索引）", "ISBN（雜湊表）", "價格區間（二分搜尋）"],
        horizontal=True,
    )

    # ----- 書名關鍵字：反轉索引 -----
    if mode == "書名關鍵字（反轉索引）":
        books, inverted, _, _ = build_search_structures("open")
        query = st.text_input("輸入書名關鍵字（例如：會計、日語、文學、Python）：")
        if query:
            found, steps = inverted.search(query)
            cards = cards_for_isbns(found)
            if cards:
                show_cards(cards)
            else:
                st.info("找不到符合的書 😢")

            with st.expander("🔍 搜尋過程：查反轉索引，再取交集"):
                title_of = dict(zip(books.isbn, books.title))
                for token, isbns in steps.items():
                    names = "、".join(title_of[i] for i in isbns) or "（沒有）"
                    st.write(f"「{token}」→ {names}")
                st.write(f"取交集後，共找到 **{len(found)}** 本書。")

        with st.expander("📖 看看整個反轉索引長什麼樣子"):
            rows = [{"關鍵字": k, "出現在幾本書": len(v)} for k, v in inverted.index.items()]
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    # ----- ISBN：雜湊表 -----
    elif mode == "ISBN（雜湊表）":
        method_name = st.radio(
            "碰撞處置方法：", ["開放定址（線性探測）", "鏈結串列"], horizontal=True
        )
        method = "open" if method_name.startswith("開放") else "chain"
        books, _, table, _ = build_search_structures(method)
        title_of = dict(zip(books.isbn, books.title))

        isbn = st.selectbox(
            "選擇 ISBN：", books.isbn.tolist(),
            format_func=lambda i: f"{i}（{title_of[i]}）",
        )
        if isbn:
            value, path = table.get(isbn)
            if value:
                st.success(f"找到了：《{value['書名']}》／{value['作者']}／{value['類別']}")
            else:
                st.warning("找不到這個 ISBN")

            st.write(f"雜湊函數：{isbn} mod {table.size} = **{table.hash(isbn)}**（原位址）")
            st.write(f"經過的位置：{' → '.join(str(p) for p in path)}，共查了 **{len(path)}** 次")
            note = f"，總共多往下找了 {table.probes} 格" if method == "open" else ""
            st.caption(f"建表時有 {table.collisions} 本書發生碰撞{note}（表的大小 {table.size}，放了 {len(books)} 本書）")

        with st.expander("🗂️ 看看整個雜湊表"):
            rows = []
            for pos, cell in enumerate(table.table):
                if method == "open":
                    content = cell[1]["書名"] if cell else "（空）"
                else:
                    content = " → ".join(v["書名"] for _, v in cell) or "（空）"
                rows.append({"位置": pos, "內容": content})
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    # ----- 價格區間：二分搜尋 vs 線性搜尋 -----
    else:
        _, _, _, items = build_search_structures("open")
        low, high = st.slider("價格區間（元）：", 0, 700, (200, 300), step=10)

        result, b_steps = binary_search_range(items, low, high)
        _, l_steps = linear_search_range(items, low, high)

        col1, col2, col3 = st.columns(3)
        col1.metric("找到", f"{len(result)} 筆")
        col2.metric("二分搜尋 比較次數", b_steps, help="O(log n)")
        col3.metric("線性搜尋 比較次數", l_steps, help="O(n)")

        rows = [{"價格": p, **d} for p, d in result]
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        else:
            st.info("這個價格區間沒有書")
        st.caption(f"目前共有 {len(items)} 筆販售中的書。資料越多，兩者的差距越大，詳見「📈 效率實驗」。")

# =========================================================
# 分頁：逛書架（第 15 章：JOIN、WHERE、ORDER BY）
# =========================================================
with tab_shelf:
    f1, f2 = st.columns(2)
    category = f1.selectbox("類別：", ["全部"] + list(CATEGORY_COLORS.keys()))
    order = f2.selectbox("排序：", ["價格低到高", "價格高到低", "最省錢（折扣最多）"])

    order_sql = {
        "價格低到高": "l.price ASC",
        "價格高到低": "l.price DESC",
        "最省錢（折扣最多）": "l.price * 1.0 / b.original_price ASC",
    }[order]
    where = "AND b.category = ?" if category != "全部" else ""
    params = (category,) if category != "全部" else ()

    sql = f"""
        SELECT b.title, b.author, b.category, b.original_price,
               l.price, l.condition, u.department
        FROM listings l
        JOIN books b ON l.isbn = b.isbn
        JOIN users u ON l.seller_id = u.user_id
        WHERE l.status = '販售中' {where}
        ORDER BY {order_sql}
    """
    df = run_sql(sql, params)
    st.caption(f"共 {len(df)} 筆")
    show_cards([
        book_card(r.title, r.author, r.category, r.price, r.original_price,
                  meta=f"{r.condition}｜賣家：{r.department}")
        for r in df.itertuples()
    ])
    with st.expander("🔍 看看背後用的 SQL"):
        st.code(sql, language="sql")

# =========================================================
# 分頁：依課程找書（第 15 章：JOIN 四張表）
# =========================================================
with tab_course:
    depts = run_sql("SELECT DISTINCT department FROM courses")["department"].tolist()
    d1, d2 = st.columns(2)
    dept = d1.selectbox("開課系所：", depts)
    course_list = run_sql(
        "SELECT course_name FROM courses WHERE department = ? ORDER BY year", (dept,)
    )["course_name"].tolist()
    course = d2.selectbox("課程：", course_list)

    sql = """
        SELECT b.title, b.author, b.category, b.original_price,
               l.price, l.condition
        FROM courses c
        JOIN course_books cb ON c.course_id = cb.course_id
        JOIN books b         ON cb.isbn = b.isbn
        JOIN listings l      ON b.isbn = l.isbn
        WHERE c.course_name = ?
          AND l.status = '販售中'
        ORDER BY l.price
    """
    result = run_sql(sql, (course,))
    if result.empty:
        st.info("這門課的書目前沒有人在賣喔！")
    else:
        show_cards([
            book_card(r.title, r.author, r.category, r.price, r.original_price, meta=r.condition)
            for r in result.itertuples()
        ])
    with st.expander("🔍 看看背後用的 SQL"):
        st.code(sql, language="sql")

# =========================================================
# 分頁：效率實驗（第 8、9 章：Big-O）
# =========================================================
with tab_bench:
    st.subheader("找一本書，三種方法差多少？")
    st.write(
        f"用 {benchmark.SIZES[0]:,}～{benchmark.SIZES[-1]:,} 筆假 ISBN，"
        f"每種資料量隨機查 {benchmark.QUERIES} 次，比較平均要比對幾次。"
    )

    if st.button("🔄 重新跑一次實驗（約幾秒鐘）"):
        with st.spinner("實驗中……"):
            benchmark.run()

    if not os.path.exists("results.csv"):
        st.info("還沒有實驗結果，請先按上面的按鈕，或在終端機執行 python benchmark.py")
    else:
        df = pd.read_csv("results.csv", encoding="utf-8-sig")

        metric = st.radio("看哪一個數字：", ["平均比較次數", "平均時間（微秒）"], horizontal=True)
        chart = (
            alt.Chart(df)
            .mark_line(point=True)
            .encode(
                x=alt.X("資料量:Q", title="資料量（筆）"),
                y=alt.Y(f"{metric}:Q", title=f"{metric}（對數刻度）", scale=alt.Scale(type="log")),
                color=alt.Color(
                    "方法:N", title="方法",
                    scale=alt.Scale(domain=["線性搜尋", "二分搜尋", "雜湊"],
                                    range=["#B04A2E", "#B07D2B", "#2F5D50"]),
                ),
                tooltip=["方法", "資料量", metric],
            )
            .properties(height=380)
        )
        st.altair_chart(chart, width="stretch")
        st.caption("縱軸是對數刻度：每往上一格就是 10 倍。三條線差距太大，用一般刻度會看不到二分搜尋和雜湊。")

        table = df.pivot(index="資料量", columns="方法", values="平均比較次數")
        table = table[["線性搜尋", "二分搜尋", "雜湊"]].reset_index()
        st.write("**平均比較次數**")
        st.dataframe(table, hide_index=True, width="stretch")

        small, big = df[df.資料量 == df.資料量.min()], df[df.資料量 == df.資料量.max()]

        def ratio(m):
            a = small[small.方法 == m].平均比較次數.iloc[0]
            b = big[big.方法 == m].平均比較次數.iloc[0]
            return b / a

        times = df.資料量.max() // df.資料量.min()
        st.success(
            f"資料量變成 {times} 倍時：線性搜尋的比較次數變成 {ratio('線性搜尋'):.0f} 倍，"
            f"二分搜尋只變成 {ratio('二分搜尋'):.1f} 倍，雜湊幾乎不變（{ratio('雜湊'):.1f} 倍）。"
        )
