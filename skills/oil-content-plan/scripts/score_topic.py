#!/usr/bin/env python3
"""Compatibility entry for title preview. Historical scoring has been retired."""

from __future__ import annotations

import argparse
import json
import sys

if sys.version_info < (3, 10):
    raise SystemExit("oil-content-plan 需要 Python 3.10 或更高版本。")


def visible_title(title: str, limit: int = 30) -> str:
    """返回标题开头能显示出来的部分：汉字和全角字符算 1 个字，ASCII 字符算半个，数到 limit 个字为止。"""
    units = 0
    out = []
    for ch in title:
        cost = 1 if ord(ch) < 128 else 2
        if units + cost > limit * 2:
            break
        units += cost
        out.append(ch)
    return "".join(out)


def score_topic(*args, **kwargs):
    return {"confidence": "未知", "reason": "旧评分已停用，请用 angle_baseline.py 核对同题样本"}


def score_from_dict(item):
    return score_topic(item)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--visible-title")
    parser.add_argument("--input")
    parser.add_argument("--format")
    args = parser.parse_args()
    print(visible_title(args.visible_title) if args.visible_title else json.dumps(score_topic(), ensure_ascii=False))
