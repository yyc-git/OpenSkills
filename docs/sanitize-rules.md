# 公开化改写规则（每个被发布的 skill 都必须遵守）

> 目的：把来自真实项目的 skill 改写成**任何人拿走都能用**的公开版本。保留判据、口径、命令、坑；删掉一切私人、内部、项目专有信息。

## 1. 必须清零的 HIGH 词（工具 `python tools/scan_sensitive.py` 会拦）

- 内部项目名/工具名/前缀：`GTS-Play`、`gts-`、`Meta3D`、`meta3d`、`mmd_tool`、内部云环境 id
- 内部路径：`packages/...`、`笔记/...`、`D:\Github\...`、`C:\Users\one\...`、`/d/Github/...`
- 私人信息：真实姓名、私人邮箱号、微信、域名 `yangyuanchao.cn`、GitHub 账号 `yyc-git`、称呼「兄弟」、角色名（夏绘/小妹/XiaoMei/Xiahui）、老师称呼
- 凭据与登录态：`z_c0`、`secretId`/`secretKey`、`AKID...`、任何 cookie 值/口令/token 值
- 内部脚本与状态：`oc-dispatch`、`oc-continue`、`skill-exec-state`、`notify.ps1`、`notify.cjs`、内部端口（9222/9223/4098/4222）
- 具体日期事件叙述：「2026-12-05 兄弟拍板」「2026-11-20 实锤」→ 删日期与人称，只留结论/判据

## 2. 替换对照（推荐写法）

| 原文 | 公开版 |
|---|---|
| 兄弟 | 用户 / 你 |
| 某内部项目（GTS-Play） | 示例项目 / 你的项目 |
| `packages/frontend/src/...` | `app/src/...` 或 `<repo>/...` |
| `D:\Github\Foo` | `<repo>` |
| `C:\Users\<name>\AppData\...` | `%LOCALAPPDATA%\...` 或 `<home>` |
| 内部 issue 编号 / commit 哈希 / session id | 删除；需要示例时写 `<issue-id>` / `<commit>` |
| 门禁编号（G137 / P111 / L61） | 删除编号，只保留判据本身 |
| `OpenCode` 派工、`skill-exec-manager`、`state.json` | 改成「编码智能体 / 任务看板 / 状态文件（按你的工具替换）」 |
| 「拍板」「实锤」 | 「确认」「实测」 |
| 日期 | 删除（放在坑表里时改成无日期表述） |

> 通用产品名（CloudBase、EdgeOne、Webpack、Blender、Playwright、Hermes）可以保留；只删私有 id、私有域名、私有路径。

## 3. 结构规范（公开版 SKILL.md）

```markdown
---
name: <与目录名一致，kebab-case>
description: Use when <一句话触发条件>。<一句话能做什么/怎么判>
license: MIT
tags: [<2-5 个英文小写标签>]
---

# <中文标题>

## 何时用
- 2~5 条触发场景（大众多能遇到）

## 怎么用
1. 步骤 / 命令（可直接照抄；路径用占位符 `<repo>`、`<dir>`）

## 判据
- 怎么算成了（可量化的 exit code / 数字 / 观察点）

## 常见坑
- 每条坑只留「现象 → 原因 → 做法」，不带日期、不带人名、不带内部编号

（可选）## 示例 / ## 相关
```

要点：
- **保留**：判据、阈值、命令、坑表、失败案例的因果关系。
- **删除**：内部流程代码（G 编号、state 文件路径、内部脚本调用）、私人项目事实、无助于读者的自述。
- **改写**：把「在某项目里」的叙述抽象成方法；纯项目细节（例如某个内部配置字段名）泛化成占位说明。
- 长度：普通 60~300 行；核心（`rewrite-distill` 类）150~450 行；**不要照搬 100KB 长文**，提炼成读者能照着做的一套方法。
- 所有代码块必须有语言标注；命令用 bash / powershell 标注。
- 中文为主，英文术语首次出现保留原词。

## 4. 附属文件

- `references/*.md`：只保留通用内容并按上述规则去敏；内部证据/日志/路径删掉。
- `scripts/`：只有参数化后可直接复用的才保留；硬编码本机路径、凭据、内部端口的脚本一律不放。
- 每个 skill 最多带 1~3 个 references，避免把内部大文件整包带出去。

## 5. 自检（交付前必跑）

```bash
python tools/scan_sensitive.py --root D:/Github/OpenSkills   # 必须 HIGH 0
python tools/validate_repo.py                                # frontmatter + 必需段
```

再人工读一遍：假设读者完全不知道你的项目，他能不能只用这篇把事情做成？
