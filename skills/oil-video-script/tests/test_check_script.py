from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CHECK_SCRIPT = SCRIPTS_DIR / "check_script.py"
INIT_SCRIPT = SCRIPTS_DIR / "init_style_profile.py"


class ScriptTest(unittest.TestCase):
    def check(
        self,
        body: str,
        title: str = "幻灯片",
        code: int = 0,
        profile: Path | None = None,
        data_dir: Path | None = None,
    ) -> dict:
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "script.md"
            path.write_text(f"推荐短标题：《{title}》\n## 一、开场\n" + body, encoding="utf-8")
            cmd = [sys.executable, "-B", str(CHECK_SCRIPT), str(path), "--json"]
            if profile is not None:
                cmd.extend(["--profile", str(profile)])
            if data_dir is not None:
                cmd.extend(["--data-dir", str(data_dir)])
            out = subprocess.run(cmd, text=True, capture_output=True, check=False)
            self.assertEqual(out.returncode, code, out.stderr)
            return json.loads(out.stdout)

    def test_terms(self) -> None:
        r = self.check("大家好。我们双击幻灯片。现在跑一下全量测试。")
        self.assertEqual(r["banlist_hits"], {})
        self.assertEqual(r["status"], "PASS")
        self.assertEqual(r["profile"], "default")

    def test_opening(self) -> None:
        r = self.check("大家好。今天给大家分享一个新功能。我们可以用它做页面设计。", "页面设计")
        self.assertEqual(r["status"], "PASS")
        r = self.check("今天分享新功能。感谢大家支持。接下来我会从三个方面来讲。", "路线规划")
        for key in ("更新清单", "感谢", "目录", "标题"):
            self.assertIn(key, str(r["warnings"]))
        self.assertEqual(
            self.check("大家好。你点错了车站，怎么撤销呢？我们把终点改成西站。", "选错车站怎么撤销")["status"],
            "PASS",
        )

    def test_format(self) -> None:
        self.check("", code=1)
        self.check("正文。", title="", code=1)
        duo = "**【画面演示】**\n- 双击\n**【逐字口播】**\n双击幻灯片。\n## 纯净版口播稿\n"
        self.check(duo + "其他文字。", code=1)
        self.check(duo + "双击幻灯片。")

    def test_default_profile_universal_anti_ai_and_no_normal_word_false_positives(self) -> None:
        r = self.check("大家好，今天分享幻灯片。不仅如此，赋能整个工作流，说实话原因很简单，100%保证不出问题。我们双击幻灯片。")
        self.assertIn("不仅如此", str(r["banlist_hits"]))
        self.assertIn("赋能", str(r["banlist_hits"]))
        self.assertIn("说实话", str(r["banlist_hits"]))
        self.assertIn("100%保证", str(r["banlist_hits"]))

        # Everyday Chinese expressions should NOT be flagged in universal default profile
        clean = self.check(
            "大家好，今天分享幻灯片。我做了一次实机演示，找了一个折中方案来把关质量，效率提升很明显，客户也买账，预算没有打水漂。"
        )
        self.assertEqual(clean["banlist_hits"], {})
        self.assertEqual(clean["status"], "PASS")

    def test_cross_domain_scripts_no_false_positives(self) -> None:
        # Cross-domain script 1: pour-over coffee guide (non-developer / non-UI)
        coffee = (
            "大家好，今天聊聊在家冲手冲咖啡为什么经常偏苦。我这周用同一款浅烘豆子对比了三次不同水温，发现原因大多出在水温和研磨度。\n\n"
            "平时我每天早上都会冲一杯，以前水温直接烧到九十六度，喝起来尾段总是发涩。后来我把水温降到九十度左右，再把磨豆机调粗一格，入口就顺滑很多，酸甜感也出来了。\n\n"
            "如果你刚入门，不用买很贵的器材，先把水温和粉水比固定下来，每次只调一个变量，很容易就能找到自己喜欢的口味。以上就是我的实测经验。"
        )
        r1 = self.check(coffee, title="手冲咖啡为什么经常偏苦？")
        self.assertEqual(r1["banlist_hits"], {})
        self.assertEqual(r1["status"], "PASS")

        # Cross-domain script 2: weekend hiking gear review (non-developer / non-UI)
        hiking = (
            "大家好，今天分享一下我背这套轻量化徒步装备走了两天山路的真实感受。出发前我最担心的是鞋底防滑和背包透气性。\n\n"
            "这次路线一共走了二十八公里，第二天还下了小雨，这套折中选出来的轻量徒步鞋在湿滑石阶上表现很稳，没有打滑。不过背包的腰带收纳袋偏小，装完手机就不太好塞纸巾。\n\n"
            "如果你平时只走一两天的郊野路线，这套重量控制得很合适，没必要花高价上重装包。"
        )
        r2 = self.check(hiking, title="轻量化徒步装备两天实测")
        self.assertEqual(r2["banlist_hits"], {})
        self.assertEqual(r2["status"], "PASS")

    def test_custom_profile_and_data_dir_and_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "user-data"
            data_dir.mkdir()
            custom_profile = data_dir / "style-profile.json"
            custom_profile.write_text(
                json.dumps(
                    {
                        "profile_name": "custom-creator",
                        "extends_default": True,
                        "extra_banlist": {"custom": ["绝对禁用词"]},
                        "closing": {
                            "required_signoff_groups": [["我们下次聊"]],
                            "required_signoff_message": "缺少自定义落幕句：我们下次聊",
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            body = "大家好，今天分享幻灯片。这里出现绝对禁用词。" + "我们双击幻灯片看效果。" * 45
            r = self.check(body, data_dir=data_dir)
            self.assertEqual(r["profile"], "custom-creator")
            self.assertIn("绝对禁用词", str(r["banlist_hits"]))
            self.assertIn("缺少自定义落幕句", "\n".join(r["warnings"]))

            # Missing script -> exit 2 with friendly stderr
            missing_proc = subprocess.run(
                [sys.executable, "-B", str(CHECK_SCRIPT), str(root / "nonexistent.md")],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(missing_proc.returncode, 2)
            self.assertIn("找不到待审计稿件文件", missing_proc.stderr)

            # Corrupted profile -> exit 2 with friendly stderr
            broken = root / "broken.json"
            broken.write_text("{bad json", encoding="utf-8")
            script = root / "ok.md"
            script.write_text("推荐短标题：《测试》\n## 一、开场\n大家好，测试一下。\n", encoding="utf-8")
            broken_proc = subprocess.run(
                [sys.executable, "-B", str(CHECK_SCRIPT), str(script), "--profile", str(broken)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(broken_proc.returncode, 2)
            self.assertIn("风格配置文件解析失败", broken_proc.stderr)

    def test_style_onboarding_edges_disambiguation_and_srt_rate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Missing --inputs must exit non-zero and write NOTHING
            bad_dir = root / "should-not-exist"
            missing_res = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(INIT_SCRIPT),
                    "--data-dir",
                    str(bad_dir),
                    "--inputs",
                    str(root / "missing1.srt"),
                    str(root / "missing2.srt"),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(missing_res.returncode, 2)
            self.assertIn("missing1.srt", missing_res.stderr)
            self.assertIn("missing2.srt", missing_res.stderr)
            self.assertFalse(bad_dir.exists())

            # 2. No inputs & no demo -> sample_count == 0
            empty_dir = root / "empty-init"
            empty_res = subprocess.run(
                [sys.executable, "-B", str(INIT_SCRIPT), "--data-dir", str(empty_dir)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(empty_res.returncode, 0, empty_res.stderr)
            empty_profile = json.loads((empty_dir / "style-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(empty_profile["onboarding_stats"]["sample_count"], 0)
            self.assertEqual(empty_profile["onboarding_stats"]["total_zh"], 0)

            # 3. Same filename from different directories preserved + SRT speech rate estimated
            dir_a = root / "ep01"
            dir_b = root / "ep02"
            dir_a.mkdir()
            dir_b.mkdir()
            srt_a = dir_a / "sub.srt"
            srt_b = dir_b / "sub.srt"
            srt_a.write_text(
                "1\n00:00:00,000 --> 00:00:20,000\n"
                + "大家好今天聊聊本地自动化脚本，然后我平时写代码比较喜欢用简单的命令行工具，其实这样维护起来非常方便而且不容易出错。" * 2
                + "\n",
                encoding="utf-8",
            )
            srt_b.write_text(
                "1\n00:00:00,000 --> 00:00:20,000\n"
                + "大家好这期对比两款本地笔记工具，我用了一个月之后发现同步速度和全文搜索的体验差别非常明显。" * 2
                + "\n",
                encoding="utf-8",
            )
            out_dir = root / "user-style"
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(INIT_SCRIPT),
                    "--data-dir",
                    str(out_dir),
                    "--creator",
                    "alice",
                    "--inputs",
                    str(srt_a),
                    str(srt_b),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            saved_samples = sorted(p.name for p in (out_dir / "samples").iterdir())
            self.assertEqual(len(saved_samples), 2, saved_samples)
            self.assertIn("sub.srt", saved_samples)
            self.assertIn("ep02__sub.srt", saved_samples)

            profile = json.loads((out_dir / "style-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(profile["onboarding_stats"]["sample_count"], 2)
            self.assertIsNotNone(profile["onboarding_stats"]["estimated_eff_units_per_min"])
            self.assertIn("speech_rate", profile)

            # Re-running with same inputs skips both files idempotently
            proc2 = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(INIT_SCRIPT),
                    "--data-dir",
                    str(out_dir),
                    "--creator",
                    "alice",
                    "--inputs",
                    str(srt_a),
                    str(srt_b),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            self.assertEqual(len(list((out_dir / "samples").iterdir())), 2)


if __name__ == "__main__":
    unittest.main()
