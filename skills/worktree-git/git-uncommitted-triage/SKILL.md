---
name: git-uncommitted-triage
description: Use when 仓库里积压了几天的未提交文件，要分类、决定处置并按主题分批提交。每一步都有可判定的出口，绝不吞别的会话的在途工作。
license: MIT
tags: [git, triage, backlog, hygiene]
---

# 未提交积压的分诊与分批提交

一个仓库跨几天、几个任务攒下几十个未提交文件时：先分类、逐类定处置、按主题分批提交，而且**不能把别的会话的在途工作卷进来**。

不覆盖：多仓批量拉取（见 `git-dirty-classification`）、单任务的提交范围门禁（见 `parallel-session-git-safety`）。

## 何时用

- `git status --porcelain` 几十条，用户问「这些为什么没提交」「把工作区清一下」。
- 发布/合并之前，索引里混着陈旧产物和真交付物。
- 给一个反复出现这种形态的仓库立一条卫生门禁。

不适用：一个任务刚产出的几个已知文件 —— 那是普通的 `git add <点名路径>`。

## 怎么用

按顺序做，每步有判据。

### 1. 盘点并分类

```bash
git -C <repo> status --porcelain | wc -l        # 积压规模
```

每条条目只能归入一个桶：

| 桶 | 信号 | 下一步 |
|---|---|---|
| 临时证据产物 | 名字匹配临时模式（见 §2） | 删（先验证没被跟踪） |
| 写了没提交的交付物 | 源码/文档，mtime 较新 | 分批提交 |
| 别人/别的会话的在途工作 | 属于另一个正在跑的任务 | 不动 |
| 被跟踪的临时文件 | `.tmp-*` / `.bak` / `*.log` 且在 HEAD 里 | `git rm --cached` |

判据：每条都有桶，没有「待定」。

### 2. 删临时产物 —— 先验证跟踪状态

```bash
git ls-tree HEAD -- <path>     # 非空输出 = 已跟踪，绝不删
```

然后删未跟踪的临时文件。判据：`git status --porcelain` 不再列出它们；`git status --short -- <path>` 无输出（出现 `D` = 误删了已跟踪文件，`git checkout HEAD -- <path>` 恢复）。

### 3. 修 ignore 规则：用根锚定模式，然后重新物理扫描

被 ignore 的临时文件不出现在 `git status` 里 —— 它们会**藏起来**。加根锚定模式后，还要物理扫一遍工作区：

```bash
find <repo> -maxdepth 1 -type f -newer <某个近期文件>        # 或按 mtime 列表
```

- ⚠️ **用前导 `/` 锚定**：裸模式 `m5-*` 会匹配到树里别处的真实文件（真实场景文件、真实页面）。根锚定 `/m5-*.txt` 只命中根下的临时副本。
- 判据：物理扫描里不再有临时文件，即使 `git status` 的行数比实际少。

### 4. 定「别人在途工作」的处置

**绝不提交另一个会话的工作**：把它们的条目留在索引，单独列出来报告，让拥有它的会话去收尾。

判据：你即将做的 commit 不含任何声明范围之外的文件（用范围检查脚本，一个文件一个 `--expect`，不要传目录）。

### 5. 分批提交，一个主题一个 commit

按主题分组（临时清理 / 工具 / 文档 / 门禁），每批 message 写清里面有什么，每批各跑一次范围检查。

判据：每个 commit 的 `git show --stat` 与声明范围一致；全部提交完后 `git status --porcelain` 只剩别人的条目。

### 6. 重跑仓库自己的卫生门禁

有门禁就清理后跑一次，确认 exit 0 再汇报；有 `--self-test` 也要过。

## 判据

- 前后计数：`git status --porcelain | wc -l` 的差值 = 删掉的临时文件 + 提交的交付物，别人的条目数量不变。
- 每次提交：范围检查 exit 0；`git show --name-only --format= HEAD` 只含自己那批。
- 物理扫描：无临时文件残留（不漏过被 ignore 藏起来的）。
- 卫生门禁 exit 0，含自检。

## 常见坑

- **`git add <被 ignore 目录下的已跟踪文件>` 打印 `paths are ignored by one of your .gitignore files` 并 exit 1，但文件其实已暂存** → ignore 规则从不拦已跟踪路径，git 只是警告 → 不要用 `git add -f` 重试，也不要断定失败：看 `git status --short <path>`（第一列 `M `）或 `git diff --cached --stat`。
- **ignore 规则对已跟踪文件无效** → 加规则后文件仍是 tracked 且显示为修改 → `git rm --cached <path>`（保留工作区），规则才生效。
- **并行会话把你的暂存文件扫进它的 commit** → 内容没丢 → `git show <their-sha> -- <file>` 确认你的内容进了 HEAD；**不要重写历史去修归属**，记录并说明。
- **ignore 模式两个方向都会错**：锚定不足会杀真实文件；锚定过头（临时目录其实在子目录，却写 `/.verify/`）会漏掉文件 → 每条模式先对一个已知临时路径验证。
- **基线文件手写** → 门禁解析格式跑偏 → 用门禁自带的 `--write-baseline` 生成。

## 相关

- dirty 三级分类与批量处置：[git-dirty-classification](../git-dirty-classification/SKILL.md)
- 并行会话下的提交纪律：[parallel-session-git-safety](../parallel-session-git-safety/SKILL.md)
