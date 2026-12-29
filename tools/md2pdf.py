# -*- coding: utf-8 -*-
"""Markdown → A4 PDF (离线, 无第三方 markdown 依赖)。

用法:
    python3 tools/md2pdf.py docs/manual/site-check-guide.md [输出路径]

实现: 自写极简 Markdown 子集渲染 (标题/段落/列表/表格/代码/引用/图片/粗斜体/
分隔线) → 带打印样式的 HTML → 无头 Chrome 打印 A4 PDF。

为什么不用 pandoc: 本机没装; 为什么不用 python-markdown: 没装且系统无 pip
(v1.29.0 Linux 移植约定: 系统无 pip/venv)。子集渲染覆盖本手册用到的全部语法。

图片: 相对路径按 md 文件所在目录解析, 转成 file:// 绝对 URL (Chrome 打印时
才加载得到), 并加 max-height 约束避免图片撑破页面。
"""
import html as _html
import os
import re
import shutil
import subprocess
import sys
import tempfile

# ── 打印样式 (A4 · 浅色 · 适合装维打印后随身携带) ──
CSS = """
@page { size: A4; margin: 16mm 15mm; }
:root {
  --text: #1a2230; --dim: #5b6472; --mute: #8a94a3;
  --rule: #d8dde5; --soft: #f6f7f9; --navy: #0a3b6e; --link: #12508f;
}
* { box-sizing: border-box; }
body {
  font-family: "Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei",
               "PingFang SC", "WenQuanYi Zen Hei", sans-serif;
  color: var(--text); font-size: 10.5pt; line-height: 1.75;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
  margin: 0;
}
h1 { font-size: 21pt; font-weight: 800; letter-spacing: .3px;
     margin: 0 0 6pt; padding-bottom: 8pt; border-bottom: 2.5px solid var(--navy); }
h2 { font-size: 14pt; font-weight: 800; color: var(--navy);
     margin: 13pt 0 6pt; padding-left: 9pt; border-left: 4px solid var(--navy);
     break-after: avoid; }
h3 { font-size: 11.8pt; font-weight: 700; color: var(--text);
     margin: 13pt 0 5pt; break-after: avoid; }
p { margin: 0 0 8pt; }
ul, ol { margin: 0 0 9pt; padding-left: 20pt; }
li { margin: 2.5pt 0; }
strong { font-weight: 700; }
em { font-style: italic; }
a { color: var(--link); text-decoration: none; }
code { font-family: "DejaVu Sans Mono", "Cascadia Mono", Consolas, monospace;
       font-size: 9pt; background: var(--soft); border: 1px solid var(--rule);
       border-radius: 3px; padding: 1px 4px; }
pre { background: var(--soft); border: 1px solid var(--rule); border-radius: 5px;
      padding: 9pt 11pt; overflow-x: hidden; break-inside: avoid;
      font-size: 9pt; line-height: 1.55; }
pre code { background: none; border: none; padding: 0; font-size: 9pt; }
blockquote { margin: 0 0 9pt; padding: 8pt 11pt; background: var(--soft);
             border-left: 3px solid var(--rule); color: var(--dim);
             break-inside: avoid; }
blockquote p:last-child { margin-bottom: 0; }
table { width: 100%; border-collapse: collapse; margin: 0 0 11pt;
        font-size: 9.6pt; break-inside: avoid; }
th, td { border: 1px solid var(--rule); padding: 4pt 6pt; text-align: left;
         vertical-align: top; }
th { background: var(--soft); font-weight: 700; }
tr:nth-child(even) td { background: #fbfcfd; }
hr { border: none; border-top: 1px solid var(--rule); margin: 14pt 0; }
img { max-width: 100%; max-height: 72mm; display: block; margin: 5pt auto 2pt;
      border: 1px solid var(--rule); border-radius: 4px; break-inside: avoid;
      break-after: avoid; }
img[alt="填写信息"] { max-height: 86mm; }
img[alt="自动诊断进度"],
img[alt="机房核对"] { max-height: 76mm; }
.pb { break-after: page; height: 0; margin: 0; }
/* 图注: Markdown 里紧跟图片的斜体行 */
p > em:only-child { display: block; text-align: center; color: var(--mute);
                    font-size: 9pt; margin: 0 0 12pt; }
blockquote > p:first-child strong:first-child { color: var(--navy); }
/* 目录: 「## 目录」下的一串链接 */
h2#目录 + ul { list-style: none; padding-left: 0; }
h2#目录 + ul li { margin: 3.5pt 0; font-weight: 600; }
@media print {
  a[href^="http"]::after { content: ""; }
}
"""

_TAG_RE = re.compile(r"<[^>]+>")


