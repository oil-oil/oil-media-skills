import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import angle_baseline as baseline
import init_workspace as init


class BaselineInputs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.personal = self.home / "personal"
        self.demo = self.home / "personal-demo"
        init.init_workspace(self.personal, with_demo=True, snapshot_root="exports")
        self.snap = next((self.demo / "exports").glob("*.json"))
        self.data = json.loads(self.snap.read_text())
        self.platforms = self.data["platforms"]
        self.xhs = self.platforms["xiaohongshu"]["items"][0]
        self.dy = self.platforms["douyin"]["items"][0]
        self.mapping = self.demo / "post-map.csv"

    def run_cli(self, code=0, *args):
        self.snap.write_text(json.dumps(self.data))
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(SCRIPTS / "angle_baseline.py"),
                "--data-dir",
                str(self.demo),
                "--as-of",
                "2026-06-20",
                "--task",
                "UX改版",
                "--audit",
                *args,
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, code, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.errors = proc.stderr
        return json.loads(proc.stdout) if code == 0 else None

    def test_paid_both_encodings_and_later_empty_or_conflicting_snapshot(self):
        later = json.loads(json.dumps(self.data))
        later["platforms"]["douyin"]["captured_at"] = "2026-06-09T01:00:00+08:00"
        later["platforms"]["douyin"]["items"][0].update(paid=None, organic_verified=True)
        self.snap.with_name("later.json").write_text(json.dumps(later))
        for status in ({"paid": True}, {"paid_status": "paid_confirmed"}):
            with self.subTest(status=status):
                self.dy.update(paid=None, paid_status=None)
                self.dy.update(status)
                result = self.run_cli()
                self.assertEqual(len(result["audit"]), 6)
                self.assertTrue(all(r["excluded"] for r in result["audit"]))
                for platform in ("小红书", "抖音", "B 站"):
                    self.assertEqual(result[platform]["同任务·已核"]["n"], 0)

    def test_incentive_only_and_false_string(self):
        self.dy.update(inc=3)
        self.xhs.update(organic_verified="false")
        result = self.run_cli()
        self.assertEqual(result["excluded"], ["douyin DEMO001 激励"])
        self.assertEqual(result["小红书"]["同任务·已核"]["n"], 0)
        self.assertEqual(result["B 站"]["同任务·已核"]["n"], 1)
        self.assertIn("organic_verified", self.errors)
        self.assertIn(self.snap.name, self.errors)

    def test_invalid_config_headers_identifiers_and_dates(self):
        profile = self.demo / "profile.json"
        original = profile.read_text()
        profile.write_text('{"platforms":["youtube"]}')
        self.run_cli(2)
        self.assertIn("platforms", self.errors)
        profile.write_text(original)
        valid = self.mapping.read_text()
        for bad in (
            valid.replace("minute,", "bad,"),
            valid.replace("DEMO001", ""),
            valid.replace("2026-06-01", "invalid"),
        ):
            self.mapping.write_text(bad)
            self.run_cli(2)
            self.assertIn(self.mapping.name, self.errors)
        self.mapping.write_text(valid)
        self.run_cli(2, "--as-of", "nonsense")

    def test_dirty_rows_and_bad_file_do_not_hide_good_platform(self):
        self.snap.with_name("bad.json").write_text("{")
        self.xhs["views"] = "1.2万"
        self.dy["publish_time"] = "oops"
        result = self.run_cli()
        self.assertEqual(result["skipped"], {"坏快照": 1, "脏指标行": 1, "坏记录": 1})
        self.assertIn("bad.json", self.errors)
        self.assertIn(self.snap.name, self.errors)
        self.assertEqual(result["B 站"]["同任务·已核"]["n"], 1)

    def test_title_timezone_tags_exact_priority_and_collisions(self):
        self.xhs.update(title="C# 入门", publish_time="2026-06-01T17:00:00Z")
        rows = "platform,minute,title,work,tier\nxiaohongshu,2026-06-02 01:00,C# 入门,DEMO001,B\n"
        self.mapping.write_text(rows)
        self.assertEqual(self.run_cli()["audit"][0]["title"], "C# 入门")
        self.xhs["title"] += " #程序设计 #新手"
        self.assertEqual(self.run_cli()["audit"][0]["work"], "DEMO001")
        self.mapping.write_text(rows + "xiaohongshu,2026-06-01T17:00:00Z,C# 入门 #其他,DEMO002,B\n")
        self.assertFalse(self.run_cli()["audit"])
        self.xhs["title"] = "C# 入门"
        self.assertEqual(self.run_cli()["audit"][0]["work"], "DEMO001")
        self.mapping.write_text(rows + "xiaohongshu,2026-06-02 01:00,C# 入门,DEMO002,B\n")
        self.assertEqual(self.run_cli()["skipped"]["未配对"], 3)

    def test_empty_series_not_collapsed(self):
        (self.demo / "angle-labels.csv").write_text(
            "work,task,series,opening\nDEMO001,UX改版,,\nDEMO002,UX改版,,\n"
        )
        self.platforms["xiaohongshu"]["items"].append(dict(self.xhs, note_id="two", title="另一期"))
        with self.mapping.open("a") as out:
            out.write("\nxiaohongshu,2026-06-01 18:00,另一期,DEMO002,B\n")
        self.assertEqual(self.run_cli()["小红书"]["同任务·已核"]["n"], 2)

    def test_demo_preview_force_protection_and_custom_root(self):
        init.init_workspace(self.personal)
        for name in ("feedback-ledger.md", "calibration-cases.md", "angle-labels.csv", "post-map.csv"):
            (self.personal / name).write_text("手填")
        before = {p: p.read_bytes() for p in self.personal.iterdir() if p.is_file()}
        for dry in (True, False):
            actions = init.init_workspace(self.personal, with_demo=True, dry_run=dry, force=True)
            self.assertIn(str(self.demo), actions[0])
            init.init_workspace(self.personal, force=True, dry_run=dry)
            self.assertEqual(before, {p: p.read_bytes() for p in before})
        preview = init.init_workspace(
            self.home / "other", with_demo=True, snapshot_root="exports", dry_run=True
        )
        self.assertIn("other-demo/exports", str(preview))
        self.assertFalse((self.home / "other-demo").exists())
        self.assertEqual(len(self.run_cli()["audit"]), 3)
        with self.assertRaises(ValueError):
            init.init_workspace(self.personal, with_demo=True, snapshot_root=str(self.personal))

    def test_cwd_does_not_select_other_profile(self):
        with patch.dict(os.environ, {"HOME": str(self.home), "OIL_CONTENT_PLAN_HOME": ""}):
            for cwd in (self.home, self.demo):
                (cwd / "data").mkdir()
                (cwd / "data/profile.json").write_text("{}")
                with patch.object(Path, "cwd", return_value=cwd):
                    self.assertEqual(init.resolve_data_dir(None), self.home / ".oil-content-plan")
                    self.assertEqual(baseline.resolve_data_dir(None), init.resolve_data_dir(None))
            self.assertEqual(baseline.load_profile(self.demo / "exports", None), ({}, None))
