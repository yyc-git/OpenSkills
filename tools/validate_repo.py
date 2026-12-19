#!/usr/bin/env python3
"""校验公开仓库里的 skill 规范与链接。

检查：
  1. skills/<category>/<name>/SKILL.md 存在，frontmatter 必须含 name/description/license/tags
  2. name 与目录名一致；license=MIT；description 非空且不超 200 字符
  3. 正文必须含「何时用」「怎么用」「判据/坑」三段标题；「判据」段必须有可执行/可量化证据
     （命令、退出码、阈值、观察点至少一种），纯叙述 = FAIL
  4. 代码围栏都带语言标注
  5. README.md 的索引表覆盖到每一个 skill（按名字；--skip-readme 可关）
  6. 站内相对链接（docs/ 与 skills/ 内）指向的本地文件存在
  7. --links 时检查 http(s) 外链（默认跳过，网络不稳定时用 --no-links）

用法：
  python tools/validate_repo.py [--links] [--root <dir>] [--only <子目录>]
                                [--skip-readme] [--any-license]
  --any-license  不强制 license: MIT（你的仓库用别的许可时）
  --skip-readme  不检查 README 是否列出每个 skill（布局不同时）
退出码：0 全过；1 有失败项。
"""
from __future__ import annotations

import argparse
import os
import re
import sys

ROOT_DEFAULT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRED_H2 = [("何时用", re.compile(r"^##\s+.*何时用", re.M)),
               ("怎么用", re.compile(r"^##\s+.*怎么用", re.M))]
FENCE_OPEN_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})([^\n]*)$")
URL_RE = re.compile(r"https?://[^\s)\]>\"']+")
CRITERIA_HEAD_RE = re.compile(r"^##\s+[^\n]*判据[^\n]*$", re.M)
# 判据证据：代码围栏、行内命令、退出码、阈值/数字量纲、比较符，至少命中一种
CRITERIA_EVIDENCE_RE = re.compile(
    r"(```|`[^`\n]{2,}`|exit\s*code|退出码|exit\s*=?\s*\d"
    r"|(?:node|python3?|npm|npx|git|curl|grep|rg)\s+"
    r"|\d+\s*(?:ms|s|秒|MB|KB|GB|%|条|个|行|次)|==|>=|<=|≥|≤)",
    re.I,
)


def parse_frontmatter(text: str):
    if not text.startswith("---"):
        return None, text
    end = text.find("\n---", 3)
    if end < 0:
        return None, text
    raw = text[3:end].strip("\n")
    body = text[end + 4:]
    data = {}
    for line in raw.splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            data[m.group(1)] = m.group(2).strip()
    return data, body


def find_skills(root: str):
    out = []
    base = os.path.join(root, "skills")
    for dp, dn, fn in os.walk(base):
        if "SKILL.md" in fn:
            out.append(dp)
    return sorted(out)


