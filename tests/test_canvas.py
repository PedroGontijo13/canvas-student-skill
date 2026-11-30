"""Offline tests: run with `python3 -m unittest discover -s tests`."""
import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "canvas-student" / "scripts"))
import canvas  # noqa: E402


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = canvas.main(["--demo", *argv])
    return code, json.loads(buf.getvalue())


class DemoCommands(unittest.TestCase):
    def setUp(self):
        os.environ["CANVAS_STUDENT_NOW"] = "2026-11-20T12:00:00Z"

    def test_courses(self):
        code, data = run("courses")
        self.assertEqual(code, 0)
        self.assertEqual([c["id"] for c in data], [101, 102, 103])

    def test_upcoming_excludes_done_and_far_items(self):
        _, data = run("upcoming", "--days", "14")
        self.assertEqual([a["name"] for a in data], ["Project Stage 2", "Lab 3 – Monitoring with Zabbix"])

    def test_missing(self):
        _, data = run("missing")
        names = {a["name"] for a in data}
        self.assertEqual(names, {"Learning Check I", "Exam 2"})
        self.assertTrue(all(a["still_open"] is False for a in data))

    def test_whatif_weighted(self):
        _, r = run("whatif", "Algorithms", "--target", "60")
        self.assertAlmostEqual(r["guaranteed_if_zero_on_rest"], 24.57, places=2)
        self.assertAlmostEqual(r["needed_percent_on_remaining"], 71.8, places=1)
        self.assertEqual(r["verdict"], "reachable")

    def test_whatif_unreachable(self):
        _, r = run("whatif", "Teamwork", "--target", "70")
        self.assertEqual(r["verdict"], "not reachable")

    def test_announcements_strip_html(self):
        _, data = run("announcements", "--days", "30")
        self.assertNotIn("<", data[0]["message"])
        self.assertIn("graphs, greedy and DP.", data[0]["message"])

    def test_calendar(self):
        out = ROOT / "tests" / "_tmp.ics"
        try:
            _, r = run("calendar", "--out", str(out))
            text = out.read_text()
            self.assertEqual(r["events"], text.count("BEGIN:VEVENT"))
            self.assertIn("TRIGGER:-P1D", text)
        finally:
            out.unlink(missing_ok=True)

    def test_study(self):
        _, r = run("study", "Teamwork")
        self.assertEqual(len(r["pages"]), 2)
        self.assertIn("forming, storming", r["pages"][1]["text"])


class Safety(unittest.TestCase):
    def test_client_requires_https(self):
        with self.assertRaises(canvas.CanvasError):
            canvas.Client("http://insecure.example", "x")

    def test_client_is_read_only(self):
        src = (ROOT / "skills" / "canvas-student" / "scripts" / "canvas.py").read_text()
        for verb in ("POST", "PUT", "DELETE", "PATCH"):
            self.assertNotIn(f'method="{verb}"', src)


if __name__ == "__main__":
    unittest.main()
