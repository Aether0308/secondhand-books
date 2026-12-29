import streamlit as st
import reading
import json
import time
import sqlite3
from collections import Counter
from personal import rank,model

def visit(key,k):
    state=st.session_state
    reading.finish(state,key)
    if state.get(key+"_db"):
        state[key]=reading.update(*state[key+"_db"],k)
    else:
        recent=state.get(key,{})
        n,t=recent.pop(k,[0,0])
        state[key]={k:[min(n+1,9999),t],**dict(list(recent.items())[:99])}
    state[key+"_detail"]=k
    state[key+"_new"]=True

def close(key):
    reading.finish(st.session_state,key)
    st.session_state.pop(key+"_detail",None)

def clear(key):
    if st.session_state.get(key+"_db"):
        reading.update(*st.session_state[key+"_db"],replace={})
    st.session_state[key]={}
    st.session_state.pop(key+"_start",None)
    st.session_state.pop(key+"_detail",None)

def panel(key,page,books,listings,uid,excluded,path):
    by={b["isbn"]:b for b in books}
    state=st.session_state
    state[key+"_db"]=(path,uid) if path else None
    reading.finish(state,key)
    if path:
        state[key]=reading.load(path,uid)
    history=state.setdefault(key,{})
    if state.pop(key+"_new",False):
        state[key+"_start"]=time.monotonic()
    with st.sidebar:
        st.subheader("我的瀏覽紀錄")
        st.caption(("帳號保存 · 登出後可讀取，雲端主機重建可能遺失。" if path else "教學身分 · 只保留本次連線。")+"最多 100 種。")
        if history:
            st.button("清除紀錄",on_click=clear,args=(key,))
            for k in list(history)[:5]:
                if k in by:
                    st.button(by[k]["title"],key="again_"+k,on_click=visit,args=(key,k))
            with st.expander("全部紀錄與興趣分析"):
                counts=Counter()
                for k,(n,seconds) in history.items():
                    if k in by:
                        counts[by[k]["category"]]+=n
                        st.text(f"{by[k]['title']} · {n} 次 · 約 {seconds} 秒")
                st.caption("興趣分布（次數）")
                st.write(dict(counts.most_common(5)))
                st.caption("從點書到下一次操作估算，每次最多 120 秒。關閉頁面前未操作的時間不計，不代表實際閱讀。")
        else:
            st.caption("點選「查看這本書」後會顯示在這裡。")
        with st.expander("備份與還原瀏覽紀錄"):
            if history:
                st.download_button("下載我的紀錄",json.dumps(history),"reading.json","application/json",key="save_"+key)
            st.caption("備份只含書號、次數及秒數。還原會取代目前身分的紀錄，請勿上傳他人的檔案。")
            file=st.file_uploader("選擇紀錄檔",type="json",key="file_"+key)
            if file and st.button("確認取代並還原"):
                try:
                    data=reading.restore(file.getvalue(),by)
                    state[key]=reading.update(path,uid,replace=data) if path else data
                    state.pop(key+"_start",None)
                    state.pop(key+"_detail",None)
                    st.rerun()
                except (ValueError,RecursionError,sqlite3.Error):
                    st.error("無法匯入，請確認備份格式與目前書目。")
    opened=st.session_state.get(key+"_detail")
    if opened in by and page in ("探索書架","智慧推薦","依課程找書","靜宜課綱用書"):
        b=by[opened]
        with st.container(border=True):
            st.subheader(b["title"])
            st.text(f"{b['author']} · {b['category']} · ISBN {opened}")
            prices=[r["price"] for r in listings if r["isbn"]==opened]
            if prices:
                st.write(f"共 {len(prices)} 筆刊登，最低 NT$ {min(prices)}")
            similar=rank(dict(bought=set(),excluded=excluded|{opened},user_id=uid),[],listings,books,[opened])
            if similar:
                st.caption("和這本書相似 · 只看這次點選，完整個人排行請見智慧推薦")
                for item in similar[:3]:
                    st.button(item["title"],key="related_"+item["isbn"],on_click=visit,args=(key,item["isbn"]))
            st.caption("已更新興趣，請看「智慧推薦」的前五名。")
            st.button("收合書籍資訊",on_click=close,args=(key,))
    return history

def compare(profile,original,listings,books,history):
    new=rank(profile,original,listings,books,history)
    st.caption(f"依系級、選課、已購書籍及最近 {min(30,len(history))} 種瀏覽紀錄排序。分數代表排序權重。")
    st.caption("每次點書即更新個人興趣。重看每次加權 10%（上限 30%），累計停留每 30 秒加權 5%（上限 15%）。公開評分模型採離線訓練。")
    if len(history)>=2:
        st.caption("已啟用類別偏好：由購買與瀏覽權重估計各類興趣，最高加 10 分。國際讀物與靜宜教材屬跨領域書架，不計入類別偏好。")
    with st.expander("第 20 章 · 比較推薦結果與模型成效"):
        before=rank(profile,original,listings,books,[]) if history else new
        for title,items in [("不計瀏覽",before),("加入瀏覽",new)]:
            st.write(title)
            st.text("\n".join(f"{i}. {r['title']}　{r['value']} 分" for i,r in enumerate(items[:5],1)) or "尚無資料")
        n,users,total,hits,pop=model()[2]
        st.write(f"國際讀物模型採用 {users:,} 位讀者的 {n:,} 筆四、五星評分。隨機保留 {total:,} 筆測試，前五名命中率為 {hits/total:.2%}，熱門榜為 {pop/total:.2%}。")
        st.caption("只評估公開書目的協同過濾，未測量校內成交率。教材依書名、作者、類別及原有規則推薦。購買權重 1.4，瀏覽從 1 開始，每往前一筆乘 0.8。")
        st.markdown("[Goodbooks-10k · Zygmunt Zając](https://github.com/zygmuntz/goodbooks-10k) · 書目節選、轉換與相似度資料採 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)")
    return new
