#!/usr/bin/env python3
"""检查提词稿格式与口播风格。支持通过 --data-dir / --profile 加载个人风格配置。"""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, NamedTuple

if sys.version_info < (3, 10):
    raise SystemExit("oil-video-script 需要 Python 3.10 或更高版本。")

SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROFILE_PATH = SKILL_ROOT / "references" / "default-style-profile.json"

NOT_A_BUT_B_RE = re.compile(
    r"(?:(?:不是|不去|不让|不会|并非|不要|不再)[^。！？\n]{2,60}而是|"
    r"(?:不只是|不仅是|还不只是)[^。！？\n]{2,50}更)"
)

TIMED_SEC_RE = re.compile(
    r"^#{2,3}\s*\[(\d{2}):(\d{2})\s*[–\-~]\s*(\d{2}):(\d{2})\]\s*(.*)$"
)
CLEAN_SEC_RE = re.compile(r"^#{2,3}\s+(.*)$")
SHOT_RE = re.compile(
    r"镜\s*\d+\s*[（(][`]?(\d{2}):(\d{2})\s*[–\-~]\s*(\d{2}):(\d{2})[`]?[，,\s]*(\d+)s?[）)]"
)
PAUSE_RE = re.compile(
    r"(?:静停\s*[`]?(\d+)(?:[–\-~]\d+)?\s*(?:秒|s)[`]?|[`]?(\d+)(?:[–\-~]\d+)?\s*(?:秒|s)[`]?\s*静停)"
)
SENTENCE_BREAK = re.compile(r"[。！？!?\n]+|(?<!\d)\.(?=\s|$|[\u4e00-\u9fff])")
TITLE_RE = re.compile(r"推荐短标题[^《\n]*《([^》\n]+)》")
EN_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9._/\-]*|\d+(?:\.\d+)?")


class ScriptAuditError(ValueError):
    """输入稿件或风格配置文件读取失败。"""


def resolve_profile_path(profile_path: Path | None = None, data_dir: Path | None = None) -> Path | None:
    if profile_path is not None:
        resolved = Path(profile_path).expanduser().resolve()
        if not resolved.is_file():
            raise ScriptAuditError(f"找不到风格配置文件：{resolved}（请检查 --profile 路径）")
        return resolved
    if data_dir is not None:
        candidate = Path(data_dir).expanduser().resolve() / "style-profile.json"
        if not candidate.is_file():
            raise ScriptAuditError(
                f"在数据目录中未找到 style-profile.json：{candidate}（请先运行 init_style_profile.py 或省略 --data-dir 使用默认配置）"
            )
        return candidate
    env_profile = os.environ.get("OIL_VIDEO_SCRIPT_PROFILE")
    if env_profile:
        resolved = Path(env_profile).expanduser().resolve()
        if not resolved.is_file():
            raise ScriptAuditError(f"环境变量 OIL_VIDEO_SCRIPT_PROFILE 指向的文件不存在：{resolved}")
        return resolved
    env_home = os.environ.get("OIL_VIDEO_SCRIPT_HOME")
    if env_home:
        candidate = Path(env_home).expanduser().resolve() / "style-profile.json"
        if candidate.is_file():
            return candidate
    return None


