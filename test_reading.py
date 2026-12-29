import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import app_test_support,market,market_extensions,reading,pu_books

class ReadingTest(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.db=self.root/"market.db"
        from shutil import copyfile
        copyfile(Path(__file__).with_name("books.db"),self.root/"books.db")
        market_extensions.initialize(self.db,self.root/"books.db")
        self.a,self.b=[market.register(self.db,u,"examplepass01",u,"資訊工程學系",1) for u in ("reader1","reader2")]
        self.k=pu_books.DATA[0][0]

    def test_account(self):
        reading.update(self.db,self.a,self.k)
        reading.update(self.db,self.a,self.k,55)
        saved=reading.update(self.db,self.a,self.k)
        self.assertEqual(saved,{self.k:[2,55]})
        self.assertEqual(reading.load(self.db,self.b),{})
        self.assertEqual(reading.update(self.db,self.a,replace={}),{})
        data=reading.restore(json.dumps(saved),{self.k})
        self.assertEqual(reading.update(self.db,self.a,replace=data),saved)
        self.assertGreater(reading.weight(data[self.k]),1.1)
        for raw in ["[]","{}",'{"bad":[1,1]}',json.dumps({self.k:[-1,0]})]:
            with self.assertRaises(ValueError): reading.restore(raw,{self.k})

    def test_ui(self):
        from streamlit.testing.v1 import AppTest
        with patch.object(app_test_support,"ROOT",self.root):
            def login(user):
                a=AppTest.from_string("import app_test_support\napp_test_support.render()",default_timeout=20).run()
                a.radio(key="mode").set_value("校園交易").run()
                a.text_input(key="login_user").set_value(user)
                a.text_input(key="login_password").set_value("examplepass01")
                press(a,"登入平台")
                return a
            def press(a,label):
                next(b for b in a.button if b.label==label).click().run()
                self.assertFalse(a.exception)
            a=login("reader1")
            a.radio(key="page_購書").set_value("靜宜課綱用書").run()
            a.button(key="pu_"+self.k).click().run()
            self.assertFalse(a.exception)
            press(a,"登出")
            self.assertFalse(any(b.label=="清除紀錄" for b in login("reader2").button))
            a=login("reader1")
            self.assertTrue(any(b.label.startswith("Foundations") for b in a.button))
            press(a,"清除紀錄")
            self.assertEqual(reading.load(self.db,self.a),{})

