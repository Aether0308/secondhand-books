"""第 15 章：帳號、刊登、面交訂單、庫存及資料庫升級。"""

import hashlib
import hmac
import secrets
import sqlite3
import re
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta


TAIPEI = timezone(timedelta(hours=8), "Asia/Taipei")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL,
    department TEXT NOT NULL,
    year INTEGER NOT NULL CHECK(year BETWEEN 1 AND 8),
    salt TEXT NOT NULL,
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS books(
    isbn TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    category TEXT NOT NULL,
    original_price INTEGER NOT NULL CHECK(original_price > 0)
);
CREATE TABLE IF NOT EXISTS courses(
    course_id TEXT PRIMARY KEY,
    course_name TEXT NOT NULL,
    department TEXT NOT NULL,
    year INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS course_books(
    course_id TEXT NOT NULL REFERENCES courses(course_id),
    isbn TEXT NOT NULL REFERENCES books(isbn),
    PRIMARY KEY(course_id,isbn)
);
CREATE TABLE IF NOT EXISTS listings(
    listing_id TEXT PRIMARY KEY,
    isbn TEXT NOT NULL REFERENCES books(isbn),
    seller_id TEXT NOT NULL REFERENCES users(user_id),
    price INTEGER NOT NULL CHECK(price > 0),
    condition TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('販售中','已售出','已下架')),
    created_at TEXT NOT NULL,
    meeting_place TEXT NOT NULL DEFAULT '',
    meeting_time TEXT NOT NULL DEFAULT '',
    contact TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS orders(
    order_id TEXT PRIMARY KEY,
    listing_id TEXT NOT NULL UNIQUE REFERENCES listings(listing_id),
    buyer_id TEXT NOT NULL REFERENCES users(user_id),
    date TEXT NOT NULL,
    sale_price INTEGER NOT NULL CHECK(sale_price > 0),
    state TEXT NOT NULL CHECK(state IN ('待面交','已完成','已取消')),
    buyer_confirmed INTEGER NOT NULL DEFAULT 0,
    seller_confirmed INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    cancelled_by TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sale ON listings(status,price);
CREATE INDEX IF NOT EXISTS idx_book ON listings(isbn,status);
CREATE INDEX IF NOT EXISTS idx_buyer ON orders(buyer_id,state);
CREATE INDEX IF NOT EXISTS idx_seller ON listings(seller_id,status);
"""

ADDITIONS = {
    "listings": ("meeting_place", "meeting_time", "contact"),
    "orders": ("note", "cancelled_by"),
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def taipei_time(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(TAIPEI).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return "時間未知"


@contextmanager
def connection(path, write=False):
    db = sqlite3.connect(path, timeout=8)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        if write:
            db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def migration_plan(path):
    if not Path(path).exists():
        return ["建立六張交易資料表"]
    with connection(path) as db:
        tables = {
            row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        if "users" in tables:
            columns = {
                row[1] for row in db.execute("PRAGMA table_info(users)")
            }
            if "password_hash" not in columns:
                raise ValueError("此檔案為教學資料庫，禁止升級為交易庫")
        plan = []
        for table, fields in ADDITIONS.items():
            columns = {
                row[1] for row in db.execute(f"PRAGMA table_info({table})")
            }
            for field in fields:
                if field not in columns:
                    plan.append(f"{table}.{field}")
        return plan


def initialize(path, source=None):
    """由網站確認後建立或升級交易庫，不刪除既有交易。"""
    if source and Path(path).resolve() == Path(source).resolve():
        raise ValueError("交易庫與教學庫不可使用相同檔案")
    migration_plan(path)
    with connection(path) as db:
        db.executescript(SCHEMA)

    with connection(path, True) as db:
        for table, fields in ADDITIONS.items():
            columns = {
                row[1] for row in db.execute(f"PRAGMA table_info({table})")
            }
            for field in fields:
                if field not in columns:
                    db.execute(
                        f"ALTER TABLE {table} ADD COLUMN "
                        f"{field} TEXT NOT NULL DEFAULT ''"
                    )
        db.execute("PRAGMA user_version=2")

    if source:
        if not Path(source).is_file():
            raise ValueError("找不到教學資料庫")
        with connection(source) as src:
            books = src.execute(
                "SELECT isbn,title,author,category,original_price FROM books"
            ).fetchall()
            courses = src.execute(
                "SELECT course_id,course_name,department,year FROM courses"
            ).fetchall()
            links = src.execute(
                "SELECT course_id,isbn FROM course_books"
            ).fetchall()

        with connection(path, True) as db:
            db.executemany(
                "INSERT OR IGNORE INTO books VALUES(?,?,?,?,?)", books
            )
            db.executemany(
                "INSERT OR IGNORE INTO courses VALUES(?,?,?,?)", courses
            )
            db.executemany(
                "INSERT OR IGNORE INTO course_books VALUES(?,?)", links
            )


def query(path, sql, params=()):
    with connection(path) as db:
        return [dict(row) for row in db.execute(sql, params)]


def departments(path):
    rows = query(path, """
        SELECT DISTINCT department FROM courses
        WHERE department<>'' AND department<>'通識教育中心'
        ORDER BY department
    """)
    return [row["department"] for row in rows]


def digest(password, salt):
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=bytes.fromhex(salt),
        n=16384, r=8, p=1, dklen=32,
        maxmem=64 * 1024 * 1024
    ).hex()


def register(path, username, password, name, department, year):
    username = username.strip().lower()
    name = name.strip()
    department = department.strip()
    if not re.fullmatch(r"[a-z0-9_]{4,32}", username):
        raise ValueError("帳號須為 4～32 個英文字母、數字或底線")
    if not 10 <= len(password) <= 128:
        raise ValueError("密碼長度須為 10～128 個字元")
    if not 1 <= len(name) <= 30 or not 1 <= len(department) <= 50:
        raise ValueError("請確認暱稱及系所")
    if type(year) is not int or not 1 <= year <= 8:
        raise ValueError("年級不正確")

    uid = secrets.token_hex(12)
    salt = secrets.token_hex(16)
    secret = digest(password, salt)
    try:
        with connection(path, True) as db:
            db.execute(
                "INSERT INTO users VALUES(?,?,?,?,?,?,?)",
                (uid, username, name, department, year, salt, secret)
            )
    except sqlite3.IntegrityError as exc:
        raise ValueError("帳號已被使用") from exc
    return uid


def login(path, username, password):
    if len(password) > 128:
        return None
    rows = query(
        path, "SELECT * FROM users WHERE username=?",
        (username.strip().lower(),)
    )
    if not rows:
        return None
    row = rows[0]
    if hmac.compare_digest(
        digest(password, row["salt"]), row["password_hash"]
    ):
        return row["user_id"]
    return None


def valid_isbn(isbn):
    if not re.fullmatch(r"97[89][0-9]{10}", isbn):
        return False
    return sum(
        int(char) * (1 if i % 2 == 0 else 3)
        for i, char in enumerate(isbn)
    ) % 10 == 0


def clean_text(value, limit, required=False):
    if not isinstance(value, str):
        raise ValueError("資料格式不正確")
    value = value.strip()
    if required and not value:
        raise ValueError("請填寫完整面交資訊")
    if len(value) > limit:
        raise ValueError(f"內容不可超過 {limit} 個字元")
    return value


def publish(path, uid, isbn, title, author, category, original, price,
            condition, meeting_place="", meeting_time="", contact=""):
    isbn = isbn.replace("-", "").replace(" ", "")
    if not re.fullmatch(r"[0-9]{13}", isbn):
        raise ValueError("ISBN 必須是 13 位數字")
    if any(type(x) is not int or not 1 <= x <= 100000
           for x in (original, price)):
        raise ValueError("價格須為 1～100000 元")
    if condition not in ("全新", "九成新", "八成新", "有筆記", "其他"):
        raise ValueError("請選擇書況")

    required = any((meeting_place, meeting_time, contact))
    meeting_place = clean_text(meeting_place, 120, required)
    meeting_time = clean_text(meeting_time, 120, required)
    contact = clean_text(contact, 120, required)

    lid = secrets.token_hex(12)
    with connection(path, True) as db:
        if not db.execute(
            "SELECT 1 FROM users WHERE user_id=?", (uid,)
        ).fetchone():
            raise ValueError("請先登入")

        book = db.execute(
            "SELECT * FROM books WHERE isbn=?", (isbn,)
        ).fetchone()
        if not book:
            if not valid_isbn(isbn):
                raise ValueError("新書目的 ISBN-13 檢查碼不正確")
            fields = [title.strip(), author.strip(), category.strip()]
            if any(not x or len(x) > 120 for x in fields):
                raise ValueError("請填寫有效的書名、作者及分類")
            db.execute(
                "INSERT INTO books VALUES(?,?,?,?,?)",
                (isbn, *fields, original)
            )

        db.execute("""
            INSERT INTO listings
            (listing_id,isbn,seller_id,price,condition,status,created_at,
             meeting_place,meeting_time,contact)
            VALUES(?,?,?,?,?,?,?,?,?,?)
        """, (
            lid, isbn, uid, price, condition, "販售中", now(),
            meeting_place, meeting_time, contact
        ))
    return lid


def withdraw(path, uid, listing_id):
    with connection(path, True) as db:
        changed = db.execute("""
            UPDATE listings SET status='已下架'
            WHERE listing_id=? AND seller_id=? AND status='販售中'
        """, (listing_id, uid)).rowcount
        if changed != 1:
            raise ValueError("無法下架，請確認刊登狀態及權限")


def purchase(path, buyer, listing_ids, budget=None, note=""):
    """在同一筆寫入交易內檢查所有庫存與購買限制。"""
    ids = list(listing_ids)
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("購書清單為空或有重複刊登")
    if budget is not None and (type(budget) is not int or budget < 0):
        raise ValueError("預算不正確")

    note = clean_text(note, 300)
    orders = []
    total = 0
    seen = set()

    with connection(path, True) as db:
        if not db.execute(
            "SELECT 1 FROM users WHERE user_id=?", (buyer,)
        ).fetchone():
            raise ValueError("請先登入")

        for lid in ids:
            row = db.execute(
                "SELECT * FROM listings WHERE listing_id=?", (lid,)
            ).fetchone()
            if not row or row["status"] != "販售中":
                raise ValueError("部分書籍已售出或下架，請重新選擇")
            if row["seller_id"] == buyer:
                raise ValueError("不能購買自己的刊登")

            isbn = row["isbn"]
            if isbn in seen:
                raise ValueError("同一 ISBN 不可重複購買")
            seen.add(isbn)

            previous = db.execute("""
                SELECT 1 FROM orders o
                JOIN listings l ON l.listing_id=o.listing_id
                WHERE o.buyer_id=? AND l.isbn=?
                AND o.state IN ('待面交','已完成')
                LIMIT 1
            """, (buyer, isbn)).fetchone()
            if previous:
                raise ValueError("此書已有待面交或已完成的訂單")

            total += row["price"]
            if budget is not None and total > budget:
                raise ValueError("訂單金額超過預算")

            changed = db.execute("""
                UPDATE listings SET status='已售出'
                WHERE listing_id=? AND status='販售中'
            """, (lid,)).rowcount
            if changed != 1:
                raise ValueError("庫存已變動")

            oid = secrets.token_hex(12)
            db.execute("""
                INSERT INTO orders
                (order_id,listing_id,buyer_id,date,sale_price,state,note)
                VALUES(?,?,?,?,?,'待面交',?)
            """, (oid, lid, buyer, now(), row["price"], note))
            orders.append(oid)
    return orders


def user_orders(path, uid):
    """只有訂單雙方可取得該筆訂單及待面交聯絡資料。"""
    return query(path, """
        SELECT o.*,l.seller_id,b.title,
               buyer.name AS buyer_name,seller.name AS seller_name,
               CASE WHEN o.state='待面交' THEN l.meeting_place
                    ELSE '' END AS meeting_place,
               CASE WHEN o.state='待面交' THEN l.meeting_time
                    ELSE '' END AS meeting_time,
               CASE WHEN o.state='待面交' THEN l.contact
                    ELSE '' END AS contact
        FROM orders o
        JOIN listings l ON l.listing_id=o.listing_id
        JOIN books b ON b.isbn=l.isbn
        JOIN users buyer ON buyer.user_id=o.buyer_id
        JOIN users seller ON seller.user_id=l.seller_id
        WHERE o.buyer_id=? OR l.seller_id=?
        ORDER BY o.date DESC,o.order_id
    """, (uid, uid))


def update_order(path, uid, oid, action):
    with connection(path, True) as db:
        row = db.execute("""
            SELECT o.*,l.seller_id,l.isbn,l.condition,l.price,
                   l.meeting_place,l.meeting_time,l.contact
            FROM orders o
            JOIN listings l ON l.listing_id=o.listing_id
            WHERE o.order_id=?
        """, (oid,)).fetchone()

        if not row or uid not in (row["buyer_id"], row["seller_id"]):
            raise ValueError("沒有此訂單的操作權限")
        if row["state"] != "待面交":
            raise ValueError("訂單已結束")

        if action == "取消":
            if row["buyer_confirmed"] or row["seller_confirmed"]:
                raise ValueError("已有一方確認面交，無法單方取消")

            buyer_cancel = uid == row["buyer_id"]
            db.execute("""
                UPDATE orders SET state='已取消',cancelled_by=?
                WHERE order_id=?
            """, ("買家" if buyer_cancel else "賣家", oid))

            db.execute(
                "UPDATE listings SET status='已下架' WHERE listing_id=?",
                (row["listing_id"],)
            )

            if buyer_cancel:
                db.execute("""
                    INSERT INTO listings
                    (listing_id,isbn,seller_id,price,condition,status,
                     created_at,meeting_place,meeting_time,contact)
                    VALUES(?,?,?,?,?,?,?,?,?,?)
                """, (
                    secrets.token_hex(12), row["isbn"], row["seller_id"],
                    row["price"], row["condition"], "販售中", now(),
                    row["meeting_place"], row["meeting_time"], row["contact"]
                ))

        elif action == "確認":
            column = (
                "buyer_confirmed" if uid == row["buyer_id"]
                else "seller_confirmed"
            )
            if row[column]:
                raise ValueError("您已確認過這筆訂單")
            db.execute(
                f"UPDATE orders SET {column}=1 WHERE order_id=?", (oid,)
            )
            db.execute("""
                UPDATE orders SET state='已完成'
                WHERE order_id=? AND buyer_confirmed=1 AND seller_confirmed=1
            """, (oid,))
        else:
            raise ValueError("未知的訂單操作")