def _positive(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def validate_style(profile: dict[str, Any]) -> dict[str, Any]:
    speech = profile["speech_rate"]
    for name in ("eff_units_per_min", "en_weight"):
        if not isinstance(speech, dict) or not _positive(speech.get(name)):
            raise ScriptAuditError(f"speech_rate.{name} 必须为有限正数")
    ranges = speech.get("timed_ranges")
    for name in ("first", "middle", "last"):
        pair = ranges.get(name) if isinstance(ranges, dict) else None
        if not (isinstance(pair, list) and len(pair) == 2
                and all(map(_positive, pair)) and pair[0] < pair[1]):
            raise ScriptAuditError(f"speech_rate.timed_ranges.{name} 应为递增的两个正数")

    def check_regex(path, value):
        try:
            re.compile(value)
        except (TypeError, re.error, OverflowError) as exc:
            raise ScriptAuditError(f"{path} 正则表达式无效：{exc}") from exc

    for key, pattern in profile.get("voice_signatures", {}).items():
        check_regex(f"voice_signatures.{key}", pattern)
    opening = profile["opening"]
    if opening.get("late_topic") is not None:
        for key in ("pattern", "unless_first_two"):
            check_regex(f"opening.late_topic.{key}", opening["late_topic"].get(key))
    for index, rule in enumerate(opening.get("forbid_opening_patterns") or []):
        check_regex(f"opening.forbid_opening_patterns[{index}].pattern", rule.get("pattern"))
    for index, rule in enumerate(profile.get("style_rules", [])):
        if rule.get("kind") in ("regex_min", "regex_max"):
            check_regex(f"style_rules[{index}].pattern", rule.get("pattern"))
    closing = profile["closing"]
    if closing.get("forbid_regex") is not None:
        check_regex("closing.forbid_regex", closing["forbid_regex"])
    return profile


def load_style_profile(profile_path: Path | None = None, data_dir: Path | None = None) -> dict[str, Any]:
    base = json.loads(DEFAULT_PROFILE_PATH.read_text(encoding="utf-8"))
    chosen = resolve_profile_path(profile_path, data_dir)
    if chosen is None:
        return validate_style(base)

    try:
        override = json.loads(chosen.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ScriptAuditError(f"风格配置文件解析失败：{chosen}（{exc}）。请修正 JSON 语法后重试。") from exc
    if not isinstance(override, dict):
        raise ScriptAuditError(f"风格配置文件顶层必须是 JSON 对象：{chosen}")

    for key in ("speech_rate", "opening", "closing", "voice_signatures", "sentence_pacing", "custom_checks"):
        if key in override and not isinstance(override[key], dict):
            raise ScriptAuditError(f"{key} 必须是对象")
    if not override.get("extends_default", False):
        merged = copy.deepcopy(base)
        for key, value in override.items():
            if key in ("speech_rate", "opening", "closing", "sentence_pacing", "custom_checks") and isinstance(value, dict):
                merged[key] = {**merged.get(key, {}), **value}
            else:
                merged[key] = value
        return validate_style(merged)

    merged = copy.deepcopy(base)
    for key in ("profile_name", "creator_label", "breath_signature_key", "screencast_signature_key"):
        if key in override:
            merged[key] = override[key]
    for key in ("speech_rate", "opening", "closing", "sentence_pacing", "voice_signatures", "custom_checks"):
        if isinstance(override.get(key), dict):
            merged[key] = {**merged.get(key, {}), **override[key]}
    if isinstance(override.get("banlist"), dict):
        merged["banlist"] = override["banlist"]
    if isinstance(override.get("extra_banlist"), dict):
        for tier, words in override["extra_banlist"].items():
            existing = list(merged["banlist"].get(tier, []))
            for w in words:
                if w not in existing:
                    existing.append(w)
            merged["banlist"][tier] = existing
    if isinstance(override.get("style_rules"), list):
        merged["style_rules"] = override["style_rules"]
    if isinstance(override.get("extra_style_rules"), list):
        merged["style_rules"] = list(merged.get("style_rules", [])) + list(override["extra_style_rules"])
    return validate_style(merged)


def _sec(mm: str, ss: str) -> int:
    return int(mm) * 60 + int(ss)


def _zh_count(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def _en_count(text: str) -> int:
    return len(EN_TOKEN_RE.findall(text))


def _zh_only(text: str) -> str:
    return "".join(re.findall(r"[\u4e00-\u9fff]", text))


def _find_near_duplicate_sents(sents: list[str], window: int = 6) -> list[dict[str, Any]]:
    """Detect repeated long phrases / redundant claims across nearby sentences."""
    hits: list[dict[str, Any]] = []
    zh_sents = [_zh_only(s) for s in sents]
    ngram_sets = [
        {z[k : k + 4] for k in range(len(z) - 3)} if len(z) >= 4 else set()
        for z in zh_sents
    ]
    for i in range(len(sents)):
        if len(zh_sents[i]) < 12:
            continue
        for j in range(i + 1, min(len(sents), i + window + 1)):
            if len(zh_sents[j]) < 12:
                continue
            shared = ngram_sets[i] & ngram_sets[j]
            if len(shared) >= 5:
                hits.append({
                    "sent_a_idx": i + 1,
                    "sent_b_idx": j + 1,
                    "shared_4grams": len(shared),
                    "sent_a": sents[i][:45],
                    "sent_b": sents[j][:45],
                })
    return hits


def _norm_spoken(text: str) -> str:
    s = re.sub(r"`([^`]+)`", r"\1", text)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def opening_review(title: str, body: str, profile: dict[str, Any]) -> tuple[str, list[str]]:
    """只找值得听回去的地方，无法从文本确认画面或因果。"""
    parts = [p.strip() for p in SENTENCE_BREAK.split(body) if p.strip()]
    if not parts:
        return "", []
    if not re.search(r"[。！？!?]", body):
        return body[:120], ["字幕未断句，请按意思核对开头和标题"]
    opening = "".join(re.findall(r"[^。！？!?\n]+[。！？!?\n]*", body)[:3]).strip()
    notes: list[str] = []
    topic = re.sub(
        r"如何|怎么|从零到一|分享|一个|今天|我们|大家|我的|视频|工具|功能|使用|设计方法",
        " ",
        title.lower(),
    )
    keys = re.findall(r"[a-z][a-z0-9]+", topic) + re.findall(r"(?=([\u4e00-\u9fff]{2}))", topic)
    numbers = re.findall(r"\d+(?:\.\d+)?(?:\s*万)?", re.sub(r"从\s*0\s*到\s*1", "", topic))
    if keys and not any(k in opening.lower() for k in keys):
        notes.append("前三句没认出标题里的对象，请核对任务或首屏")
    if any(n.replace(" ", "") not in opening.replace(" ", "") for n in numbers):
        notes.append("标题数字尚未出现，请核对口径或画面")
    follow = "。".join(parts[1:4]) or opening
    concrete = re.search(
        r"左边|右边|刚刚录|双击|拖[动拽]|点击|打开.{1,12}(?:面板|项目|文件)|迁移|相比|换成|改成|搜不到|找不到|做出|做.{0,6}页面|"
        r"用了.{1,8}[天周月年]|半年|个月|\d+\s*(?:万|块|元|杯|期|分钟|秒|小时|星|Star|度|克|毫升|公里|步|次)|"
        r"[一二两三四五六七八九十百千万]+\s*(?:天|周|月|年|公里|米|分钟|秒|小时|次|步|块|元|杯|期|度|克)|"
        r"导出|删除|恢复|撤销|点错|剪辑一下|最近|前两天|之前|聊天|发布|推出|开源|买|入手|体验|感受|"
        r"遇到.{1,10}问题|会不会有一种感受|实测|测试|对比|花了|省了|试了|做完|跑了|走了|发现|总结|平时|每天|每周|案例|例子",
        follow,
    )
    if not concrete:
        notes.append("请听第 2–3 句，是否已经落到具体对象、使用时长、真实背景或对比")
        if re.search(r"新功能|最近更新|更新了|新增了", opening):
            notes.append("像在报更新清单，试着先说能做什么")

    opening_cfg = profile.get("opening") or {}
    late_cfg = opening_cfg.get("late_topic")
    if isinstance(late_cfg, dict):
        sent_idx = int(late_cfg.get("sentence_index", 2))
        target_part = parts[sent_idx] if len(parts) > sent_idx else ""
        first_two = parts[0] + (parts[1] if len(parts) > 1 else "")
        if re.search(late_cfg["pattern"], target_part) and not re.search(
            late_cfg["unless_first_two"], first_two
        ):
            notes.append(late_cfg["message"])

    for item in opening_cfg.get("forbid_opening_patterns") or []:
        if re.search(item["pattern"], body[:200]):
            notes.append(item["message"])

    for pattern, hint in [
        (r"系统梳理|不同的角度|全面的了解|希望.{0,16}帮助|颠覆你的认知|建议先收藏", "这句话换个选题也成立，试着说一件具体的事"),
        (r"接下来.{0,25}(?:方面|讲|介绍|首先|、)|从.{1,20}个方面|、[^。]{1,12}、", "可能先报了目录"),
        (r"感谢|谢谢大家.{0,6}支持", "感谢是否挡住了正题"),
        (r"文字版|看一下原文|扫码|加群|报名|购买课程|链接在", "检查开头是否先导流"),
    ]:
        hit = re.search(pattern, opening)
        if hit:
            notes.append(f"「{hit.group()}」{hint}")
    return opening, notes


def closing_review(body: str, total_zh: int, profile: dict[str, Any]) -> list[str]:
    """检查完整稿结尾是否符合配置要求（短开场试写跳过）。"""
    closing_cfg = profile.get("closing") or {}
    min_zh = int(closing_cfg.get("min_zh", 300))
    if total_zh < min_zh:
        return []
    tail = body.strip()[-100:]
    notes: list[str] = []
    forbid_regex = closing_cfg.get("forbid_regex")
    if forbid_regex and re.search(forbid_regex, tail):
        notes.append(closing_cfg.get("forbid_message") or "结尾出现求互动或下期见话术，建议直接干脆收尾")
    signoff_groups = closing_cfg.get("required_signoff_groups") or []
    if signoff_groups:
        has_signoff = all(any(phrase in tail for phrase in group) for group in signoff_groups)
        if not has_signoff and closing_cfg.get("required_signoff_message"):
            notes.append(closing_cfg["required_signoff_message"])
    return notes


def _evaluate_style_rules(
    clean_spoken: str,
    total_zh: int,
    sig_counts: dict[str, int],
    profile: dict[str, Any],
) -> list[str]:
    warnings: list[str] = []
    for rule in profile.get("style_rules") or []:
        min_zh = int(rule.get("min_zh", 0))
        max_zh = rule.get("max_zh")
        if total_zh < min_zh:
            continue
        if max_zh is not None and total_zh >= int(max_zh):
            continue
        unless_sig = rule.get("unless_sig_gt0")
        if unless_sig and sig_counts.get(unless_sig, 0) > 0:
            continue

        kind = rule.get("kind")
        msg_tpl = str(rule.get("message", ""))

        if kind == "substring_min":
            terms = rule.get("terms") or []
            cnt = sum(clean_spoken.count(t) for t in terms)
            per_k = cnt / max(1, total_zh) * 1000.0
            min_count = rule.get("min_count")
            min_per_k = rule.get("min_per_k")
            hit = (min_count is not None and cnt < int(min_count)) or (
                min_per_k is not None and per_k < float(min_per_k)
            )
            if hit:
                warnings.append(msg_tpl.format(count=cnt, per_k=per_k))

        elif kind == "substring_max":
            terms = rule.get("terms") or []
            cnt = sum(clean_spoken.count(t) for t in terms)
            per_k = cnt / max(1, total_zh) * 1000.0
            max_count = rule.get("max_count")
            max_per_k = rule.get("max_per_k")
            hit = (max_count is not None and cnt >= int(max_count)) or (
                max_per_k is not None and per_k > float(max_per_k)
            )
            if hit:
                warnings.append(msg_tpl.format(count=cnt, per_k=per_k))

        elif kind == "regex_min":
            matches = re.findall(rule["pattern"], clean_spoken)
            cnt = len(matches)
            per_k = cnt / max(1, total_zh) * 1000.0
            if cnt < int(rule.get("min_count", 1)):
                warnings.append(msg_tpl.format(count=cnt, per_k=per_k, matches=matches[:4]))

        elif kind == "regex_max":
            matches = re.findall(rule["pattern"], clean_spoken)
            cnt = len(matches)
            per_k = cnt / max(1, total_zh) * 1000.0
            if cnt >= int(rule.get("max_count", 1)):
                warnings.append(msg_tpl.format(count=cnt, per_k=per_k, matches=matches[:4]))

        elif kind == "bare_vs_preferred":
            bare_term = rule["bare"]
            pref_term = rule["preferred"]
            bare_cnt = clean_spoken.count(bare_term) - clean_spoken.count(pref_term)
            pref_cnt = clean_spoken.count(pref_term)
            if bare_cnt >= int(rule.get("min_bare", 2)) and pref_cnt == 0:
                warnings.append(msg_tpl.format(bare_count=bare_cnt, count=bare_cnt))

        elif kind == "sig_min":
            sig_key = rule["sig_key"]
            cnt = sig_counts.get(sig_key, 0)
            per_k = cnt / max(1, total_zh) * 1000.0
            min_count = rule.get("min_count")
            min_per_k = rule.get("min_per_k")
            hit = (min_count is not None and cnt < int(min_count)) or (
                min_per_k is not None and per_k < float(min_per_k)
            )
            if hit:
                warnings.append(msg_tpl.format(count=cnt, per_k=per_k))

    return warnings


def _evaluate_custom_checks(
    clean_spoken: str,
    total_zh: int,
    zhijie_per_k: float,
    zhezhong_per_k: float,
    profile: dict[str, Any],
) -> list[str]:
    warnings: list[str] = []
    checks = profile.get("custom_checks") or {}

    zz = checks.get("zhijie_zhezhong") or {}
    if zz.get("enabled") and total_zh >= int(zz.get("min_zh", 800)):
        if zhijie_per_k > float(zz.get("zhijie_max_per_k", 5.5)) or zhezhong_per_k > float(
            zz.get("zhezhong_max_per_k", 7.5)
        ):
            warnings.append(zz.get("message") or "顺读时留意连续使用的“直接”和“这种”")

    dry = checks.get("dry_paragraph") or {}
    if dry.get("enabled") and total_zh >= int(dry.get("min_zh", 800)):
        para_min = int(dry.get("para_min_zh", 110))
        connectors = dry.get("connectors") or ["然后", "其实", "就是", "因为", "所以说", "觉得", "它", "这个", "这种"]
        max_hits = int(dry.get("max_hits", 1))
        body_long_paras = [x.strip() for x in clean_spoken.splitlines() if len(_zh_only(x)) >= para_min][1:]
        for p in body_long_paras:
            oral_hits = sum(p.count(k) for k in connectors)
            if oral_hits <= max_hits:
                warnings.append(
                    f"存在偏干紧致的评测长段（{p[:24]}...，{para_min}+字内几乎零口语连接/复指），请用线性口语松弛串联"
                )
                break

    fh = checks.get("first_half_pronoun") or {}
    if fh.get("enabled") and total_zh >= int(fh.get("min_zh", 1000)):
        first_half = clean_spoken[: len(clean_spoken) // 2]
        token = fh.get("token", "我")
        if first_half.count(token) < int(fh.get("min_count", 4)):
            warnings.append(fh.get("message") or f"前半段「{token}」视角偏少，顺读补入个人观察与判断")

    seq = checks.get("seq_orphan_first") or {}
    if seq.get("enabled") and total_zh >= int(seq.get("min_zh", 800)):
        if "首先第一个" in clean_spoken and not re.search(r"第二个|下一个|再一个|第二种|另外一种", clean_spoken):
            warnings.append("前文起了「首先第一个」但后文未见「第二个/下一个/再一个」承接，检查序数是否断头")

    paras = [p.strip() for p in clean_spoken.splitlines() if len(_zh_only(p)) >= 40]

    consec = checks.get("consec_starter") or {}
    if consec.get("enabled") and total_zh >= int(consec.get("min_zh", 800)):
        starter = consec.get("starter", "然后")
        max_consec_limit = int(consec.get("max_consec", 3))
        cur = 0
        best = 0
        for p in paras:
            if p.startswith(starter):
                cur += 1
                best = max(best, cur)
            else:
                cur = 0
        if best >= max_consec_limit:
            warnings.append(f"连续 {best} 个自然段段首机械用「{starter}」起手，多点拆解改用轻序数/收口转场/设问推进")

    unif = checks.get("uniform_body_paragraphs") or {}
    if unif.get("enabled") and total_zh >= int(unif.get("min_zh", 800)):
        min_paras = int(unif.get("min_paras", 5))
        min_body = int(unif.get("min_body", 4))
        min_avg = int(unif.get("min_avg_zh", 120))
        tol = float(unif.get("tolerance", 0.16))
        body_lens = [len(_zh_only(p)) for p in paras[1:-1]] if len(paras) >= min_paras else []
        if len(body_lens) >= min_body:
            avg_len = sum(body_lens) / len(body_lens)
            if avg_len >= min_avg and all(abs(x - avg_len) / avg_len <= tol for x in body_lens):
                warnings.append(
                    f"主体 {len(body_lens)} 段长度过于齐整（{body_lens} 字，像等长豆腐干），口播应有详有略，挑核心点展开、轻点精简"
                )

    tiny = checks.get("tiny_solo_paragraph") or {}
    if tiny.get("enabled") and total_zh >= int(tiny.get("min_zh", 800)):
        prefixes = tuple(tiny.get("prefixes") or ["那我自己", "我自己"])
        lo_len = int(tiny.get("min_len", 18))
        hi_len = int(tiny.get("max_len", 45))
        tiny_solo = [p[:24] for p in paras if lo_len <= len(_zh_only(p)) <= hi_len and p.startswith(prefixes)]
        if tiny_solo:
            warnings.append(f"存在孤立短句个人过渡段（{tiny_solo[0]}...），建议融入相邻段落或补充真实细节")

    return warnings


class ParsedScript(NamedTuple):
    segments: list[dict[str, Any]]
    shots: list[dict[str, Any]]
    pure_lines: list[str]
    has_pure_section: bool
    in_fence: bool
    incomplete: list[str]
    has_explicit_spoken: bool
    is_spoken_only_mode: bool
    is_timed_mode: bool
    mode_name: str
    title_text: str
    title_len: int
    mixed: bool
    timing_errors: list[str]


def parse_script(raw: str) -> ParsedScript:
    """Parse the spoken track once, ignoring title, production notes and teleprompter copies."""
    lines = raw.splitlines()
    preamble = None
    mixed = False
    fenced = False
    for index, line in enumerate(lines):
        text = line.strip()
        if text.startswith("```"):
            fenced = not fenced
        if fenced or text.startswith("```"):
            continue
        if CLEAN_SEC_RE.match(text) or TIMED_SEC_RE.match(text):
            mixed = preamble is not None
            break
        if (preamble is None and text and not TITLE_RE.search(text) and not text.startswith(
                ("#", ">", "|", "-", "预计时长", "预估时长", "预计拍摄时长"))):
            preamble = index
    if preamble is not None:
        lines.insert(preamble, "## 未分节正文")
    timing_errors = []

    title_match = TITLE_RE.search(raw)
    title_text = title_match.group(1) if title_match else ""
    title_len = len(title_text)

    segments: list[dict[str, Any]] = []
    shots: list[dict[str, Any]] = []
    cur_seg: dict[str, Any] | None = None
    in_spoken = False
    in_demo = False
    in_pure = False
    in_fence = False
    has_pure_section = False
    pure_lines: list[str] = []

    for ln in lines:
        s = ln.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        if re.match(r"^#{2,3}\s+纯净版口播稿", s):
            if cur_seg:
                segments.append(cur_seg)
                cur_seg = None
            in_spoken = False
            in_demo = False
            in_pure = True
            has_pure_section = True
            continue

        if in_pure:
            if re.match(r"^#{1,3}\s+", s):
                in_pure = False
            elif s and s != "---":
                pure_lines.append(s)
            continue

        tm = TIMED_SEC_RE.match(s)
        if tm:
            if cur_seg:
                segments.append(cur_seg)
            st = _sec(tm.group(1), tm.group(2))
            ed = _sec(tm.group(3), tm.group(4))
            if int(tm[2]) >= 60 or int(tm[4]) >= 60 or ed <= st:
                timing_errors.append(f"计时区间无效 {s}，秒位须小于 60，结束须晚于开始")
            hdr = tm.group(5)
            claimed_m = re.search(r"(\d+)\s*(?:中文)?字", hdr)
            claimed = int(claimed_m.group(1)) if claimed_m else None
            cur_seg = {
                "timed": True,
                "label": f"{tm.group(1)}:{tm.group(2)}–{tm.group(3)}:{tm.group(4)}",
                "dur_sec": ed - st if ed > st else None,
                "pause_sec": 0,
                "claimed_zh": claimed,
                "spoken_lines": [],
                "raw_prose_lines": [],
                "demo_lines": [],
            }
            in_spoken = False
            in_demo = False
            continue

        cm = CLEAN_SEC_RE.match(s)
        if cm:
            heading_text = cm.group(1).strip()
            if any(k in heading_text for k in ("准备清单", "分工清单", "自检", "全片逐字口播", "事实边界")):
                if cur_seg:
                    segments.append(cur_seg)
                    cur_seg = None
                in_spoken = False
                in_demo = False
                continue
            if cur_seg:
                segments.append(cur_seg)
            cur_seg = {
                "timed": False,
                "label": heading_text,
                "dur_sec": None,
                "pause_sec": 0,
                "claimed_zh": None,
                "spoken_lines": [],
                "raw_prose_lines": [],
                "demo_lines": [],
            }
            in_spoken = False
            in_demo = False
            continue

        if cur_seg is None:
            continue

        if s.startswith("**【具体演示什么】**") or s.startswith("**【画面演示】**"):
            in_demo = True
            in_spoken = False
            continue
        if s.startswith("**【逐字口播】**"):
            in_spoken = True
            in_demo = False
            continue
        if s == "---":
            in_spoken = False
            in_demo = False
            continue

        if in_demo:
            cur_seg["demo_lines"].append(s)
            sm = SHOT_RE.search(s)
            if sm:
                sh_dur = _sec(sm.group(3), sm.group(4)) - _sec(sm.group(1), sm.group(2))
                if int(sm[2]) >= 60 or int(sm[4]) >= 60 or sh_dur <= 0:
                    timing_errors.append(f"镜次区间无效 {sm[0]}")
                shots.append({
                    "segment": cur_seg["label"],
                    "shot_range": f"{sm.group(1)}:{sm.group(2)}–{sm.group(3)}:{sm.group(4)}",
                    "dur_sec": sh_dur,
                    "declared_sec": int(sm.group(5)),
                })
            pm = PAUSE_RE.search(s)
            if pm:
                p_val = int(pm.group(1) or pm.group(2))
                cur_seg["pause_sec"] += p_val
        elif in_spoken and s and not re.fullmatch(r"【[^】]*】", s):
            cur_seg["spoken_lines"].append(s)
        elif (
            s
            and not s.startswith(("-", "*", "•", ">", "|", "**【"))
            and not re.fullmatch(r"【[^】]*】", s)
            and not re.match(r"^\d+\.\s+", s)
        ):
            cur_seg["raw_prose_lines"].append(s)

    if cur_seg:
        segments.append(cur_seg)

    incomplete = [
        seg["label"] for seg in segments if not seg["spoken_lines"] and not seg["raw_prose_lines"]
    ]
    has_explicit_spoken = any(seg["spoken_lines"] for seg in segments)
    is_spoken_only_mode = False
    if has_explicit_spoken:
        if preamble is not None and segments and segments[0]["label"] == "未分节正文":
            first = segments[0]
            first["spoken_lines"] = first["raw_prose_lines"] + first["spoken_lines"]
        incomplete.extend(
            seg["label"] for seg in segments if seg["raw_prose_lines"] and not seg["spoken_lines"]
        )
        segments = [seg for seg in segments if seg["spoken_lines"]]
    else:
        prose_segments = [seg for seg in segments if seg["raw_prose_lines"]]
        if prose_segments:
            for seg in prose_segments:
                seg["spoken_lines"] = seg["raw_prose_lines"]
            segments = prose_segments
            is_spoken_only_mode = True
        else:
            segments = []
    is_timed_mode = (not is_spoken_only_mode) and bool(segments) and all(seg["timed"] for seg in segments)
    mode_name = "timed" if is_timed_mode else ("spoken_only" if is_spoken_only_mode else "clean")

    return ParsedScript(
        segments, shots, pure_lines, has_pure_section, in_fence, incomplete,
        has_explicit_spoken, is_spoken_only_mode, is_timed_mode, mode_name,
        title_text, title_len, mixed, timing_errors,
    )


def audit_script(
    path: Path,
    profile_path: Path | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    script_path = Path(path).expanduser()
    if not script_path.is_file():
        raise ScriptAuditError(f"找不到待审计稿件文件：{script_path}")

    profile = load_style_profile(profile_path=profile_path, data_dir=data_dir)
    banlist: dict[str, list[str]] = profile.get("banlist") or {}
    voice_signatures: dict[str, str] = profile.get("voice_signatures") or {}
    speech_cfg = profile.get("speech_rate") or {}
    eff_units_per_min = float(speech_cfg.get("eff_units_per_min", 280.0))
    en_weight = float(speech_cfg.get("en_weight", 1.8))
    timed_ranges = speech_cfg.get("timed_ranges") or {
        "first": [250, 320],
        "middle": [240, 310],
        "last": [230, 300],
    }

    try:
        raw = script_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ScriptAuditError(f"无法读取稿件文件：{script_path}（{exc}）") from exc
    parsed = parse_script(raw)
    segments, shots = parsed.segments, parsed.shots
    title_text, title_len = parsed.title_text, parsed.title_len
    has_pure_section, pure_lines = parsed.has_pure_section, parsed.pure_lines
    is_timed_mode = parsed.is_timed_mode

    all_spoken_parts: list[str] = []
    seg_reports: list[dict[str, Any]] = []
    total_zh = 0
    total_en = 0
    total_dur = 0
    total_pause = 0
    slash_hits = 0

    for idx, seg in enumerate(segments):
        txt = "\n".join(seg["spoken_lines"])
        all_spoken_parts.append(txt)
        zh = _zh_count(txt)
        en = _en_count(txt)
        pause = seg["pause_sec"]
        total_zh += zh
        total_en += en
        total_pause += pause
        slash_hits += len(re.findall(r"[，。？！、；]\s*/\s*|\s+/\s+", txt))

        if seg["timed"] and seg["dur_sec"]:
            dur = seg["dur_sec"]
            total_dur += dur
            speak_dur = max(1, dur - pause)
            zh_rate = round(zh / (speak_dur / 60.0), 1)
            eff_rate = round((zh + en_weight * en) / (speak_dur / 60.0), 1)
            err_pct = (
                round((zh - seg["claimed_zh"]) / seg["claimed_zh"] * 100.0, 1)
                if seg["claimed_zh"]
                else None
            )
        else:
            dur = None
            zh_rate = None
            eff_rate = None
            err_pct = None

        seg_reports.append({
            "index": idx + 1,
            "label": seg["label"],
            "timed": seg["timed"],
            "dur_sec": dur,
            "pause_sec": pause,
            "actual_zh": zh,
            "en_tokens": en,
            "claimed_zh": seg["claimed_zh"],
            "claim_err_pct": err_pct,
            "zh_per_min": zh_rate,
            "eff_units_per_min": eff_rate,
        })

    full_spoken = "\n".join(all_spoken_parts)
    clean_spoken = re.sub(r"`([^`]+)`", r"\1", full_spoken)

    ban_hits: dict[str, list[str]] = {}
    narration = re.sub(r'“[^”]*”|「[^」]*」|《[^》]*》|"[^"]*"', "", clean_spoken)
    for tier, words in banlist.items():
        found = [w for w in words if w in narration]
        if found:
            ban_hits[tier] = found

    not_a_but_b_hits = NOT_A_BUT_B_RE.findall(clean_spoken)

    sents = [s.strip() for s in SENTENCE_BREAK.split(clean_spoken) if _zh_count(s) >= 2]
    near_dup_hits = _find_near_duplicate_sents(sents, window=6)
    sent_zh = sorted(_zh_count(s) for s in sents)
    short_sent_ratio = round(sum(1 for x in sent_zh if x <= 10) / max(1, len(sent_zh)), 3)
    long_sent_ratio = round(sum(1 for x in sent_zh if x >= 65) / max(1, len(sent_zh)), 3)
    max_sent_zh = sent_zh[-1] if sent_zh else 0

    def _pct(arr: list[int], q: float) -> int:
        return arr[min(len(arr) - 1, max(0, int(len(arr) * q)))] if arr else 0

    p50_sent_zh = _pct(sent_zh, 0.50)

    sig_counts = {k: len(re.findall(pat, full_spoken)) for k, pat in voice_signatures.items()}
    breath_key = profile.get("breath_signature_key") or ""
    breath_per_k = round(sig_counts.get(breath_key, 0) / max(1, total_zh) * 1000.0, 2)

    zhijie_count = full_spoken.count("直接")
    zhijie_per_k = round(zhijie_count / max(1, total_zh) * 1000.0, 2)
    zhezhong_count = full_spoken.count("这种")
    zhezhong_per_k = round(zhezhong_count / max(1, total_zh) * 1000.0, 2)

    enum_first = len(re.findall(r"第一[个类步点条项种，、：]", full_spoken))
    enum_second = len(re.findall(r"第二[个类步点条项种，、：]", full_spoken))
    enum_sets = min(enum_first, enum_second)

    max_shot = max((s["dur_sec"] for s in shots), default=0)
    shot_mismatches = [s for s in shots if s["dur_sec"] != s["declared_sec"]]

    est_real_sec = round((total_zh + en_weight * total_en) / eff_units_per_min * 60.0 + total_pause)
    est_mm, est_ss = divmod(est_real_sec, 60)

    pure_match: bool | None = None
    pure_dirty_markers: list[str] = []
    if has_pure_section:
        pure_joined = "\n".join(pure_lines)
        if "`" in pure_joined:
            pure_dirty_markers.append("包含 Markdown 反引号 `")
        if any(re.match(r"^[-*•]\s+", ln) or ln.startswith("**【") for ln in pure_lines):
            pure_dirty_markers.append("包含列表或【】标注")
        pure_match = _norm_spoken(pure_joined) == _norm_spoken(full_spoken)

    issues = list(parsed.timing_errors)
    if not segments or not (total_zh or total_en):
        issues.append("未解析到任何口播段落（纯口播正文或「**【逐字口播】**」）")
    if not title_text.strip():
        issues.append("未检测到「推荐短标题：《...》」")
    if parsed.incomplete:
        issues.append(f"章节缺口播正文 {parsed.incomplete}")
    if parsed.in_fence:
        issues.append("代码块未闭合")
    if parsed.has_explicit_spoken and not is_timed_mode and any(not any(seg["demo_lines"]) for seg in segments):
        issues.append("双轨稿缺画面演示")

    opening, warnings = opening_review(title_text, clean_spoken, profile)
    if parsed.mixed:
        warnings.append("首节前正文已计入开场，请核对分节")
    warnings.extend(closing_review(clean_spoken, total_zh, profile))

    if title_len > 30:
        warnings.append("短标题较长，请检查显示范围")
    if slash_hits:
        warnings.append("顺读斜杠处，按换气改标点")
    for words in ban_hits.values():
        for word in words:
            pos = narration.index(word)
            warnings.append(f"核对旁白措辞「{narration[max(0, pos - 8):pos + len(word) + 8]}」")
    if len(not_a_but_b_hits) > max(1, total_zh // 1500):
        warnings.append("对仗较多，顺读时听听是否刻意")

    pacing = profile.get("sentence_pacing") or {}
    if total_zh >= int(pacing.get("long_script_min_zh", 800)) and short_sent_ratio > float(pacing.get("short_ratio_max", 0.30)):
        warnings.append("短句过密，顺读时检查能否合并相邻意思")
    if sents and (
        max_sent_zh > int(pacing.get("max_sent_zh", 72))
        or sum(1 for x in sent_zh if x >= int(pacing.get("long_sent_threshold", 60))) >= int(pacing.get("long_sent_max_count", 4))
        or (
            total_zh >= int(pacing.get("long_script_min_zh", 800))
            and (
                p50_sent_zh > int(pacing.get("p50_max", 42))
                or long_sent_ratio > float(pacing.get("long_ratio_max", 0.40))
            )
        )
    ):
        warnings.append("长句偏多或超限，顺读时检查停顿与拆句")

    if re.search(r"#[0-9A-Fa-f]{3,8}\b|https?://", clean_spoken):
        warnings.append("口播正文包含无法直接念出的色码或链接符号，请转成自然口语（精确值留给画面备注）")

    warnings.extend(_evaluate_custom_checks(clean_spoken, total_zh, zhijie_per_k, zhezhong_per_k, profile))
    warnings.extend(_evaluate_style_rules(clean_spoken, total_zh, sig_counts, profile))

    if enum_sets >= 3:
        warnings.append("多次列举，检查是否重复报目录")
    if near_dup_hits:
        h = near_dup_hits[0]
        warnings.append(f"第{h['sent_a_idx']}句和第{h['sent_b_idx']}句可能重复，请连起来读")

    if parsed.is_spoken_only_mode:
        if "`" in full_spoken:
            issues.append("纯口播稿正文包含 Markdown 反引号 `（请保持提词器直拷干净）")
    elif not is_timed_mode and not has_pure_section:
        issues.append("缺少文末「## 纯净版口播稿（提词器直拷版）」")
    if has_pure_section:
        if pure_dirty_markers:
            issues.append(f"纯净版口播稿不干净：{pure_dirty_markers}")
        if pure_match is False:
            issues.append("纯净版口播稿与正文逐字口播内容不一致")

    if is_timed_mode:
        if max_shot > 25:
            warnings.append(f"存在超长单镜：{max_shot}s（上限 25s）")
        if shot_mismatches:
            issues.append(f"存在镜次标注时长与起止秒数不一致：{shot_mismatches}")
        for sr in seg_reports:
            if sr["claim_err_pct"] is not None and abs(sr["claim_err_pct"]) > 5.0:
                warnings.append(f"段 {sr['label']} 标称字数误差 {sr['claim_err_pct']:+.1f}% 超过 ±5%")
            if sr["index"] == 1:
                lo, hi = timed_ranges["first"]
            elif sr["index"] == len(seg_reports):
                lo, hi = timed_ranges["last"]
            else:
                lo, hi = timed_ranges["middle"]
            if sr["eff_units_per_min"] is not None and not (lo <= sr["eff_units_per_min"] <= hi):
                warnings.append(f"段 {sr['label']} 含英文有效语速 {sr['eff_units_per_min']} 音节/分超出区间 [{lo}, {hi}]")

    return {
        "file": str(script_path),
        "profile": profile.get("profile_name", "default"),
        "mode": parsed.mode_name,
        "pass": len(issues) == 0,
        "title": title_text,
        "title_chars": title_len,
        "total_dur_sec": total_dur if is_timed_mode else None,
        "total_pause_sec": total_pause,
        "total_zh": total_zh,
        "total_en": total_en,
        "overall_zh_per_min": round(total_zh / max(1, total_dur - total_pause) * 60.0, 1) if is_timed_mode else None,
        "overall_eff_units_per_min": round((total_zh + en_weight * total_en) / max(1, total_dur - total_pause) * 60.0, 1) if is_timed_mode else None,
        "estimated_shoot_duration": f"{est_mm:02d}:{est_ss:02d}",
        "segments": seg_reports,
        "shot_count": len(shots),
        "max_shot_sec": max_shot,
        "has_pure_section": has_pure_section,
        "pure_matches_body": pure_match,
        "breath_slash_hits": slash_hits,
        "breath_per_k": breath_per_k,
        "not_a_but_b_hits": not_a_but_b_hits,
        "zhijie_count": zhijie_count,
        "zhijie_per_k": zhijie_per_k,
        "zhezhong_count": zhezhong_count,
        "zhezhong_per_k": zhezhong_per_k,
        "enum_sets": enum_sets,
        "sentence_zh_stats": {
            "count": len(sent_zh),
            "p25": _pct(sent_zh, 0.25),
            "p50": p50_sent_zh,
            "p75": _pct(sent_zh, 0.75),
            "max": max_sent_zh,
            "short_le10_ratio": short_sent_ratio,
            "long_ge65_ratio": long_sent_ratio,
        },
        "banlist_hits": ban_hits,
        "near_duplicate_hits": near_dup_hits,
        "voice_signatures": sig_counts,
        "issues": issues,
        "warnings": warnings,
        "opening": opening,
        "status": "FAIL" if issues else ("WARN" if warnings else "PASS"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="oil-video-script 口播脚本确定性审计")
    parser.add_argument("script", type=Path, help="待审计的脚本 Markdown 文件路径")
    parser.add_argument("--data-dir", type=Path, help="个人风格目录（自动读取 <data-dir>/style-profile.json）")
    parser.add_argument("--profile", type=Path, help="个人 style-profile.json 路径（优先级高于 --data-dir）")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    parser.add_argument("--target-seconds", type=int)
    args = parser.parse_args(argv)

    try:
        report = audit_script(args.script, profile_path=args.profile, data_dir=args.data_dir)
    except ScriptAuditError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    except (TypeError, ValueError, KeyError, IndexError, AttributeError, OverflowError, re.error) as exc:
        print(f"错误：请检查稿件编码或风格配置字段（{exc}）", file=sys.stderr)
        return 2

    if args.target_seconds is not None:
        report["estimated_delta_seconds"] = _sec(*report["estimated_shoot_duration"].split(":")) - args.target_seconds
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[{report['status']}] ({report['profile']}) {report['title']} · 粗估 {report['estimated_shoot_duration']}")
        print("开头", report["opening"][:180])
        if args.target_seconds is not None:
            print("预估与目标相差", report["estimated_delta_seconds"], "秒")
        for kind, key in [("FAIL", "issues"), ("WARN", "warnings")]:
            for msg in report[key]:
                print(kind, msg)
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
