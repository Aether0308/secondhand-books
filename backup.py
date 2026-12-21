"""管理員備份及復原。預設預演，禁止覆寫現有檔案。"""

import argparse
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile


REQUIRED = {
    "users": {"user_id", "username", "password_hash", "salt"},
    "books": {"isbn", "title"},
    "courses": {"course_id", "department"},
    "course_books": {"course_id", "isbn"},
    "listings": {"listing_id", "isbn", "seller_id", "status"},
    "orders": {"order_id", "listing_id", "buyer_id", "state"},
}


def readonly(path):
    return sqlite3.connect(
        Path(path).resolve().as_uri() + "?mode=ro",
        uri=True,
    )


def validate(path):
    path = Path(path)

    if not path.is_file():
        raise ValueError("來源資料庫不存在")

    db = readonly(path)

    try:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("資料庫完整性檢查失敗")

        for table, required in REQUIRED.items():
            columns = {
                row[1] for row in db.execute(
                    f"PRAGMA table_info({table})"
                )
            }

            if not required.issubset(columns):
                raise ValueError(f"交易庫結構不符：{table}")

        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("資料庫包含無效外鍵")

        return {
            table: db.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in REQUIRED
        }

    finally:
        db.close()


def publish_copy(temp, destination):
    """優先硬連結，不支援時以排他建立方式複製。"""

    try:
        os.link(temp, destination)
        return

    except FileExistsError as exc:
        raise ValueError("目的檔已存在") from exc

    except OSError:
        pass

    created = False

    try:
        with open(temp, "rb") as source:
            with open(destination, "xb") as target:
                created = True
                shutil.copyfileobj(source, target, 1024 * 1024)
                target.flush()
                os.fsync(target.fileno())

        validate(destination)

    except FileExistsError as exc:
        raise ValueError("目的檔已存在") from exc

    except Exception:
        if created:
            destination.unlink(missing_ok=True)
        raise


def transfer(source, destination, apply=False, restore=False):
    source = Path(source).resolve()
    destination = Path(destination).absolute()

    if source == destination.resolve():
        raise ValueError("來源及目的檔不可相同")

    if destination.exists() or destination.is_symlink():
        raise ValueError("目的檔已存在，請選擇新的檔名")

    if destination.name.lower() == "books.db":
        raise ValueError("禁止使用教學資料庫檔名")

    if not destination.parent.is_dir():
        raise ValueError("目的資料夾不存在")

    counts = validate(source)
    operation = "復原至新檔" if restore else "建立備份"

    print(f"{operation}：{source} → {destination}")
    print("來源資料筆數", counts)

    if not apply:
        print("預演完成，沒有寫入目的檔案。")
        return counts

    fd, temporary = tempfile.mkstemp(
        prefix=".market-",
        suffix=".tmp",
        dir=destination.parent,
    )

    os.close(fd)
    temp = Path(temporary)

    try:
        src = readonly(source)

        try:
            target = sqlite3.connect(temp)

            try:
                src.backup(target)
            finally:
                target.close()

        finally:
            src.close()

        copied = validate(temp)
        publish_copy(temp, destination)

        print("已完成 SQLite 完整性及外鍵檢查。")
        return copied

    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("source")
    parser.add_argument("destination")

    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--apply", action="store_true")
    flags.add_argument("--dry-run", action="store_true")

    args = parser.parse_args()

    try:
        transfer(
            args.source,
            args.destination,
            apply=args.apply,
            restore=args.action == "restore",
        )
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()