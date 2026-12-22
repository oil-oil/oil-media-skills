import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_script as check
import init_style_profile as style


class DraftAndProfile(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.target = self.home / "personal"
        self.script = self.home / "draft.md"
        self.title = "推荐短标题：《自行车》\n"
        self.opening = "我在车库修好了自行车。"
        self.script.write_text(self.title + self.opening)

    def cli(self, body, code=0, profile=None):
        self.script.write_text(self.title + body)
        args = [sys.executable, "-B", str(SCRIPTS / "check_script.py"), str(self.script), "--json"]
        if profile is not None:
            config = self.home / "profile.json"
            config.write_text(json.dumps(profile))
            args.extend(["--profile", str(config)])
        result = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(code, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr if code == 2 else json.loads(result.stdout)

    def test_raw_no_heading_and_mixed(self):
        raw = self.cli(self.opening)
        self.assertEqual(raw["total_zh"], 10)
        self.assertEqual(raw["opening"], self.opening)
        self.assertEqual(raw["estimated_shoot_duration"], "00:02")
        mixed = self.cli(self.opening + "\n## 正文\n今天试了刹车。")
        self.assertEqual(mixed["total_zh"], 16)
        self.assertTrue(mixed["opening"].startswith(self.opening))
        self.assertEqual(mixed["estimated_shoot_duration"], "00:03")
        self.assertIn("首节前", str(mixed["warnings"]))

    def test_demo_opening_and_dual_track_uses_one_copy(self):
        text = style.extract_text_from_file(style.DEMO_SAMPLE)
        self.assertTrue(style.analyze_corpus([text])["observed_openings"][0].startswith("大家好"))
        self.assertNotIn("预计时长", text)
        single = style.extract_text_from_file(self.script)
        self.script.write_text(
            self.title + "预计时长约 1 分钟\n## 正文\n**【画面演示】**\n镜头说明\n"
            "**【逐字口播】**\n" + single + "\n## 纯净版口播稿\n" + single
        )
        self.assertEqual(style.extract_text_from_file(self.script), single)
        self.assertTrue(check.audit_script(self.script)["pure_matches_body"])

    def test_duplicate_inputs_demo_isolation_append_and_rebuild(self):
        init = style.init_style_profile
        init(self.target, with_demo=True)
        self.assertFalse(self.target.exists())
        self.assertTrue((self.home / "personal-demo/style-profile.json").is_file())
        duplicate = self.home / "copy.md"
        duplicate.write_bytes(self.script.read_bytes())
        init(self.target, inputs=[self.script, self.script, duplicate])
        samples = self.target / "samples"
        profile = self.target / "style-profile.json"
        doc = self.target / "my-spoken-style.md"
        self.assertEqual(len(list(samples.iterdir())), 1)
        self.assertEqual(json.loads(profile.read_text())["onboarding_stats"]["sample_count"], 1)
        self.assertIn("280 有效字/分钟（默认配置", doc.read_text())
        self.assertNotIn("365", doc.read_text())
        doc.write_text(doc.read_text().replace("例如「哈喽大家好」", "我的问候") + "\n## 手填\n我的笔记")
        duplicate.write_text("另一份稿子。")
        before = profile.read_bytes()
        for dry in (True, False):
            actions = init(self.target, inputs=[duplicate], dry_run=dry)
            self.assertIn("仅加入样本", actions[0])
            self.assertEqual(before, profile.read_bytes())
        for dry in (True, False):
            actions = init(self.target, inputs=[samples / "draft.md"], force=True, dry_run=dry)
            self.assertIn("重建", actions[0])
            self.assertIn("copy.md", str(actions))
            self.assertIn("draft.md", str(actions))
        self.assertEqual(json.loads(profile.read_text())["onboarding_stats"]["sample_count"], 2)
        self.assertIn("我的问候", doc.read_text())
        self.assertIn("我的笔记", doc.read_text())
        self.assertEqual(doc.read_text().count("<!-- auto:start -->"), 1)

    def test_srt_rate_subtitle_length_and_estimate(self):
        srt = self.home / "sample.srt"
        srt.write_text(
            "1\n00:00:00,000 --> 00:00:30,000\n" + "今天天气不错" * 10 + "\n" + "明天天气不错" * 10
        )
        style.init_style_profile(self.target, inputs=[srt])
        profile = check.load_style_profile(data_dir=self.target)
        stats = json.loads((self.target / "style-profile.json").read_text())["onboarding_stats"]
        self.assertEqual(stats["subtitle_line_p50_zh"], 60)
        self.assertIsNone(stats["sentence_p50_zh"])
        self.assertEqual(profile["speech_rate"]["eff_units_per_min"], 240)
        doc = (self.target / "my-spoken-style.md").read_text()
        self.assertIn("240 有效字/分钟（SRT", doc)
        self.assertNotIn("280", doc)
        self.script.write_text(self.title + "今天" * 60)
        self.assertEqual(
            check.audit_script(self.script, data_dir=self.target)["estimated_shoot_duration"], "00:30"
        )

    def test_legacy_manual_notes_and_invalid_subtitle_time(self):
        old = (
            "- **常用语速**：约 `365` 有效字/分钟\n## 我的习惯\n- 留下这段\n"
            "## 自动提取的样本特征（旧）\n- 句长中位数：12 字\n- 手写补充\n"
        )
        doc = style.render_style_doc("test", style.analyze_corpus(["今天很好。"]), old)
        self.assertNotIn("365", doc)
        self.assertNotIn("旧", doc)
        self.assertIn("留下这段", doc)
        self.assertIn("手写补充", doc)
        src = self.home / "broken.srt"
        for stamp in ("00:00:60,000 --> 00:01:05,000", "00:00:30,000 --> 00:00:01,000"):
            src.write_text(stamp)
            with self.assertRaises(style.OnboardingInputError):
                style.init_style_profile(self.target, inputs=[src])
            self.assertFalse(self.target.exists())

    def test_invalid_config_and_partial_override(self):
        for rate in (0, -1, "280", True, float("inf")):
            self.assertIn(
                "eff_units_per_min", self.cli(self.opening, 2, {"speech_rate": {"eff_units_per_min": rate}})
            )
        for intervals in ({"first": [1, 2], "last": [1, 2]}, {"first": [2, 1]}):
            self.assertIn(
                "timed_ranges", self.cli(self.opening, 2, {"speech_rate": {"timed_ranges": intervals}})
            )
        for cfg in (
            {"voice_signatures": {"sig": "["}},
            {"closing": {"forbid_regex": "("}},
            {"style_rules": [{"kind": "regex_min", "pattern": "["}]},
            {"opening": {"forbid_opening_patterns": [{"pattern": "["}]}},
        ):
            self.assertIn("正则", self.cli(self.opening, 2, cfg))
        report = self.cli(self.opening, profile={"speech_rate": {"eff_units_per_min": 120}})
        self.assertEqual(report["estimated_shoot_duration"], "00:05")

    def test_pacing_and_sentence_breaks(self):
        short = str(self.cli("今天试了刹车。" * 140)["warnings"])
        self.assertIn("短句过密", short)
        self.assertNotIn("长句偏多", short)
        self.assertIn("长句偏多", str(self.cli("今天" * 40 + "。")["warnings"]))
        text = "今天试了刹车!明天呢?天气很好。风大吗？"
        report = self.cli(text)
        self.assertEqual(report["sentence_zh_stats"]["count"], 4)
        self.assertEqual(report["sentence_zh_stats"]["p50"], style.analyze_corpus([text])["sentence_p50_zh"])

    def test_invalid_timestamps_and_cross_minute(self):
        for interval in ("01:00-00:30", "00:30-00:30", "00:60-01:05", "00:20-00:90", "00:50-01:05"):
            valid = interval == "00:50-01:05"
            report = self.cli(f"## [{interval}] 开场\n**【逐字口播】**\n" + self.opening, 0 if valid else 1)
            self.assertEqual(report["pass"], valid)
            if valid:
                self.assertEqual(report["total_dur_sec"], 15)
            else:
                self.assertIn("计时区间无效", str(report["issues"]))
