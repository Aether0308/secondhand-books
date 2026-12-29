"""二手書循環站｜校園交易、搜尋、智慧推薦與購書最佳化。"""

import hashlib
import html
import os
import sqlite3
import time
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import benchmark
import catalog
import market
import market_extensions as service

from engine import (
    SearchEngine, RecommendAgent, to_items, wishlist_candidates
)
from optimizer import optimize, greedy, exhaustive
from grouped_optimizer import (
    CONDITION_BONUS, MAX_COMBINATIONS,
    condition_candidates, grouped_optimize,
    grouped_greedy, grouped_exhaustive,
)
from optimizer_view import (
    render_comparison, render_efficiency,
    render_matrix, render_example, money,
)


ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "books.db"
LIVE = Path(os.environ.get("BOOK_MARKET_DB", str(ROOT / "market.db")))
ADMIN = os.environ.get("BOOK_MARKET_ADMIN", "").strip().lower()

st.set_page_config(
    page_title="二手書循環站",
    page_icon="📚",
    layout="wide",
)

st.markdown("""
<style>
.stApp{background:#f6f7f3;color:#20372f}
.block-container{max-width:1280px;padding-top:2.3rem;padding-bottom:5rem}
[data-testid="stSidebar"]{background:#e8efe8}
h1,h2,h3{color:#173e33;letter-spacing:-.025em}
.hero{background:linear-gradient(118deg,#103d32,#287158);
border-radius:24px;padding:32px;margin-bottom:24px}
.hero h1{color:#fff;font-size:2.25rem;margin:8px 0}
.hero p{color:#d8eee3;margin:0}
.hero small{font-weight:700;color:#f1d28d;letter-spacing:.14em}
.pagehead{background:white;border:1px solid #dce6df;
border-left:5px solid #17624d;border-radius:16px;
padding:18px 24px;margin-bottom:20px}
.pagehead h2{padding:0;margin:0 0 5px;font-size:1.6rem}
.pagehead p{margin:0;color:#587268;font-size:.93rem}
.book{background:white;border:1px solid #dce5dc;
border-radius:18px;padding:20px;margin:8px 0;
min-height:225px;overflow-wrap:anywhere;
box-shadow:0 5px 16px #183e3408}
.book h3{font-size:1.13rem;margin:14px 0 7px;padding:0}
.tag,.badge{display:inline-block;background:#e8f3eb;color:#17563e;
border-radius:8px;padding:5px 10px;font-size:.82rem;font-weight:600}
.amount{font-weight:750;font-size:1.6rem;color:#17624d;margin-top:12px}
.sub{font-size:.87rem;color:#52685f;margin:5px 0}
.reason{background:#f8f2df;border-radius:8px;padding:8px;
color:#70511e;font-size:.85rem;margin-top:7px}
[data-testid="stMetric"]{background:white;padding:14px;
border:1px solid #dfe7df;border-radius:14px}
.stButton button{border-radius:10px;font-weight:600}
.pending{background:#fff1d0;color:#805400}
.complete{background:#daf1df;color:#145536}
.cancelled{background:#f4dfdf;color:#8b3232}
.empty{background:#fff;border:1px dashed #bdcec4;
border-radius:18px;padding:28px;text-align:center;margin:16px 0}
.empty div{font-size:42px}
.hash-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(65px,1fr));
gap:6px;margin:12px 0}
.hash-cell{padding:9px 3px;text-align:center;background:#e7ece8;
border-radius:8px;color:#52685f;font-size:13px}
.occupied{background:#cce8d8;color:#124831}
.collision{background:#ffe2a8;color:#744800}
.route{outline:3px solid #17624d;outline-offset:-3px}
@media(max-width:650px){
.hero{padding:20px}.hero h1{font-size:1.65rem}
.block-container{padding-left:1rem;padding-right:1rem}
.book{min-height:0}.pagehead{padding:15px}}

:root{--ink:#182d52;--blue:#324fbd;--line:#dfe5f0}
.stApp{background:#f6f8fd;color:var(--ink)}
[data-testid="stHeader"]{background:transparent;pointer-events:none}
[data-testid="stHeader"] *{pointer-events:auto}
.block-container{max-width:1370px;padding:3.7rem 3.5rem 5rem}
[data-testid="stSidebar"]{background:white;border-right:1px solid var(--line)}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-top:1.2rem}
h1,h2,h3{color:var(--ink);letter-spacing:.01em}
.brand{font-size:21px;font-weight:800;letter-spacing:1px;display:flex;align-items:center;gap:10px}
.brand i{display:inline-block;width:35px;height:35px;border-radius:11px;background:linear-gradient(75deg,#395bb9 43%,white 44% 47%,#395bb9 48%);border:7px solid #395bb9}
.hero{background:#1c336b url(data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA0MjAgMjEwIj4KPGNpcmNsZSBjeD0iMjM4IiBjeT0iMTI1IiByPSIxMTYiIGZpbGw9IiMzMDQ5OTkiLz48Y2lyY2xlIGN4PSIzMDgiIGN5PSI1MiIgcj0iMjkiIGZpbGw9IiNmZmNlNjUiLz4KPHBhdGggZD0iTTM0IDE3OEg0MDJNNzAgMTg1SDM1MiIgc3Ryb2tlPSIjOWNiYWVmIiBzdHJva2Utd2lkdGg9IjIiLz4KPGcgc3Ryb2tlPSIjMTQyOTU0IiBzdHJva2Utd2lkdGg9IjMiIHN0cm9rZS1saW5lam9pbj0icm91bmQiPgo8cGF0aCBmaWxsPSIjZjE4YjY4IiBkPSJNOTUgMTM5aDE2NXYzOEg5NXEtMTgtMTkgMC0zOFoiLz48cGF0aCBmaWxsPSIjZmZmMGNhIiBkPSJNMTA2IDE0NmgxNTR2MjRIMTA2cS0xMi0xMiAwLTI0WiIvPgo8cGF0aCBmaWxsPSIjNmJjNmMwIiBkPSJNNzAgMTA3aDE2NHExOCAxNSAwIDMySDcwWiIvPjxwYXRoIGZpbGw9IiNmZmY4ZTUiIGQ9Ik03MCAxMTNoMTUzcTEyIDEwIDAgMjBINzBaIi8+CjxwYXRoIGZpbGw9IiNmZmNiNjIiIGQ9Ik05NiA3MmgxMzd2MzVIOTZxLTE2LTE3IDAtMzVaIi8+PHBhdGggZmlsbD0iI2ZmZjhlNSIgZD0iTTEwNSA3OWgxMjh2MjFIMTA1cS0xMC0xMCAwLTIxWiIvPgo8cGF0aCBmaWxsPSIjZjE2ZDYxIiBkPSJNMTMzIDg3aDIwdjM2bC0xMC04LTEwIDhaIi8+CjxnIHRyYW5zZm9ybT0icm90YXRlKC0xMyAyOTMgMTc2KSI+PHJlY3QgeD0iMjcxIiB5PSI0NiIgd2lkdGg9IjM2IiBoZWlnaHQ9IjEzMSIgcng9IjUiIGZpbGw9IiNhMGFiZmMiLz48cGF0aCBkPSJNMjcyIDYwaDM0bS0zNCA2aDM0bS0zNCA5MmgzNCIvPjxjaXJjbGUgY3g9IjI4OSIgY3k9Ijg3IiByPSI3IiBmaWxsPSIjZmZmNmQ1Ii8+PC9nPgo8ZyB0cmFuc2Zvcm09InJvdGF0ZSgxNCAzMTggMTczKSI+PHJlY3QgeD0iMzA5IiB5PSI4MCIgd2lkdGg9IjMwIiBoZWlnaHQ9Ijk2IiByeD0iNCIgZmlsbD0iIzcyY2JjMCIvPjxwYXRoIGQ9Ik0zMDkgOTRoMzBtLTMwIDYzaDMwIi8+PC9nPjwvZz4KPHBhdGggZmlsbD0iI2ZmZjRiZSIgZD0ibTYzIDM0IDQgMTQgMTQgNC0xNCA0LTQgMTQtNC0xNC0xNC00IDE0LTRaTTM2OCA5MGwzIDkgOSAzLTkgMy0zIDktMy05LTktMyA5LTNaTTE4MCAyMGwzIDkgOSAzLTkgMy0zIDktMy05LTktMyA5LTNaIi8+PC9zdmc+) right 4% center/auto 103% no-repeat;border-radius:22px;padding:30px 36px;margin:0;box-shadow:0 8px 24px #20397712}
.hero small{color:#a6e3de;font-size:11px;letter-spacing:.19em}
.hero h1{font-size:clamp(26px,2.75vw,44px);line-height:1.3;padding:0;margin:10px 0}
.hero p{color:#e1eaff;font-size:15px}
.pagehead{border:1px solid var(--line);border-left:5px solid var(--blue);margin:0}
.pagehead p,.sub{color:#5d6c89}
[data-testid="stMetric"]{border:1px solid var(--line);padding:12px 18px;border-radius:15px}
[data-testid="stMetricValue"]{font-size:1.55rem;font-weight:700;color:var(--ink)}
[data-testid="stMetricLabel"] p{color:#586b8c}
[data-testid="stSidebar"] [role="radiogroup"] label{padding:5px 10px;border-radius:9px;width:100%}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:#eaf0ff;color:#2846a5;font-weight:700}
.book{position:relative;overflow:hidden;border:1px solid var(--line);padding:20px 22px;box-shadow:0 4px 14px #192e5306;min-height:252px}
.book:before{content:"";position:absolute;top:0;left:0;width:5px;height:100%;background:var(--spine)}
.book h3{line-height:1.4;min-height:2.8em}
.tag,.badge{background:#edf1ff;color:#314a93;border-radius:6px}
.amount{color:#234cb3;font-variant-numeric:tabular-nums}
[data-testid="stExpander"]{background:#fff;border-radius:12px}
@media(max-width:1160px){.hero{background-size:40% auto;background-position:right center}.hero p{max-width:60%}.block-container{padding-inline:1.5rem}}
@media(max-width:750px){.hero{padding:20px;background-image:none}.hero p{max-width:100%;font-size:14px}.hero h1{font-size:25px}.block-container{padding:3.8rem 1rem}.book{min-height:0}.book h3{min-height:0}}
.hero{margin-bottom:14px}
.brand{padding-bottom:16px}
.brand i{background:linear-gradient(90deg,white 44%,#395bb9 44% 56%,white 56%);border:8px solid #395bb9}
@media(max-width:750px){
.hero h1{font-size:clamp(18px,5.55vw,25px)}
.hero p{font-size:13px}
.st-key-shelf_stats [data-testid="stHorizontalBlock"]{display:grid!important;grid-template-columns:1fr 1fr;gap:10px}
.st-key-shelf_stats [data-testid="stColumn"]{width:100%!important;min-width:0!important}
.st-key-shelf_stats [data-testid="stMetric"]{padding:8px 12px}
.st-key-shelf_stats [data-testid="stMetricValue"]{font-size:1.25rem}
}
</style>
""", unsafe_allow_html=True)


