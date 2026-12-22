#!/usr/bin/env python3
"""Style Onboarding: build personal style-profile.json, my-spoken-style.md and samples/ from 3-5 SRT or MD transcripts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

from check_script import DEFAULT_PROFILE_PATH, EN_TOKEN_RE, SENTENCE_BREAK, parse_script

if sys.version_info < (3, 10):
    raise SystemExit("oil-video-script 需要 Python 3.10 或更高版本。")

SKILL_ROOT = Path(__file__).resolve().parents[1]
STYLE_TEMPLATE = SKILL_ROOT / "references" / "sample-style-template.md"
DEMO_SAMPLE = SKILL_ROOT / "references" / "sample-script-example.md"

SRT_TIMECODE_RE = re.compile(
    r"^(\d{2}):(\d{2}):(\d{2})[,\.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,\.](\d{3})"
)
CONNECTOR_CANDIDATES = [
    "然后",
    "其实",
    "就是",
    "就是说",
    "或者说",
    "所以说",
    "比如说",
    "也就是说",
    "的话",
    "而且",
    "比较",
    "非常",
    "我觉得",
    "那么",
]


class OnboardingInputError(ValueError):
    """输入样本路径缺失或不可读取。"""


def _srt_ts_to_sec(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def extract_text_and_duration(path: Path) -> tuple[str, float]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".srt":
        lines: list[str] = []
        spoken_sec = 0.0
        for ln in raw.splitlines():
            s = ln.strip()
            if not s or s.isdigit():
                continue
            tm = SRT_TIMECODE_RE.match(s)
            if tm:
                if any(int(tm[i]) >= 60 for i in (2, 3, 6, 7)):
                    raise OnboardingInputError(f"{path} 字幕时间码分秒越界：{s}")
                start = _srt_ts_to_sec(*tm.groups()[:4])
                end = _srt_ts_to_sec(*tm.groups()[4:])
                if end <= start:
                    raise OnboardingInputError(f"{path} 字幕结束须晚于开始：{s}")
                spoken_sec += end - start
                continue
            lines.append(s)
        return "\n".join(lines), spoken_sec
    cleaned = re.sub(r"\A---.*?---\s*", "", raw, flags=re.DOTALL)
    parsed = parse_script(cleaned)
    body = "\n".join(line for seg in parsed.segments for line in seg["spoken_lines"])
    if not body and not re.search(r"(?m)^#{2,3}\s|推荐短标题|【逐字口播】", cleaned):
        body = "\n".join(
            line.strip()
            for line in cleaned.splitlines()
            if line.strip() and not line.lstrip().startswith(("#", ">", "```", "|", "- ", "* "))
        )
    return body, 0.0


def extract_text_from_file(path: Path) -> str:
    text, _ = extract_text_and_duration(path)
    return text


def analyze_corpus(
    texts: list[str], srt_spoken_sec: float = 0.0, srt_eff_units: float = 0.0
) -> dict[str, Any]:
    if not texts:
        return {
            "sample_count": 0,
            "total_zh": 0,
            "sentence_p50_zh": 0,
            "sentence_p75_zh": 0,
            "wo_per_k": 0.0,
            "women_per_k": 0.0,
            "ni_per_k": 0.0,
            "top_connectors_per_k": [],
            "observed_openings": [],
            "observed_closings": [],
            "estimated_eff_units_per_min": None,
        }

    joined = "\n".join(texts)
    zh_chars = len(re.findall(r"[\u4e00-\u9fff]", joined))
    sents = [s.strip() for s in SENTENCE_BREAK.split(joined) if len(re.findall(r"[\u4e00-\u9fff]", s)) >= 2]
    sent_lens = sorted(len(re.findall(r"[\u4e00-\u9fff]", s)) for s in sents)

    def pct(q: float) -> int:
        return sent_lens[min(len(sent_lens) - 1, max(0, int(len(sent_lens) * q)))] if sent_lens else 0

    connector_rates = {
        term: round(joined.count(term) / max(1, zh_chars) * 1000.0, 2) for term in CONNECTOR_CANDIDATES
    }
    top_connectors = sorted(
        [(k, v) for k, v in connector_rates.items() if v > 0],
        key=lambda item: item[1],
        reverse=True,
    )[:6]

    openings: list[str] = []
    closings: list[str] = []
    for text in texts:
        parts = [p.strip() for p in SENTENCE_BREAK.split(text) if p.strip()]
        if parts:
            openings.append("。".join(parts[:2])[:80])
            closings.append(parts[-1][-50:])

    est_rate: float | None = None
    if srt_spoken_sec >= 30.0 and srt_eff_units > 0:
        raw_rate = srt_eff_units / (srt_spoken_sec / 60.0)
        est_rate = round(min(450.0, max(160.0, raw_rate)), 1)

    return {
        "sample_count": len(texts),
        "total_zh": zh_chars,
        "sentence_p50_zh": pct(0.50),
        "sentence_p75_zh": pct(0.75),
        "wo_per_k": round(joined.count("我") / max(1, zh_chars) * 1000.0, 2),
        "women_per_k": round(joined.count("我们") / max(1, zh_chars) * 1000.0, 2),
        "ni_per_k": round(joined.count("你") / max(1, zh_chars) * 1000.0, 2),
        "top_connectors_per_k": top_connectors,
        "observed_openings": openings,
        "observed_closings": closings,
        "estimated_eff_units_per_min": est_rate,
    }


def build_profile_payload(creator: str, stats: dict[str, Any]) -> dict[str, Any]:
    extra_rules: list[dict[str, Any]] = []
    top_terms = [term for term, rate in stats["top_connectors_per_k"] if rate >= 1.5][:3]
    if top_terms:
        extra_rules.append(
            {
                "kind": "substring_min",
                "min_zh": 1000,
                "terms": top_terms,
                "min_count": 2,
                "message": f"高频个人口语连接词（{'/'.join(top_terms)}）偏少，顺读检查是否洗得过书面",
            }
        )
    payload: dict[str, Any] = {
        "profile_name": creator,
        "creator_label": creator,
        "extends_default": True,
        "extra_banlist": {},
        "closing": {
            "required_signoff_groups": [],
            "required_signoff_message": "",
        },
        "extra_style_rules": extra_rules,
        "onboarding_stats": {
            "subtitle_line_p50_zh": stats.get("subtitle_line_p50_zh"),
            "sample_count": stats["sample_count"],
            "total_zh": stats["total_zh"],
            "sentence_p50_zh": stats["sentence_p50_zh"],
            "sentence_p75_zh": stats["sentence_p75_zh"],
            "wo_per_k": stats["wo_per_k"],
            "top_connectors_per_k": stats["top_connectors_per_k"],
            "estimated_eff_units_per_min": stats["estimated_eff_units_per_min"],
        },
    }
    if stats["estimated_eff_units_per_min"] is not None:
        rate = stats["estimated_eff_units_per_min"]
        payload["speech_rate"] = {
            "eff_units_per_min": rate,
            "timed_ranges": {
                "first": [round(rate - 25), round(rate + 35)],
                "middle": [round(rate - 35), round(rate + 25)],
                "last": [round(rate - 45), round(rate + 20)],
            },
        }
    return payload


def render_style_doc(creator: str, stats: dict[str, Any], previous: str = "") -> str:
    base = previous or STYLE_TEMPLATE.read_text(encoding="utf-8")
    base = re.sub(r"<!-- auto:start -->.*?<!-- auto:end -->", "", base, flags=re.S)
    # Migrate legacy documents without removing manual notes following the generated section.
    base = re.sub(
        r"(?m)^## 自动提取的样本特征.*\n(?:\n|- (?:句长中位数|人称密度|按 SRT 时间码估算语速|高频口语连接词).*\n"
        r"|- 样本常见(?:开头|收尾)：\n(?:  - .*\n)*)*",
        "",
        base,
    )
    rate = stats["estimated_eff_units_per_min"]
    source = "SRT 时间码估算" if rate is not None else "默认配置"
    if rate is None:
        rate = json.loads(DEFAULT_PROFILE_PATH.read_text(encoding="utf-8"))["speech_rate"][
            "eff_units_per_min"
        ]
    speed = f"- **常用语速**：{rate:g} 有效字/分钟（{source}，生效规则见 style-profile.json）。"
    base, n = re.subn(r"(?m)^- \*\*常用语速\*\*：.*$", speed, base, count=1)
    if not n:
        base += "\n" + speed

    summary_lines = [
        f"\n## 摘录参考（开收场不自动设为规则）（{creator}，共 {stats['sample_count']} 份 / {stats['total_zh']} 汉字）\n",
        f"- 正文句长中位数（P50，不含 SRT）：{stats['sentence_p50_zh']} 字；P75：{stats['sentence_p75_zh']} 字",
        f"- 人称密度（每千字）：「我」{stats['wo_per_k']} / 「我们」{stats['women_per_k']} / 「你」{stats['ni_per_k']}",
    ]
    if stats["sentence_p50_zh"] is None:
        summary_lines[1] = "- 正文句长暂无数据，字幕断行单独统计。"
    if stats.get("subtitle_line_p50_zh") is not None:
        summary_lines.append(f"- SRT 字幕行长中位数：{stats['subtitle_line_p50_zh']} 字")
    if stats["top_connectors_per_k"]:
        conn_str = "、".join(f"{k}({v}/千字)" for k, v in stats["top_connectors_per_k"])
        summary_lines.append(f"- 高频口语连接词：{conn_str}")
    if stats["observed_openings"]:
        summary_lines.append("- 样本常见开头：")
        for op in stats["observed_openings"][:5]:
            summary_lines.append(f"  - {op}")
    if stats["observed_closings"]:
        summary_lines.append("- 样本常见收尾：")
        for cl in stats["observed_closings"][:5]:
            summary_lines.append(f"  - {cl}")
    return base.rstrip() + "\n\n<!-- auto:start -->\n" + "\n".join(summary_lines) + "\n<!-- auto:end -->\n"


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _resolve_sample_dest(
    src: Path, samples_dir: Path, planned_hashes: dict[Path, str], src_hash: str
) -> tuple[Path, bool]:
    """Return (destination_path, is_duplicate_content)."""
    candidate = samples_dir / src.name
    candidates = [candidate]
    parent_tag = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+", "_", src.parent.name).strip("_") or "sample"
    candidates.append(samples_dir / f"{parent_tag}__{src.name}")
    for idx in range(2, 100):
        candidates.append(samples_dir / f"{parent_tag}__{src.stem}_{idx}{src.suffix}")

    for dst in candidates:
        if dst in planned_hashes:
            if planned_hashes[dst] == src_hash:
                return dst, True
            continue
        if dst.exists():
            if dst.resolve() == src.resolve() or _file_sha256(dst) == src_hash:
                return dst, True
            continue
        return dst, False
    raise OnboardingInputError(f"同名样本过多，请换文件名：{src}")


def init_style_profile(
    data_dir: Path,
    *,
    creator: str = "my-style",
    inputs: list[Path] | None = None,
    with_demo: bool = False,
    dry_run: bool = False,
    force: bool = False,
) -> list[str]:
    target = data_dir.expanduser().resolve()
    explicit_inputs = [Path(p).expanduser() for p in (inputs or [])]
    if with_demo:
        if explicit_inputs:
            raise OnboardingInputError("示例不能和个人样本同时导入")
        target = target.with_name(target.name + "-demo")
        if target.exists() and any(target.iterdir()):
            return [f"示例目录 {target} 已存在，请用新的 --data-dir 试用"]
    if explicit_inputs:
        missing = [str(p) for p in explicit_inputs if not p.is_file()]
        if missing:
            raise OnboardingInputError(
                "以下输入样本文件不存在或不可读取，未写入任何配置：" + ", ".join(missing)
            )
        source_files = [p.resolve() for p in explicit_inputs]
    elif with_demo:
        source_files = [DEMO_SAMPLE.resolve()]
    else:
        source_files = []

    samples_dir = target / "samples"
    profile_path = target / "style-profile.json"
    doc_path = target / "my-spoken-style.md"
    rebuild = force or not (profile_path.exists() or doc_path.exists())
    existing = sorted(
        p for p in samples_dir.glob("*") if not p.is_symlink() and p.is_file() and not p.name.startswith(".")
    )
    unique: dict[str, Path] = {}
    for path in existing + source_files:
        unique.setdefault(_file_sha256(path), path)
    source_files = list(unique.values())
    texts: list[str] = []
    prose = []
    line_lengths = []
    srt_spoken_sec = 0.0
    srt_eff_units = 0.0
    for src in source_files if rebuild else []:
        text, dur_sec = extract_text_and_duration(src)
        texts.append(text)
        if src.suffix.lower() == ".srt":
            line_lengths.extend(len(re.findall(r"[一-鿿]", line)) for line in text.splitlines())
        else:
            prose.append(text)
        if dur_sec > 0:
            srt_spoken_sec += dur_sec
            zh = len(re.findall(r"[\u4e00-\u9fff]", text))
            en = len(EN_TOKEN_RE.findall(text))
            srt_eff_units += zh + 1.8 * en

    stats = analyze_corpus(texts, srt_spoken_sec=srt_spoken_sec, srt_eff_units=srt_eff_units)
    prose_stats = analyze_corpus(prose)
    for key in ("sentence_p50_zh", "sentence_p75_zh"):
        stats[key] = prose_stats[key] if prose else None
    stats["subtitle_line_p50_zh"] = sorted(line_lengths)[len(line_lengths) // 2] if line_lengths else None
    profile_payload = build_profile_payload(creator, stats)
    previous = doc_path.read_text(encoding="utf-8") if rebuild and doc_path.exists() else ""
    style_doc = render_style_doc(creator, stats, previous)

    actions = [
        "按以下样本重建配置和说明书自动区："
        if rebuild
        else "仅加入样本，原配置与说明书不变；可用 --force 按全部样本重建"
    ]
    if rebuild:
        actions.extend(f"  {src}" for src in source_files)

    def write_file(path: Path, content: str) -> None:
        if not rebuild:
            actions.append(f"skip (exists): {path}")
            return
        actions.append(f"{'would write' if dry_run else 'write'}: {path}")
        if not dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    write_file(
        target / "style-profile.json", json.dumps(profile_payload, ensure_ascii=False, indent=2) + "\n"
    )
    write_file(target / "my-spoken-style.md", style_doc)

    if not source_files:
        if samples_dir.exists():
            actions.append(f"skip (exists): {samples_dir}")
        else:
            actions.append(f"{'would mkdir' if dry_run else 'mkdir'}: {samples_dir}")
            if not dry_run:
                samples_dir.mkdir(parents=True, exist_ok=True)
        if rebuild:
            actions.append(
                "note: 未提供输入样本（sample_count=0）；后续有 3–5 份 SRT 或口播稿时可加 --inputs ... --force 重新建档"
            )
        return actions

    if not dry_run:
        samples_dir.mkdir(parents=True, exist_ok=True)

    planned_hashes: dict[Path, str] = {}
    for src_hash, src in unique.items():
        dst, is_dup = _resolve_sample_dest(src, samples_dir, planned_hashes, src_hash)
        if is_dup or src.resolve() == dst.resolve():
            actions.append(f"skip (same content): {dst}")
            continue
        planned_hashes[dst] = src_hash
        actions.append(f"{'would copy' if dry_run else 'copy'}: {dst}")
        if not dry_run:
            shutil.copy2(src, dst)

    return actions


def default_data_dir() -> Path:
    env_home = os.environ.get("OIL_VIDEO_SCRIPT_HOME")
    if env_home:
        return Path(env_home).expanduser()
    return Path.home() / ".oil-video-script"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从 3-5 份过往字幕或口播稿初始化个人口播风格档")
    parser.add_argument("--data-dir", type=Path, default=default_data_dir(), help="个人风格目录")
    parser.add_argument("--creator", default="my-style", help="风格配置名称")
    parser.add_argument(
        "--inputs", nargs="*", type=Path, default=[], help="3-5 份历史 .srt 或 .md 口播样本路径"
    )
    parser.add_argument("--with-demo", action="store_true", help="使用内置脱敏示例初始化")
    parser.add_argument("--dry-run", action="store_true", help="仅预览输出，不写入磁盘")
    parser.add_argument("--force", action="store_true", help="按已有与新增样本重建 JSON 和说明书自动区")
    args = parser.parse_args(argv)

    try:
        actions = init_style_profile(
            args.data_dir,
            creator=args.creator,
            inputs=args.inputs,
            with_demo=args.with_demo,
            dry_run=args.dry_run,
            force=args.force,
        )
    except (ValueError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    for line in actions:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