def _inline(text):
    """行内 Markdown → HTML。先抽出代码片段占位, 避免其中的 * _ 被当强调。"""
    codes = []

    def _stash(m):
        codes.append(_html.escape(m.group(1)))
        return "\x00CODE%d\x00" % (len(codes) - 1)

    text = re.sub(r"`([^`]+)`", _stash, text)
    text = _html.escape(text)
    text = re.sub(r"\*\*\*(.+?)\*\*\*", r"<strong><em>\1</em></strong>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    for i, c in enumerate(codes):
        text = text.replace("\x00CODE%d\x00" % i, "<code>%s</code>" % c)
    return text


def _slug(text):
    """标题锚点: 与目录里的链接一致 (中文原样保留)。"""
    s = _TAG_RE.sub("", text).strip().lower()
    s = re.sub(r"[^\w\u4e00-\u9fff\- ]", "", s)
    return s.replace(" ", "-")


def md_to_html(md, base_dir):
    """Markdown 子集 → HTML。返回 (html_body, headings)。"""
    lines = md.split("\n")
    out = []
    headings = []
    i = 0
    n = len(lines)
    in_code = False
    code_buf = []
    list_stack = []          # [(tag, counter)]
    para = []

    def flush_para():
        if para:
            out.append("<p>%s</p>" % _inline(" ".join(para).strip()))
            para.clear()

    def close_lists(to_depth=0):
        while len(list_stack) > to_depth:
            tag, _s, _i = list_stack.pop()
            out.append("</%s>" % tag)

    while i < n:
        ln = lines[i]
        # 代码块
        if ln.strip().startswith("```"):
            if in_code:
                out.append("<pre><code>%s</code></pre>"
                           % _html.escape("\n".join(code_buf)))
                code_buf = []
                in_code = False
            else:
                flush_para()
                close_lists()
                in_code = True
            i += 1
            continue
        if in_code:
            code_buf.append(ln)
            i += 1
            continue
        # 空行
        if not ln.strip():
            flush_para()
            close_lists()
            i += 1
            continue
        # 标题
        m = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if m:
            flush_para()
            close_lists()
            lvl = len(m.group(1))
            txt = m.group(2).strip()
            tid = _slug(txt)
            headings.append((lvl, txt, tid))
            out.append('<h%d id="%s">%s</h%d>'
                       % (lvl, tid, _inline(txt), lvl))
            i += 1
            continue
        # 显式分页符: <!-- pagebreak -->
        if ln.strip() == "<!-- pagebreak -->":
            flush_para()
            close_lists()
            out.append('<div class="pb"></div>')
            i += 1
            continue
        # 分隔线
        if re.match(r"^\s*([-*_])\s*\1\s*\1[\s\-\*_]*$", ln):
            flush_para()
            close_lists()
            out.append("<hr>")
            i += 1
            continue
        # 表格: | a | b |  + 分隔行
        if ln.strip().startswith("|") and i + 1 < n and \
                re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            flush_para()
            close_lists()
            hdr = [c.strip() for c in ln.strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in
                             lines[i].strip().strip("|").split("|")])
                i += 1
            out.append("<table><thead><tr>")
            for c in hdr:
                out.append("<th>%s</th>" % _inline(c))
            out.append("</tr></thead><tbody>")
            for r in rows:
                out.append("<tr>")
                for c in r:
                    out.append("<td>%s</td>" % _inline(c))
                out.append("</tr>")
            out.append("</tbody></table>")
            continue
        # 引用
        if ln.strip().startswith(">"):
            flush_para()
            close_lists()
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            sub = md_to_html("\n".join(buf), base_dir)[0]
            out.append("<blockquote>%s</blockquote>" % sub)
            continue
        # 列表 (含任务清单 - [ ] / - [x])
        m = re.match(r"^(\s*)([-*+]|\d+\.)\s+(.*)$", ln)
        if m:
            flush_para()
            indent = len(m.group(1))
            marker = m.group(2)
            body = m.group(3)
            ordered = bool(re.match(r"^\d", marker))
            # ⚠ 缩进**变化**才开关列表层, 不能按「绝对层数」判断 ——
            # 否则同一层连续的 <li> 会被当成新层: 每项都另起一个 <ol>,
            # 浏览器各自从 1 编号 (目录会全显示成 "1.")。
            if not list_stack:
                tag = "ol" if ordered else "ul"
                start = int(re.match(r"^(\d+)\.", marker).group(1)) \
                    if ordered else 1
                out.append("<%s%s>" % (tag, ' start="%d"' % start
                                       if ordered and start != 1 else ""))
                list_stack.append((tag, start, indent))
            else:
                cur_tag, _cur_start, cur_indent = list_stack[-1]
                if indent > cur_indent:
                    # 进入子列表: 开新层
                    tag = "ol" if ordered else "ul"
                    out.append("<%s>" % tag)
                    list_stack.append((tag, 1, indent))
                elif indent < cur_indent:
                    # 回退: 关到匹配的层
                    while len(list_stack) > 1 and \
                            list_stack[-1][2] > indent:
                        t, _s, _i = list_stack.pop()
                        out.append("</%s>" % t)
                    cur_tag = list_stack[-1][0]
                    if ordered != (cur_tag == "ol"):
                        t, _s, _i = list_stack.pop()
                        out.append("</%s>" % t)
                        tag = "ol" if ordered else "ul"
                        out.append("<%s>" % tag)
                        list_stack.append((tag, 1, indent))
                elif ordered != (cur_tag == "ol"):
                    # 同层但类型变了 (ol ↔ ul): 关旧开新
                    t, _s, _i = list_stack.pop()
                    out.append("</%s>" % t)
                    tag = "ol" if ordered else "ul"
                    out.append("<%s>" % tag)
                    list_stack.append((tag, 1, indent))
            # 任务清单
            tm = re.match(r"^\[([ xX])\]\s*(.*)$", body)
            if tm:
                checked = tm.group(1).lower() == "x"
                box = "☑" if checked else "☐"
                out.append("<li>%s %s</li>"
                           % (box, _inline(tm.group(2))))
            else:
                out.append("<li>%s</li>" % _inline(body))
            i += 1
            continue
        # 图片 (独占一行)
        m = re.match(r"^\s*!\[([^\]]*)\]\(([^)]+)\)\s*$", ln)
        if m:
            flush_para()
            close_lists()
            alt, src = m.group(1), m.group(2)
            path = src if os.path.isabs(src) else os.path.join(base_dir, src)
            url = "file:///" + os.path.abspath(path).replace("\\", "/")
            if not os.path.exists(path):
                url = ""
            out.append('<img src="%s" alt="%s">' % (url, _html.escape(alt)))
            i += 1
            continue
        # 普通段落
        para.append(ln.strip())
        i += 1

    flush_para()
    close_lists()
    if in_code and code_buf:
        out.append("<pre><code>%s</code></pre>"
                   % _html.escape("\n".join(code_buf)))
    return "\n".join(out), headings


