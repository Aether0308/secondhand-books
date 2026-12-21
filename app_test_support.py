"""使用暫存目錄及假資料執行 Streamlit 整合測試。"""

import importlib.util
import os
from pathlib import Path
from unittest.mock import patch


ROOT = None


def render():
    if ROOT is None:
        raise RuntimeError("測試資料目錄尚未指定")

    spec = importlib.util.find_spec("app")
    if spec is None or spec.loader is None:
        raise RuntimeError("找不到 app 模組")
    source = spec.loader.get_source("app")
    if source is None:
        raise RuntimeError("無法載入程式碼")

    namespace = {
        "__name__": "__main__",
        "__file__": str(Path(ROOT) / "app.py")
    }
    with patch.dict(
        os.environ, {"BOOK_MARKET_DB": str(Path(ROOT) / "market.db")}
    ):
        exec(compile(source, spec.origin or "app.py", "exec"), namespace)