# 把这两道门禁用在你自己的仓库

`tools/scan_sensitive.py`（去敏扫描）和 `tools/validate_repo.py`（结构与判据校验）都不依赖本仓库的代码，拷走就能用。

## 1. 拷走两个脚本

```bash
mkdir -p tools && cp <OpenSkills>/tools/scan_sensitive.py <OpenSkills>/tools/validate_repo.py tools/
```

两个脚本只用 Python 3 标准库，无第三方依赖。

## 2. 去敏扫描：换成你自己的词表

词表格式每行 `级别|正则|说明`，`HIGH` = 必须清零（退出码 1），`REVIEW` = 允许但要人工确认：

```text
# tools/my-patterns.txt
HIGH|内部项目代号|不该出现在公开文档里的项目名
HIGH|/home/我的用户名|本机绝对路径
HIGH|sk-[A-Za-z0-9]{20,}|疑似密钥
REVIEW|https?://|外链，逐条确认不是私有地址
```

```bash
python tools/scan_sensitive.py --root . --rules tools/my-patterns.txt --list
python tools/scan_sensitive.py --root . --rules tools/my-patterns.txt --json   # CI 用
```

要点：
- 仓库自带的 `tools/sensitive-patterns.txt` 只是**示例词表**（写的是作者自己的项目名、本机路径、称呼），换仓库必须换词表；
- 扫描器顶部的 `allow` 字典是给「本仓库自己的公开地址」放行的，比如 `{"myorg": ("github.com/myorg/myrepo",)}`，按需改；
- 它按**词表**匹配，不是密钥熵检测——真实密钥泄露请同时用 `gitleaks` / `trufflehog`。

## 3. 结构校验：按你的仓库形状开关

```bash
python tools/validate_repo.py --root . --skip-readme --any-license --only skills/我的分类
```

| 开关 | 什么时候用 |
|---|---|
| `--skip-readme` | 你的 README 不逐条列出 skill（默认会要求 README 覆盖每个 skill 名） |
| `--any-license` | 你不用 MIT，或 frontmatter 的 `license` 写别的 |
| `--only <子目录>` | 先只校验一个分类，渐进接入 |
| `--links` | 额外对 README / CONTRIBUTING 里的外链做 HEAD 检查（网络差时会 WARN） |

它会检查：
1. `skills/**/SKILL.md` 的 frontmatter 有 `name` / `description` / `license` / `tags`，`name` 等于目录名；
2. 正文有 `## 何时用`、`## 怎么用`、`## 判据`（或 `## 常见坑`）；
3. **「判据」段必须有可执行/可量化证据**——命令、退出码、阈值、观察点至少一种，纯叙述直接 FAIL（防「提示词散文」）；
4. 所有代码围栏带语言标注、围栏闭合；
5. 站内相对链接指向的文件存在。

## 4. 接成门禁

本地 pre-commit（`.git/hooks/pre-commit` 或 husky）：

```bash
#!/usr/bin/env bash
set -e
python tools/scan_sensitive.py --rules tools/my-patterns.txt || exit 1
python tools/validate_repo.py --skip-readme --any-license || exit 1
```

CI：直接复制本仓库的 `.github/workflows/validate.yml`，把词表路径换成你的。

## 5. 渐进接入建议

1. 先只跑 `--only <一个分类>`，把 FAIL 清零；
2. 再全量跑校验；
3. 最后把 `--list` 的 REVIEW 命中过一遍，确认没有真实值；
4. 把 `scan` 的 HIGH 清零之前不要 push 公开仓库。
