---
name: yuque-jianshu-fetch
description: Use when 抓取语雀知识库或简书文章。语雀走 CDP + lake 格式解析，简书优先通用页面抽取，附参数与坑。
license: MIT
tags: [yuque, jianshu, scraping, markdown]
---

# 语雀 / 简书抓取

> 触发：用户说「抓取语雀 <url>」或「抓取简书 <url>」。
> 脚本：`<repo>/scripts/yuque-fetch.mjs`（知识库全量）、`lake-to-md.mjs`（lake 格式 → Markdown 纯函数）、`jianshu-fetch.mjs`（简书文章）。

## 何时用

- 把语雀知识库整本导出成 Markdown
- 抓简书单篇文章并落盘
- 语雀页面里 `ne-text` 抓不到内容（虚拟滚动）
- 通用页面抽取对某个站点拿不到正文，需要回落 CDP 方案

## 怎么用

### 第 1 步：先判站点选路线

| 站点 | 前置条件 | 首选手段 | 回落 |
|---|---|---|---|
| 语雀（需登录的知识库） | Chrome 以远程调试模式运行 + 已登录 + 已打开过目标知识库页 | CDP + 页面内请求 lake 格式 API | —— |
| 简书 | 无需前置条件 | 通用页面抽取（直接拿 markdown 正文 + 标题） | `jianshu-fetch.mjs` |

### 第 2 步：语雀知识库抓取

前置：Chrome 必须以远程调试模式启动并已登录语雀。

```bash
chrome.exe --remote-debugging-port=<cdp-port>
```

流程：

```text
Step 1: 检查 CDP 端口是否可用
  → 请求 http://127.0.0.1:<cdp-port>/json
  → 不可用则提示用户以远程调试模式启动 Chrome

Step 2: 运行脚本
  → node scripts/yuque-fetch.mjs <bookUrl> [outputDir] [cdpPort]
  → 默认输出到 <notes>/yuque/

Step 3: 检查结果
  → 确认 .md 文件已生成
  → 确认 index.md 已生成（篇数对得上）

Step 4: 汇报
  → 成功 N 个 / 失败 M 个 / 输出路径
```

**为什么必须走 CDP + API**：语雀使用虚拟滚动，DOM 提取不可靠（不可见区的 `ne-text` 为空）。必须用 CDP `Runtime.evaluate` + 页面内 `fetch('/api/docs/{slug}')` 拿 lake 格式，再用 `lake-to-md.mjs` 转 Markdown。

### 第 3 步：简书文章抓取

```text
Step 1: 检查 URL 是否合法（域名必须是 jianshu.com）

Step 2: 先用通用页面抽取
  → 直接得到 markdown 正文 + 标题（实测约 3300 字符、数秒完成）
  → 成功则落盘到 <notes>/jianshu/，不用再跑脚本
  → 失败或正文残缺（只剩导航、无主体）才回落 Step 2b

Step 2b: 回落 jianshu-fetch.mjs
  → node scripts/jianshu-fetch.mjs <url>
  → 自动保存到 <notes>/jianshu/

Step 3: 汇报标题与路径
```

### 第 4 步：脚本参数

```text
node yuque-fetch.mjs <bookUrl> [outputDir] [cdpPort]

bookUrl   - 必填，知识库首页 URL
outputDir - 可选，输出目录（默认 <notes>/yuque/）
cdpPort   - 可选，CDP 端口（默认 <cdp-port>）
```

```text
node jianshu-fetch.mjs <articleUrl> [outputFile]

articleUrl - 必填，简书文章 URL
outputFile - 可选，指定输出文件（默认自动命名保存到 <notes>/jianshu/）
```

### 第 5 步：脚本说明

| 脚本 | 用途 | 依赖 |
|---|---|---|
| `scripts/yuque-fetch.mjs` | 语雀知识库全量抓取 | CDP（ws 模块）+ `lake-to-md.mjs` |
| `scripts/lake-to-md.mjs` | lake 格式 → Markdown 解析 | 纯函数，无依赖 |
| `scripts/jianshu-fetch.mjs` | 简书文章抓取 | Node 内置 fetch |

## 判据

- 语雀：`index.md` + 每个文档一个 `.md` 都在；成功 / 失败计数明确（失败要写明哪个 slug）
- 输出里的正文非空（抽查 2 篇），没有「只剩标题没有正文」的条目
- 知识库页面 DOM 提取 0 命中时，能确认是走了 API 通道而不是静默产出空文件
- 简书：先试通用抽取；回落脚本后文件仍落在 `jianshu/` 下且标题正确
- **知乎不要用这套**：通用抽取对知乎必返 404（需登录 cookie + 分页 API），一律用 `zhihu-fetch`

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| CDP 不可用 / 连接被拒 | Chrome 没开远程调试端口 | 先请求 `http://127.0.0.1:<cdp-port>/json` 验证，不可用就提示重启 Chrome |
| 语雀正文大片为空 | 虚拟滚动，不可见区 `ne-text` 为空 | 别用 DOM 提取，走页面内 fetch lake 格式 API |
| 抓到的文本里有奇怪的空格 / 断字 | lake 文本含 U+200B 零宽空格 | 解析时清掉 `\u200B` |
| 抓取中途被限流 | 请求太密 | 每文档间隔 500ms |
| 简书用脚本反而慢 / 失败 | 通用抽取本来就能拿到 | 先试通用抽取，残缺才回落脚本 |
| 输出目录散乱 | 没统一落点 | 输出统一放到 `<notes>/yuque/`、`<notes>/jianshu/` |
| 知识库篇数对不上 | 部分文档无权限 / 未公开 | 记录失败清单，不静默跳过 |

## 相关

- `zhihu-fetch` —— 另一条需要登录态的抓取通道
- `external-content-to-notes` —— 抓完之后的归档与索引规范
