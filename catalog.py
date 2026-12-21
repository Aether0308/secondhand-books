"""第 15 章：正式書目、課程及指定用書批次匯入。"""

import argparse
import csv
import io
import sqlite3
from pathlib import Path

import market


HEADERS = {
    "books": [
        "isbn", "title", "author", "category", "original_price"
    ],
    "courses": [
        "course_id", "course_name", "department", "year"
    ],
    "course_books": ["course_id", "isbn"],
}

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20000


def template(kind):
    if kind not in HEADERS:
        raise ValueError("未知的資料種類")

    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(HEADERS[kind])
    return output.getvalue().encode("utf-8-sig")


def read_csv(data, kind):
    if kind not in HEADERS:
        raise ValueError("未知的資料種類")

    if not isinstance(data, bytes):
        raise ValueError("請提供 CSV 檔案內容")

    if len(data) > MAX_BYTES:
        raise ValueError("單一 CSV 不可超過 5 MB")

    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("請以 UTF-8 格式儲存 CSV") from exc

    try:
        reader = csv.DictReader(
            io.StringIO(content, newline=""),
            strict=True,
        )

        if reader.fieldnames != HEADERS[kind]:
            raise ValueError(
                f"{kind} 欄位必須依序為 "
                + ",".join(HEADERS[kind])
            )

        result = []
        seen = set()

        for row in reader:
            number = reader.line_num

            if len(result) >= MAX_ROWS:
                raise ValueError("單一資料表最多匯入 20000 筆")

            if None in row or any(
                value is None for value in row.values()
            ):
                raise ValueError(f"第 {number} 行欄位數量不正確")

            row = {
                key: value.strip()
                for key, value in row.items()
            }

            if any(
                not value or len(value) > 120 or "\x00" in value
                for value in row.values()
            ):
                raise ValueError(
                    f"第 {number} 行有空白、過長或無效欄位"
                )

            if "isbn" in row:
                isbn = row["isbn"].replace("-", "").replace(" ", "")
                if not market.valid_isbn(isbn):
                    raise ValueError(
                        f"第 {number} 行 ISBN-13 檢查碼不正確"
                    )
                row["isbn"] = isbn

            if "course_id" in row and len(row["course_id"]) > 40:
                raise ValueError(f"第 {number} 行課程編號過長")

            if "department" in row and len(row["department"]) > 50:
                raise ValueError(f"第 {number} 行系所名稱過長")

            if kind == "books":
                try:
                    price = int(row["original_price"])
                except ValueError as exc:
                    raise ValueError(
                        f"第 {number} 行原價須為整數"
                    ) from exc

                if not 1 <= price <= 100000:
                    raise ValueError(f"第 {number} 行原價超出範圍")

                row["original_price"] = price
                key = row["isbn"]

            elif kind == "courses":
                try:
                    year = int(row["year"])
                except ValueError as exc:
                    raise ValueError(
                        f"第 {number} 行年級須為整數"
                    ) from exc

                if not 1 <= year <= 8:
                    raise ValueError(f"第 {number} 行年級須為 1～8")

                row["year"] = year
                key = row["course_id"]

            else:
                key = (row["course_id"], row["isbn"])

            if key in seen:
                raise ValueError(f"第 {number} 行主鍵重複")

            seen.add(key)
            result.append(row)

    except csv.Error as exc:
        raise ValueError("CSV 格式不正確") from exc

    if not result:
        raise ValueError(f"{kind} 沒有可匯入的資料")

    return result


def parse_files(files):
    if not files:
        raise ValueError("至少需要一份 CSV")

    unknown = set(files) - set(HEADERS)
    if unknown:
        raise ValueError("包含不支援的資料表")

    return {
        kind: read_csv(data, kind)
        for kind, data in files.items()
    }


