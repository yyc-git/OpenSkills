#!/usr/bin/env python3
"""扫描仓库里的敏感命中。

用法：
  python tools/scan_sensitive.py            # 扫全仓，有 HIGH 命中 → exit 1
  python tools/scan_sensitive.py --list     # 只报命中行
  python tools/scan_sensitive.py --root <dir> --rules <你的词表.txt>   # 扫别的仓库
  python tools/scan_sensitive.py --json     # 机器可读输出（CI 用）
  python tools/scan_sensitive.py --self-test

规则文件格式（每行 `级别|正则|说明`）：HIGH = 必须清零；REVIEW = 允许但要人工确认。
仓库自带的 tools/sensitive-patterns.txt 是示例词表，换到别的仓库请换成自己的词表。

退出码：0 = 无 HIGH 命中；1 = 有 HIGH 命中；2 = 规则/参数错误。
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES_FILE = os.path.join(ROOT, "tools", "sensitive-patterns.txt")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".tmp"}
SKIP_FILES = {"LICENSE", "sensitive-patterns.txt", "scan_sensitive.py", "sanitize-rules.md"}  # 版权人姓名合法；规则/扫描器/规则文档自身含样例词
TEXT_EXT = {
    ".md", ".mdx", ".txt", ".py", ".js", ".cjs", ".mjs", ".ts", ".tsx",
    ".sh", ".ps1", ".bat", ".json", ".yaml", ".yml", ".toml", ".ini", ".csv",
}


def load_rules(path: str = RULES_FILE):
    rules = []
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("|", 2)
            if len(parts) != 3:
                raise SystemExit(f"坏规则行：{line}")
            level, pattern, note = parts
            if level not in ("HIGH", "REVIEW"):
                raise SystemExit(f"坏级别：{level}")
            rules.append((level, re.compile(pattern, re.I), note, pattern))
    return rules


def iter_text_files(root: str):
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for name in fn:
            if name in SKIP_FILES:
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext in TEXT_EXT:
                yield os.path.join(dp, name)


def scan(root: str, rules, skip_paths=()):
    hits = []
    skip_abs = {os.path.abspath(p) for p in skip_paths}
    allow = {
        "yyc-git": ("yyc-git/OpenSkills",),          # 本仓库自己的公开地址
        "yangyuanchao": ("yangyuanchao.cn/blog/",),  # 作者公开博客的系列文章链接
    }
    for path in iter_text_files(root):
        if os.path.abspath(path) in skip_abs:
            continue
        rel = os.path.relpath(path, root).replace("\\", "/")
        try:
            text = open(path, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for level, rx, note, pattern in rules:
                if rx.search(line):
                    if any(s in line for s in allow.get(pattern, ())):
                        continue
                    hits.append((level, rel, lineno, pattern, note, line.strip()[:160]))
    return hits


def summarize(hits):
    highs = [h for h in hits if h[0] == "HIGH"]
    reviews = [h for h in hits if h[0] == "REVIEW"]
    return highs, reviews


def self_test():
    sample = [
        ("HIGH", r"GTS-Play", 0),
        ("HIGH", r"兄弟", 0),
        ("REVIEW", r"token", 0),
    ]
    rules = [("HIGH", re.compile(p, re.I), "", p) for _, p, _ in sample]
    assert rules[0][1].search("see GTS-Play repo")
    assert not rules[0][1].search("open skills")
    assert rules[1][1].search("兄弟说")
    assert rules[2][1].search("token here")
    print("self-test ok")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--max-review", type=int, default=-1)
    ap.add_argument("--only", default="", help="只扫指定子目录（相对 root，如 skills/testing）")
    ap.add_argument("--rules", default=RULES_FILE, help="词表文件路径（默认仓库自带示例词表）")
    ap.add_argument("--json", action="store_true", help="输出 JSON（CI 用）")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    rules = load_rules(args.rules)
    hits = scan(args.root, rules, skip_paths=[args.rules])
    if args.only:
        only = args.only.replace("\\", "/").strip("/")
        hits = [h for h in hits if h[1].startswith(only + "/")]
    highs, reviews = summarize(hits)
    if args.json:
        import json
        print(json.dumps({
            "high": [{"file": h[1], "line": h[2], "rule": h[3], "text": h[5]} for h in highs],
            "review": [{"file": h[1], "line": h[2], "rule": h[3], "text": h[5]} for h in reviews],
            "high_count": len(highs),
            "review_count": len(reviews),
            "pass": not highs,
        }, ensure_ascii=False, indent=2))
        return 1 if highs else 0

    for level in ("HIGH", "REVIEW"):
        group = highs if level == "HIGH" else reviews
        if not group:
            continue
        by_rule = {}
        by_file = {}
        for h in group:
            by_rule.setdefault(h[3], []).append(h)
            by_file.setdefault(h[1], []).append(h)
        print(f"\n== {level}: {len(group)} 命中 / {len(by_rule)} 规则 / {len(by_file)} 文件 ==")
        for pat, items in sorted(by_rule.items(), key=lambda kv: -len(kv[1])):
            print(f"  {pat:<24} x{len(items)}  ({items[0][4]})")
            if args.list:
                for _, rel, ln, _, _, text in items[:20]:
                    print(f"      {rel}:{ln}: {text}")
                if len(items) > 20:
                    print(f"      ... 其余 {len(items) - 20} 条")

    if highs:
        print(f"\nFAIL: HIGH 命中 {len(highs)} 条，必须清零")
        return 1
    print(f"\nPASS: HIGH 0 命中；REVIEW {len(reviews)} 条待人工确认")
    if args.max_review >= 0 and len(reviews) > args.max_review:
        print(f"FAIL: REVIEW 命中 {len(reviews)} > {args.max_review}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
