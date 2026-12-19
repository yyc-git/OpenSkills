#!/usr/bin/env python3
"""从 skills/ 元数据生成 README 索引表。

用法：python tools/gen_readme.py [--write] [--lang zh|en]
  --write  写回目标 README（替换 <!-- INDEX:START --> 与 <!-- INDEX:END --> 之间的内容）
  --lang   zh（默认）：写 README.md，说明取自 SKILL.md frontmatter 的 description
           en：写 README.en.md，说明取自 tools/descriptions.en.json，
               分类标题取自 tools/categories.json 的 titleEn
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
DESC_EN_FILE = os.path.join(ROOT, "tools", "descriptions.en.json")

# 英文索引表的 Repo 列指向仓库内该 skill 的目录
REPO_SLUG = "yyc-git/OpenSkills"
REPO_BRANCH = "main"
REPO_TREE = f"https://github.com/{REPO_SLUG}/tree/{REPO_BRANCH}/skills"

LANG_FILES = {"zh": "README.md", "en": "README.en.md"}
ART_LABELS = {
    "zh": {"site": "个人站", "zhihu": "知乎", "cnblogs": "博客园"},
    "en": {"site": "personal site", "zhihu": "Zhihu", "cnblogs": "Cnblogs"},
}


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


def collect(lang: str = "zh"):
    cats = json.load(open(CAT_FILE, encoding="utf-8"))
    articles = {}
    if os.path.exists(ART_FILE):
        articles = json.load(open(ART_FILE, encoding="utf-8"))
    desc_en = {}
    if lang == "en" and os.path.exists(DESC_EN_FILE):
        desc_en = json.load(open(DESC_EN_FILE, encoding="utf-8"))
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
            desc = fm.get("description", "")
            if lang == "en":
                en = desc_en.get(name)
                if en:
                    desc = en
                else:
                    print(f"WARN: descriptions.en.json 缺 {name}，回退 frontmatter description", file=sys.stderr)
            rows.append({
                "cat": cat["dir"],
                "name": name,
                "description": desc,
                "tags": fm.get("tags", ""),
            })
    return cats, articles, rows


def render(lang: str = "zh"):
    cats, articles, rows = collect(lang)
    out = []
    total = len(rows)
    n_cats = sum(1 for c in cats if any(r["cat"] == c["dir"] for r in rows))
    if lang == "en":
        out.append(f"**{total}** skills in {n_cats} categories.\n")
    else:
        out.append(f"共 **{total}** 个 skill，分 {n_cats} 类。\n")
    for cat in cats:
        items = [r for r in rows if r["cat"] == cat["dir"]]
        if not items:
            continue
        art = articles.get(cat["dir"], {})
        if lang == "en":
            title = cat.get("titleEn") or cat["title"]
            head = f"### {title} ({len(items)})"
        else:
            head = f"### {cat['title']}（{len(items)}）"
        out.append(head)
        links = []
        for key in ("site", "zhihu", "cnblogs"):
            if art.get(key):
                links.append(f"[{ART_LABELS[lang][key]}]({art[key]})")
        if links:
            out.append(("Related: " if lang == "en" else "配文：") + " · ".join(links))
        out.append("")
        if lang == "en":
            out.append("| skill | What it does | Repo |")
            out.append("|---|---|---|")
        else:
            out.append("| skill | 说明 |")
            out.append("|---|---|")
        for r in items:
            desc = r["description"].replace("|", "\\|")
            rel = f"skills/{cat['dir']}/{r['name']}/SKILL.md"
            row = f"| [`{r['name']}`]({rel}) | {desc} |"
            if lang == "en":
                row += f" [repo]({REPO_TREE}/{cat['dir']}/{r['name']}) |"
            out.append(row)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--lang", choices=sorted(LANG_FILES), default="zh", help="zh=README.md（默认），en=README.en.md")
    args = ap.parse_args()
    block = render(args.lang)
    if not args.write:
        sys.stdout.write(block)
        return 0
    path = os.path.join(ROOT, LANG_FILES[args.lang])
    if not os.path.exists(path):
        print(f"缺 {LANG_FILES[args.lang]}（先用 --lang {args.lang} 生成，或手工建好带 INDEX 标记的文件）")
        return 1
    text = open(path, encoding="utf-8").read()
    start, end = "<!-- INDEX:START -->", "<!-- INDEX:END -->"
    if start not in text or end not in text:
        print(f"{LANG_FILES[args.lang]} 缺 INDEX 标记")
        return 1
    new = text.split(start)[0] + start + "\n" + block + end + text.split(end, 1)[1]
    open(path, "w", encoding="utf-8", newline="\n").write(new)
    label = "README" if args.lang == "zh" else LANG_FILES[args.lang]
    print(f"{label} 已更新：{block.count('| [`')} 行")
    return 0


if __name__ == "__main__":
    sys.exit(main())
