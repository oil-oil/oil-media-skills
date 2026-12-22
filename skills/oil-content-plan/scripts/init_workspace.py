#!/usr/bin/env python3
"""Initialize a clean personal data workspace for oil-content-plan."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from workspace_paths import data_source, resolve_data_dir

if sys.version_info < (3, 10):
    raise SystemExit("oil-content-plan 需要 Python 3.10 或更高版本。")

SKILL_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES_DIR = SKILL_ROOT / "references" / "examples"

PLATFORM_LABELS = {
    "xiaohongshu": "小红书",
    "douyin": "抖音",
    "bilibili": "B 站",
    "youtube": "YouTube",
    "channels": "微信视频号",
}

BLANK_ANGLE_LABELS = "work,task,series,opening\n"
BLANK_POST_MAP = "platform,minute,title,work,tier\n"


def _write_text(path: Path, content: str, *, dry_run: bool, force: bool, actions: list[str]) -> None:
    if path.exists() and not force:
        actions.append(f"skip (exists): {path}")
        return
    actions.append(f"{'would write' if dry_run else 'write'}: {path}")
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _copy_file(src: Path, dst: Path, *, dry_run: bool, force: bool, actions: list[str]) -> None:
    if dst.exists() and not force:
        actions.append(f"skip (exists): {dst}")
        return
    actions.append(f"{'would copy' if dry_run else 'copy'}: {dst}")
    if not dry_run:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def _ensure_dir(path: Path, *, dry_run: bool, actions: list[str]) -> None:
    if path.exists():
        actions.append(f"skip (exists): {path}")
        return
    actions.append(f"{'would mkdir' if dry_run else 'mkdir'}: {path}")
    if not dry_run:
        path.mkdir(parents=True, exist_ok=True)


def init_workspace(
    data_dir: Path,
    *,
    creator: str = "我的频道",
    platforms: list[str] | None = None,
    snapshot_root: str = "snapshots",
    with_demo: bool = False,
    dry_run: bool = False,
    force: bool = False,
) -> list[str]:
    target = resolve_data_dir(data_dir)
    root = Path(snapshot_root).expanduser()
    if with_demo:
        if root.is_absolute() or ".." in root.parts or root == Path("."):
            raise ValueError("示例快照必须使用独立目录内的相对路径，如 exports")
        target = target.with_name(target.name + "-demo")
        if target.exists() and any(target.iterdir()):
            return [f"skip demo bundle: {target} 已有内容，请用新的 --data-dir 生成独立示例目录"]
    snapshots_dir = target / root
    chosen = platforms or ["xiaohongshu", "douyin", "bilibili"]
    platform_map = {key: PLATFORM_LABELS.get(key, key) for key in chosen}

    profile = {
        "creator_name": creator,
        "platforms": platform_map,
        "snapshot_root": snapshot_root,
        "snapshot_globs": ["*.json", "**/cn_platforms_????????.json"],
        "unified_db_relpath": None,
        "creator_doc": None,
        "analytics_doc": None,
        "compliance_rules_dir": None,
    }

    actions: list[str] = []
    _write_text(
        target / "profile.json",
        json.dumps(profile, ensure_ascii=False, indent=2) + "\n",
        dry_run=dry_run,
        force=force,
        actions=actions,
    )
    _copy_file(
        EXAMPLES_DIR / "feedback-ledger.example.md",
        target / "feedback-ledger.md",
        dry_run=dry_run,
        force=False,
        actions=actions,
    )
    _copy_file(
        EXAMPLES_DIR / "calibration-cases.example.md",
        target / "calibration-cases.md",
        dry_run=dry_run,
        force=False,
        actions=actions,
    )

    labels_path = target / "angle-labels.csv"
    map_path = target / "post-map.csv"
    options = dict(dry_run=dry_run, force=False, actions=actions)
    if with_demo:
        _copy_file(EXAMPLES_DIR / "angle-labels.example.csv", labels_path, **options)
        _copy_file(EXAMPLES_DIR / "post-map.example.csv", map_path, **options)
        _copy_file(
            EXAMPLES_DIR / "snapshot.example.json", snapshots_dir / "demo_snapshot_20260609.json", **options
        )
    else:
        _write_text(labels_path, BLANK_ANGLE_LABELS, **options)
        _write_text(map_path, BLANK_POST_MAP, **options)
        _ensure_dir(snapshots_dir, dry_run=dry_run, actions=actions)

    return actions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="初始化 oil-content-plan 个人数据空间")
    parser.add_argument("--data-dir", type=Path, help="目标数据目录")
    parser.add_argument("--creator", default="我的频道", help="创作者或频道名称")
    parser.add_argument(
        "--platforms",
        default="xiaohongshu,douyin,bilibili",
        help="逗号分隔的平台标识（默认 xiaohongshu,douyin,bilibili）",
    )
    parser.add_argument("--snapshot-root", default="snapshots", help="数据快照目录（相对或绝对路径）")
    parser.add_argument("--with-demo", action="store_true", help="写入脱敏示例标签与合成快照，便于立即试跑")
    parser.add_argument("--dry-run", action="store_true", help="仅预览将创建的文件，不写入磁盘")
    parser.add_argument("--force", action="store_true", help="仅重写正式 profile.json")
    args = parser.parse_args(argv)

    platforms = [p.strip() for p in args.platforms.split(",") if p.strip()]
    if not platforms or not args.snapshot_root.strip():
        parser.error("平台和快照目录不能为空")
    target = resolve_data_dir(args.data_dir)
    print(f"数据目录来源 {data_source(args.data_dir)}: {target}")
    try:
        actions = init_workspace(
            target,
            creator=args.creator,
            platforms=platforms,
            snapshot_root=args.snapshot_root,
            with_demo=args.with_demo,
            dry_run=args.dry_run,
            force=args.force,
        )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    for line in actions:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