def esc(value):
    return html.escape(str(value), quote=True)


def ask(action, *args, **kwargs):
    try:
        return action(*args, **kwargs)
    except (ValueError, RuntimeError) as exc:
        st.error(str(exc))
    except (sqlite3.Error, OSError):
        st.error("資料暫時無法讀寫，請檢查資料庫及儲存空間。")
    return None


def refresh(message):
    st.session_state.notice = message
    st.rerun()


def empty(message):
    st.markdown(
        f'<div class="empty"><div>📖</div><p>{esc(message)}</p></div>',
        unsafe_allow_html=True,
    )


def show_table(rows):
    if rows:
        st.dataframe(
            pd.DataFrame(rows), hide_index=True, width="stretch"
        )
    else:
        empty("目前沒有符合條件的資料。")


def page_header(title, description):
    st.markdown(
        f'<div class="pagehead"><h2>{esc(title)}</h2>'
        f'<p>{esc(description)}</p></div>',
        unsafe_allow_html=True,
    )


@st.cache_resource(max_entries=8)
def build_engine(books, listings, method):
    return SearchEngine(books, listings, method)


@st.cache_data(max_entries=12, show_spinner=False)
def cached_optimize(items, budget, grouped):
    if grouped:
        return grouped_optimize(items, budget)
    return optimize(items, budget)


def load_listings(path, demo):
    condition = "" if demo else """
        AND trim(l.meeting_place)<>''
        AND trim(l.meeting_time)<>''
        AND trim(l.contact)<>''
    """

    return market.query(path, f"""
        SELECT l.listing_id,l.isbn,l.seller_id,l.price,l.condition,
               b.title,b.author,b.category,b.original_price,u.name AS seller
        FROM listings l
        JOIN books b ON b.isbn=l.isbn
        JOIN users u ON u.user_id=l.seller_id
        WHERE l.status='販售中'
        {condition}
        ORDER BY l.price,l.listing_id
    """)


def login_panel():
    login_tab, register_tab = st.tabs(["登入", "註冊"])

    with login_tab:
        with st.form("login"):
            username = st.text_input("帳號", key="login_user")
            password = st.text_input(
                "密碼", type="password", key="login_password"
            )

            if st.form_submit_button("登入平台", type="primary"):
                account = ask(market.login, LIVE, username, password)

                if account:
                    st.session_state.uid = account
                    refresh("登入成功")
                else:
                    st.warning("帳號或密碼不正確")

    with register_tab:
        with st.form("registration"):
            username = st.text_input("新帳號", key="reg_user")
            name = st.text_input("公開暱稱", key="reg_name")
            departments = market.departments(LIVE)

            dept = st.selectbox(
                "系所", departments + ["其他系所"], key="reg_dept"
            )

            year = st.number_input("年級", 1, 8, 1, key="reg_year")

            password = st.text_input(
                "新密碼（至少 10 字元）",
                type="password", key="reg_password",
            )

            again = st.text_input(
                "確認密碼", type="password", key="reg_again"
            )

            consent = st.checkbox(
                "確認建立帳號並儲存上述資料", key="reg_consent"
            )

            if st.form_submit_button("建立帳號"):
                if not consent:
                    st.warning("請先確認建立帳號")
                elif password != again:
                    st.warning("兩次密碼不一致")
                elif ADMIN and username.strip().lower() == ADMIN:
                    st.warning("此帳號為保留管理帳號，請聯絡管理人員。")
                else:
                    account = ask(
                        market.register, LIVE, username, password,
                        name, dept, int(year),
                    )

                    if account:
                        st.session_state.uid = account
                        refresh("註冊成功，已登入")


