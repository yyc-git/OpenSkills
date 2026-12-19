#!/usr/bin/env python3
"""从 skills/ 元数据生成 README 索引表。

用法：python tools/gen_readme.py [--write]
  --write  写回 README.md（替换 <!-- INDEX:START --> 与 <!-- INDEX:END --> 之间的内容）
  不带 --write 只打印到 stdout
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT_FILE = os.path.join(ROOT, "tools", "categories.json")
ART_FILE = os.path.join(ROOT, "tools", "articles.json")


def parse_fm(text: str):
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    data = {}
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            data[m.group(1)] = m.group(2).strip().strip("'\"")
    return data


def collect():
    cats = json.load(open(CAT_FILE, encoding="utf-8"))
    articles = {}
    if os.path.exists(ART_FILE):
        articles = json.load(open(ART_FILE, encoding="utf-8"))
    rows = []
    base = os.path.join(ROOT, "skills")
    for cat in cats:
        cdir = os.path.join(base, cat["dir"])
        if not os.path.isdir(cdir):
            continue
        for name in sorted(os.listdir(cdir)):
            sp = os.path.join(cdir, name, "SKILL.md")
            if not os.path.isfile(sp):
                continue
            fm = parse_fm(open(sp, encoding="utf-8", errors="ignore").read())
            rows.append({
                "cat": cat["dir"],
                "name": name,
                "description": fm.get("description", ""),
                "tags": fm.get("tags", ""),
            })
    return cats, articles, rows


def render():
    cats, articles, rows = collect()
    out = []
    total = len(rows)
    out.append(f"共 **{total}** 个 skill，分 {sum(1 for c in cats if any(r['cat'] == c['dir'] for r in rows))} 类。\n")
    for cat in cats:
        items = [r for r in rows if r["cat"] == cat["dir"]]
        if not items:
            continue
        art = articles.get(cat["dir"], {})
        head = f"### {cat['title']}（{len(items)}）"
        out.append(head)
        if art.get("site") or art.get("zhihu") or art.get("cnblogs"):
            links = []
            for label, key in (("个人站", "site"), ("知乎", "zhihu"), ("博客园", "cnblogs")):
                if art.get(key):
                    links.append(f"[{label}]({art[key]})")
            out.append("配文：" + " · ".join(links))
        out.append("")
        out.append("| skill | 说明 |")
        out.append("|---|---|")
        for r in items:
            desc = r["description"].replace("|", "\\|")
            out.append(f"| [`{r['name']}`](skills/{cat['dir']}/{r['name']}/SKILL.md) | {desc} |")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    block = render()
    if not args.write:
        sys.stdout.write(block)
        return 0
    path = os.path.join(ROOT, "README.md")
    text = open(path, encoding="utf-8").read()
    start, end = "<!-- INDEX:START -->", "<!-- INDEX:END -->"
    if start not in text or end not in text:
        print("README 缺 INDEX 标记")
        return 1
    new = text.split(start)[0] + start + "\n" + block + end + text.split(end, 1)[1]
    open(path, "w", encoding="utf-8", newline="\n").write(new)
    print(f"README 已更新：{block.count('| [`')} 行")
    return 0


if __name__ == "__main__":
    sys.exit(main())
