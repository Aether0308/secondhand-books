import importlib.util
import unittest
import tempfile
import sqlite3
from pathlib import Path
from unittest.mock import patch

import market
import app_test_support


AVAILABLE = all(
    importlib.util.find_spec(name) is not None
    for name in ("streamlit", "pandas", "altair")
)


def fake_demo(path):
    """使用與原教學庫相同的六表結構，自行建立假資料。"""
    db = sqlite3.connect(path)
    try:
        db.executescript("""
        CREATE TABLE users(
            user_id TEXT PRIMARY KEY,name TEXT,department TEXT,year INTEGER
        );
        CREATE TABLE books(
            isbn TEXT PRIMARY KEY,title TEXT,author TEXT,
            category TEXT,original_price INTEGER
        );
        CREATE TABLE courses(
            course_id TEXT PRIMARY KEY,course_name TEXT,
            department TEXT,year INTEGER
        );
        CREATE TABLE course_books(
            course_id TEXT,isbn TEXT,PRIMARY KEY(course_id,isbn)
        );
        CREATE TABLE listings(
            listing_id TEXT PRIMARY KEY,isbn TEXT,seller_id TEXT,
            price INTEGER,condition TEXT,status TEXT
        );
        CREATE TABLE orders(
            order_id TEXT PRIMARY KEY,listing_id TEXT,buyer_id TEXT,date TEXT
        );
        INSERT INTO users VALUES('u','測試甲','資訊',1);
        INSERT INTO users VALUES('v','測試乙','資訊',1);
        INSERT INTO books VALUES(
            '9780306406157','測試書籍','測試作者','資訊',500
        );
        INSERT INTO courses VALUES('c','測試課程','資訊',1);
        INSERT INTO course_books VALUES('c','9780306406157');
        INSERT INTO listings VALUES(
            'l','9780306406157','v',200,'全新','販售中'
        );
        """)
        db.commit()
    finally:
        db.close()


@unittest.skipIf(not AVAILABLE, "未安裝 Streamlit、pandas 或 Altair")
class AppTests(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fake_demo(self.root / "books.db")
        self.live = self.root / "market.db"

        patcher = patch.object(app_test_support, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.AppTest = AppTest

    def new_app(self):
        test = self.AppTest.from_string(
            "import app_test_support\napp_test_support.render()",
            default_timeout=12
        )
        test.run()
        self.check(test)
        return test

    def check(self, test):
        self.assertEqual(
            len(test.exception), 0,
            [str(x) for x in test.exception]
        )

    def navigate(self, test, group, page):
        test.radio(key="group").set_value(group).run()
        self.check(test)
        test.radio(key="page_" + group).set_value(page).run()
        self.check(test)

    def click(self, test, label):
        matches = [x for x in test.button if x.label == label]
        self.assertTrue(matches, label)
        matches[0].click().run()
        self.check(test)

    def register(self, test, username):
        test.text_input(key="reg_user").set_value(username)
        test.text_input(key="reg_name").set_value(username)
        test.text_input(key="reg_password").set_value("fakepassword01")
        test.text_input(key="reg_again").set_value("fakepassword01")
        test.checkbox(key="reg_consent").check()
        self.click(test, "建立帳號")

    def test_demo_pages(self):
        test = self.new_app()
        for group, pages in {
            "購書": ["探索書架", "智慧推薦", "預算最佳化", "依課程找書"],
            "交易": ["購物車", "刊登書籍", "我的交易"],
            "演算法展示": ["搜尋實驗室", "效率實驗", "章節指南"],
        }.items():
            for page in pages:
                self.navigate(test, group, page)

    def test_live_transaction(self):
        seller = self.new_app()
        seller.radio(key="mode").set_value("校園交易").run()
        self.click(seller, "確認建立或升級交易資料庫")
        self.register(seller, "seller")

        self.navigate(seller, "交易", "刊登書籍")
        seller.text_input(key="place").set_value("圖書館")
        seller.text_input(key="slot").set_value("週三")
        seller.text_input(key="contact").set_value("測試聯絡資料")
        seller.checkbox(key="publish_consent").check()
        self.click(seller, "確認上架")

        rows = market.query(self.live, "SELECT * FROM listings")
        self.assertEqual(len(rows), 1)

        buyer = self.new_app()
        buyer.radio(key="mode").set_value("校園交易").run()
        self.register(buyer, "buyer")
        self.click(buyer, "登出")
        buyer.radio(key="mode").set_value("校園交易").run()
        buyer.text_input(key="login_user").set_value("buyer")
        buyer.text_input(key="login_password").set_value("fakepassword01")
        self.click(buyer, "登入平台")

        self.navigate(buyer, "購書", "探索書架")
        self.click(buyer, "加入購物車")
        self.navigate(buyer, "交易", "購物車")
        buyer.text_area[0].set_value("測試備註")
        next(
            x for x in buyer.checkbox
            if x.label == "確認書籍、金額及面交交易方式"
        ).check()
        self.click(buyer, "確認送出訂單")

        orders = market.query(self.live, "SELECT * FROM orders")
        self.assertEqual(len(orders), 1)
        oid = orders[0]["order_id"]
        self.assertEqual(orders[0]["note"], "測試備註")

        for test in (buyer, seller):
            self.navigate(test, "交易", "我的交易")
            test.checkbox(key="oc" + oid).check().run()
            self.click(test, "已完成面交")

        self.assertEqual(
            market.query(self.live, "SELECT state FROM orders")[0]["state"],
            "已完成"
        )


if __name__ == "__main__":
    unittest.main()