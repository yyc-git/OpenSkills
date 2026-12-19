---
name: zhihu-fetch
description: Use when 抓取知乎问题回答/专栏文章。本机 Chrome + 持久化登录 profile，走分页 API 而非 DOM 提取。
license: MIT
tags: [zhihu, scraping, playwright, cdp]
---

# 知乎内容抓取（问题回答 / 单篇回答 / 专栏）

> 触发：用户说「抓知乎 <url>」「抓取知乎回答」「知乎问题抓取」，**也包括丢一个知乎链接说「学习 / 看 / 读上面的内容」** —— 否则容易误用通用抓取撞 404。
> 脚本位置：`<repo>/scripts/zhihu-fetch-api.cjs`（问题全量）、`zhihu-fetch-answer.cjs`（单篇回答）、`zhihu-fetch-article.cjs`（专栏文章）、`zhihu-fetch-column.cjs`（专栏全量）、`zhihu-fetch.cjs`（DOM 版，仅备用）。
> 登录态：持久化浏览器 profile 目录单独存放（例如 `<tmp>/zhihu-profile/`），登录一次永久复用；**登录 cookie 存在浏览器 profile 里，不要把它写进脚本、日志或仓库**。

## 何时用

- 抓一个知乎问题的全部 / 前 N 个回答
- 用户贴的是某个回答的单条链接（`question/<QID>/answer/<AID>`）
- 抓知乎专栏的某篇文章，或整个专栏（`zhuanlan.zhihu.com/c_<id>`）
- 通用抓取工具对知乎返回 404，需要换通道

## 怎么用

### 第 0 步：先判 URL 类型（决定跑哪个脚本）

| URL 形态 | 内容 | 用哪个脚本 |
|---|---|---|
| `zhihu.com/question/<QID>` | 整个问题的全部回答 | `zhihu-fetch-api.cjs` |
| `zhihu.com/question/<QID>/answers/updated`、`.../answers`、`?sort=created` | **仍是整个问题的全部回答**（视图变体，不是「只看更新」） | `zhihu-fetch-api.cjs` |
| `zhihu.com/question/<QID>/answer/<AID>` | 单篇回答 | `zhihu-fetch-answer.cjs` |
| `zhuanlan.zhihu.com/p/<id>` | 专栏文章 | `zhihu-fetch-article.cjs` |
| `zhuanlan.zhihu.com/c_<id>` | 整个专栏 | `zhihu-fetch-column.cjs` |

### 第 1 步：准备登录态（只需一次）

1. 首次使用让用户在弹出窗口里登录一次（窗口自动移到可见位置，留 3 分钟）。
2. 之后抓取直接复用该 profile，无需再登录。
3. 登录态判据：用 `context.cookies()` 查登录 cookie 是否存在（排除 `anonymous` 值）；**DOM 判断不可靠**（头像占位符会误判已登录）。

### 第 2 步：运行抓取

```bash
# 问题全量（推荐；每页 20 条 + 游标翻页）
node scripts/zhihu-fetch-api.cjs "https://www.zhihu.com/question/<QID>" <out>

# 单篇回答
node scripts/zhihu-fetch-answer.cjs "https://www.zhihu.com/question/<QID>/answer/<AID>" <out>

# 专栏文章
node scripts/zhihu-fetch-article.cjs "https://zhuanlan.zhihu.com/p/<id>" <out>

# 专栏全量
node scripts/zhihu-fetch-column.cjs "https://zhuanlan.zhihu.com/c_<id>" <out> --max=N
```

输出（问题全量）：`answers-full.json`（author / vote / comments / created / content）+ `answers-full.md`（按赞同降序）。

### 第 3 步：为什么走 API 而不是 DOM

DOM 选择器受虚拟滚动和类名改版影响，经常只抓到 5–10 个；靠 `scrollHeight` 判「页面已到底」的脚本会在**只拿到 5 个回答时就误判到底**。API 版每页固定 20 条 + `paging.is_end` 判结束，作者名也能正常拿到。

