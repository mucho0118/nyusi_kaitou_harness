import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import harness


class BrowserFallbackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.job = harness.new_job(Path(self.temp.name), "example", "架空大学", "理学部", "数学", "unknown")
        self.answers = {"answers": [
            {"group": "I", "number": "(1)", "answer": r"$x=\frac{1}{2}$",
             "explanation": r"$\sqrt{4}=2$ より。$$\int_0^1 x\,dx=\frac{1}{2}$$", "review_note": ""},
            {"group": "II", "number": "(1)", "answer": "$3$", "explanation": "計算した。", "review_note": ""}
        ]}
        harness.write_json(self.job / "answers.json", self.answers)

    def test_html_has_native_math_and_no_external_assets(self):
        html = app.document_html(harness.payload(self.job))
        self.assertIn("<mfrac>", html)
        self.assertIn("<msqrt>", html)
        self.assertIn("未確認・提出不可", html)
        self.assertIn("架空大学", html)
        self.assertNotIn("2027年", html)
        self.assertNotIn("<script", html)
        self.assertNotIn("<link", html)
        self.assertIn("default-src 'none'", html)

    def test_numeric_math_entities_are_rendered_as_symbols(self):
        a = harness.payload(self.job)
        a["answers"][0]["answer"] = r"$\alpha+\beta\le\pi$"
        html = app.document_html(a)
        self.assertIn("α", html)
        self.assertIn("≤", html)
        self.assertIn("π", html)
        self.assertIn("∫", html)
        self.assertNotIn("&amp;#x", html)

    def test_prose_and_math_text_are_escaped(self):
        a = harness.payload(self.job)
        a["answers"][0]["explanation"] = r"<img src=x onerror=alert(1)> $\text{<script>}$"
        html = app.document_html(a)
        self.assertNotIn("<img", html)
        self.assertNotIn("<script", html)
        self.assertIn("&lt;img", html)

    def test_forbidden_math_still_rejected(self):
        a = harness.payload(self.job)
        a["answers"][0]["answer"] = r"$\input{secrets}$"
        with self.assertRaises(app.ValidationError):
            app.document_html(a)

    def test_browser_workflow_without_tex(self):
        if not app.find_browser():
            self.skipTest("Chromium browser unavailable")
        with patch("app.tex_ready", return_value=False):
            report = harness.environment_report()
            self.assertEqual(report["renderer"], "browser")
            self.assertTrue(report["ready"])
            p = harness.draft(self.job)
            self.assertTrue(p.read_bytes().startswith(b"%PDF-"))
            self.assertTrue((self.job / "draft.html").is_file())
            record = harness.read_json(self.job / "draft-review.json")
            self.assertEqual(record["renderer"], "browser")
            with self.assertRaises(harness.HarnessError):
                harness.finalize_from_chat(self.job, "修正して")
            harness.revise(self.job, {"changes": [{"group": "I", "number": "(1)", "explanation": r"$\frac{2}{4}=\frac{1}{2}$"}]})
            self.assertEqual(harness.read_json(self.job / "answers.json")["answers"][1], self.answers["answers"][1])
            self.assertTrue((self.job / "revisions/001/draft.html").is_file())
            final = harness.finalize_from_chat(self.job, "確認OK")
            self.assertEqual(final.name, "架空大学_理学部_数学_修正版01.pdf")
            self.assertTrue(final.read_bytes().startswith(b"%PDF-"))
            self.assertNotIn("未確認・提出不可", final.with_suffix(".html").read_text(encoding="utf-8"))

    def test_no_renderer_stops_instead_of_claiming_success(self):
        with patch("app.tex_ready", return_value=False), patch("app.find_browser", return_value=None):
            self.assertFalse(harness.environment_report()["ready"])
            with self.assertRaises(app.ValidationError):
                app.render_answer(harness.payload(self.job))
