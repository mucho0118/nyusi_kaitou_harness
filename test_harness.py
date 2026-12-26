import unittest, tempfile, json
from pathlib import Path
from harness import new_job, draft, finalize, HarnessError
class HarnessTests(unittest.TestCase):
    def setup_job(self, root, note=""):
        j=new_job(root,"example","架空大学","理学部","数学","2026-02-15")
        (j/"answers.json").write_text(json.dumps({"answers":[{"group":"I","number":"(1)","answer":"$x=2$","explanation":"$2x=4$ より $x=2$。","review_note":note}]},ensure_ascii=False))
        return j
    def test_new_job_files(self):
        with tempfile.TemporaryDirectory() as d:
            j=new_job(Path(d),"example","架空大学","理学部","数学","2026-02-15")
            self.assertTrue((j/"images").is_dir())
            self.assertEqual(json.loads((j/"job.json").read_text())["faculty"],"理学部")
            with self.assertRaises(HarnessError):new_job(Path(d),"example","別の大学","","数学","2026-02-15")
    def test_unsafe_job_slug(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(HarnessError):new_job(Path(d),"../escape","架空大学","","数学","2026-02-15")
    def test_draft_and_final(self):
        with tempfile.TemporaryDirectory() as d:
            j=self.setup_job(Path(d))
            p=draft(j);self.assertTrue(p.read_bytes().startswith(b"%PDF-"))
            with self.assertRaises(HarnessError):finalize(j,"")
            f=finalize(j,"確認済み")
            self.assertEqual(f.name,"架空大学_理学部_数学.pdf")
            self.assertTrue(f.read_bytes().startswith(b"%PDF-"))
    def test_final_requires_draft_and_rejects_modified_input(self):
        with tempfile.TemporaryDirectory() as d:
            j=self.setup_job(Path(d))
            with self.assertRaises(HarnessError):finalize(j,"確認済み")
            draft(j)
            p=j/"answers.json";a=json.loads(p.read_text());a["answers"][0]["answer"]="$x=3$";p.write_text(json.dumps(a))
            with self.assertRaises(HarnessError):finalize(j,"確認済み")
    def test_unresolved_review_note_blocks_final(self):
        with tempfile.TemporaryDirectory() as d:
            j=self.setup_job(Path(d),"図が不鮮明");draft(j)
            with self.assertRaises(HarnessError):finalize(j,"確認済み")
    def test_modified_draft_blocks_final(self):
        with tempfile.TemporaryDirectory() as d:
            j=self.setup_job(Path(d));p=draft(j);p.write_bytes(b"changed")
            with self.assertRaises(HarnessError):finalize(j,"確認済み")
    def test_changed_problem_image_requires_new_draft(self):
        with tempfile.TemporaryDirectory() as d:
            j=self.setup_job(Path(d));image=j/"images"/"1.png"
            image.write_bytes(b"synthetic-image-v1");draft(j);image.write_bytes(b"synthetic-image-v2")
            with self.assertRaises(HarnessError):finalize(j,"確認済み")
    def test_missing_explanation_blocks_final(self):
        with tempfile.TemporaryDirectory() as d:
            j=self.setup_job(Path(d));p=j/"answers.json"
            a=json.loads(p.read_text());a["answers"][0]["explanation"]="";p.write_text(json.dumps(a))
            draft(j)
            with self.assertRaises(HarnessError):finalize(j,"確認済み")
