import tempfile, json, unittest
from pathlib import Path
from harness import new_job, draft, finalize, HarnessError
import harness

class URLWorkflowTests(unittest.TestCase):
    def job(self, root):
        j=new_job(root,"example","架空大学","理学部","数学","2027-02-15")
        a={"answers":[{"group":"I","number":"(1)","answer":"$x=2$","explanation":"両辺を2で割る。","review_note":""},{"group":"II","number":"(1)","answer":"$3$","explanation":"計算した。","review_note":""}]}
        (j/"answers.json").write_text(json.dumps(a,ensure_ascii=False),encoding="utf-8")
        return j,a
    def test_revision_changes_only_target_and_regenerates_draft(self):
        with tempfile.TemporaryDirectory() as d:
            j,a=self.job(Path(d));draft(j)
            patch={"changes":[{"group":"I","number":"(1)","answer":"$x=3$","explanation":"新しい条件より。"}]}
            p=harness.revise(j,patch)
            new=json.loads((j/"answers.json").read_text())
            self.assertEqual(new["answers"][0]["answer"],"$x=3$")
            self.assertEqual(new["answers"][1],a["answers"][1])
            self.assertTrue(p.read_bytes().startswith(b"%PDF-"))
            self.assertEqual(len(list((j/"revisions").glob("*/answers.json"))),1)
    def test_revision_unmatched_target_preserves_data(self):
        with tempfile.TemporaryDirectory() as d:
            j,a=self.job(Path(d));draft(j)
            with self.assertRaises(HarnessError):harness.revise(j,{"changes":[{"group":"III","number":"(1)","answer":"$9$"}]})
            self.assertEqual(json.loads((j/"answers.json").read_text()),a)
    def test_revision_bad_tex_preserves_data(self):
        with tempfile.TemporaryDirectory() as d:
            j,a=self.job(Path(d));p=draft(j);old=p.read_bytes()
            with self.assertRaises(HarnessError):harness.revise(j,{"changes":[{"group":"I","number":"(1)","answer":r"$\input{a}$"}]})
            self.assertEqual(json.loads((j/"answers.json").read_text()),a)
            self.assertEqual(p.read_bytes(),old)
    def test_revisions_require_unique_explicit_target(self):
        with tempfile.TemporaryDirectory() as d:
            j,a=self.job(Path(d));draft(j)
            with self.assertRaises(HarnessError):harness.revise(j,{"changes":[{"group":"I","number":"(1)","answer":"$3$"},{"group":"I","number":"(1)","answer":"$4$"}]})
            self.assertEqual(json.loads((j/"answers.json").read_text()),a)
    def test_chat_approval_exact_message(self):
        with tempfile.TemporaryDirectory() as d:
            j,a=self.job(Path(d));draft(j)
            with self.assertRaises(HarnessError):harness.finalize_from_chat(j,"修正して")
            self.assertTrue(harness.finalize_from_chat(j,"確認OK").is_file())
    def test_doctor_has_clear_dependency_report(self):
        result=harness.environment_report()
        self.assertIn("python",result)
        self.assertIn("uplatex",result)
        self.assertIn("dvipdfmx",result)
    def test_unknown_date_does_not_invent_date(self):
        with tempfile.TemporaryDirectory() as d:
            j=new_job(Path(d),"example","架空大学","","数学","unknown")
            self.assertEqual(json.loads((j/"job.json").read_text())["exam_date"],"")
