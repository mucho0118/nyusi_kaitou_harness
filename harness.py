"""Offline orchestration for exam answer generation; AI is supplied by the instructor."""
import argparse, hashlib, json, re, sys
from pathlib import Path
from datetime import date
from app import document, render_pdf, ValidationError

ROOT=Path(__file__).resolve().parent
class HarnessError(ValueError):pass
def write_json(path, data):
    if path.is_symlink():raise HarnessError("リンクされたファイルには書き込みません。")
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def read_json(path):
    if path.is_symlink() or not path.is_file():raise HarnessError(f"{path.name} が見つかりません。")
    if path.stat().st_size>300_000:raise HarnessError(f"{path.name} が大きすぎます。")
    try:return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError,UnicodeError):raise HarnessError(f"{path.name} のJSONを確認してください。")
def check_slug(slug):
    if not isinstance(slug,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}",slug):raise HarnessError("案件IDは英数字、ハイフン、アンダースコアのみ（1〜80文字）です。")
    return slug
def new_job(root,slug,school,faculty,subject,exam_date):
    slug=check_slug(slug)
    if not school.strip() or not subject.strip():raise HarnessError("大学名と科目は必須です。")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",exam_date):raise HarnessError("試験日は YYYY-MM-DD 形式です。")
    try:date.fromisoformat(exam_date)
    except ValueError:raise HarnessError("試験日が不正です。")
    root.mkdir(parents=True,exist_ok=True)
    if root.is_symlink():raise HarnessError("案件フォルダへのリンクは利用できません。")
    j=root/slug
    try:j.mkdir()
    except FileExistsError:raise HarnessError("同じ案件IDが存在します。別のIDを使用してください。")
    (j/"images").mkdir()
    write_json(j/"job.json",{"school":school.strip(),"faculty":faculty.strip(),"subject":subject.strip(),"exam_date":exam_date,"mode":"explanation"})
    write_json(j/"answers.json",{"answers":[]})
    return j
def payload(j):
    meta=read_json(j/"job.json");answer=read_json(j/"answers.json")
    if not isinstance(meta,dict) or not isinstance(answer,dict) or not isinstance(answer.get("answers"),list):raise HarnessError("案件情報または解答の形式が不正です。")
    return {k:meta.get(k,"") for k in ("school","faculty","subject","exam_date")} | {"mode":"explanation","answers":answer["answers"]}
def digest_file(path):
    if path.is_symlink() or not path.is_file():raise HarnessError(f"{path.name} がリンクまたは通常ファイルではありません。")
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()
def input_digest(j, p):
    h=hashlib.sha256(json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode())
    images=j/"images"
    if images.is_symlink() or not images.is_dir():raise HarnessError("images フォルダが不正です。")
    for f in sorted(images.iterdir(),key=lambda path:path.name):
        if not f.is_file() or f.is_symlink():raise HarnessError("images 内には原本ファイルのみ置いてください。")
        h.update(json.dumps([f.name,digest_file(f)],ensure_ascii=False).encode())
    return h.hexdigest()
def safe_text_file(s):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]',"_",s).strip(". ")[:75]
def write_bytes(path, data):
    if path.is_symlink():raise HarnessError("リンクされたファイルには書き込みません。")
    path.write_bytes(data)
def draft(j):
    p=payload(j); before=input_digest(j,p)
    tex=document(p,approved=False); pdf=render_pdf(tex)
    if input_digest(j,payload(j))!=before:raise HarnessError("生成中に入力が変わりました。もう一度実行してください。")
    out=j/"draft.pdf";write_bytes(out,pdf)
    write_bytes(j/"draft.tex",tex.encode("utf-8"))
    write_json(j/"draft-review.json",{"inputs_sha256":before,"pdf_sha256":digest_file(out),"status":"awaiting_instructor"})
    return out
def finalize(j,confirmation):
    if confirmation!="確認済み":raise HarnessError("講師の確認が必要です。")
    p=payload(j); record=read_json(j/"draft-review.json")
    before=input_digest(j,p)
    if not isinstance(record,dict) or record.get("inputs_sha256")!=before or record.get("pdf_sha256")!=digest_file(j/"draft.pdf"):raise HarnessError("入力または確認用PDFが変更されました。もう一度 draft を実行してください。")
    if any(not isinstance(a,dict) or not isinstance(a.get("explanation"),str) or not a["explanation"].strip() for a in p["answers"]):raise HarnessError("解説・途中式が未入力の設問があります。")
    try:tex=document(p,approved=True);pdf=render_pdf(tex)
    except ValidationError as e:raise HarnessError(str(e)) from e
    if input_digest(j,payload(j))!=before:raise HarnessError("入力が変更されました。もう一度 draft を実行してください。")
    name="_".join(safe_text_file(p[k]) for k in ("school","faculty","subject") if p[k])
    out=j/(name+".pdf");write_bytes(out,pdf);write_bytes(j/(name+".tex"),tex.encode("utf-8"))
    return out
def main():
    parser=argparse.ArgumentParser(description="入試解答作成ハーネス（外部APIなし）")
    sub=parser.add_subparsers(dest="action",required=True)
    n=sub.add_parser("new");n.add_argument("job");n.add_argument("--school",required=True);n.add_argument("--faculty",default="");n.add_argument("--subject",required=True);n.add_argument("--date",required=True)
    for a in ("draft","final"):
        x=sub.add_parser(a);x.add_argument("job")
    args=parser.parse_args()
    try:
        slug=check_slug(args.job)
        jobs=ROOT/"jobs"
        if jobs.is_symlink():raise HarnessError("jobs がリンク先になっています。")
        if args.action=="new":out=new_job(jobs,slug,args.school,args.faculty,args.subject,args.date)
        else:
            j=jobs/slug
            if j.is_symlink() or not j.is_dir():raise HarnessError("案件フォルダを確認してください。")
            if args.action=="draft":out=draft(j)
            else:
                if not sys.stdin.isatty():raise HarnessError("確定は講師が対話式ターミナルで実行してください。")
                print("確認用PDF、原本、全問の解答・途中式を照合しましたか？")
                out=finalize(j,input("確認済み と入力して確定: ").strip())
        print(out)
    except (HarnessError,ValidationError,OSError) as e:print(f"停止: {e}",file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
