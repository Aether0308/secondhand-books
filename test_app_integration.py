"""使用暫存資料驗證新版網站功能。"""

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import market
import market_extensions as service
import app_test_support

from test_app import fake_demo


AVAILABLE = all(
    importlib.util.find_spec(name) is not None
    for name in ("streamlit", "pandas", "altair")
)


@unittest.skipIf(not AVAILABLE, "未安裝 Streamlit、pandas 或 Altair")
class IntegrationTests(unittest.TestCase):
    def setUp(self):
        from streamlit.testing.v1 import AppTest

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)
        self.db = self.root / "market.db"
        fake_demo(self.root / "books.db")

        root_patch = patch.object(app_test_support, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)

        env = patch.dict(os.environ, {"BOOK_MARKET_ADMIN": "admin01"})
        env.start()
        self.addCleanup(env.stop)

        service.initialize(self.db, self.root / "books.db")

        self.seller = market.register(
            self.db, "seller", "examplepass01", "甲", "資訊", 1
        )

        self.buyer = market.register(
            self.db, "buyer", "examplepass02", "乙", "資訊", 1
        )

        self.admin = market.register(
            self.db, "admin01", "examplepass03", "管理員", "資訊", 1
        )

        self.lid = market.publish(
            self.db, self.seller, "9780306406157",
            "測試書籍", "測試作者", "資訊", 500, 200, "全新",
            "圖書館", "中午", "測試聯絡方式",
        )

        self.AppTest = AppTest

    def check(self, app):
        self.assertEqual(
            len(app.exception), 0,
            [str(x) for x in app.exception],
        )

    def app(self, uid):
        app = self.AppTest.from_string(
            "import app_test_support\napp_test_support.render()",
            default_timeout=15,
        )

        app.run()
        self.check(app)
        app.radio(key="mode").set_value("校園交易").run()
        app.session_state["uid"] = uid
        app.run()
        self.check(app)
        return app

    def navigate(self, app, group, page):
        app.radio(key="group").set_value(group).run()
        app.radio(key="page_" + group).set_value(page).run()
        self.check(app)

    def click(self, app, label):
        button = next(x for x in app.button if x.label == label)
        button.click().run()
        self.check(app)

    def test_grouped_page(self):
        app = self.app(self.buyer)
        self.navigate(app, "購書", "預算最佳化")

        app.toggle[0].set_value(True).run()
        self.check(app)

        self.assertTrue(
            any("兩種購書模型" in x.value for x in app.subheader)
        )

        self.click(app, "用窮舉法驗證")

        self.assertTrue(
            any("窮舉" in x.value for x in app.success)
        )

    def test_admin_visibility(self):
        buyer = self.app(self.buyer)
        self.assertNotIn("管理", buyer.radio(key="group").options)

        admin = self.app(self.admin)
        self.assertIn("管理", admin.radio(key="group").options)
        self.navigate(admin, "管理", "書目與課程匯入")

    def test_price_change(self):
        app = self.app(self.buyer)
        self.click(app, "加入購物車")

        self.assertEqual(
            app.session_state["cart"][self.lid], 200
        )

        service.edit_listing(
            self.db, self.seller, self.lid, 250, "九成新",
            "圖書館", "中午", "測試聯絡方式",
        )

        self.navigate(app, "交易", "購物車")

        self.assertFalse(
            any(x.label == "確認送出訂單" for x in app.button)
        )

        self.click(app, "接受最新價格")

        self.assertEqual(
            app.session_state["cart"][self.lid], 250
        )

        self.assertEqual(
            market.query(self.db, "SELECT * FROM orders"), []
        )

    def test_edit_listing(self):
        app = self.app(self.seller)
        self.navigate(app, "交易", "我的交易")

        app.number_input(key="ep_" + self.lid).set_value(280)
        self.click(app, "儲存刊登修改")

        row = market.query(
            self.db,
            "SELECT price FROM listings WHERE listing_id=?",
            (self.lid,),
        )[0]

        self.assertEqual(row["price"], 280)

    def test_change_password(self):
        app = self.app(self.buyer)

        values = {
            "目前密碼": "examplepass02",
            "新密碼": "changedpass01",
            "再次輸入新密碼": "changedpass01",
        }

        for widget in app.text_input:
            if widget.label in values:
                widget.set_value(values[widget.label])

        self.click(app, "確認修改密碼")

        self.assertIsNone(
            market.login(self.db, "buyer", "examplepass02")
        )

        self.assertEqual(
            market.login(self.db, "buyer", "changedpass01"),
            self.buyer,
        )

    def test_hidden_incomplete_listing(self):
        market.publish(
            self.db, self.seller, "9780131103627",
            "未完成書籍", "作者", "資訊", 500, 100, "全新",
        )

        app = self.app(self.buyer)

        self.assertEqual(
            len([x for x in app.button if x.label == "加入購物車"]),
            1,
        )


if __name__ == "__main__":
    unittest.main()