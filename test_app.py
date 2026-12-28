import unittest
from app import tex_ready, document, render_pdf, parse_solution, ValidationError
class Tests(unittest.TestCase):
    def fixture(self):
        return {"school":"例題高校","subject":"数学","answers":[{"number":"1","answer":"$x=2$","explanation":"$2x=4$ より $x=2$。","review_note":""}]}
    def test_approved_output_contains_math(self):
        p=self.fixture()
        s=document(p, approved=True)
        self.assertIn(r"$x=2$",s)
        self.assertNotIn("未確認",s)
    def test_unapproved_output_is_labeled(self):
        self.assertIn("未確認",document(self.fixture(),approved=False))
    def test_tex_injection_rejected_in_math(self):
        p=self.fixture(); p["answers"][0]["answer"]=r"$\input{private}$"
        with self.assertRaises(ValidationError): document(p,approved=True)
    def test_unsafe_plaintext_is_escaped(self):
        p=self.fixture(); p["school"]=r"学校\input{private}"
        s=document(p,approved=True)
        self.assertNotIn(r"\input{private}",s)
        self.assertIn(r"\textbackslash{}",s)
    def test_duplicate_problem_numbers_rejected(self):
        p=self.fixture();p["answers"].append(p["answers"][0])
        with self.assertRaises(ValidationError): document(p,approved=True)
    def test_unresolved_flag_blocks_approval(self):
        p=self.fixture();p["answers"][0]["review_note"]="図が不鮮明"
        with self.assertRaises(ValidationError): document(p,approved=True)
    @unittest.skipUnless(tex_ready(), "既存LaTeXがないためTeX固有のテストをスキップ")
    def test_pdf_is_real(self):
        pdf = render_pdf(document(self.fixture(),approved=True))
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertGreater(len(pdf),2000)
if __name__=='__main__': unittest.main()
