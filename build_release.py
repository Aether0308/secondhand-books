"""建立或檢查二手書循環站完整 ZIP。

只封裝現有檔案，不修改任何程式。
預設預演，加上 --apply 才寫入，拒絕覆寫既有 ZIP。
加上 --verify 檔名.zip 可唯讀檢查任何 ZIP（例如 AI Office 產生的版本）
是否包含新版程式、全部測試、教學資料庫、六張圖片及所有文件。
"""

import argparse
import io
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "secondhand-books-final.zip"

PROGRAMS = [
    "reading.py",
    "pu_books.py",
    "personal.py",
    "reader_ui.py",
    "train_books.py",
    "check_reader.py",
    "app.py",
    "app_test_support.py",
    "backup.py",
    "benchmark.py",
    "build_release.py",
    "catalog.py",
    "db_setup.py",
    "engine.py",
    "grouped_optimizer.py",
    "market.py",
    "market_extensions.py",
    "optimizer.py",
    "optimizer_view.py",
    "recommend.py",
    "search.py",
]

TESTS = [
    "test_reading.py",
    "test_app.py",
    "test_app_integration.py",
    "test_backup.py",
    "test_backup_compatibility.py",
    "test_benchmark.py",
    "test_benchmark_extended.py",
    "test_build_release.py",
    "test_catalog.py",
    "test_core_upgrade.py",
    "test_engine.py",
    "test_grouped_optimizer.py",
    "test_market.py",
    "test_market_extensions.py",
    "test_market_upgrade.py",
    "test_optimizer.py",
    "test_optimizer_view.py",
    "test_recommend.py",
    "test_search.py",
]

DATA_AND_DOCS = [
    "neighbors.json",
    "GOODBOOKS-LICENSE.txt",
    "books.db",
    "results.csv",
    "requirements.txt",
    ".gitignore",
    ".streamlit/config.toml",
    "README.md",
    "HANDOFF.md",
    "CHANGES.md",
    "RUN.md",
    "docs/規格書.md",
    "docs/成果展示講稿.md",
    "docs/專題大綱.md",
    "docs/正式資料匯入說明.md",
    "docs/images/ui1_home.png",
    "docs/images/ui3_search.png",
    "docs/images/ui4_hash.png",
    "docs/images/ui5_shelf.png",
    "docs/images/ui6_course.png",
    "docs/images/ui7_bench.png",
]

REQUIRED = PROGRAMS + TESTS + DATA_AND_DOCS

# 確認封裝的是新版演算法，避免誤包舊版程式。
MARKERS = {
    "engine.py": "by_isbn",
    "grouped_optimizer.py": "def prune_dominated",
    "benchmark.py": "def measure_build",
    "recommend.py": "def leave_one_out",
}

SKIP_DIRS = {
    ".git", ".venv", "venv", "__pycache__",
    ".pytest_cache", "backups",
}

SKIP_NAMES = {".env", ".streamlit/secrets.toml"}

SKIP_SUFFIXES = {
    ".zip", ".pyc", ".bak", ".backup", ".sqlite", ".sqlite3", ".tmp",
}


def collect(root):
    root = Path(root)
    entries = {}

    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        name = relative.as_posix()

        if not path.is_file() or path.is_symlink():
            continue
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        if name in SKIP_NAMES:
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        if path.name.startswith("market.db"):
            continue
        if path.suffix.lower() == ".db" and name != "books.db":
            continue

        entries[name] = path

    return entries


def package(root=ROOT, output=OUTPUT, apply=False):
    root = Path(root)
    output = Path(output)

    for name in REQUIRED:
        if not (root / name).is_file():
            raise ValueError(f"缺少必要檔案 {name}")

    for name, marker in MARKERS.items():
        text = (root / name).read_text(encoding="utf-8-sig")
        if marker not in text:
            raise ValueError(f"{name} 不是新版演算法，停止封裝")

    entries = collect(root)

    print("封裝檔案數", len(entries))
    print("輸出位置", output)

    if not apply:
        print("預演完成，尚未寫入檔案。加上 --apply 建立 ZIP。")
        return sorted(entries)

    if output.exists():
        raise FileExistsError("輸出檔已存在，請改用新檔名")

    buffer = io.BytesIO()

    with zipfile.ZipFile(
        buffer, "w", compression=zipfile.ZIP_DEFLATED
    ) as archive:
        for name, path in entries.items():
            archive.writestr("secondhand-books/" + name, path.read_bytes())

    buffer.seek(0)

    with zipfile.ZipFile(buffer) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP 完整性檢查失敗")

        for name in REQUIRED:
            member = "secondhand-books/" + name
            if archive.read(member) != (root / name).read_bytes():
                raise ValueError(f"封裝內容不符 {name}")

    with output.open("xb") as target:
        target.write(buffer.getvalue())

    print("已完成封裝與完整性檢查。")
    return sorted(entries)


def is_sensitive(name):
    return (
        name in SKIP_NAMES
        or Path(name).name.startswith("market.db")
    )


def verify(archive_path):
    """
    唯讀檢查 ZIP 內容，不解壓、不修改任何檔案。

    自動判斷 ZIP 是否有最外層資料夾。
    回傳報告字典，ok 為 True 表示檢查通過。
    """
    path = Path(archive_path)

    if not path.is_file():
        raise ValueError("找不到 ZIP 檔案")

    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ValueError("不是有效的 ZIP 檔案") from exc

    with archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP 內容損毀")

        names = [n for n in archive.namelist() if not n.endswith("/")]
        candidates = [
            n[:-len("app.py")]
            for n in names
            if n == "app.py" or n.endswith("/app.py")
        ]

        if not candidates:
            raise ValueError("ZIP 內找不到 app.py，無法判斷專案位置")

        prefix = min(candidates, key=len)
        present = {
            n[len(prefix):] for n in names if n.startswith(prefix)
        }

        missing = [name for name in REQUIRED if name not in present]

        old = []
        for name, marker in MARKERS.items():
            if name not in present:
                continue
            text = archive.read(prefix + name).decode(
                "utf-8-sig", "replace"
            )
            if marker not in text:
                old.append(name)

        sensitive = sorted(n for n in present if is_sensitive(n))

    return {
        "ok": not missing and not old and not sensitive,
        "prefix": prefix,
        "file_count": len(present),
        "required_count": len(REQUIRED),
        "missing": missing,
        "old_version": old,
        "sensitive": sensitive,
    }


def print_report(report):
    print("ZIP 內專案位置", report["prefix"] or "（根目錄）")
    print("ZIP 內檔案數", report["file_count"])
    print("必要檔案數", report["required_count"])

    if report["missing"]:
        print("缺少檔案：")
        for name in report["missing"]:
            print("  -", name)

    if report["old_version"]:
        print("不是新版演算法：")
        for name in report["old_version"]:
            print("  -", name)

    if report["sensitive"]:
        print("不應包含的私人資料檔：")
        for name in report["sensitive"]:
            print("  -", name)

    print("檢查通過" if report["ok"] else "檢查未通過")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--apply", action="store_true")
    flags.add_argument("--dry-run", action="store_true")
    flags.add_argument(
        "--verify", type=Path, metavar="ZIP",
        help="唯讀檢查指定 ZIP 是否完整",
    )
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    try:
        if args.verify:
            report = verify(args.verify)
            print_report(report)
            if not report["ok"]:
                parser.exit(1)
            return

        package(ROOT, args.output, args.apply)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
