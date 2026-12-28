"""Local-only answer-sheet prototype. No AI or network calls."""
import json, os, re, shutil, subprocess, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import date

class ValidationError(ValueError): pass
ROOT=Path(__file__).resolve().parent
MAX_BYTES=300_000
ESC={'\\':r'\textbackslash{}','{':r'\{','}':r'\}','#':r'\#','%':r'\%','&':r'\&','_':r'\_','$':r'\$','^':r'\textasciicircum{}','~':r'\textasciitilde{}'}
ALLOWED=set("frac dfrac tfrac sqrt binom cdot times div pm mp le leq ge geq ne neq approx equiv infty pi theta alpha beta gamma delta lambda mu sigma omega sin cos tan log ln lim sum prod int left right text mathrm mathbf mathit operatorname overline underline vec angle triangle circ degree ldots cdots dots quad qquad colon mid parallel perp in notin subset subseteq cup cap emptyset therefore because to rightarrow leftarrow implies iff longrightarrow partial nabla fbox boxed cases".split())-{"cases","fbox"}
ALLOWED.update("Re Im bar hat widehat widetilde tilde dot ddot varepsilon epsilon varphi phi rho tau eta zeta iota kappa nu xi upsilon chi psi Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega lvert rvert lVert rVert langle rangle vert Vert mathcal mathbb mathsf mathtt arctan arcsin arccos coth sinh cosh sec csc cot degree".split())
ALLOWED.discard("degree")  # use ^{\\circ} instead
def text(v, limit=16000, optional=False):
    if not isinstance(v,str) or len(v)>limit or (not optional and not v.strip()):
        raise ValidationError("空欄または長すぎる入力があります。")
    if any(ord(c)<32 and c not in "\n\t\r" for c in v): raise ValidationError("使用できない文字があります。")
    return v.strip()
def esc(v):
    return ''.join(ESC.get(c,c) for c in v).replace('\r','').replace('\n',r'\par '+"\n").replace('\t',' ')
def mathsafe(value):
    # Reject TeX control sequences outside the small math command allow-list.
    if not value.strip() or len(value)>2000 or any(c in value for c in ("%", "#", "&", "~", "\r", "\n", "^^", "$")):
        raise ValidationError("数式に対応外の文字が含まれています。")
    depth=0; i=0
    while i<len(value):
        c=value[i]
        if c=='\\':
            m=re.match(r"\\([A-Za-z]+|[,;:! {}|])",value[i:])
            if not m or (m[1].isalpha() and m[1] not in ALLOWED):
                raise ValidationError("対応外のLaTeX命令です。一般的な数式だけを使用してください。")
            i+=len(m[0])
            continue
        if c=="{": depth+=1
        if c=="}": depth-=1
        if depth<0 or depth>40: raise ValidationError("数式の括弧を確認してください。")
        i+=1
    if depth: raise ValidationError("数式の括弧を確認してください。")
    return value
def rich(v):
    # Prose is escaped. Only delimited, validated math is emitted as TeX.
    parts=re.split(r"(\$\$[^$]*\$\$|\$[^$]*\$)",v)
    out=[]
    for j,p in enumerate(parts):
        if j%2:
            delim=2 if p.startswith("$$") else 1
            expr=mathsafe(p[delim:-delim])
            out.append(r"\["+expr+r"\]" if delim==2 else "$"+expr+"$")
        else:
            if "$" in p: raise ValidationError("数式の $ の対応を確認してください。")
            out.append(esc(p))
    return "".join(out)
def parse_solution(value):
    if not isinstance(value,dict): raise ValidationError("JSON形式が不正です。")
    school=text(value.get("school"),120); faculty=text(value.get("faculty",""),80,optional=True)
    subject=text(value.get("subject"),40)
    mode=value.get("mode","explanation")
    if mode not in ("answers","explanation","detailed"): raise ValidationError("出力形式を確認してください。")
    exam_date=text(value.get("exam_date",""),10,optional=True)
    if exam_date:
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",exam_date): raise ValueError
            d=date.fromisoformat(exam_date)
            exam_date=f"{d.year}年{d.month}月{d.day}日"
        except ValueError: raise ValidationError("試験日を確認してください。")
    items=value.get("answers")
    if not isinstance(items,list) or not 1<=len(items)<=100: raise ValidationError("解答は1〜100件です。")
    result=[]; seen=set(); groups=set(); previous=None
    for x in items:
        if not isinstance(x,dict): raise ValidationError("解答の形式が不正です。")
        n=text(x.get("number"),80); g=text(x.get("group",""),120,optional=True)
        if (g,n) in seen: raise ValidationError("同じ大問内で問題番号が重複しています。")
        if g!=previous and g in groups: raise ValidationError("同じ大問の設問を続けて並べてください。")
        groups.add(g);previous=g;seen.add((g,n))
        result.append(dict(group=g,number=n,question=text(x.get("question",""),optional=True),answer=text(x.get("answer")),explanation=text(x.get("explanation"),optional=True),review_note=text(x.get("review_note",""),4000,optional=True)))
    return school,faculty,subject,exam_date,mode,result
