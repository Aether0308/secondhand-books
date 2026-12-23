# 二手書循環站｜Windows 執行指南

建議使用 Python 3.11 或 3.12。

## 一、開啟 PowerShell

1. 用檔案總管進入專案資料夾（裡面有 app.py 和 books.db）。
2. 在資料夾上方的網址列輸入 `powershell`，按 Enter。

## 二、安裝依賴

### 步驟 1：確認 Python 版本

```powershell
python --version
```

### 步驟 2：建立虛擬環境

```powershell
python -m venv .venv
```

### 步驟 3：啟用虛擬環境

```powershell
.\.venv\Scripts\Activate.ps1
```

如果 PowerShell 禁止執行，後續指令中的 `python` 全部改成 `.\.venv\Scripts\python.exe`。

### 步驟 4：安裝套件

```powershell
python -m pip install -r requirements.txt
```

## 三、完整自動化測試（驗收關鍵）

```powershell
python -m unittest discover -v 2>&1 | Tee-Object -FilePath test-report.txt
```

看最後一行：

- `OK` 表示全部通過，才算完成驗收。
- 出現 `FAILED` 時，請把 test-report.txt 傳回來修正。
- 出現 `skipped` 時，通常是套件沒裝好，請重做第二節步驟 4。

## 四、新版效率實驗

### 步驟 1：預演

```powershell
python benchmark.py --dry-run
```

### 步驟 2：實際執行（約需數十秒）

```powershell
python benchmark.py --apply --output new_results.csv
```

原始 results.csv 會保留。若 new_results.csv 已存在，請改用其他檔名，例如 `new_results_2.csv`。

## 五、推薦效果驗證（唯讀，不修改資料庫）

```powershell
python recommend.py books.db
```

會顯示樣本數、Hit@3、Hit@5 及熱門基準。請把結果保存下來，作為報告中的推薦效果依據。

## 六、啟動網站

```powershell
python -m streamlit run app.py
```

瀏覽器通常會自動開啟；沒有開啟時，使用 PowerShell 顯示的 Local URL。

## 七、網站驗收

1. 搜尋：「購書 → 探索書架」，輸入 ISBN 或書名，展開「查看這次搜尋的演算法過程」，確認檢查筆數比全部刊登少。
2. 分組背包：「購書 → 預算最佳化」，開啟「考慮書況（分組背包）」，展開「完整計算過程與回溯」查看剪枝前後筆數，再按「用窮舉法驗證」。
3. 效率實驗：「演算法展示 → 效率實驗」，按「執行新實驗（不覆寫原始結果）」，在表格中查看失敗查詢、碰撞率及記憶體欄位。

## 八、確認 ZIP 完整（收到壓縮包後先做）

### 步驟 1：放置 ZIP

把收到的 ZIP 放進專案資料夾，和 build_release.py 同一層。

### 步驟 2：唯讀檢查

把檔名換成實際收到的 ZIP 名稱：

```powershell
python build_release.py --verify secondhand-books.zip
```

工具只讀取 ZIP，不解壓、不修改任何檔案，會檢查：

- 全部 14 個程式及 build_release.py。
- 全部 18 個測試檔。
- books.db、results.csv、requirements.txt、設定檔。
- docs/images 內六張圖片。
- README.md、HANDOFF.md、CHANGES.md、RUN.md 及 docs 內四份文件。
- engine.py、grouped_optimizer.py、benchmark.py、recommend.py 是否為新版演算法。
- 是否誤含 market.db 或 .env 等私人資料。

### 步驟 3：看結果

- 最後一行顯示「檢查通過」：內容完整，可以交付。
- 顯示「檢查未通過」：畫面會列出缺少、舊版或不應包含的檔案，請把畫面內容傳回來。

### 自行建立 ZIP（選用）

如果收到的 ZIP 未通過，可在專案資料夾自行封裝：

```powershell
python build_release.py --dry-run
python build_release.py --apply
python build_release.py --verify secondhand-books-final.zip
```

封裝工具只封裝現有檔案，不修改程式，並拒絕覆寫既有 ZIP。

## 九、資料安全

- books.db 是原始教學資料庫，不要執行 db_setup.py（會刪除並重建）。
- market.db 為交易資料庫，不放入公開提交版本，封裝工具會自動排除，檢查工具也會攔截。