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

    def test_pagebreak_marker(self):
        html, _ = md2pdf.md_to_html("第一段\n\n<!-- pagebreak -->\n\n第二段\n", ROOT)
        self.assertIn('<div class="pb"></div>', html)
        self.assertNotIn("&lt;!--", html)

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
        img = os.path.join(ROOT, "docs", "manual", "images", "02-site-fill.png")
        if not os.path.exists(img):
            self.skipTest("手册截图不在 (未生成)")
        html, _ = md2pdf.md_to_html("![图 1](images/02-site-fill.png)\n",
                                    os.path.join(ROOT, "docs", "manual"))
        self.assertIn("file:///", html)
        self.assertIn("02-site-fill.png", html)

    def test_real_manual_converts(self):
        """真手册: 只面向 Windows 装维速查 (去 Linux 说明/旧编号, 截图都存在)。"""
        src = os.path.join(ROOT, "docs", "manual", "site-check-guide.md")
        if not os.path.exists(src):
            self.skipTest("手册不在")
        with open(src, encoding="utf-8") as fh:
            md = fh.read()
        html, _ = md2pdf.md_to_html(md, os.path.dirname(src))
        self.assertIn("<h1", html)
        for bad in ("选项 6", "Linux", "linux", "NETPULSE_CHROME_OZONE",
                    "XWayland", "/media/", "Wayland"):
            self.assertNotIn(bad, md, "Windows 装维手册不应出现: %s" % bad)
        # 篇幅收敛: 正文字符数远短于旧版 (旧版 > 8000 字符)
        plain = re.sub(r"\s+", "", re.sub(r"!\[[^\]]*\]\([^)]+\)", "", md))
        self.assertLess(len(plain), 3200, "装维速查手册应保持简短")
        # 引用的截图全部真实存在
        imgs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", md)
        self.assertGreaterEqual(len(imgs), 4)   # 四个步骤各至少一张真实截图
        for rel in imgs:
            self.assertTrue(os.path.exists(os.path.join(os.path.dirname(src), rel)),
                            "缺少截图: %s" % rel)


if __name__ == "__main__":
    unittest.main()
