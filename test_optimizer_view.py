import unittest

from optimizer import Item, optimize
from optimizer_view import matrix_html, money


class OptimizerViewTests(unittest.TestCase):
    def setUp(self):
        self.items = [
            Item("1", "a", "A", 100, 60),
            Item("2", "b", "B", 200, 100),
            Item("3", "c", "C", 300, 120),
        ]

    def test_matrix(self):
        result = optimize(self.items, 500)
        markup = matrix_html(result)

        self.assertIn("<table", markup)
        self.assertIn("220", markup)
        self.assertIn("500 元", markup)
        self.assertIn("dp-path", markup)
        self.assertIn("dp-take", markup)
        self.assertEqual(markup.count("<td "), 24)

    def test_path(self):
        result = optimize(self.items, 500)
        markup = matrix_html(result)

        self.assertEqual(markup.count(' dp-path"'), 4)

    def test_empty(self):
        result = optimize([], 0)
        markup = matrix_html(result)

        self.assertIn("初始狀態", markup)
        self.assertEqual(markup.count("<td "), 1)

    def test_escape_title(self):
        item = Item(
            "1",
            "a",
            "<script>alert(1)</script>",
            100,
            60,
        )

        markup = matrix_html(optimize([item], 100))

        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt;", markup)

    def test_hidden_matrix(self):
        result = optimize(
            self.items,
            500,
            show_matrix=False,
        )

        markup = matrix_html(result)

        self.assertNotIn("<table", markup)
        self.assertIn("逐輪計算", markup)

    def test_money(self):
        self.assertEqual(money(12345), "NT$ 12,345")


if __name__ == "__main__":
    unittest.main()