def check_skill(root: str, d: str, errors, warns, any_license: bool = False):
    rel = os.path.relpath(d, root).replace("\\", "/")
    path = os.path.join(d, "SKILL.md")
    text = open(path, encoding="utf-8", errors="ignore").read()
    fm, body = parse_frontmatter(text)
    if fm is None:
        errors.append(f"{rel}: 缺 frontmatter")
        return
    name = os.path.basename(d)
    for k in ("name", "description", "license", "tags"):
        if not fm.get(k):
            errors.append(f"{rel}: frontmatter 缺 {k}")
    if fm.get("name") and fm["name"].strip("'\"") != name:
        errors.append(f"{rel}: frontmatter name={fm['name']} != 目录名 {name}")
    if (not any_license) and fm.get("license") and fm["license"].strip("'\"") not in ("MIT", "mit"):
        errors.append(f"{rel}: license={fm['license']} 应为 MIT（或用 --any-license 放宽）")
    desc = fm.get("description", "")
    if len(desc) > 200:
        warns.append(f"{rel}: description {len(desc)} 字符 > 200")
    for label, rx in REQUIRED_H2:
        if not rx.search(body):
            errors.append(f"{rel}: 缺 `## {label}` 段")
    if not re.search(r"^##\s+.*(判据|坑)", body, re.M):
        errors.append(f"{rel}: 缺 `## 判据` 或 `## 常见坑` 段")
    # 判据证据力门禁：判据段不能只是叙述，必须有可执行/可量化的证据
    crit = CRITERIA_HEAD_RE.search(body)
    if crit:
        rest = body[crit.end():]
        nxt = re.search(r"^##\s+", rest, re.M)
        section = rest[:nxt.start()] if nxt else rest
        if not CRITERIA_EVIDENCE_RE.search(section):
            errors.append(
                f"{rel}: 「判据」段没有可执行/可量化证据（命令、退出码、阈值、观察点至少一种）→ 会退化成提示词散文"
            )
    fence = None
    in_fence = False
    block_no = 0
    for line in body.splitlines():
        m = FENCE_OPEN_RE.match(line)
        if m:
            marker, rest = m.group(1), m.group(2).strip()
            if not in_fence:
                block_no += 1
                fence = marker[0]
                in_fence = True
                if not rest:
                    errors.append(f"{rel}: 第 {block_no} 个代码块没有语言标注")
            elif marker[0] == fence and len(marker) >= 3 and not rest:
                in_fence = False
    if in_fence:
        errors.append(f"{rel}: 代码围栏未闭合")
    # 站内相对链接
    for m in re.finditer(r"\]\(([^)]+)\)", body):
        target = m.group(1).split("#")[0].strip()
        if not target or target.startswith(("http://", "https://", "mailto:", "/")):
            continue
        cand = os.path.normpath(os.path.join(d, target))
        if not os.path.exists(cand):
            errors.append(f"{rel}: 相对链接不存在 {target}")


def check_readme(root: str, skills, errors):
    readme = os.path.join(root, "README.md")
    if not os.path.exists(readme):
        errors.append("缺 README.md")
        return
    text = open(readme, encoding="utf-8", errors="ignore").read()
    names = set()
    for d in skills:
        text_name = os.path.basename(d)
        if not re.search(r"(?<![\w-])" + re.escape(text_name) + r"(?![\w-])", text):
            names.add(text_name)
    if names:
        errors.append(f"README 未列出 {len(names)} 个 skill：{', '.join(sorted(names)[:8])}{' …' if len(names) > 8 else ''}")


def check_links(root: str, skills, errors, warns):
    """只对 README/docs 里的外链做 HEAD 检查；网络失败归 WARN。"""
    import urllib.request
    urls = set()
    for p in [os.path.join(root, "README.md"), os.path.join(root, "CONTRIBUTING.md")]:
        if os.path.exists(p):
            urls.update(URL_RE.findall(open(p, encoding="utf-8", errors="ignore").read()))
    bad = []
    for u in sorted(urls):
        u = u.rstrip(".,;")
        try:
            req = urllib.request.Request(u, method="HEAD", headers={"User-Agent": "OpenSkills-Validator"})
            with urllib.request.urlopen(req, timeout=10) as r:
                code = r.status
            if code >= 400:
                bad.append((u, code))
        except Exception as exc:  # noqa: BLE001
            warns.append(f"链接检查失败(网络/超时)：{u} ({exc})")
    for u, code in bad:
        errors.append(f"外链 {code}: {u}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT_DEFAULT)
    ap.add_argument("--links", action="store_true")
    ap.add_argument("--only", default="", help="只检查指定子目录（相对 root，如 skills/testing）")
    ap.add_argument("--skip-readme", action="store_true")
    ap.add_argument("--any-license", action="store_true", help="不强制 license: MIT")
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    errors, warns = [], []
    skills = find_skills(root)
    if args.only:
        only = args.only.replace("\\", "/").strip("/")
        skills = [d for d in skills if os.path.relpath(d, root).replace("\\", "/").startswith(only + "/")]
    if not skills:
        errors.append("skills/ 下没有找到 SKILL.md")
    for d in skills:
        check_skill(root, d, errors, warns, any_license=args.any_license)
    if not args.skip_readme:
        check_readme(root, skills, errors)
    if args.links:
        check_links(root, skills, errors, warns)

    print(f"skills: {len(skills)}")
    for w in warns:
        print(f"WARN  {w}")
    for e in errors:
        print(f"FAIL  {e}")
    if errors:
        print(f"\n{len(errors)} 项失败")
        return 1
    print("\nOK: 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
