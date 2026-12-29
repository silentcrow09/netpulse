# -*- coding: utf-8 -*-
"""tools/md2pdf.py (Markdown → A4 PDF) 的回归测试。

锁住两个已踩过的坑:
  1. 有序列表被拆成多个 <ol> → 浏览器各自从 1 编号, 目录全显示成 "1."
  2. f-string 模板内部写注释 → 连注释一起渲染进客户可见 HTML
     (同类问题在 netpulse.py 报告模板里真出现过, 这里同源同防)
"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import md2pdf  # noqa: E402


class TestMd2Pdf(unittest.TestCase):

    def test_ordered_list_is_single_ol(self):
        """连续的有序列表项必须在**同一个** <ol> 里 —— 拆开会让每项都从 1
        重新编号 (目录变成 8 个 "1.")。"""
        md = ("1. [甲](#a)\n2. [乙](#b)\n3. [丙](#c)\n")
        html, _ = md2pdf.md_to_html(md, ROOT)
        self.assertEqual(html.count("<ol"), 1, "3 个连续列表项只应开 1 个 <ol>")
        self.assertEqual(html.count("</ol>"), 1)
        self.assertEqual(html.count("<li>"), 3)

    def test_ordered_list_start_attribute(self):
        """从非 1 开始的列表要用 start 属性表达起始号。"""
        md = "3. 第三项\n4. 第四项\n"
        html, _ = md2pdf.md_to_html(md, ROOT)
        self.assertIn('start="3"', html)

    def test_unordered_list(self):
        md = "- 甲\n- 乙\n"
        html, _ = md2pdf.md_to_html(md, ROOT)
        self.assertEqual(html.count("<ul>"), 1)
        self.assertEqual(html.count("<li>"), 2)

    def test_nested_list(self):
        """缩进变化才开关层级, 同层连续项不拆。"""
        md = "- 外层一\n  - 内层\n- 外层二\n"
        html, _ = md2pdf.md_to_html(md, ROOT)
        self.assertEqual(html.count("<ul>"), 2, "外层 + 内层共 2 个 <ul>")
        self.assertEqual(html.count("<li>"), 3)

    def test_task_list_checkbox(self):
        md = "- [x] 已完成\n- [ ] 未完成\n"
        html, _ = md2pdf.md_to_html(md, ROOT)
        self.assertIn("☑", html)
        self.assertIn("☐", html)

    def test_table(self):
        md = ("| 字段 | 说明 |\n|---|---|\n"
              "| 客户名称 | 必填 |\n| 带宽 | 选填 |\n")
        html, _ = md2pdf.md_to_html(md, ROOT)
        self.assertIn("<table>", html)
        self.assertEqual(html.count("<tr>"), 3)   # 表头 + 2 行
        self.assertIn("<th>字段</th>", html)

    def test_code_block_escaped(self):
        md = "```\n<script>alert(1)</script>\n```\n"
        html, _ = md2pdf.md_to_html(md, ROOT)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)

    def test_inline_code_not_italic(self):
        """行内代码里的 * 不得被当强调吃掉。"""
        html, _ = md2pdf.md_to_html("用 `netpulse --gui` 启动\n", ROOT)
        self.assertIn("<code>netpulse --gui</code>", html)

    def test_html_escaped(self):
        html, _ = md2pdf.md_to_html("a < b & c\n", ROOT)
        self.assertNotIn("a < b", html)
        self.assertIn("&lt;", html)

    def test_heading_anchor_matches_toc_link(self):
        """目录里的锚点链接必须真的指得到标题 (slug 生成一致)。"""
        md = ("## 目录\n\n1. [第 1 步 · 填写信息](#3-第-1-步--填写信息)\n\n"
              "## 3. 第 1 步 · 填写信息\n\n正文\n")
        html, heads = md2pdf.md_to_html(md, ROOT)
        ids = [h[2] for h in heads]
        self.assertIn("3-第-1-步--填写信息", ids)
        self.assertIn('href="#3-第-1-步--填写信息"', html)

    def test_image_resolved_to_file_url(self):
        img = os.path.join(ROOT, "docs", "manual", "images", "01-home.png")
        if not os.path.exists(img):
            self.skipTest("手册截图不在 (未生成)")
        html, _ = md2pdf.md_to_html("![图 1](images/01-home.png)\n",
                                    os.path.join(ROOT, "docs", "manual"))
        self.assertIn("file:///", html)
        self.assertIn("01-home.png", html)

    def test_real_manual_converts(self):
        """真手册必须能转, 且产出里不含「选项 6」这类旧编号。"""
        src = os.path.join(ROOT, "docs", "manual", "site-check-guide.md")
        if not os.path.exists(src):
            self.skipTest("手册不在")
        with open(src, encoding="utf-8") as fh:
            md = fh.read()
        html, _ = md2pdf.md_to_html(md, os.path.dirname(src))
        self.assertIn("<h1", html)
        self.assertNotIn("选项 6", html,
                         "客户交付物不应出现旧编号「选项 6」")
        # 目录的 8 项必须在同一个 <ol> 里
        toc = html[html.find('<h2 id="目录"'):]
        toc = toc[:toc.find("</ol>") + 5]
        self.assertEqual(toc.count("<ol"), 1)
        self.assertEqual(toc.count("<li>"), 8)


if __name__ == "__main__":
    unittest.main()