def md_to_pdf(md_path, pdf_path=None):
    md_path = os.path.abspath(md_path)
    base = os.path.dirname(md_path)
    if pdf_path is None:
        pdf_path = os.path.splitext(md_path)[0] + ".pdf"
    pdf_path = os.path.abspath(pdf_path)
    md = open(md_path, encoding="utf-8").read()
    body, _heads = md_to_html(md, base)
    html = ("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n"
            "<meta charset=\"utf-8\">\n"
            "<title>%s</title>\n<style>%s</style>\n</head>\n<body>\n%s\n"
            "</body>\n</html>\n"
            % (_html.escape(os.path.basename(md_path)), CSS, body))
    tmp_dir = tempfile.mkdtemp(prefix="md2pdf_")
    tmp_html = os.path.join(tmp_dir, "doc.html")
    open(tmp_html, "w", encoding="utf-8").write(html)
    chrome = _find_chrome()
    if not chrome:
        raise RuntimeError("未找到 Chrome/Edge, 无法打印 PDF")
    prof = os.path.join(tmp_dir, "profile")
    cmd = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
           "--no-pdf-header-footer", "--no-first-run",
           "--no-default-browser-check", "--no-proxy-server",
           "--disable-crash-reporter", "--disable-breakpad",
           "--disable-extensions", "--disable-background-networking",
           "--disable-component-update", "--disable-sync",
           "--user-data-dir=" + prof, "--print-to-pdf=" + pdf_path,
           "file:///" + tmp_html.replace("\\", "/")]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if not os.path.exists(pdf_path):
        raise RuntimeError("PDF 生成失败: %s"
                           % ((r.stderr or "")[-400:] or "未知错误"))
    shutil.rmtree(tmp_dir, ignore_errors=True)
    return pdf_path


def _find_chrome():
    for exe in ("google-chrome", "google-chrome-stable", "chromium",
                "chromium-browser", "microsoft-edge", "msedge"):
        p = shutil.which(exe)
        if p:
            return p
    for p in ("/usr/bin/google-chrome", "/usr/bin/chromium",
              "/opt/google/chrome/chrome"):
        if os.path.exists(p):
            return p
    return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    src = sys.argv[1]
    out = md_to_pdf(src, sys.argv[2] if len(sys.argv) > 2 else None)
    print("✓ %s (%.1f KB)"
          % (out, os.path.getsize(out) / 1024.0))
