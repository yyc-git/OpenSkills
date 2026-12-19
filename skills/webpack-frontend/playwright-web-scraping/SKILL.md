---
name: playwright-web-scraping
description: Use when 用 Playwright 抓网页或调站内 API。page.evaluate 序列化陷阱、批量多站策略、浏览器内 fetch 与 XHR 拦截。
license: MIT
tags: [playwright, scraping, browser, api]
---

# Playwright 网页抓取模式

用 Playwright 抓内容时，90% 的坑在**边界**：Node 与浏览器上下文的序列化、shell 引号、DOM 选择器不可靠、以及「页面已经帮你查好的接口」怎么拿来用。

## 何时用

- 用 Playwright 抓取网页、提取页面内容、批量抓多个 URL。
- 在浏览器上下文里调站内 API（绕开 DOM 选择器）。
- `page.evaluate()` 报函数找不到 / 返回 undefined / 返回不可序列化对象。
- 想拿到页面自己发的 XHR 原始响应。

## 怎么用

### 1. `page.evaluate()` 序列化

`page.evaluate(fn)` 只能执行**可在浏览器上下文运行的函数**。Node.js 变量、闭包、外部引用**无法自动序列化到浏览器**。

```javascript
// ❌ 错误：extractFromDOM 是 Node.js 变量，不会被序列化
const extractFromDOM = () => { /* ... */ };
await page.evaluate(extractFromDOM);  // 浏览器里看不到这个函数

// ✅ 正确：内联箭头函数，Playwright 会自动序列化
await page.evaluate(() => {
  const items = [];
  document.querySelectorAll('.List-item').forEach(item => { /* ... */ });
  return items;
});
```

规则：

1. 永远用**内联箭头函数**传给 `page.evaluate()`，不要引用外部变量。
2. 需要参数时用第二个参数传：`await page.evaluate((url) => fetch(url), apiUrl)`。
3. 返回值必须 **JSON-safe**（不能返回 DOM 节点、函数、Map / Set）。

### 2. 批量多站点抓取策略

多个 URL 时，按站点类型选择不同抓取方式：

| 站点类型 | 抓取方式 | 示例 |
|---|---|---|
| 静态 HTML | Node.js `https.get` + 去标签 | 图书页、文章站 |
| JS 渲染 | Playwright `page.evaluate(() => document.body.innerText)` | 在线教程、文档站 |
| 问答站（站内有 JSON API） | Playwright + 站内 API（见下节） | 问题回答页 |
| 专栏 / 文章站 | Playwright + 站内 API，403 时 fallback 到 DOM | 专栏文章 |
| 反爬 / 登录站 | Playwright `launchPersistentContext` + 持久化 profile | 需登录的博客 |

**批量处理**：多个 URL 分批（4-6 个/批），用 `for` 循环 + `page.goto` 逐个处理。

### 3. 浏览器内 API 调用（绕过 DOM 选择器）

DOM 选择器不可靠（虚拟滚动、CSS 类名改版）。**直接在浏览器 context 内调 API 更可靠**：

```javascript
// 在 browser context 内 fetch（自动带当前登录态 cookie）
const resp = await page.evaluate(async (url) => {
  const r = await fetch(url, { credentials: 'include' });
  if (!r.ok) return { error: r.status + ' ' + r.statusText };
  return r.json();
}, apiUrl);
// resp.data 是结构化数组，不受虚拟滚动影响
```

- 优势：不受虚拟滚动影响；结构化字段（作者名、赞同数）直接返回；分页由 `paging.next` 控制。
- 限制：有些文章 API 可能返回 403，需 fallback 到「直接打开页面 + DOM 提取」；需要登录态（持久化 profile 的 cookie）。

### 4. 浏览器控制台表达式的 shell 引号陷阱

经 shell 传 `expression="..."` 时，表达式**会被 shell 先解析一遍**，带字符串字面量就炸：

