import unittest
from app import tex_ready, document, render_pdf, ValidationError
class LayoutTests(unittest.TestCase):
    def fixture(self):
        return {"school":"架空大学","faculty":"理学部","subject":"数学","exam_date":"2026-02-15","mode":"detailed","answers":[
          {"group":"I. 微分","number":"(1)","question":"$f(x)=x^2$ を微分せよ。","answer":"$2x$","explanation":"公式を使う。","review_note":""},
          {"group":"II. 積分","number":"(1)","question":"$2x$ を積分せよ。","answer":"$x^2+C$","explanation":"不定積分。","review_note":""}]}
    def test_metadata_and_date(self):
        p=self.fixture();p["answers"]=p["answers"][:1]
        out=document(p,True)
        self.assertIn("架空大学",out);self.assertIn("理学部",out);self.assertIn("解答・解説",out)
        self.assertIn("チューター",out);self.assertIn("2026年2月15日",out)
    def test_group_scopes_duplicate_numbers(self):
        out=document(self.fixture(),True)
        self.assertIn("I. 微分",out);self.assertIn("II. 積分",out)
        self.assertLess(out.index("I. 微分"),out.index("II. 積分"))
    def test_answer_only_excludes_explanations_and_questions(self):
        p=self.fixture();p["answers"]=p["answers"][:1];p["mode"]="answers"
        out=document(p,True);self.assertIn("$2x$",out)
        self.assertNotIn("公式を使う。",out);self.assertNotIn("微分せよ。",out)
        self.assertNotIn("解答・解説",out)
    def test_detailed_includes_questions(self):
        p=self.fixture();p["answers"]=p["answers"][:1];out=document(p,True)
        self.assertIn("微分せよ。",out);self.assertIn("公式を使う。",out)
    def test_invalid_exam_date(self):
        p=self.fixture();p["answers"]=p["answers"][:1];p["exam_date"]="2026-02-30"
        with self.assertRaises(ValidationError):document(p,True)
    def test_invalid_mode(self):
        p=self.fixture();p["answers"]=p["answers"][:1];p["mode"]="unknown"
        with self.assertRaises(ValidationError):document(p,True)
    def test_same_group_duplicate_rejected(self):
        p=self.fixture();p["answers"][1]["group"]="I. 微分"
        with self.assertRaises(ValidationError):document(p,True)
    @unittest.skipUnless(tex_ready(), "既存LaTeXがないためTeX固有のテストをスキップ")
    def test_render_both_modes(self):
        p=self.fixture()
        for mode in ("answers","detailed"):
            p["mode"]=mode
            self.assertTrue(render_pdf(document(p,True)).startswith(b"%PDF-"))
    def test_explanation_omits_question(self):
        p=self.fixture();p["answers"]=p["answers"][:1];p["mode"]="explanation"
        out=document(p,True)
        self.assertIn("解答・解説",out); self.assertIn("公式を使う。",out)
        self.assertNotIn("微分せよ。",out)
    @unittest.skipUnless(tex_ready(), "既存LaTeXがないためTeX固有のテストをスキップ")
    def test_standard_math_and_physics_symbols(self):
        p=self.fixture();p["answers"]=p["answers"][:1]
        p["answers"][0]["answer"]=r"$\Re(z)=x,\;\varepsilon_0,\;\left\{x\right\}$"
        self.assertTrue(render_pdf(document(p,True)).startswith(b"%PDF-"))
    def test_default_explanation_without_question(self):
        p=self.fixture(); del p["mode"]
        out=document(p,True)
        self.assertIn("公式を使う。",out)
        self.assertIn("解答・解説",out)
        self.assertNotIn("微分せよ。",out)
    def test_ui_explanation_is_the_only_submission_format(self):
        from pathlib import Path
        from html.parser import HTMLParser
        class ModeParser(HTMLParser):
            def __init__(self): super().__init__(); self.options=[]; self.in_mode=False
            def handle_starttag(self,tag,attrs):
                attr=dict(attrs)
                if tag=="select" and attr.get("id")=="mode":self.in_mode=True
                if tag=="option" and self.in_mode:self.options.append(attr.get("value"))
                if tag=="input" and attr.get("id")=="mode":self.options.append(attr.get("value"))
            def handle_endtag(self,tag):
                if tag=="select":self.in_mode=False
        parser=ModeParser();parser.feed(Path("index.html").read_text())
        self.assertEqual(parser.options,["explanation"])
