"""靜宜 115-1 公開課綱，版次與 ISBN 另行區分。"""
URL="https://mypu.pu.edu.tw/Framework/Academic/CourseCatalogSys/"
# ISBN is a catalog match, not necessarily specified by the instructor.
DATA=[
("9781408088418","Foundations of Computer Science, 3/e","Behrouz A. Forouzan","計算機概論(一)",1,"1685B","課綱列明 ISBN"),
("9781292110974","C How to Program, 8/e Global Edition","Paul & Harvey Deitel","程式設計",1,"1681A 1686B","課綱列書名與版次"),
("9789865647032","線性代數（第八版）","劉霈 譯","線性代數",1,"1679A 1684B","主要教科書"),
("9789863630432","動畫圖解資料結構－使用 C 語言","李春雄","資料結構",2,"1690A 1702B","課綱列 CS0357，示例為第二版，請核對版本"),
("9789864762491","演算法：使用 C++ 虛擬碼（第五版）","蔡宗翰 譯","演算法概論",3,"1715A 1723B","教科書"),
("9780262046305","Introduction to Algorithms, 4/e","Thomas H. Cormen et al.","進階演算法",5,"1752","資工碩一課綱用書，亦為 1715、1723 參考書"),
("9780132316811","Introduction to the Design and Analysis of Algorithms, 3/e","Anany Levitin","演算法概論",3,"1715A 1723B","參考書"),
("9780124077263","Computer Organization and Design: The Hardware/Software Interface","David Patterson & John Hennessy","計算機組織學",3,"1714A 1722B","未指定版本，示例為 MIPS 第五版"),
("9780134610993","Artificial Intelligence: A Modern Approach, 4/e","Stuart Russell & Peter Norvig","高等人工智慧學",5,"1756 1759","人工智慧碩一課綱用書"),
("9781484287507","Programming for Absolute Beginners Using the JavaScript Programming Language","Jonathan Bartlett","網頁前端程式設計",2,"1699A","參考書"),
("9781484253335","Building Progressive Web Applications with Vue.js","Carlos Rojas","網頁前端程式設計",2,"1699A","參考書")]
def labels(row):
    for tag in row[5].split():
        dept="資訊工程學系" if row[4]<5 else ("資工碩班" if tag=="1752" else "人工智慧碩班")
        group="資工"+" 一二三"[row[4]]+tag[-1] if row[4]<5 else dept+"一年級"
        yield ("PU"+tag[:4],"靜宜 "+tag[:4]+" "+row[3]+" · "+group,dept,row[4] if row[4]<5 else 1)

def seed(cur):
    for i,r in enumerate(DATA):
        k,title,author=r[:3]
        assert len(k)==13 and sum(int(x)*(1+2*(p%2)) for p,x in enumerate(k))%10==0,k
        cur.execute("INSERT INTO books VALUES (?,?,?,?,?)",(k,title,author,"靜宜教材",800))
        cur.execute("INSERT INTO listings VALUES (?,?,?,?,?,?)",(f"P{i:03}",k,"U03",320+i*10,"九成新","販售中"))
        for course in labels(r):
            cur.execute("INSERT OR IGNORE INTO courses VALUES (?,?,?,?)",course)
            cur.execute("INSERT INTO course_books VALUES (?,?)",(course[0],k))
    for cid in ["PU1715","PU1723"]:
        cur.execute("INSERT INTO course_books VALUES (?,?)",(cid,"9780262046305"))

def page(st,books,listings,key,visit,uid):
    st.markdown(f"115 學年度第 1 學期 · [靜宜大學課程綱要查詢系統]({URL})")
    st.caption("以選課號查課綱「主要教科書及其他參考書」。僅 1685 直接列出 ISBN-13，其餘為書目配對，購買前請確認版本。1680 資工一 A 的計概課綱未列書，請勿套用 B 班。")
    term=st.text_input("搜尋課號、課名、書名或班別",placeholder="例如 1685、資工一、演算法")
    available={b["isbn"] for b in books}
    for r in DATA:
        courses=" ／ ".join(c[1] for c in labels(r))
        if term.strip().lower() not in (courses+" ".join(map(str,r))).lower(): continue
        with st.container(border=True):
            st.caption(courses)
            st.subheader(r[1])
            st.write(f"{r[2]} · {r[0]}")
            st.caption(r[-1])
            if uid and r[0] in available:
                st.button("查看這本書",key="pu_"+r[0],on_click=visit,args=(key,r[0]))
            if not any(b["isbn"]==r[0] for b in listings):
                st.caption("目前無刊登")

