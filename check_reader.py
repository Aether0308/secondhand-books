from streamlit.testing.v1 import AppTest
def check():
    a=AppTest.from_file("app.py",default_timeout=30).run()
    assert not a.exception,a.exception
    print([x.value for x in a.selectbox], [x.value for x in a.radio])
    a.radio(key="page_購書").set_value("智慧推薦").run()
    assert not a.exception,a.exception
    print([x.value for x in a.text][:4])
    a.radio(key="page_購書").set_value("探索書架").run()
    next(t for t in a.text_input if "搜尋書名" in t.label).set_value("Hunger Games").run()
    print([x.value[:180] for x in a.markdown if 'class="book"' in x.value][:3])
    next(b for b in a.button if b.label=="查看這本書").click().run()
    assert not a.exception,a.exception
    a.radio(key="page_購書").set_value("智慧推薦").run()
    assert not a.exception,a.exception
    print([x.value for x in a.text][:4])
    assert any("協同過濾" in x.value for x in a.markdown)
    next(b for b in a.button if b.label=="清除紀錄").click().run()
    assert not a.exception and not any(b.label=="清除紀錄" for b in a.button)
if __name__=="__main__":
    check()
