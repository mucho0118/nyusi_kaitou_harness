"""Local HTML/MathML to PDF via an existing Chromium-family browser.
No JavaScript, remote fonts, external assets, API calls, or browser profile reuse.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from html import escape
import re
from xml.etree.ElementTree import tostring

from latex2mathml.converter import convert_to_element

def find_browser():
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable",
                 "chrome", "msedge", "microsoft-edge", "microsoft-edge-stable"):
        path = shutil.which(name)
        if path:
            return path
    candidates = [
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
        Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if os.environ.get(key):
            root = Path(os.environ[key])
            candidates += [root / "Google/Chrome/Application/chrome.exe",
                           root / "Microsoft/Edge/Application/msedge.exe"]
    return next((str(p) for p in candidates if p.is_file()), None)

def rich_html(value, mathsafe):
    from app import ValidationError
    parts = re.split(r"(\$\$[^$]*\$\$|\$[^$]*\$)", value)
    out = []
    for i, part in enumerate(parts):
        if i % 2:
            display = part.startswith("$$")
            n = 2 if display else 1
            expr = mathsafe(part[n:-n])
            try:
                tree = convert_to_element(expr, display="block" if display else "inline")
                # Reject visibly unconverted commands instead of silently omitting math.
                if any(re.search(r"\\[A-Za-z]+", s) for s in tree.itertext()):
                    raise ValueError("unconverted command")
                # The bundled converter represents symbols as XML numeric references.
                # Decode only numeric references before serializing/escaping the tree.
                def symbols(value):
                    return re.sub(r"&#x([0-9A-Fa-f]+);", lambda m: chr(int(m[1], 16)), value)
                for node in tree.iter():
                    if node.text:node.text=symbols(node.text)
                    if node.tail:node.tail=symbols(node.tail)
                    for key, value in node.attrib.items():node.set(key,symbols(value))
                out.append(tostring(tree, encoding="unicode", short_empty_elements=False))
            except Exception as e:
                raise ValidationError("ブラウザ数式変換に失敗しました。数式を確認し、必要なら短い標準数式へ分割してください。") from e
        else:
            if "$" in part:
                raise ValidationError("数式の $ の対応を確認してください。")
            out.append(escape(part).replace("\r", "").replace("\n", "<br>\n"))
    return "".join(out)

def document_html(payload, approved=False):
    from app import parse_solution, mathsafe, ValidationError
    school, faculty, subject, exam_date, mode, items = parse_solution(payload)
    if approved and any(x["review_note"] for x in items):
        raise ValidationError("要確認事項を解消してから確定してください。")
    heading = "　".join(v for v in (school, faculty, subject, "解答" if mode == "answers" else "解答・解説") if v)
    out = ['<!doctype html><html lang="ja"><head><meta charset="utf-8">',
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
           '<title>' + escape(heading) + '</title>',
           """<style>
@page { size: A4; margin: 22mm; @bottom-center { content: counter(page); color: #333; font-size: 10pt; } }
body { font-family: "Hiragino Mincho ProN", "Yu Mincho", "Noto Serif CJK JP", "Noto Sans CJK JP", serif; font-size: 11pt; line-height: 1.65; color: #111; }
header { text-align: center; margin-bottom: 8mm; break-inside: avoid; }
h1 { font-size: 17pt; line-height: 1.35; margin: 0 0 4mm; }
h2 { font-size: 15pt; margin: 5mm 0 2mm; break-after: avoid; }
h3 { font-size: 12pt; margin: 3mm 0 1mm; break-after: avoid; }
p { margin: 1mm 0; overflow-wrap: anywhere; orphans: 2; widows: 2; }
math { font-family: "STIX Two Math", "Cambria Math", "Latin Modern Math", "DejaVu Math TeX Gyre", "STIXGeneral", serif; }
math[display="block"] { margin: 3mm 0; break-inside: avoid; }
.notice { text-align: center; font-weight: bold; border: 1px solid #888; padding: 2mm; margin-bottom: 4mm; }
.label { font-weight: bold; }
</style></head><body>""",
           "<header><h1>" + escape(heading) + "</h1><div>チューター</div>"]
    if exam_date:
        out.append("<div>" + escape(exam_date) + "</div>")
    out.append("</header>")
    if not approved:
        out.append('<div class="notice">未確認・提出不可（確認用）</div>')
    previous = None
    for item in items:
        if item["group"] != previous and item["group"]:
            out.append("<h2>" + escape(item["group"]) + "</h2>")
        previous = item["group"]
        if mode == "answers":
            out.append('<p><span class="label">' + escape(item["number"]) + "</span>　" + rich_html(item["answer"], mathsafe) + "</p>")
        else:
            out.append("<h3>" + escape(item["number"]) + "</h3>")
            if mode == "detailed" and item["question"]:
                out.append("<p>" + rich_html(item["question"], mathsafe) + "</p>")
            if item["explanation"]:
                out.append('<p><span class="label">【解説】</span> ' + rich_html(item["explanation"], mathsafe) + "</p>")
            out.append('<p><span class="label">【解答】</span> ' + rich_html(item["answer"], mathsafe) + "</p>")
        if item["review_note"]:
            out.append('<p><span class="label">要確認：</span>' + escape(item["review_note"]).replace("\n", "<br>") + "</p>")
    return "\n".join(out + ["</body></html>"])

def render_html_pdf(html):
    from app import ValidationError
    browser = find_browser()
    if not browser:
        raise ValidationError("Chrome/Edge/Chromiumが見つかりません。LaTeXまたは対応ブラウザを使えるAIの実行環境が必要です。")
    with tempfile.TemporaryDirectory(prefix="answer-browser-") as folder:
        root = Path(folder)
        src, pdf = root / "answer.html", root / "answer.pdf"
        src.write_text(html, encoding="utf-8")
        args = [browser, "--headless=new", "--disable-gpu", "--disable-extensions",
                "--disable-background-networking", "--disable-sync", "--disable-component-update",
                "--no-first-run", "--no-default-browser-check", "--metrics-recording-only",
                "--no-pdf-header-footer", "--user-data-dir=" + str(root / "profile"),
                "--print-to-pdf=" + str(pdf), src.as_uri()]
        try:
            result = subprocess.run(args, cwd=folder, capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ValidationError("ブラウザのPDF生成が実行できません。AIの実行環境・権限を確認してください。") from e
        if result.returncode or not pdf.is_file():
            raise ValidationError("ブラウザによるPDF生成に失敗しました。AIの実行環境・権限を確認してください。")
        data = pdf.read_bytes()
        if not data.startswith(b"%PDF-"):
            raise ValidationError("生成されたファイルがPDFではありません。")
        return data