def add_cart(rows, limit=None):
    cart = dict(st.session_state.get("cart", {}))
    available = {r["listing_id"]: r for r in listings}
    used = {}

    for lid, price in cart.items():
        row = available.get(lid)

        if (
            not row or row["price"] != price
            or row["isbn"] in excluded
        ):
            st.warning("既有購物車資料已變更，請先前往購物車處理。")
            return

        used[row["isbn"]] = lid

    for row in rows:
        lid = row["listing_id"]
        isbn = row["isbn"]

        if row["seller_id"] == uid or isbn in excluded:
            st.warning("包含無法購買的書籍。")
            return

        if isbn in used and used[isbn] != lid:
            st.warning("購物車已有相同 ISBN，請先移除原有刊登。")
            return

        if lid in cart and cart[lid] != row["price"]:
            st.warning("價格已變更，請先確認購物車。")
            return

        used[isbn] = lid
        cart[lid] = row["price"]

    effective = limit if limit is not None else st.session_state.get("limit")

    if effective is not None and sum(cart.values()) > effective:
        st.warning("合併後超過購物車預算，請先調整購物車。")
        return

    st.session_state.cart = cart

    if limit is not None:
        st.session_state.limit = limit

    refresh(f"購物車目前有 {len(cart)} 本書")


import reader_ui
import pu_books
import reading

def listing_card(row, prefix):
    reasons = "".join(
        f'<div class="reason">{esc(reason)}</div>'
        for reason in row.get("reasons", [])
    )

    price = row["price"]
    saving = row["original_price"] - price

    saving_text = (
        f"比原價省 {money(saving)}" if saving >= 0 else "高於原價"
    )

    score = (
        f" · 推薦價值 {row['value']} 分" if "value" in row else ""
    )

    st.markdown(f"""
<div class="book" style="--spine:{('#5778d5','#ec9174','#4bb5a5','#9277cc')[int(hashlib.sha256(str(row['isbn']).encode()).hexdigest()[:2],16)%4]}">
<span class="tag">{esc(row['category'])}</span>
<h3>{esc(row['title'])}</h3>
<div class="sub">{esc(row['author'])} · {esc(row['condition'])}</div>
<div class="amount">{money(price)}</div>
<div class="sub">{esc(saving_text)}{esc(score)}</div>
<div class="sub">ISBN {esc(row['isbn'])}</div>
<div class="sub">賣家 {esc(row['seller'])}</div>
{reasons}
</div>
""", unsafe_allow_html=True)

    if uid:
        st.button("查看這本書",key=f"read_{prefix}_{row['listing_id']}",on_click=reader_ui.visit,args=(history_key,row["isbn"]))
    if demo or not uid:
        return

    cart = st.session_state.get("cart", {})

    if row["seller_id"] == uid:
        st.caption("這是您的刊登")
    elif row["isbn"] in excluded:
        st.caption("已有待面交或已完成訂單")
    elif any(
        r["listing_id"] in cart and r["isbn"] == row["isbn"]
        for r in listings
    ):
        st.caption("相同 ISBN 已在購物車")
    elif st.button(
        "加入購物車",
        key=f"{prefix}_{row['listing_id']}",
        width="stretch",
    ):
        add_cart([row])


def cards(rows, prefix):
    if not rows:
        empty("目前沒有符合條件的書籍，請調整搜尋或課程。")
        return

    for start in range(0, len(rows), 3):
        columns = st.columns(3)

        for column, row in zip(columns, rows[start:start + 3]):
            with column:
                listing_card(row, prefix)


def cart_panel():
    cart = dict(st.session_state.get("cart", {}))

    if not cart:
        empty("購物車目前是空的，請到探索書架選擇書籍。")
        return

    available = {r["listing_id"]: r for r in listings}
    stale = False

    for lid, expected in cart.items():
        row = available.get(lid)

        with st.container(border=True):
            a, b = st.columns([4, 1])

            if row is None or row["isbn"] in excluded:
                stale = True
                a.warning("刊登已無法購買，請移除。")
            else:
                a.text(f"《{row['title']}》 · {row['condition']}")
                a.text(f"賣家 {row['seller']} · 原確認價格 {money(expected)}")

                if row["price"] != expected:
                    stale = True
                    a.warning(f"最新售價為 {money(row['price'])}")

                    if a.button("接受最新價格", key="accept_" + lid):
                        cart[lid] = row["price"]
                        st.session_state.cart = cart
                        st.rerun()

            if b.button("移除", key="remove_" + lid):
                cart.pop(lid)
                st.session_state.cart = cart

                if not cart:
                    st.session_state.pop("limit", None)

                st.rerun()

    total = sum(cart.values())
    limit = st.session_state.get("limit")
    a, b = st.columns(2)

    a.metric("購物車合計", money(total))
    b.metric("書籍數量", len(cart))

    if limit is not None:
        st.caption(f"購書預算 {money(limit)} · 剩餘 {money(limit-total)}")

        if total > limit:
            stale = True
            st.warning("已超過原購書預算。")

        if st.button("解除購物車預算限制"):
            st.session_state.pop("limit", None)
            st.rerun()

    if stale:
        st.info("請先處理已變更的刊登及金額。")
        return

    def submit_order():
        if not st.session_state.get("checkout_confirm"):
            st.warning("請先確認訂單內容")
            return
        result = ask(service.checkout, path, uid, cart, limit,
                     st.session_state.get("checkout_note", ""))
        if result:
            st.session_state.cart = {}
            st.session_state.pop("limit", None)
            st.session_state.notice = f"已建立 {len(result)} 筆訂單，請前往我的交易。"

    with st.form("checkout", clear_on_submit=True):
        st.text_area("訂單備註", key="checkout_note", max_chars=300,
                     help="所有相關賣家均可看到備註，請勿填寫敏感資料。")
        st.checkbox("確認書籍、金額及面交交易方式", key="checkout_confirm")
        st.form_submit_button("確認送出訂單", type="primary", on_click=submit_order)


def account_panel():
    with st.sidebar.expander("帳號設定"):
        with st.form("password_change", clear_on_submit=True):
            old = st.text_input("目前密碼", type="password")
            new = st.text_input("新密碼", type="password")
            again = st.text_input("再次輸入新密碼", type="password")

            if st.form_submit_button("確認修改密碼"):
                if new != again:
                    st.warning("兩次新密碼不一致")
                elif ask(service.change_password, LIVE, uid, old, new):
                    st.session_state.clear()
                    refresh("密碼已更新，請重新登入。")


