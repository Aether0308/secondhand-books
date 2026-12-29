import streamlit as st
from personal import rank,model

def visit(key,k):
    st.session_state[key]=([k]+[x for x in st.session_state.get(key,[]) if x!=k])[:30]
    st.session_state[key+"_detail"]=k

def clear(key):
    st.session_state[key]=[]
    st.session_state.pop(key+"_detail",None)

def panel(key,page,books,listings,uid,excluded):
    by={b["isbn"]:b for b in books}
    history=st.session_state.get(key,[])
    with st.sidebar:
        st.subheader("我的瀏覽紀錄")
        st.caption("僅限本次連線，最多 30 種。點書名重新查看。")
        if history:
            st.button("清除紀錄",on_click=clear,args=(key,))
            for k in history:
                if k in by:
                    st.button(by[k]["title"],key="again_"+k,on_click=visit,args=(key,k))
        else:
            st.caption("點選「查看這本書」後會顯示在這裡。")
    opened=st.session_state.get(key+"_detail")
    if opened in by and page in ("探索書架","智慧推薦","依課程找書"):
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
            st.button("收合書籍資訊",on_click=st.session_state.pop,args=(key+"_detail",None))
    return history

def compare(profile,original,listings,books,history):
    new=rank(profile,original,listings,books,history)
    st.caption(f"依系級、選課、已購書籍及最近 {min(10,len(history))} 種瀏覽紀錄排序。分數代表排序權重。")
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
