from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
import angle_baseline as ab
import init_workspace
import score_topic


class EvidenceTest(unittest.TestCase):
    def test_no_score(self) -> None:
        out = score_topic.score_from_dict(dict.fromkeys("abcde", 4))
        self.assertEqual(out["confidence"], "未知")
        self.assertNotIn("score", out)
        self.assertEqual(score_topic.visible_title("中AI文", 2), "中AI")

    def test_metrics(self) -> None:
        out = ab.metrics(dict(c5="32%", completion="1%", avgdur="1分1秒", play=100, fav=5))
        self.assertEqual((out["c5"], out["seconds"], out["save_rate"]), (0.32, 61, 0.05))
        self.assertIsNone(ab.metrics({})["views"])

    def test_window(self) -> None:
        row = dict(pub=1, series="甲", work="1", views=2, excluded=None, age=168)
        data = [
            row,
            dict(row, age=160),
            dict(row, age=192),
            dict(row, age=170),
            dict(row, work="2", pub=2),
            dict(row, series="乙", excluded="异常"),
        ]
        chosen = ab.select(data, 168, 192, "views")
        self.assertEqual([x["work"] for x in chosen], ["2"])
        self.assertEqual(ab.summarize([], "views")["confidence"], "未知")

    def test_blank_init_and_demo_verified_buckets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            blank_dir = Path(tmp) / "blank"
            init_workspace.init_workspace(blank_dir, with_demo=False)
            self.assertTrue((blank_dir / "profile.json").is_file())
            self.assertTrue((blank_dir / "feedback-ledger.md").is_file())
            self.assertTrue((blank_dir / "angle-labels.csv").is_file())
            self.assertTrue((blank_dir / "post-map.csv").is_file())

            # Repeated blank init is idempotent and logs skip (exists) for snapshots dir
            second_blank = init_workspace.init_workspace(blank_dir, with_demo=False)
            self.assertTrue(all(line.startswith("skip (exists):") for line in second_blank), second_blank)

            blank_run = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(SCRIPTS_DIR / "angle_baseline.py"),
                    "--data-dir",
                    str(blank_dir),
                    "--tier",
                    "B",
                    "--task",
                    "UX改版",
                    "--window",
                    "D7",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(blank_run.returncode, 0, blank_run.stderr)
            blank_payload = json.loads(blank_run.stdout)
            self.assertIn("notice", blank_payload)
            self.assertEqual(blank_payload["小红书"]["同任务·投放未核参考"]["confidence"], "未知")

            # Demo runs in a separate sibling directory
            init_workspace.init_workspace(blank_dir, with_demo=True)
            upgraded_run = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(SCRIPTS_DIR / "angle_baseline.py"),
                    "--data-dir",
                    str(blank_dir.with_name("blank-demo")),
                    "--tier",
                    "B",
                    "--task",
                    "UX改版",
                    "--opening",
                    "对比",
                    "--window",
                    "D7",
                    "--as-of",
                    "2026-06-20T00:00:00+08:00",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(upgraded_run.returncode, 0, upgraded_run.stderr)
            payload = json.loads(upgraded_run.stdout)
            self.assertEqual(payload["skipped"], {})
            # xiaohongshu has organic_verified=true, bilibili has paid_status=organic_confirmed -> 已核
            self.assertEqual(payload["小红书"]["同任务与讲法·已核"]["n"], 1)
            self.assertEqual(payload["小红书"]["同任务与讲法·已核"]["median"], 1800.0)
            self.assertEqual(payload["B 站"]["同任务与讲法·已核"]["n"], 1)
            self.assertEqual(payload["B 站"]["同任务与讲法·已核"]["median"], 2400.0)
            # douyin has no verified flag -> 投放未核参考
            self.assertEqual(payload["抖音"]["同任务与讲法·投放未核参考"]["n"], 1)
            self.assertEqual(payload["抖音"]["同任务与讲法·投放未核参考"]["median"], 3200.0)

            # Running --with-demo again when data exists skips demo bundle without overwriting
            repeat_demo = init_workspace.init_workspace(blank_dir, with_demo=True)
            self.assertTrue(any("skip demo bundle" in line for line in repeat_demo), repeat_demo)

    def test_custom_platform_no_c5_field_and_custom_tier(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "yt"
            init_workspace.init_workspace(ws, platforms=["youtube", "channels"], with_demo=False)
            (ws / "angle-labels.csv").write_text("work,task,series,opening\nYT1,教程,系列A,对比\n", encoding="utf-8")
            (ws / "post-map.csv").write_text(
                "platform,minute,title,work,tier\nyoutube,2026-06-01 18:00,自定义平台示例,YT1,CORE\n",
                encoding="utf-8",
            )
            (ws / "snapshots" / "yt_snap.json").write_text(
                json.dumps(
                    {
                        "meta": {"captured_at": "2026-06-09T00:00:00+08:00"},
                        "platforms": {
                            "youtube": {
                                "items": [
                                    {
                                        "video_id": "yt-001",
                                        "publish_time": "2026-06-01T18:00:00+08:00",
                                        "title": "自定义平台示例",
                                        "views": 900,
                                        "organic_verified": True,
                                    }
                                ]
                            }
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(SCRIPTS_DIR / "angle_baseline.py"),
                    "--data-dir",
                    str(ws),
                    "--tier",
                    "CORE",
                    "--task",
                    "教程",
                    "--window",
                    "D7",
                    "--as-of",
                    "2026-06-20T00:00:00+08:00",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            yt_card = payload["YouTube"]["同任务·已核"]
            self.assertEqual(yt_card["n"], 1)
            self.assertEqual(yt_card["median"], 900.0)
            self.assertNotIn("c5_vs_views", yt_card)
            self.assertNotIn("ctr_vs_views", yt_card)
            self.assertNotIn("c5_vs_views", payload["微信视频号"]["同任务·已核"])

    def test_corrupted_profile_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "broken"
            ws.mkdir()
            (ws / "profile.json").write_text("{not valid json", encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(SCRIPTS_DIR / "angle_baseline.py"),
                    "--data-dir",
                    str(ws),
                    "--tier",
                    "B",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertIn("配置文件解析失败", proc.stderr)


if __name__ == "__main__":
    unittest.main()