| 写法 | 结果 |
|---|---|
| `expression="JSON.stringify(obj)"` | `Unexpected end of input`（双引号被吃） |
| `expression="'len='+arr.length"` | 引号被 shell 拆开，报「不是内部或外部命令」 |
| `expression="arr.length"` | ✅ 纯表达式可跑 |
| `expression="arr[0].resp.slice(0,900)"` | ✅ |
| `expression="arr.map(function(d){return Math.round((d.ts-Date.now())/60000)}).join()"` | ✅ `join()` 默认逗号分隔，不用拼字符串 |

规则：只传**纯表达式**，不自拼标签 / 前缀；需要标志位就分开多调几次；需要结构化就先看原响应再手动读。

### 5. 拦截 XHR 取「原响应」

不想重写请求、只想看页面自己发的那个请求返回了什么（含原字段 / 原类型）：

```javascript
window.__reqs = [];
var _open = XMLHttpRequest.prototype.open, _send = XMLHttpRequest.prototype.send;
XMLHttpRequest.prototype.open = function (m, u) { this.__u = u; this.__m = m; return _open.apply(this, arguments); };
XMLHttpRequest.prototype.send = function (b) {
  var self = this;
  this.addEventListener('load', function () {
    window.__reqs.push({ u: self.__u, m: self.__m, body: b, resp: self.responseText });
  });
  return _send.apply(this, arguments);
};
```

关键步骤：hook 后必须**触发一次重新请求**（点 tab 切 SPA 路由 / 点刷新按钮），否则 `__reqs` 是空的。

**为什么要原响应**：页面渲染层会把原值变形（时间戳 → 本地时间串、枚举 → 中文标签、派生字段），拿界面上看到的文字当数据源会直接错判。

### 6. 站内 JSON API 的两类形态（以问答站为例）

```text
GET https://<site>/api/v4/articles/{article_id}
# 返回: title, content(HTML), author.name, voteup_count, comment_count
# content 去 HTML 标签: content.replace(/<[^>]+>/g, '')
```

```text
GET https://<site>/api/v4/questions/{question_id}/answers?include=data[*].content,voteup_count,author.name&limit=20&offset=0
# 返回: data[] 数组，每项有 author.name / content(HTML) / voteup_count
# 分页: resp.paging.next 给下一页 URL；每页 20 条，循环请求直到无下一页
```

## 判据

- 提取结果来自**浏览器上下文内**的执行（内联函数 / 站内 fetch），不是 Node 侧闭包。
- 返回结构化数据字段数与接口一致（不是界面上被格式化过的文本）。
- 拦截 XHR 后能读到至少一条含 `resp` 的记录（否则是没触发重请求）。
- 批量抓取时每条 URL 都有成功或明确错误记录，无静默丢失。

## 常见坑

- **把 Node 变量当函数传给 `evaluate`** → 浏览器里不存在，报函数未定义 / undefined。
- **返回 DOM 节点 / Map / Set** → 序列化失败或丢结构；先转成普通对象 / 数组。
- **只用 `innerText` 拿数据** → 拿到的是渲染后的文本（时间、枚举、派生字段都被改写），当数据源会错判；要原响应就拦 XHR 或直接调 API。
- **XHR hook 完不触发请求** → `__reqs` 永远是空的。
- **shell 里给 `expression` 拼字符串** → 引号被 shell 吃掉；只传纯表达式。
- **`launchPersistentContext` 不落盘 profile** → 每次都要重新登录；profile 目录要长期保留。
- **文章 API 403 就放弃** → fallback 到打开页面 + DOM 提取，或复用已登录 profile 再调一次。

## 相关

- 浏览器侧的 CDP 探针 / 控制台表达式也常用同样手法，见 `sourcemap-stack-traceability` 的本地冒烟一节
- 抓下来的内容要落成笔记时，按项目笔记规范归档（不在本 skill 范围）
