#!/usr/bin/env python3
"""Read local account snapshots. One measurement per series and platform, no score."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import correlation, median
from typing import Any

from workspace_paths import data_source, resolve_data_dir

if sys.version_info < (3, 10):
    raise SystemExit("oil-content-plan 需要 Python 3.10 或更高版本。")

CN = timezone(timedelta(hours=8))
DEFAULT_PLATFORMS = {"xiaohongshu": "小红书", "douyin": "抖音", "bilibili": "B 站"}
RANK_METRIC_BY_PLATFORM = {"xiaohongshu": "ctr", "douyin": "c5"}
DEFAULT_SNAPSHOT_GLOBS = ["*.json", "**/cn_platforms_????????.json"]
WINDOWS = {"24h": (24, 48), "48h": (48, 72), "D7": (168, 192), "D14": (336, 360)}


class ProfileError(ValueError):
    """配置文件读取或 JSON 语法错误。"""


def date(x: Any) -> datetime:
    if isinstance(x, bool):
        raise ValueError("日期不能是布尔值")
    if isinstance(x, (float, int)):
        return datetime.fromtimestamp(x, CN)
    dt = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    return dt.astimezone(CN) if dt.tzinfo else dt.replace(tzinfo=CN)


def first(row: dict[str, Any], *keys: str) -> Any:
    return next((row[k] for k in keys if row.get(k) is not None), None)


def number(x: Any) -> float | None:
    value = _parse_number(x)
    if value is not None and (not math.isfinite(value) or value < 0):
        raise ValueError(f"无效指标 {x!r}")
    return value


def _parse_number(x: Any) -> float | None:
    if x in (None, "", "-", "--"):
        return None
    s = str(x).strip().replace(",", "")
    if s.endswith("%"):
        return float(s[:-1]) / 100
    m = re.fullmatch(r"(?:(\d+)分)?([\d.]+)(?:秒|s)", s)
    return int(m[1] or 0) * 60 + float(m[2]) if m else float(s)


def metrics(r: dict[str, Any]) -> dict[str, float | None]:
    views = number(first(r, "views", "play"))
    saves = number(first(r, "saves", "fav", "favorites", "favs"))
    return dict(
        views=views,
        save_rate=saves / views if views and saves is not None else None,
        exposure=number(first(r, "impressions", "imp")),
        ctr=number(first(r, "cover_ctr", "ctr")),
        c5=number(first(r, "complete_5s_rate", "completion_5s_rate", "c5")),
        guest=number(first(r, "visitor_play_ratio", "visitor_view_ratio", "guest_ratio")),
        seconds=number(
            first(r, "avg_watch_sec", "avg_view_sec", "avgsec", "avgdur", "avg_play_duration_str")
        ),
    )


def title(r: dict[str, Any]) -> str:
    value = first(r, "title_raw", "title")
    if value is not None and not isinstance(value, str):
        raise ValueError("标题必须为字符串")
    return (value or "").strip()


def without_tags(text: str) -> str:
    return re.sub(r"(?:\s+#[^#\s]+)+$", "", text).strip()


def validate_profile(cfg: dict[str, Any]) -> None:
    platforms = cfg.get("platforms", DEFAULT_PLATFORMS)
    if not isinstance(platforms, dict) or not platforms or not all(
        isinstance(v, str) and v.strip() for pair in platforms.items() for v in pair
    ):
        raise ProfileError("platforms 必须是非空的平台标识到名称的字符串映射")
    globs = cfg.get("snapshot_globs", DEFAULT_SNAPSHOT_GLOBS)
    if not isinstance(globs, list) or not globs or not all(
        isinstance(g, str) and g.strip() and not Path(g).is_absolute()
        and ".." not in Path(g).parts for g in globs
    ):
        raise ProfileError("snapshot_globs 必须是相对路径模式列表")
    for key in ("snapshot_root", "unified_db_relpath"):
        if cfg.get(key) is not None and (not isinstance(cfg[key], str) or not cfg[key].strip()):
            raise ProfileError(f"{key} 必须是非空路径")


def load_profile(data_dir: Path, explicit_profile: Path | None) -> tuple[dict[str, Any], Path | None]:
    candidate = explicit_profile.expanduser().resolve() if explicit_profile else data_dir / "profile.json"
    if not candidate.is_file():
        if explicit_profile:
            raise ProfileError(f"找不到配置文件：{candidate}（请检查 --profile 路径或先运行 init_workspace.py）")
        return {}, None
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProfileError(f"配置文件解析失败：{candidate}（{exc}）。请修正 JSON 语法后重试。") from exc
    if not isinstance(data, dict):
        raise ProfileError(f"配置文件顶层必须是 JSON 对象：{candidate}")
    try:
        validate_profile(data)
    except ProfileError as exc:
        raise ProfileError(f"{candidate} {exc}") from exc
    return data, candidate


def resolve_snapshot_root(
    explicit_root: Path | None,
    data_dir: Path,
    profile: dict[str, Any],
    profile_path: Path | None,
) -> Path | None:
    if explicit_root is not None:
        return explicit_root.expanduser().resolve()
    configured = profile.get("snapshot_root")
    if isinstance(configured, str) and configured.strip():
        raw = Path(configured).expanduser()
        if raw.is_absolute():
            return raw.resolve()
        base = profile_path.parent if profile_path is not None else data_dir
        return (base / raw).resolve()
    return data_dir / "snapshots"


def _read_csv_rows(path: Path, columns: str) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if not set(columns.split()).issubset(fields) or len(set(fields)) != len(fields):
            raise ProfileError(f"{path} 表头应包含 {columns}")
        rows = []
        for row in reader:
            location = f"{path}:{reader.line_num}"
            if None in row or None in row.values():
                raise ProfileError(f"{location} 列数错误")
            row = {k: row[k].strip() for k in columns.split()}
            if not row["work"]:
                raise ProfileError(f"{location} 缺 work")
            if "minute" in row:
                if not all(row[k] for k in ("platform", "title", "tier")):
                    raise ProfileError(f"{location} 缺平台、标题或分层")
                try:
                    if not re.search(r"[T ]\d{2}:\d{2}", row["minute"]):
                        raise ValueError
                    row["minute"] = str(date(row["minute"]))[:16]
                except (ValueError, OverflowError) as exc:
                    raise ProfileError(f"{location} minute 日期无效") from exc
            rows.append(row)
        return rows


def _discover_snapshot_files(root: Path, globs: list[str]) -> list[Path]:
    if not root.is_dir():
        return []
    seen: set[Path] = set()
    files: list[Path] = []
    for pattern in globs:
        for path in sorted(root.glob(pattern)):
            if path.is_symlink() or not path.is_file():
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            files.append(path)
    return sorted(files, key=lambda p: str(p))


def load(
    root: Path | None,
    cutoff: datetime,
    *,
    data_dir: Path | None = None,
    profile: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], Counter[str]]:
    cfg = profile or {}
    platforms: dict[str, str] = cfg.get("platforms") or DEFAULT_PLATFORMS
    labels_dir = data_dir if data_dir is not None else resolve_data_dir(None)
    validate_profile(cfg)
    labels = {}
    for row in _read_csv_rows(labels_dir / "angle-labels.csv", "work task series opening"):
        row["series"] = row["series"] or row["work"]
        labels[row["work"]] = row
    aliases = defaultdict(set)
    stripped = defaultdict(set)

    def register(p, minute, name, key):
        aliases[p, minute, name].add(key)
        stripped[p, minute, without_tags(name)].add(key)

    for row in _read_csv_rows(labels_dir / "post-map.csv", "platform minute title work tier"):
        register(row["platform"], row["minute"], row["title"], (row["work"], row["tier"]))
    ids: dict[tuple[str, str], tuple[str, str]] = {}
    rows: list[dict[str, Any]] = []
    blocked: dict[str, str] = {}
    bad_posts: dict[tuple[str, str], str] = {}
    skipped: Counter[str] = Counter()

    unified_rel = cfg.get("unified_db_relpath")
    old = (root / unified_rel) if (root is not None and isinstance(unified_rel, str) and unified_rel) else None

    def warn(kind, source, detail):
        skipped[kind] += 1
        print(f"警告 {source} {kind} {detail}", file=sys.stderr)

    db = {}
    works = {}
    if old and old.is_file():
        try:
            db = json.loads(old.read_text(encoding="utf-8"))
            if not isinstance(db, dict) or not isinstance(db.get("platform_records"), list):
                raise ValueError("缺少 platform_records 数组")
            works = {w["work_id"]: w for w in db["works"]}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            warn("坏快照", old, exc)
            db = {}

    def append(
        p: str,
        r: dict[str, Any],
        pub: datetime,
        capture: datetime,
        key: tuple[str, str],
        source: Path,
        raw: bool = False,
    ) -> None:
        if capture > cutoff or pub > capture:
            return
        work, tier = key
        if work not in labels:
            skipped["未标注"] += 1
            return
        pair = (p, work)
        status = r.get("paid_status")
        paid = r.get("paid")
        verified = r.get("organic_verified")
        invalid = False
        for field, flag in (("paid", paid), ("organic_verified", verified)):
            if flag is not None and not isinstance(flag, bool):
                warn("状态字段异常", source, f"{p} {work} {field} 应为布尔值")
                invalid = True
        if status is not None and not isinstance(status, str):
            warn("状态字段异常", source, f"{p} {work} paid_status 应为字符串")
            invalid = True
            status = None
        if raw:
            commercial = works[work].get("work_commercial_flag")
            if commercial and commercial != "none":
                blocked[work] = commercial
            if not r.get("include_in_organic_model"):
                bad_posts[pair] = "不进自然样本"
        if isinstance(status, str):
            status = status.strip()
        if status and not status.startswith("organic_"):
            blocked[work] = status
        if paid is True:
            blocked[work] = "投流"
        if r.get("adorder_id") or r.get("sponsored") or r.get("commercial"):
            blocked[work] = "商单"
        try:
            if number(first(r, "traffic_incentive_plays", "inc")):
                bad_posts[pair] = "激励"
            values = metrics(r)
        except (ValueError, OverflowError) as exc:
            warn("脏指标行", source, f"{p} {work} {exc}")
            return
        if any(
            r.get(k)
            for k in ("limit_state", "status_in_reviewing", "status_self_see", "reject_reason", "anomaly_flags")
        ):
            bad_posts[pair] = "状态异常"
        if r.get("audit_status", 1) != 1:
            bad_posts[pair] = "审核状态待核"

        is_verified = not invalid and (
            verified is True or (verified is None and status == "organic_confirmed")
        )
        rows.append(
            dict(
                **labels[work],
                **values,
                platform=p,
                tier=tier,
                title=title(r),
                pub=pub,
                capture=capture,
                age=(capture - pub).total_seconds() / 3600,
                source=source.name,
                verified=is_verified,
            )
        )

    row_errors = (ValueError, KeyError, TypeError, OverflowError, OSError)
    for index, r in enumerate(db.get("platform_records", []), 1):
        try:
            p, work = r["platform"], r["work_id"]
            if p not in platforms or work not in labels or r.get("post_format") != "video":
                continue
            if r.get("video_age_hours") is None:
                warn("缺片龄", old, index)
                continue
            pub = date(r["publish_time"])
            capture = pub + timedelta(hours=number(r["video_age_hours"]))
            if capture > cutoff:
                continue
            key = (work, works[work]["topic_tier"])
            if r.get("platform_post_id"):
                ids[p, str(r["platform_post_id"])] = key
            register(p, str(pub)[:16], title(r), key)
            append(p, r, pub, capture, key, old, True)
        except row_errors as exc:
            warn("坏记录", old, f"{index} {exc}")

    if root is not None:
        globs = cfg.get("snapshot_globs", DEFAULT_SNAPSHOT_GLOBS)
        for src in _discover_snapshot_files(root, globs):
            if old is not None and src.resolve() == old.resolve():
                continue
            try:
                snap = json.loads(src.read_text(encoding="utf-8"))
                if not isinstance(snap, dict) or not isinstance(snap.get("platforms"), dict):
                    raise ValueError("缺少 platforms 对象")
            except (OSError, ValueError) as exc:
                warn("坏快照", src, exc)
                continue
            for p in platforms:
                if p not in snap["platforms"]:
                    continue
                section = snap["platforms"][p]
                try:
                    if not isinstance(section, dict) or not isinstance(section.get("items"), list):
                        raise ValueError("缺少 items 数组")
                    if not section["items"]:
                        continue
                    capture = date(section.get("captured_at") or snap["meta"]["captured_at"])
                except row_errors as exc:
                    warn("坏记录", src, f"{p} {exc}")
                    continue
                if capture > cutoff:
                    continue
                for index, r in enumerate(section["items"], 1):
                    try:
                        if not isinstance(r, dict):
                            raise ValueError("记录必须是对象")
                        pub = date(first(r, "publish_time", "time", "pub"))
                        if pub > capture:
                            raise ValueError("发布日期晚于采集日期")
                        identifier = first(r, "item_id", "note_id", "bvid", "video_id", "id")
                        if identifier is not None and type(identifier) not in (int, str):
                            raise ValueError("帖子 ID 必须为字符串或整数")
                        key = ids.get((p, str(identifier))) if identifier else None
                        if not key:
                            name, minute = title(r), str(pub)[:16]
                            if not name:
                                raise ValueError("缺少可匹配标题或已知 ID")
                            matches = aliases.get((p, minute, name)) or stripped.get(
                                (p, minute, without_tags(name)), set()
                            )
                            if len(matches) != 1:
                                warn("未配对", src, f"{p} {index} 候选数 {len(matches)}")
                                continue
                            key = next(iter(matches))
                        if identifier:
                            ids[p, str(identifier)] = key
                        append(p, r, pub, capture, key, src)
                    except row_errors as exc:
                        warn("坏记录", src, f"{p} {index} {exc}")

    previous: dict[tuple[str, str], dict[str, Any]] = {}
    for r in sorted(rows, key=lambda x: x["capture"]):
        pair = (r["platform"], r["work"])
        r["excluded"] = blocked.get(r["work"]) or bad_posts.get(pair)
        prev = previous.get(pair)
        if prev and prev["seconds"] and r["seconds"] and prev["views"] and r["views"]:
            if r["seconds"] * r["views"] < prev["seconds"] * prev["views"] or r["seconds"] > 2 * prev["seconds"]:
                r["review"] = "人均时长跨截点异常，需复核"
        if "review" in r:
            r["seconds_raw"] = r["seconds"]
            r["seconds"] = None
        previous[pair] = r
    return rows, skipped


def select(rows: list[dict[str, Any]], lo: float, hi: float, metric: str) -> list[dict[str, Any]]:
    # Prefer newest independent episode, then earliest observation within this age band.
    chosen: dict[str, dict[str, Any]] = {}
    for r in sorted(rows, key=lambda x: (x["pub"], -x["age"], x["work"])):
        if not r["excluded"] and lo <= r["age"] < hi and r[metric] is not None:
            chosen[r["series"]] = r
    return sorted(chosen.values(), key=lambda r: r["pub"], reverse=True)


def rank_check(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    pairs = [(r[metric], r["views"]) for r in rows if r[metric] is not None and r["views"] is not None]

    def ranks(xs: tuple[float, ...]) -> list[float]:
        return [sum(t < x for t in xs) + xs.count(x) / 2 for x in xs]

    if len(pairs) < 3 or any(len(set(x)) < 2 for x in zip(*pairs)):
        return {"n": len(pairs), "rho": None}
    return {"n": len(pairs), "rho": round(correlation(*(ranks(xs) for xs in zip(*pairs))), 3)}


def summarize(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    vals = [r[metric] for r in rows]
    mid = median(vals) if vals else None
    low = next((r for r in rows if r[metric] < mid), None) if mid is not None else None
    return dict(
        n=len(rows),
        median=mid,
        maximum=max(vals, default=None),
        without_best=median(sorted(vals)[:-1]) if len(vals) > 1 else None,
        recent_below_median=low and [low["title"], low[metric]],
        confidence="弱" if vals else "未知",
        reason="历史累计，只能描述样本，未做新片验证" if vals else "本窗无可比记录",
        samples=rows,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, help="个人数据目录（含 angle-labels.csv、post-map.csv）")
    parser.add_argument("--profile", type=Path, help="个人 profile.json 路径")
    parser.add_argument("--root", type=Path, help="本地数据快照目录（默认读 profile.json 或 <data-dir>/snapshots）")
    parser.add_argument("--as-of", default=datetime.now(CN).isoformat())
    parser.add_argument("--window", choices=WINDOWS, default="D7")
    parser.add_argument("--age-days", nargs=2, type=int, metavar=("START", "END"))
    parser.add_argument("--task")
    parser.add_argument("--tier", help="受众分层标签（默认推荐 A/B/C，支持自定义分层）")
    parser.add_argument("--opening")
    parser.add_argument("--metric", choices=list(metrics({})), default="views")
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args(argv)

    try:
        cutoff = date(args.as_of)
    except (ValueError, OverflowError):
        parser.error("--as-of 日期无效")
    lo, hi = [24 * x for x in args.age_days] if args.age_days else WINDOWS[args.window]
    if not 0 <= lo < hi:
        parser.error("片龄范围无效")

    data_dir = resolve_data_dir(args.data_dir)
    try:
        profile, profile_path = load_profile(data_dir, args.profile)
        print(f"数据目录来源 {data_source(args.data_dir)}: {data_dir}，配置 {profile_path or '默认'}", file=sys.stderr)
        snapshot_root = resolve_snapshot_root(args.root, data_dir, profile, profile_path)
        platforms = profile.get("platforms", DEFAULT_PLATFORMS)
        rows, skipped = load(snapshot_root, cutoff, data_dir=data_dir, profile=profile)
    except (ValueError, OSError, csv.Error, NotImplementedError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    result: dict[str, Any] = dict(
        as_of=cutoff,
        hours=[lo, hi],
        metric=args.metric,
        skipped=skipped,
        excluded=sorted({f"{r['platform']} {r['work']} {r['excluded']}" for r in rows if r["excluded"]}),
    )
    if not rows:
        result["notice"] = "没有匹配的历史数据，请核对数据目录、快照和日期（可用 init_workspace.py 初始化）"
    if args.audit:
        result["audit"] = rows
    if not args.task and not args.tier:
        result["notice"] = "请用 --tier 或 --task 指定受众或任务，未选择的组不作判断"

    for p, name in platforms.items():
        pool = [
            r
            for r in rows
            if r["platform"] == p
            and cutoff - timedelta(days=90) <= r["pub"] < cutoff
            and (not args.tier or r["tier"] == args.tier)
        ]
        topic = [r for r in pool if args.task and r["task"] == args.task]
        angle = [r for r in topic if args.opening and r["opening"] == args.opening]
        result[name] = {}
        rank_field = RANK_METRIC_BY_PLATFORM.get(p)
        for scope, group in [("题材背景", pool if args.tier else []), ("同任务", topic), ("同任务与讲法", angle)]:
            confirmed = select([r for r in group if r["verified"]], lo, hi, args.metric)
            used = {r["series"] for r in confirmed}
            other = select([r for r in group if not r["verified"] and r["series"] not in used], lo, hi, args.metric)
            for suffix, subset in [("已核", confirmed), ("投放未核参考", other)]:
                card = summarize(subset, args.metric)
                if rank_field is not None:
                    card[rank_field + "_vs_views"] = rank_check(subset, rank_field)
                result[name][scope + "·" + suffix] = card

    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