def document(payload, approved=False):
    school,faculty,subject,exam_date,mode,items=parse_solution(payload)
    if approved and any(x["review_note"] for x in items): raise ValidationError("要確認事項を解消してから確定してください。")
    heading="　".join(v for v in (school,faculty,subject,"解答" if mode=="answers" else "解答・解説") if v)
    out=[r"\documentclass[uplatex,dvipdfmx,a4paper,11pt]{jsarticle}",r"\usepackage[margin=22mm]{geometry}",r"\usepackage{amsmath,amssymb}",r"\setlength{\parindent}{0pt}",r"\setlength{\parskip}{3pt}",r"\begin{document}",r"\begin{center}",r"{\LARGE\bfseries "+esc(heading)+r"\par}",r"\vspace{4mm}",r"チューター\par",r"\vspace{2mm}"]
    if exam_date:out.append(esc(exam_date)+r"\par")
    out.extend([r"\end{center}",r"\vspace{5mm}"])
    if not approved: out.append(r"\begin{center}\textbf{未確認・提出不可（確認用）}\end{center}")
    previous=None
    for x in items:
        if x["group"]!=previous and x["group"]:
            out.append(r"\section*{"+esc(x["group"])+"}")
        previous=x["group"]
        if mode=="answers":
            out.append(r"\noindent\textbf{"+esc(x["number"])+r"}\quad "+rich(x["answer"])+r"\par")
        else:
            out.append(r"\subsection*{"+esc(x["number"])+"}")
            if mode=="detailed" and x["question"]:
                out.append(rich(x["question"])+r"\par")
            if x["explanation"]:
                out.append(r"\textbf{【解説】} "+rich(x["explanation"])+r"\par")
            out.append(r"\textbf{【解答】} "+rich(x["answer"])+r"\par")
        if x["review_note"]: out.append(r"\par\textbf{要確認：} "+esc(x["review_note"]))
    out.append(r"\end{document}")
    return "\n".join(out)
def render_pdf(tex):
    compiler=shutil.which("uplatex")
    converter=shutil.which("dvipdfmx")
    if not compiler or not converter: raise ValidationError("upLaTeX / dvipdfmx が見つかりません。TeX Liveをインストールしてください。")
    with tempfile.TemporaryDirectory(prefix="answer-tex-") as d:
        Path(d,"answer.tex").write_text(tex,encoding="utf-8")
        env=dict(os.environ,openin_any="p",openout_any="p")
        try: p=subprocess.run([compiler,"-no-shell-escape","-interaction=nonstopmode","-halt-on-error","answer.tex"],cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=45)
        except subprocess.TimeoutExpired: raise ValidationError("PDF生成がタイムアウトしました。数式や解答の長さを確認してください。")
        if p.returncode: raise ValidationError("PDF生成に失敗しました。数式の括弧・命令を確認してください。")
        try: p=subprocess.run([converter,"-o","answer.pdf","answer.dvi"],cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=45)
        except subprocess.TimeoutExpired: raise ValidationError("PDF変換がタイムアウトしました。")
        pdf=Path(d,"answer.pdf")
        if p.returncode or not pdf.exists(): raise ValidationError("PDF生成に失敗しました。数式の括弧・命令を確認してください。")
        return pdf.read_bytes()
# Common renderer selection: preserve LaTeX when available, otherwise use offline MathML + browser.
from browser_renderer import document_html, find_browser, render_html_pdf
def tex_status():
    kpse=shutil.which("kpsewhich")
    report={}
    for package in ("jsarticle.cls","geometry.sty","amsmath.sty","amssymb.sty"):
        try:report[package]=bool(kpse and subprocess.run([kpse,package],capture_output=True,timeout=5).returncode==0)
        except (OSError,subprocess.TimeoutExpired):report[package]=False
    return report
def tex_ready():
    return bool(shutil.which("uplatex") and shutil.which("dvipdfmx") and all(tex_status().values()))
def choose_renderer():
    if tex_ready():return "latex"
    if find_browser():return "browser"
    return None
def render_answer(payload, approved=False, renderer=None):
    renderer=renderer or choose_renderer()
    if renderer=="latex":
        source=document(payload,approved)
        return render_pdf(source),source,"tex","latex"
    if renderer=="browser":
        source=document_html(payload,approved)
        return render_html_pdf(source),source,"html","browser"
    raise ValidationError("PDF生成環境がありません。LaTeXまたは既存のChrome/Edge/Chromiumが必要です。")

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def valid_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}
    def send_bytes(self,data,mime,status=200,filename=None):
        self.send_response(status); self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store"); self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src blob: data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        if filename:self.send_header("Content-Disposition",f'inline; filename="{filename}"')
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if not self.valid_host():self.send_error(403);return
        if self.path!="/": self.send_error(404);return
        self.send_bytes((ROOT/"index.html").read_bytes(),"text/html; charset=utf-8")
    def do_POST(self):
        if not self.valid_host() or self.headers.get("Origin") not in {f"http://127.0.0.1:{self.server.server_port}",f"http://localhost:{self.server.server_port}"}:
            self.send_error(403);return
        if self.path not in ("/preview","/pdf","/tex"):self.send_error(404);return
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=MAX_BYTES: raise ValidationError("入力が大きすぎます。")
            payload=json.loads(self.rfile.read(n))
            approved=self.path!="/preview"
            if approved and (not isinstance(payload,dict) or payload.get("approved") is not True):raise ValidationError("講師による確認が必要です。")
            tex=document(payload,approved)
            if self.path=="/tex":self.send_bytes(tex.encode(),"application/x-tex",filename="answer.tex")
            else:self.send_bytes(render_answer(payload,approved)[0],"application/pdf",filename="answer.pdf")
        except (ValidationError,ValueError,TypeError) as e:
            self.send_bytes(str(e).encode("utf-8"),"text/plain; charset=utf-8",400)
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--port",type=int,default=8765);a=p.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",a.port),Handler)
    print(f"入試解答作成・試作版: http://127.0.0.1:{a.port}",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