def edit_panel(row):
    lid = row["listing_id"]
    conditions = list(CONDITION_BONUS)

    with st.expander("修改刊登"):
        with st.form("edit_" + lid):
            price = st.number_input(
                "修改售價", 1, 100000,
                min(100000, max(1, row["price"])),
                key="ep_" + lid,
            )

            current = row["condition"]

            condition = st.selectbox(
                "修改書況", conditions,
                index=conditions.index(current) if current in conditions else 4,
                key="ec_" + lid,
            )

            place = st.text_input(
                "面交地點", row["meeting_place"], key="em_" + lid
            )
            slot = st.text_input(
                "面交時段", row["meeting_time"], key="et_" + lid
            )
            contact = st.text_input(
                "聯絡方式", row["contact"], key="el_" + lid
            )

            if st.form_submit_button("儲存刊登修改"):
                if ask(
                    service.edit_listing, path, uid, lid,
                    int(price), condition, place, slot, contact,
                ):
                    refresh("刊登已更新。")


def admin_allowed():
    if demo or not uid or not ADMIN:
        return False

    rows = market.query(
        LIVE,
        "SELECT username FROM users WHERE user_id=?",
        (uid,),
    )

    return bool(rows and rows[0]["username"].lower() == ADMIN)


def admin_panel():
    if not admin_allowed():
        st.error("您沒有管理權限。")
        return

    st.info("正式匯入前請先建立交易資料庫備份。")

    files = {}
    labels = {
        "books": "書目",
        "courses": "課程",
        "course_books": "課程指定用書",
    }

    for kind, label in labels.items():
        with st.container(border=True):
            a, b = st.columns([3, 1])

            upload = a.file_uploader(
                label + " CSV", type=["csv"], key="upload_" + kind
            )

            b.download_button(
                "下載空白模板",
                catalog.template(kind),
                file_name=kind + ".csv",
                mime="text/csv",
                key="template_" + kind,
            )

            if upload is not None:
                files[kind] = upload.getvalue()

    replace = st.checkbox("替換本次指定課程的既有用書關係")

    st.caption("UTF-8 CSV，每份最多 5 MB、20000 筆。")

    if not files:
        st.session_state.pop("catalog_preview", None)
        return

    digest = hashlib.sha256()
    digest.update(str((uid, replace, str(path))).encode())

    for kind in sorted(files):
        digest.update(kind.encode())
        digest.update(hashlib.sha256(files[kind]).digest())

    token = digest.hexdigest()

    if st.button("預演匯入"):
        preview = ask(catalog.import_catalog, path, files, False, replace)

        if preview is not None:
            st.session_state.catalog_preview = (token, preview)

    saved = st.session_state.get("catalog_preview")

    if not saved or saved[0] != token:
        st.info("請先預演目前選取的檔案。")
        return

    report = saved[1]

    show_table([
        {"項目": key, "筆數": value}
        for key, value in report.items() if key != "applied"
    ])

    confirm = st.checkbox(
        "已確認預演結果及資料庫備份",
        key="confirm_import_" + token,
    )

    if st.button("確認正式匯入", disabled=not confirm, type="primary"):
        if not admin_allowed():
            st.error("管理權限已失效。")
            return

        latest = ask(catalog.import_catalog, path, files, False, replace)

        if latest != report:
            st.session_state.pop("catalog_preview", None)
            st.warning("資料已變更，請重新預演。")
            return

        result = ask(catalog.import_catalog, path, files, True, replace)

        if result:
            st.session_state.pop("catalog_preview", None)
            refresh("正式匯入完成，書目及課程已更新。")


