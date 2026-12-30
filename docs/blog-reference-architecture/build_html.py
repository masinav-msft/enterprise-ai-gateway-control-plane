"""Build blog.html (self-contained preview with embedded images) from blog.md for pasting into the Tech Community editor.

Copy the rendered page from a browser and paste it into the Tech Community editor: headings, tables,
code and images are kept. Alternatively upload images/*.png manually and paste blog.md section by section.
"""
import base64
import re
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
md = (HERE / "blog.md").read_text(encoding="utf-8")
body = markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])


def embed(m):
    src = m.group(1)
    data = base64.b64encode((HERE / src).read_bytes()).decode()
    return f'src="data:image/png;base64,{data}"'


body = re.sub(r'src="(images/[^"]+\.png)"', embed, body)
html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Blog preview</title>
<style>
body{{font-family:"Segoe UI",Arial,sans-serif;max-width:960px;margin:40px auto;line-height:1.55;color:#1b1b1f;padding:0 20px}}
table{{border-collapse:collapse;margin:12px 0}} th,td{{border:1px solid #d0d7de;padding:6px 10px;vertical-align:top}} th{{background:#f3f5f8}}
img{{max-width:100%;border:1px solid #d0d7de;border-radius:6px;margin:8px 0}}
pre{{background:#f6f8fa;padding:12px;overflow:auto;border-radius:6px}} code{{font-family:Consolas,monospace;font-size:13px}}
blockquote{{border-left:4px solid #0078d4;margin:12px 0;padding:4px 14px;background:#f3f8fd}}
</style></head><body>{body}</body></html>"""
(HERE / "blog.html").write_text(html, encoding="utf-8")
print("wrote blog.html", round(len(html) / 1e6, 1), "MB")