```javascript
// 在 Playwright 页面上下文里调 API（自动带 cookie）
const resp = await page.evaluate(async (url) => {
  const r = await fetch(url, { credentials: 'include' });
  return r.json();
}, 'https://www.zhihu.com/api/v4/questions/<QID>/answers?include=data[*].content,voteup_count,author.name&limit=20&offset=0');
// resp.data：每条有 author.name / content(HTML，需去标签) / voteup_count
// 分页：resp.paging.next 给下一页 URL；paging.is_end 判结束
```

单篇回答的正文来源优先级：v4 单条回答 API（`/api/v4/answers/<AID>`，带 `include=` 取 content、voteup_count、author、question.title）→ 失败再回落 DOM。注意「v4 **articles** API 已 403」这条结论**不能套到 answers API 上**。

### 第 4 步：抓完必做的核对

- 回答数量 ≥ 目标数（不足可加大滚动轮次或提示用户手动「查看全部」）
- `paging.totals` == 最终条数、`paging.is_end` == true、单页 `data.length` 累加 == totals（三口径一致才算抓全）
- author / content / vote 字段提取完整；`created` 是真实时间而非硬编码
- 图片全部本地化，且 `ls -la images/` 里的时间戳都是本次抓取时刻

### 第 5 步：按用途整理

- 原始全文：`answers-full.md`
- 分析提炼：按 `external-content-to-notes` 的交付形状写笔记（含「来源与追溯」段）
- 图片本地化后改用相对路径引用；正文里的 `<img>` 标签在转 markdown 时清掉

## 判据

- 抓取数量 == 目标数（或明确写出为什么拿不到更多），三口径一致
- 输出目录里 json + md 都在，图片数 > 0（除非确认文中无图）
- 作者名非空；正文无页面杂讯（作者卡片 / 关注他 / N 人赞同）
- 每篇图片时间戳均为本次抓取时刻（无旧图残留）
- 没有把登录 cookie 的值写进任何文件

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 只抓到 5 个就停 | DOM 版靠 `scrollHeight` 误判到底 / 虚拟滚动 | 改用 API 版脚本 |
| 登录态被丢弃 | 无头浏览器的 UA 与本机 Chrome 不一致，cookie 绑定指纹 | 必须用本机真实 Chrome（`channel: 'chrome'`）+ 持久化 profile |
| 每次都要重新登录 | 没用持久化 profile | `launchPersistentContext` + 固定 profile 目录 |
| 抓到的图片 0 张 | 页内 `fetch()` 受 CORS / 防盗链限制 | 用 `context.request.get(src, { headers: { Referer: 页面URL } })` |
| 图片 URL 无效 | `&amp;` 未解码；`data:image/svg+xml` 占位图被当真图 | 先解实体；跳过 svg 占位；校验 `buf.length > 100` |
| 页面 `goto` 返回 403 但内容正常 | 站点对导航返回 403 仍渲染 | 别用 HTTP status 判失败，判「正文 innerText 长度」 |
| 启动报 `Target page, context or browser has been closed` | 持久化上下文启动竞态 | 先直接重跑一次；仍失败再查是否有进程占用该 profile、有无 Singleton 锁。**不要一看这句就杀浏览器或换 profile**（会丢登录态） |
| 输出重定向后静默无输出 | 接了管道（`\| tail`）触发 `stdin is not a tty` | 重定向到文件再 `tail`，或加 `< /dev/null` |
| 旧图混进本次正文 | 同一输出目录反复用 | 每篇独立目录，或抓前 `rm -rf images/` |
| 文章很短、图 0 张 | 转载的诗/短答本来就没图 | 属正常，不必疑心截断 |
| 临时脚本 `require('playwright')` 报 `MODULE_NOT_FOUND` | 依赖装在别处 | 用绝对路径 require（从已有脚本里抄写法） |
| 找不到专栏 `c_<id>` | 按标题/作者搜不到 | 抓该专栏任一篇文章页，枚举 `a[href]` 里含 `/c_` 的那个 |
| 正则里写域名带斜杠报 `Invalid regular expression flags` | `/` 未转义 | 用字符串 `indexOf('/c_')` 判断 |

## 相关

- `external-content-to-notes` —— 抓完之后的笔记归档与门禁
- `zhihu-auto-publish` —— 反向：把 markdown 发布到知乎专栏