def hash_grid(table, route):
    routes = {int(str(x).split("-")[0]) for x in route}

    page_size = 98
    count = max(1, (table.size + page_size - 1) // page_size)

    page_no = st.selectbox(
        "雜湊表頁次", range(1, count + 1),
        key="hash_page",
    )

    first = (page_no - 1) * page_size
    last = min(first + page_size, table.size)
    cells = []
    details = []

    for i in range(first, last):
        cell = table.table[i]

        if table.method == "open":
            entries = [cell] if cell else []
            collision = bool(cell and table.hash(cell[0]) != i)
        else:
            entries = cell
            collision = len(cell) > 1

        names = "、".join(str(x[1]["title"]) for x in entries)
        css = "collision" if collision else "occupied" if entries else ""

        if i in routes:
            css += " route"

        cells.append(
            f'<div class="hash-cell {css}" title="{esc(names or "空")}">'
            f'{i}<br>{len(entries)} 筆</div>'
        )

        if entries:
            details.append({"位置": i, "書目": names})

    st.caption("灰色為空位，綠色為已使用，金色為碰撞，深綠框為查詢路徑。")
    st.markdown(
        '<div class="hash-grid">' + "".join(cells) + "</div>",
        unsafe_allow_html=True,
    )

    if details:
        show_table(details)


def optimization_panel(candidates, profile):
    budget = int(st.number_input(
        "購書預算（NT$）", 0, 100000, 800, 50
    ))

    eligible = sorted({
        r["isbn"] for r in listings
        if r["seller_id"] != uid
        and r["isbn"] not in profile["excluded"]
    })

    wishes = st.multiselect(
        "個人想買清單 · 每本加 30 分",
        eligible,
        placeholder="選擇想買的書（可以多選）",
        format_func=lambda x: f"{titles[x]} · {x}",
    )

    grouped = st.toggle("考慮書況（分組背包）", value=False)

    base = wishlist_candidates(candidates, listings, profile, wishes)
    normal_rows = list(base.values())
    normal_items = tuple(to_items(normal_rows))

    if grouped:
        st.caption("相同 ISBN 最多購買一本，系統會同時比較書況及售價。")

        show_table([
            {"書況": name, "調整分數": points}
            for name, points in CONDITION_BONUS.items()
        ])

        rows = condition_candidates(base, listings, profile)
    else:
        rows = normal_rows

    items = tuple(to_items(rows))

    with st.spinner("正在計算購書方案…"):
        result = ask(cached_optimize, items, budget, grouped)

    if result is None:
        return

    baseline = (
        grouped_greedy(items, budget)
        if grouped else greedy(items, budget)
    )

    a, b, c = st.columns(3)
    a.metric("最佳總價值", result["value"])
    b.metric("使用金額", money(result["cost"]))
    c.metric("剩餘預算", money(result["remaining"]))

    if grouped:
        normal = ask(cached_optimize, normal_items, budget, False)

        if normal is not None:
            st.subheader("兩種購書模型")

            show_table([
                {
                    "模型": name,
                    "總價值": value["value"],
                    "總成本": value["cost"],
                    "書籍數量": len(value["items"]),
                    "購書組合": "、".join(
                        x.title for x in value["items"]
                    ) or "空集合",
                }
                for name, value in [
                    ("0/1 背包", normal),
                    ("書況分組背包", result),
                ]
            ])

            st.caption("兩種模型評分規則不同，總分不可直接視為效能提升。")

    if not items:
        empty("請選擇課程或加入想買清單。")
    elif not result["items"]:
        empty("目前預算不足，或沒有正分的可購買書籍。")

    lookup = {row["listing_id"]: row for row in rows}
    chosen = [lookup[x.listing_id] for x in result["items"]]

    if chosen:
        st.subheader("最佳購書組合")
        cards(chosen, "dp")

        if not demo and st.button("整組加入購物車", type="primary"):
            add_cart(chosen, budget)

    with st.expander("查看完整候選與評分"):
        show_table([
            {
                "ISBN": r["isbn"],
                "書名": r["title"],
                "書況": r["condition"],
                "售價": r["price"],
                "價值": r["value"],
                "理由": "、".join(r["reasons"]),
            }
            for r in rows
        ])

    render_comparison(result, baseline, budget)

    if grouped:
        st.latex(
            r"D(i,b)=\max\left(D(i-1,b),"
            r"\max_{j:p_{ij}\le b}"
            r"\{D(i-1,b-p_{ij})+v_{ij}\}\right)"
        )
        st.caption("同一輪讀取上一組的結果，每個 ISBN 最多選取一筆。")
    else:
        st.latex(
            r"D(i,b)=\max\{D(i-1,b),D(i-1,b-p_i)+v_i\}"
        )
        st.caption("選取條件為 b ≥ pᵢ，容量反向更新。")

    st.caption("價值相同時，兩種模型都選擇總成本最低的方案。")

    render_efficiency(result)

    with st.expander("完整計算過程與回溯"):
        st.caption(
            f"有效書種 {result['candidate_count']} 種 · "
            f"實際選取比較 {result['transitions']:,} 次"
        )

        show_table(result["trace"])
        render_matrix(result)

        if grouped:
            st.caption("矩陣每列為一個 ISBN 群組，選取表示採用該組的一筆刊登。")
        else:
            st.caption("矩陣每列為一本候選書。")

    can_verify = (
        result["combinations"] <= MAX_COMBINATIONS
        if grouped else result["candidate_count"] <= 16
    )

    if can_verify:
        if st.button("用窮舉法驗證"):
            proof = (
                grouped_exhaustive(items, budget)
                if grouped else exhaustive(items, budget)
            )

            if (proof["value"], proof["cost"]) == (
                result["value"], result["cost"]
            ):
                st.success("窮舉最佳價值及最低成本均與動態規劃一致。")
            else:
                st.error("驗證失敗，請停止使用本次組合。")
    else:
        st.caption("候選組合超過 65536，停用窮舉驗證。")

    if st.checkbox("展開教學案例 · 貪婪法為什麼可能選錯？"):
        render_example()


def recommendation_page():
    if not uid:
        st.info("請先登入，以使用個人化推薦。")
        return

    selection = st.multiselect(
        "下學期預計修習的課程",
        list(course_names),
        placeholder="選擇課程（可以多選）",
        format_func=lambda x: course_names[x],
        key="courses_" + mode + uid,
    )

    agent = RecommendAgent(path, demo)
    response = ask(agent.act, uid, selection, listings)

    if response is None:
        return

    profile, candidates = response
    if page=="智慧推薦":
        candidates=reader_ui.compare(profile,candidates,listings,books,history)

    with st.expander("推薦代理的感知、推理與行動"):
        st.text(
            f"{profile['name']} · {profile['department']} · "
            f"{profile['year']} 年級"
        )

        st.write("已購書籍", [
            titles.get(x, x) for x in sorted(profile["bought"])
        ])

        st.write("待面交", [
            titles.get(x, x) for x in sorted(profile["pending"])
        ])

        st.markdown("""
- 指定用書加 50 分。
- 同系或通識同年級加 20 分。
- 最強購買關聯依 30 × 信賴度四捨五入。
- 已購、待面交與本人刊登均排除。
- 一般模式同 ISBN 保留最低價。
- 分組模式保留各筆書況及價格方案。
""")

        st.caption(f"有效推薦候選共 {len(candidates)} 種。")

    with st.expander("資料探勘 · 關聯規則"):
        st.caption("共同買家至少 2 人、信賴度至少 50%、提升度大於 1。")

        show_table([
            {
                "前項": titles.get(r["A"], r["A"]),
                "後項": titles.get(r["B"], r["B"]),
                "共同買家": r["count"],
                "支持度": f"{r['support']:.1%}",
                "信賴度": f"{r['confidence']:.1%}",
                "提升度": round(r["lift"], 2),
                "關聯加分": r["bonus"],
            }
            for r in profile["rules"]
        ])

    if page == "智慧推薦":
        st.subheader("推薦排行 · 前五名")
        cards(candidates[:5], "rec")
    else:
        optimization_panel(candidates, profile)


def shelf_page():
    if demo:
        st.caption("教學體驗｜11 種靜宜課綱用書、52 種模擬教材、1,000 種國際讀物。價格、庫存及交易皆為模擬。國際書目來源 Goodbooks-10k（CC BY-SA 4.0）。")
    with st.container(key='shelf_stats'):
        stats = st.columns(4)
    stats[0].metric("販售中", f"{len(listings):,} 本")
    stats[1].metric("可選書種", len({r["isbn"] for r in listings}))
    stats[2].metric("收錄課程", len(courses))
    stats[3].metric(
        "平均售價",
        f"NT$ {sum(r['price'] for r in listings)/len(listings):,.0f}"
        if listings else "—",
    )

    a, b = st.columns([2, 1])
    words = a.text_input("搜尋書名或作者", placeholder="資料結構、Python")
    isbn = b.text_input("ISBN-13", placeholder="輸入完整 ISBN")

    a, b, c = st.columns([2, 1, 1])
    maximum = max([r["price"] for r in listings] + [700])
    low, high = a.slider("價格範圍", 0, maximum, (0, maximum))

    category = b.selectbox(
        "分類", ["全部"] + sorted({r["category"] for r in books})
    )

    order = c.selectbox("排序", ["最低價", "最高價", "最高折扣"])

    with st.expander("進階設定 · ISBN 碰撞處置"):
        method = st.radio("ISBN 碰撞處置", ["開放定址", "鏈結法"], horizontal=True)

    engine = build_engine(
        books, listings, "open" if method == "開放定址" else "chain"
    )

    response = ask(engine.search, words, isbn, low, high, category)

    if response is None:
        return

    rows, detail = response

    if order == "最高價":
        rows.reverse()
    elif order == "最高折扣":
        rows.sort(key=lambda r: r["price"] / r["original_price"])

    count = max(1, (len(rows) + 11) // 12)
    left, right = st.columns([4, 1])
    left.subheader(f"找到 {len(rows)} 筆刊登")
    number = right.selectbox("頁次", range(1, count + 1), format_func=lambda n: f"第 {n} / {count} 頁", label_visibility="collapsed")
    with st.expander("查看這次搜尋的演算法過程"):
        a, b, c = st.columns(3)
        a.metric("二分搜尋 · 邊界比較", detail["binary"])
        b.metric(
            "反轉索引 · 詞項查找",
            len(detail["tokens"]) if detail["keyword_used"] else "未使用",
        )
        c.metric(
            "雜湊 · 探查位置",
            len(detail["route"]) if detail["isbn_used"] else "未使用",
        )

        st.caption(
            f"價格候選 {detail['scanned']} 筆 · "
            f"合併排序比較 {detail['sort']} 次"
        )

        st.write(f"價格半開區間 [{detail['start']}, {detail['end']})")

        for token, matches in detail["tokens"].items():
            st.write(token, [titles[x] for x in sorted(matches)])

        if detail["route"]:
            st.write("雜湊路徑", " → ".join(map(str, detail["route"])))

        st.caption("詞項查找、探查與二分比較使用不同計量單位。")
        st.caption("中文採相鄰雙字交集，英文採完整單字。")

    cards(rows[(number - 1) * 12:number * 12], "shelf")

    with st.expander("書架 SQL JOIN"):
        st.code("""
SELECT b.title,l.price,l.condition,u.name
FROM listings l
JOIN books b ON b.isbn=l.isbn
JOIN users u ON u.user_id=l.seller_id
WHERE l.status='販售中'
ORDER BY l.price;
""", language="sql")


def publish_page():
    source = st.radio(
        "書目來源", ["現有書目", "新增 ISBN"],
        horizontal=True,
    )

    if source == "現有書目" and not books:
        st.info("目前沒有書目，請選擇新增 ISBN。")
        return

    with st.form("publish", clear_on_submit=True):
        if source == "現有書目":
            isbn = st.selectbox(
                "選擇書籍", list(titles),
                format_func=lambda x: f"{titles[x]} · {x}",
            )

            meta = next(r for r in books if r["isbn"] == isbn)
            title, author = meta["title"], meta["author"]
            category = meta["category"]
            original = meta["original_price"]
        else:
            isbn = st.text_input("ISBN-13")
            title = st.text_input("書名")
            author = st.text_input("作者")
            category = st.text_input("分類", "資訊")
            original = st.number_input("原價", 1, 100000, 500)

        price = st.number_input("二手售價", 1, 100000, 250)
        condition = st.selectbox("書況", list(CONDITION_BONUS))

        st.subheader("面交安排")
        st.caption("僅提供給成立訂單的雙方，建議選擇校園公共場所。")

        place = st.text_input("面交地點", max_chars=120, key="place")
        slot = st.text_input("可面交時段", max_chars=120, key="slot")
        contact = st.text_input("聯絡方式", max_chars=120, key="contact")

        confirm = st.checkbox(
            "確認資料正確並公開刊登", key="publish_consent"
        )

        if st.form_submit_button("確認上架", type="primary"):
            if not confirm:
                st.warning("請先確認刊登內容")
            elif not all(x.strip() for x in (place, slot, contact)):
                st.warning("請填寫完整的面交資訊。")
            else:
                lid = ask(
                    market.publish, path, uid, isbn, title,
                    author, category, int(original), int(price),
                    condition, place, slot, contact,
                )

                if lid:
                    refresh("刊登成功，已更新書架。")


def orders_page():
    own = market.query(path, """
        SELECT l.*,b.title FROM listings l
        JOIN books b ON b.isbn=l.isbn
        WHERE l.seller_id=? ORDER BY l.created_at DESC
    """, (uid,))

    orders = market.user_orders(path, uid)

    a, b, c = st.columns(3)
    a.metric("販售中", sum(x["status"] == "販售中" for x in own))
    b.metric("待面交", sum(x["state"] == "待面交" for x in orders))
    c.metric("已完成", sum(x["state"] == "已完成" for x in orders))

    st.subheader("我的刊登")

    if not own:
        empty("還沒有刊登紀錄。")

    for row in own:
        lid = row["listing_id"]

        with st.container(border=True):
            st.text(
                f"《{row['title']}》 · {money(row['price'])} · "
                f"{row['condition']} · {row['status']}"
            )
            st.caption(market.taipei_time(row["created_at"]) + " 台灣時間")

            if row["status"] == "販售中":
                if not all(
                    row[x].strip()
                    for x in ("meeting_place", "meeting_time", "contact")
                ):
                    st.warning("請補齊面交資料，完整後才會顯示在公開書架。")

                edit_panel(row)

                check = st.checkbox("確認下架", key="wcheck" + lid)

                if st.button(
                    "下架", key="withdraw" + lid, disabled=not check
                ):
                    try:
                        market.withdraw(path, uid, lid)
                        refresh("已下架")
                    except (ValueError, sqlite3.Error) as exc:
                        st.error(str(exc))

    st.subheader("買賣訂單")

    if not orders:
        empty("尚無訂單。")

    for row in orders:
        oid = row["order_id"]
        buying = uid == row["buyer_id"]
        other = row["seller_name"] if buying else row["buyer_name"]

        css = {
            "待面交": "pending",
            "已完成": "complete",
            "已取消": "cancelled",
        }.get(row["state"], "")

        with st.container(border=True):
            st.markdown(
                f'<span class="badge {css}">{esc(row["state"])}</span>',
                unsafe_allow_html=True,
            )

            st.text(
                f"{'購入' if buying else '售出'} · 《{row['title']}》"
                f" · {money(row['sale_price'])}"
            )

            st.text(
                f"交易對象 {other} · {market.taipei_time(row['date'])} 台灣時間"
            )

            st.caption("訂單 " + oid)

            if row["note"]:
                st.text("訂單備註：" + row["note"])

            if row["cancelled_by"]:
                st.caption("取消方：" + row["cancelled_by"])

            if row["state"] != "待面交":
                continue

            if row["contact"]:
                st.text("面交地點：" + row["meeting_place"])
                st.text("可面交時段：" + row["meeting_time"])
                st.text("賣家聯絡方式：" + row["contact"])
            else:
                st.warning("舊版訂單未提供面交資訊。")

            st.write(
                f"買家確認 {'是' if row['buyer_confirmed'] else '否'}"
                f" ｜ 賣家確認 {'是' if row['seller_confirmed'] else '否'}"
            )

            st.caption(
                "買家取消將重新刊登，賣家取消將下架。"
                "任一方已確認後不可單方取消。"
            )

            confirm = st.checkbox("確認執行以下操作", key="oc" + oid)

            a, b = st.columns(2)
            already = (
                row["buyer_confirmed"] if buying
                else row["seller_confirmed"]
            )

            action = None

            if a.button(
                "已完成面交", key="done" + oid,
                disabled=not confirm or bool(already),
            ):
                action = "確認"

            if b.button(
                "取消訂單", key="cancel" + oid,
                disabled=not confirm or bool(
                    row["buyer_confirmed"] or row["seller_confirmed"]
                ),
            ):
                action = "取消"

            if action:
                try:
                    market.update_order(path, uid, oid, action)
                    refresh("訂單狀態已更新")
                except (ValueError, sqlite3.Error) as exc:
                    st.error(str(exc))


def course_page():
    if not courses:
        empty("尚未匯入課程資料。")
        return

    dept = st.selectbox(
        "開課系所", sorted({r["department"] for r in courses})
    )

    options = [
        r["course_id"] for r in courses if r["department"] == dept
    ]

    course = st.selectbox(
        "課程", options, format_func=lambda x: course_names[x]
    )

    sql = """
SELECT b.isbn,b.title,l.listing_id,l.price
FROM courses c
JOIN course_books cb ON cb.course_id=c.course_id
JOIN books b ON b.isbn=cb.isbn
LEFT JOIN listings l ON l.isbn=b.isbn AND l.status='販售中'
WHERE c.course_id=?
ORDER BY l.price
"""

    rows = market.query(path, sql, (course,))
    ids = {r["listing_id"] for r in rows}
    available = [r for r in listings if r["listing_id"] in ids]
    stock = {r["isbn"] for r in available}

    for isbn, title in {
        r["isbn"]: r["title"] for r in rows
    }.items():
        if isbn not in stock:
            st.info(f"《{title}》目前缺書。")

    cards(available, "course")

    with st.expander("SQL JOIN 查詢"):
        st.code(sql, language="sql")


def laboratory():
    method = st.radio(
        "碰撞處置", ["開放定址", "鏈結法"], horizontal=True
    )

    engine = build_engine(
        books, listings, "open" if method == "開放定址" else "chain"
    )

    search_mode = st.radio(
        "搜尋方式", ["書名關鍵字", "ISBN", "價格區間"],
        horizontal=True,
    )

    if search_mode == "書名關鍵字":
        word = st.text_input("輸入書名關鍵字", "會計")
        found, steps = engine.keyword(word)
        rows = [r for r in listings if r["isbn"] in found]

        st.caption(f"符合 {len(found)} 種書，共 {len(rows)} 筆刊登。")

        with st.expander("反轉索引與集合交集", expanded=True):
            for token, matches in steps.items():
                st.write(token, [titles[i] for i in sorted(matches)])

            st.write("交集結果", [titles[i] for i in sorted(found)])

        cards(rows[:24], "query")

        if len(rows) > 24:
            show_table(rows)

    elif search_mode == "ISBN":
        isbn = st.text_input(
            "輸入 ISBN-13", books[0]["isbn"] if books else ""
        ).replace("-", "").replace(" ", "")

        if len(isbn) != 13 or not isbn.isascii() or not isbn.isdigit():
            st.info("請輸入完整的 13 位數字。")
            return

        value, route = engine.table.get(isbn)
        table = engine.table

        st.write(f"{isbn} mod {table.size} = {table.hash(isbn)}")
        st.write("探查路徑", " → ".join(map(str, route)))

        a, b, c = st.columns(3)
        a.metric("目前容量", table.size)
        b.metric("碰撞筆數", table.collisions)
        c.metric("負載率", f"{table.load_factor:.1%}")

        st.caption(f"初始容量 97 · 擴充 {table.resizes} 次")

        if table.resize_history:
            st.write("擴充紀錄", table.resize_history)

        if value:
            st.success(f"找到《{value['title']}》")
            cards([r for r in listings if r["isbn"] == isbn], "isbn")
        else:
            st.info("查無此 ISBN。")

        hash_grid(table, route)

    else:
        maximum = max([r["price"] for r in listings] + [700])
        low, high = st.slider("價格範圍", 0, maximum, (100, 300))
        result, steps, start, end = engine.price_range(low, high)

        linear = [
            r for r in engine.items if low <= r["price"] <= high
        ]

        a, b, c = st.columns(3)
        a.metric("找到刊登", len(result))
        b.metric("二分邊界比較", steps)
        c.metric("線性檢查", len(engine.items))

        st.write(f"排序索引的半開區間 [{start}, {end})")
        st.caption(f"合併排序比較 {engine.sort_comparisons} 次。")

        if result == linear:
            st.success("逐筆比對通過，兩種搜尋結果相同。")
        else:
            st.error("搜尋結果不一致。")

        show_table([
            {"書名": r["title"], "售價": r["price"], "書況": r["condition"]}
            for r in result
        ])


def experiment_page():
    st.markdown("""
| 方法 | 平均查詢 | 最差查詢 | 建立索引 |
|---|---|---|---|
| 線性 | O(n) | O(n) | 不需要 |
| 二分 | O(log n) | O(log n) | 合併排序 O(n log n) |
| 雜湊 | O(1) | O(n) | 平均 O(n) |
""")

    if st.button("執行新實驗（不覆寫原始結果）", type="primary"):
        with st.spinner("正在執行搜尋及正確性檢查…"):
            started = time.perf_counter()
            result = ask(benchmark.measure)

            if result:
                st.session_state.experiment = result
                st.session_state.elapsed = time.perf_counter() - started

    if "experiment" in st.session_state:
        df = pd.DataFrame(st.session_state.experiment)
        if "失敗查詢數" in df.columns:
            st.caption("新版實測 · 已包含成功與失敗查詢")
        st.success(f"本次實驗耗時 {st.session_state.elapsed:.2f} 秒")
    elif (ROOT / "results.csv").exists():
        df = pd.read_csv(ROOT / "results.csv", encoding="utf-8-sig")
        st.caption("隨附實測結果 · 5 種資料量 × 3 種搜尋法，每組 500 次成功查詢。時間不含索引建立。")
    else:
        df = pd.DataFrame()

    if df.empty:
        empty("請執行效率實驗。")
        return

    metric = st.radio(
        "觀察指標", ["平均比較次數", "平均時間（微秒）"],
        horizontal=True,
    )

    chart = alt.Chart(df).mark_line(point=True).encode(
        x=alt.X("資料量:Q", title="資料量"),
        y=alt.Y(f"{metric}:Q", scale=alt.Scale(type="log")),
        color=alt.Color("方法:N", scale=alt.Scale(range=["#365cc0", "#008675", "#d36c35"])),
        tooltip=["資料量", "方法", metric],
    ).properties(height=360)

    st.altair_chart(chart, width="stretch")
    st.dataframe(df, hide_index=True, width="stretch")

    st.download_button(
        "下載實驗 CSV",
        df.to_csv(index=False).encode("utf-8-sig"),
        file_name="experiment.csv",
        mime="text/csv",
    )

    st.caption("固定種子可重現資料，實際時間受電腦負載影響。")


st.sidebar.markdown('<div class="brand"><i></i>二手書循環站</div>', unsafe_allow_html=True)

modes = ["教學體驗", "校園交易"] if DEMO.exists() else ["校園交易"]
mode = st.sidebar.radio("使用環境", modes, key="mode")
demo = mode == "教學體驗"

if st.session_state.get("last_mode") != mode:
    for name in ("cart", "limit", "catalog_preview"):
        st.session_state.pop(name, None)

    st.session_state.last_mode = mode

if demo:
    path = DEMO

    users = ask(
        market.query, path,
        "SELECT user_id,name,department,year FROM users ORDER BY user_id",
    )

    if not users:
        st.warning("教學資料庫沒有可用資料。")
        st.stop()

    labels = {
        row["user_id"]: f"{row['name']}｜{row['department']}"
        for row in users
    }

    uid = st.sidebar.selectbox(
        "體驗身分", list(labels),
        index=min(7, len(labels) - 1),
        format_func=lambda key: labels[key],
    )

    st.sidebar.info("模擬資料 · 唯讀體驗")

else:
    path = LIVE

    if LIVE.resolve() == DEMO.resolve():
        st.error("交易庫不可指向教學資料庫。")
        st.stop()

    plan = ask(service.migration_plan, LIVE)

    if plan is None:
        st.stop()

    if plan:
        st.info("首次使用或資料庫升級，請確認以下變更。")
        st.write(plan)

        copy_demo = False

        if DEMO.exists() and not LIVE.exists():
            copy_demo = st.checkbox(
                "匯入教學書目與課程，不複製模擬帳號及訂單",
                value=True,
            )
            st.caption("教學 ISBN 為模擬資料。正式營運建議取消勾選。")

        st.caption("升級前請先建立備份。")

        if st.button("確認建立或升級交易資料庫", type="primary"):
            try:
                service.initialize(LIVE, DEMO if copy_demo else None)
                st.rerun()
            except (ValueError, sqlite3.Error, OSError) as exc:
                st.error(f"資料庫初始化失敗：{exc}")

        st.stop()

    uid = st.session_state.get("uid")

    if uid:
        account = market.query(
            path, "SELECT name FROM users WHERE user_id=?", (uid,)
        )

        if not account:
            st.session_state.pop("uid", None)
            st.rerun()

        st.sidebar.success(f"已登入 · {account[0]['name']}")
        account_panel()

        if st.sidebar.button("登出"):
            reading.finish(st.session_state,f"recent:{mode}:{uid}")
            st.session_state.clear()
            st.rerun()
    else:
        st.sidebar.caption("登入後可刊登、購買及管理訂單。")


groups = {
    "購書": ["探索書架", "智慧推薦", "預算最佳化", "依課程找書","靜宜課綱用書"],
    "交易": ["購物車", "刊登書籍", "我的交易"],
    "演算法展示": ["搜尋實驗室", "效率實驗", "章節指南"],
}

if admin_allowed():
    groups["管理"] = ["書目與課程匯入"]

group = st.sidebar.radio("功能分組", list(groups), key="group")

page = st.sidebar.radio(
    "功能導覽", groups[group], key="page_" + group
)

st.sidebar.divider()
st.sidebar.caption("第 8、9、14、15、20 章")

if not demo and uid:
    st.sidebar.write(f"購物車 · {len(st.session_state.get('cart', {}))} 本")

if page == "探索書架":
    st.markdown("""
<div class="hero">
<small>CAMPUS BOOK EXCHANGE</small>
<h1>讓課本，遇見下一位讀者。</h1>
<p>依課程找書、比較書況，把預算留給最需要的書。</p>
</div>
""", unsafe_allow_html=True)

if "notice" in st.session_state:
    st.success(st.session_state.pop("notice"))

if not demo and not uid:
    with st.expander("登入或建立帳號", expanded=True):
        login_panel()

descriptions = {
    "靜宜課綱用書":"依靜宜大學公開課綱整理，請以任課教師公告為準。",
    "探索書架": "搜尋書名、作者、ISBN，並比較售價與書況。",
    "智慧推薦": "從課程需求及購買關聯取得可解釋的推薦。",
    "預算最佳化": "比較兩種背包模型，查看最佳組合及計算過程。",
    "依課程找書": "快速查詢指定教材及目前庫存。",
    "購物車": "確認每本書的售價、購書預算及訂單備註。",
    "刊登書籍": "提供書籍資料及校園面交安排。",
    "我的交易": "管理刊登、修改售價及追蹤面交進度。",
    "搜尋實驗室": "觀察索引、碰撞處理及二分搜尋。",
    "效率實驗": "演算法強化版 · 執行新實驗後，可在表格右側查看未命中、碰撞率與記憶體用量。",
    "章節指南": "從實際功能理解五個課程章節。",
    "書目與課程匯入": "管理正式書目、課程及指定用書。",
}

if page != "探索書架":
    page_header(page, descriptions[page])

try:
    books = market.query(
        path,
        "SELECT isbn,title,author,category,original_price FROM books ORDER BY isbn",
    )

    listings = load_listings(path, demo)

    courses = market.query(
        path,
        "SELECT * FROM courses ORDER BY department,year,course_id",
    )

    titles = {row["isbn"]: row["title"] for row in books}

    course_names = {
        row["course_id"]: f"{row['course_name']} · {row['department']}"
        for row in courses
    }

    excluded = set()

    if not demo and uid:
        excluded = {
            row["isbn"] for row in market.query(path, """
                SELECT l.isbn FROM orders o
                JOIN listings l ON l.listing_id=o.listing_id
                WHERE o.buyer_id=? AND o.state IN ('待面交','已完成')
            """, (uid,))
        }

    history_key=f"recent:{mode}:{uid}"
    history=reader_ui.panel(history_key,page,books,listings,uid,excluded,None if demo else path) if uid else {}
    if page == "探索書架":
        shelf_page()
    elif page=="靜宜課綱用書":
        pu_books.page(st,books,listings,history_key,reader_ui.visit,uid)

    elif page in ("智慧推薦", "預算最佳化"):
        recommendation_page()

    elif page == "依課程找書":
        course_page()

    elif page in ("購物車", "刊登書籍", "我的交易"):
        if demo:
            st.info("請切換至校園交易使用此功能。")
        elif not uid:
            st.info("請先登入。")
        elif page == "購物車":
            cart_panel()
        elif page == "刊登書籍":
            publish_page()
        else:
            orders_page()

    elif page == "搜尋實驗室":
        laboratory()

    elif page == "效率實驗":
        experiment_page()

    elif page == "書目與課程匯入":
        admin_panel()

    else:
        for title, description in [
            ("第 8 章 · 演算法",
             "遞迴合併排序、二分搜尋、0/1 背包及分組背包。"),
            ("第 9 章 · 效率",
             "比較搜尋效率、最大公因數縮放及決策空間。"),
            ("第 14 章 · 檔案結構",
             "反轉索引、ISBN 雜湊、碰撞處理及動態擴充。"),
            ("第 15 章 · 資料庫",
             "六張關聯表、正規化、SQL JOIN、交易及關聯規則。"),
            ("第 20 章 · 人工智慧",
             "規則式代理、感知、推理、行動，以及從讀者評分學習的協同過濾。"),
        ]:
            with st.container(border=True):
                st.subheader(title)
                st.write(description)

        st.info("最佳解保證建立在目前候選集合、評分規則及整數預算上。")

except (sqlite3.Error, OSError):
    st.error("資料讀取失敗，請檢查資料庫結構、存取權限及儲存空間。")
except (ValueError, RuntimeError) as exc:
    st.error(str(exc))
