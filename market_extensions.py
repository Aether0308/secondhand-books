"""交易庫結構檢查、修改刊登、修改密碼及價格確認。"""

from pathlib import Path
import hmac
import secrets

import market


REQUIRED = {
    "users": {
        "user_id", "username", "name", "department",
        "year", "salt", "password_hash"
    },
    "books": {
        "isbn", "title", "author", "category", "original_price"
    },
    "courses": {
        "course_id", "course_name", "department", "year"
    },
    "course_books": {"course_id", "isbn"},
    "listings": {
        "listing_id", "isbn", "seller_id", "price",
        "condition", "status", "created_at"
    },
    "orders": {
        "order_id", "listing_id", "buyer_id", "date",
        "sale_price", "state", "buyer_confirmed",
        "seller_confirmed"
    },
}


def migration_plan(path):
    """檢查所有核心資料表及欄位。"""
    if not Path(path).exists():
        return ["建立六張交易資料表"]

    result = []

    with market.connection(path) as db:
        tables = {
            row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        for table, required in REQUIRED.items():
            if table not in tables:
                result.append(f"建立缺少的資料表 {table}")
                continue

            fields = {
                row[1] for row in db.execute(
                    f"PRAGMA table_info({table})"
                )
            }

            if table == "users" and "password_hash" not in fields:
                raise ValueError("禁止將教學資料庫升級為交易庫")

            missing = required - fields

            if missing:
                raise ValueError(
                    f"{table} 缺少核心欄位 "
                    + "、".join(sorted(missing))
                    + "，請先使用完整備份復原"
                )

            for field in market.ADDITIONS.get(table, ()):
                if field not in fields:
                    result.append(f"{table}.{field}")

    return result


def initialize(path, source=None):
    """確認後建立或升級資料庫。預設不匯入模擬資料。"""
    migration_plan(path)

    if source is not None and not Path(source).is_file():
        raise ValueError("找不到教學資料庫")

    market.initialize(path, source)

    remaining = migration_plan(path)

    if remaining:
        raise ValueError("資料庫升級尚未完成")

    with market.connection(path) as db:
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("資料庫包含失效外鍵，請從完整備份復原")


def edit_listing(
    path,
    uid,
    listing_id,
    price,
    condition,
    place,
    slot,
    contact,
):
    """只允許刊登者修改仍在販售的書。"""

    if type(price) is not int or not 1 <= price <= 100000:
        raise ValueError("價格須為 1～100000 元的整數")

    if condition not in ("全新", "九成新", "八成新", "有筆記", "其他"):
        raise ValueError("書況不正確")

    place = market.clean_text(place, 120, True)
    slot = market.clean_text(slot, 120, True)
    contact = market.clean_text(contact, 120, True)

    with market.connection(path, True) as db:
        changed = db.execute("""
            UPDATE listings SET
                price=?,
                condition=?,
                meeting_place=?,
                meeting_time=?,
                contact=?
            WHERE listing_id=?
              AND seller_id=?
              AND status='販售中'
        """, (
            price, condition, place, slot, contact,
            listing_id, uid,
        )).rowcount

        if changed != 1:
            raise ValueError("刊登已售出、已下架或您沒有修改權限")

    return True


def change_password(path, uid, old_password, new_password):
    if not isinstance(old_password, str) or len(old_password) > 128:
        raise ValueError("舊密碼不正確")

    if not isinstance(new_password, str) or not 10 <= len(new_password) <= 128:
        raise ValueError("新密碼長度須為 10～128 個字元")

    if old_password == new_password:
        raise ValueError("新密碼不可與舊密碼相同")

    rows = market.query(
        path,
        "SELECT salt,password_hash FROM users WHERE user_id=?",
        (uid,),
    )

    if not rows:
        raise ValueError("找不到帳號")

    record = rows[0]

    if not hmac.compare_digest(
        market.digest(old_password, record["salt"]),
        record["password_hash"],
    ):
        raise ValueError("舊密碼不正確")

    salt = secrets.token_hex(16)
    password_hash = market.digest(new_password, salt)

    with market.connection(path, True) as db:
        changed = db.execute("""
            UPDATE users
            SET salt=?,password_hash=?
            WHERE user_id=? AND password_hash=?
        """, (
            salt, password_hash, uid, record["password_hash"],
        )).rowcount

        if changed != 1:
            raise ValueError("帳號資料已變更，請重新登入")

    return True


def checkout(path, buyer, prices, budget=None, note=""):
    """逐本確認使用者看到的價格，防止結帳期間價格變更。"""

    if not isinstance(prices, dict) or not prices:
        raise ValueError("購物車是空的")

    if budget is not None and (
        type(budget) is not int or budget < 0
    ):
        raise ValueError("預算不正確")

    if any(
        type(price) is not int or price <= 0
        for price in prices.values()
    ):
        raise ValueError("購物車價格不正確")

    note = market.clean_text(note, 300)
    ids = []
    seen = set()
    total = 0

    with market.connection(path, True) as db:
        if not db.execute(
            "SELECT 1 FROM users WHERE user_id=?", (buyer,)
        ).fetchone():
            raise ValueError("請先登入")

        for lid, expected in prices.items():
            row = db.execute("""
                SELECT * FROM listings
                WHERE listing_id=? AND status='販售中'
            """, (lid,)).fetchone()

            if not row:
                raise ValueError("書籍已售出或下架，請更新購物車")

            if row["price"] != expected:
                raise ValueError("售價已變更，請重新確認購物車金額")

            if row["seller_id"] == buyer:
                raise ValueError("不能購買自己的刊登")

            if not all(
                row[field].strip()
                for field in ("meeting_place", "meeting_time", "contact")
            ):
                raise ValueError("賣家尚未補齊面交資訊")

            isbn = row["isbn"]

            if isbn in seen:
                raise ValueError("同一 ISBN 不可重複購買")

            seen.add(isbn)

            previous = db.execute("""
                SELECT 1 FROM orders o
                JOIN listings l ON o.listing_id=l.listing_id
                WHERE o.buyer_id=? AND l.isbn=?
                  AND o.state IN ('待面交','已完成')
                LIMIT 1
            """, (buyer, isbn)).fetchone()

            if previous:
                raise ValueError("已有待面交或已完成訂單")

            total += expected

            if budget is not None and total > budget:
                raise ValueError("訂單金額超過預算")

            changed = db.execute("""
                UPDATE listings SET status='已售出'
                WHERE listing_id=? AND status='販售中' AND price=?
            """, (lid, expected)).rowcount

            if changed != 1:
                raise ValueError("庫存或價格已變動")

            oid = secrets.token_hex(12)

            db.execute("""
                INSERT INTO orders(
                    order_id,listing_id,buyer_id,date,
                    sale_price,state,note
                )
                VALUES(?,?,?,?,?,'待面交',?)
            """, (
                oid, lid, buyer, market.now(), expected, note,
            ))

            ids.append(oid)

    return ids