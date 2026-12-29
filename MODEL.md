# 第 20 章｜個人化推薦
本版教學庫共 1,052 種書。舊文件中 52 種指原始模擬教材。新增 1,000 種國際讀物，價格及刊登皆為模擬。
書目、評分來源 [Goodbooks-10k / Zygmunt Zając](https://github.com/zygmuntz/goodbooks-10k)，節選書目、ISBN 轉換、相似度衍生資料採 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。
將該資料集的 books.csv 和 ratings.csv 放在相對於程式目錄的 ../../work，再執行 python train_books.py 可重建 neighbors.json。線上只讀取預先算好的鄰居，無需下載原始評分。請勿在正式資料庫執行 db_setup.py，該程式重建教學庫。
以四星以上當正例。至少六個正例的讀者以約一成機率抽樣，各隱藏一本。以剩餘正例計算物品間餘弦相似度，至少十人共同喜歡，保留各書前四十名。測試時加總每位讀者已知喜愛書籍的鄰居分數，排除已知書籍，和訓練集熱門榜同場比較。此隨機切分未模擬未來時間，未評估網站混合權重。
執行 python check_reader.py 檢查教學體驗。側欄紀錄按模式及使用者區隔，保留於 Streamlit 連線，未寫入交易庫。