def import_catalog(path, files, apply=False, replace_links=False):
    """預設只預演。正式匯入時所有資料共用一筆交易。"""

    if not Path(path).is_file():
        raise ValueError("請先建立交易資料庫")

    parsed = parse_files(files)

    if replace_links and "course_books" not in parsed:
        raise ValueError("替換指定用書時必須提供 course_books.csv")

    report = {
        "books_added": 0,
        "books_updated": 0,
        "courses_added": 0,
        "courses_updated": 0,
        "links_added": 0,
        "links_removed": 0,
        "applied": bool(apply),
    }

    with market.connection(path, write=apply) as db:
        users_columns = {
            row[1] for row in db.execute("PRAGMA table_info(users)")
        }

        if "password_hash" not in users_columns:
            raise ValueError("禁止匯入教學資料庫")

        books = {
            row[0] for row in db.execute("SELECT isbn FROM books")
        }

        courses = {
            row[0] for row in db.execute(
                "SELECT course_id FROM courses"
            )
        }

        existing = {
            tuple(row)
            for row in db.execute(
                "SELECT course_id,isbn FROM course_books"
            )
        }

        for row in parsed.get("books", []):
            key = row["isbn"]

            if key in books:
                report["books_updated"] += 1
            else:
                report["books_added"] += 1

            books.add(key)

        for row in parsed.get("courses", []):
            key = row["course_id"]

            if key in courses:
                report["courses_updated"] += 1
            else:
                report["courses_added"] += 1

            courses.add(key)

        incoming = set()

        for row in parsed.get("course_books", []):
            cid = row["course_id"]
            isbn = row["isbn"]

            if cid not in courses:
                raise ValueError(f"找不到課程編號 {cid}")

            if isbn not in books:
                raise ValueError(f"找不到書目 ISBN {isbn}")

            incoming.add((cid, isbn))

        removed = set()

        if replace_links:
            affected = {cid for cid, _ in incoming}
            removed = {
                pair for pair in existing
                if pair[0] in affected and pair not in incoming
            }

        added = incoming - existing

        report["links_added"] = len(added)
        report["links_removed"] = len(removed)

        if not apply:
            return report

        db.executemany("""
            INSERT INTO books(
                isbn,title,author,category,original_price
            )
            VALUES(
                :isbn,:title,:author,:category,:original_price
            )
            ON CONFLICT(isbn) DO UPDATE SET
                title=excluded.title,
                author=excluded.author,
                category=excluded.category,
                original_price=excluded.original_price
        """, parsed.get("books", []))

        db.executemany("""
            INSERT INTO courses(
                course_id,course_name,department,year
            )
            VALUES(
                :course_id,:course_name,:department,:year
            )
            ON CONFLICT(course_id) DO UPDATE SET
                course_name=excluded.course_name,
                department=excluded.department,
                year=excluded.year
        """, parsed.get("courses", []))

        db.executemany("""
            DELETE FROM course_books
            WHERE course_id=? AND isbn=?
        """, sorted(removed))

        db.executemany("""
            INSERT INTO course_books(course_id,isbn)
            VALUES(?,?)
        """, sorted(added))

        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("外鍵檢查失敗，已取消整批匯入")

    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")

    for kind in HEADERS:
        parser.add_argument("--" + kind.replace("_", "-"))

    parser.add_argument(
        "--replace-links",
        action="store_true",
        help="替換本次 CSV 涉及課程的指定用書",
    )

    group = parser.add_mutually_exclusive_group()
    group.add_argument("--apply", action="store_true")
    group.add_argument("--dry-run", action="store_true")

    args = parser.parse_args()

    try:
        files = {}

        for kind in HEADERS:
            filename = getattr(args, kind)

            if filename:
                file = Path(filename)

                if file.stat().st_size > MAX_BYTES:
                    raise ValueError("單一 CSV 不可超過 5 MB")

                files[kind] = file.read_bytes()

        report = import_catalog(
            args.database,
            files,
            apply=args.apply,
            replace_links=args.replace_links,
        )

        print("正式匯入完成" if args.apply else "預演完成，沒有修改資料")

        for key, value in report.items():
            print(f"{key} = {value}")

    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()