"""Render PROJECT_DOCUMENTATION.md to docs/PROJECT_DOCUMENTATION.html and .pdf.

Uses a CommonMark parser (markdown-it) so the output matches how GitHub renders the file.

    pip install markdown-it-py mdit-py-plugins playwright
    python scripts/export_docs.py
"""
import re
from pathlib import Path

from markdown_it import MarkdownIt
from mdit_py_plugins.anchors import anchors_plugin
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "PROJECT_DOCUMENTATION.md"
OUT = ROOT / "docs"

CSS = """
:root { --ink:#0f172a; --muted:#475569; --line:#e2e8f0; --brand:#be123c; --soft:#fff1f2; --code:#f8fafc; }
* { box-sizing: border-box; }
body { margin:0; background:#fff; color:var(--ink); font:15px/1.6 "Segoe UI", system-ui, -apple-system, Roboto, sans-serif; }
main { max-width: 900px; margin: 0 auto; padding: 48px 24px 80px; }
h1 { font-size: 2.1rem; line-height:1.2; margin: 0 0 .25rem; color: var(--brand); letter-spacing:-.02em; }
h2 { font-size: 1.5rem; margin: 2.6rem 0 .8rem; padding-bottom:.35rem; border-bottom: 2px solid var(--soft); break-after: avoid; }
h3 { font-size: 1.2rem; margin: 2rem 0 .6rem; color: var(--brand); break-after: avoid; }
h4 { font-size: 1.05rem; margin: 1.6rem 0 .5rem; break-after: avoid; }
p, li { color: var(--ink); }
a { color: var(--brand); text-decoration: none; }
a:hover { text-decoration: underline; }
hr { border: 0; border-top: 1px solid var(--line); margin: 2rem 0; }
code { font: .86em/1.4 Consolas, "Cascadia Mono", ui-monospace, monospace; background: var(--code); border: 1px solid var(--line); border-radius: 4px; padding: .05em .35em; }
pre { background: #0f172a; color: #e2e8f0; border-radius: 10px; padding: 14px 16px; overflow-x: auto; font-size: 12.5px; line-height: 1.45; break-inside: avoid; }
pre code { background: none; border: 0; padding: 0; color: inherit; font-size: inherit; }
table { width: 100%; border-collapse: collapse; margin: .8rem 0 1.2rem; font-size: .9em; break-inside: auto; }
.table-wrap { overflow-x: auto; }
th, td { border: 1px solid var(--line); padding: 6px 9px; text-align: left; vertical-align: top; }
th { background: #f8fafc; font-weight: 600; }
tr { break-inside: avoid; }
blockquote { margin: 1rem 0; padding: .6rem 1rem; background: var(--soft); border-left: 4px solid var(--brand); border-radius: 0 8px 8px 0; color: var(--ink); }
blockquote p { margin: .2rem 0; }
@media print {
  main { max-width: none; padding: 0; }
  body { font-size: 11pt; }
  h2 { break-before: page; }
  h2:first-of-type { break-before: avoid; }
  a { color: var(--ink); }
  pre { white-space: pre-wrap; }
}
"""


def github_slug(value, separator="-"):
    """Same anchors as GitHub, so the Markdown TOC links work in the HTML/PDF too."""
    value = re.sub(r"[^\w\- ]", "", value.strip().lower())
    return value.replace(" ", separator)


def main():
    text = SRC.read_text(encoding="utf-8")
    md = MarkdownIt("commonmark", {"html": False}).enable("table").use(
        anchors_plugin, min_level=1, max_level=4, slug_func=github_slug)
    body = md.render(text)
    body = body.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LifeLink - Project Documentation</title><style>{CSS}</style></head>
<body><main>{body}</main></body></html>"""
    OUT.mkdir(exist_ok=True)
    html_path = OUT / "PROJECT_DOCUMENTATION.html"
    html_path.write_text(html, encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page()
        page.goto(html_path.as_uri())
        page.pdf(path=str(OUT / "PROJECT_DOCUMENTATION.pdf"), format="A4", print_background=True,
                 margin={"top": "18mm", "bottom": "18mm", "left": "16mm", "right": "16mm"},
                 display_header_footer=True, header_template="<span></span>",
                 footer_template='<div style="width:100%;font-size:8px;color:#64748b;text-align:center">'
                                 'LifeLink · Project Documentation · page <span class="pageNumber"></span> / <span class="totalPages"></span></div>')
        browser.close()
    print("wrote", html_path, "and", OUT / "PROJECT_DOCUMENTATION.pdf")


if __name__ == "__main__":
    main()
