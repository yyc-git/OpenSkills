# SEO 预渲染：head 规格与模板注入

## 1. 两件事要分清

| | 由什么产出 | 需要渲染器吗 |
|---|---|---|
| `<head>` 里的 title / description / canonical / hreflang / JSON-LD | 路由数据派生（字符串模板） | 不需要 |
| `<body>` 里的正文 HTML | 需要渲染 markdown/组件 | 需要（或另做静态正文） |

绝大多数「SEO 预渲染」的需求其实只要第一类。把两类混在一起谈，就会用浏览器去产 head（慢且正文还进不去）。

## 2. 产物审计（任何优化之前先跑）

```bash
node -e "
const fs=require('fs');const h=fs.readFileSync(process.argv[1],'utf8');
const i=h.indexOf('</head>');const b=h.slice(h.indexOf('<body'));
console.log('head:',i,'bytes | body:',b.length,'bytes | article:',(b.match(/<article/g)||[]).length);
" dist/blog/<slug>/index.html
```

`article === 0` → 预渲染只产出了 head，body 是空壳。此时讨论「并发几路」是错的问题。

Why：`--virtual-time-budget` 只加速定时器，等不到真实网络 I/O（数据从云端/接口来），React 还没渲染正文就被 `--dump-dom` 抓走。

## 3. 模板注入实现

```text
1) 读 dist/index.html 作模板（构建产物，含 <div id="root"> + script 引用）→ 先读进内存
   ⚠️ 写 "/" 会覆盖模板自身，所以模板必须提前读好
2) 每条 route：
   - 清掉模板里已有的 title / meta[description] / link[canonical] / link[alternate hreflang] / script[ld+json]
   - 注入该 route 的完整 head
   - 写 dist/<path>/index.html
3) 全程不 spawn 任何进程；body 原样保留（不要动 root 之后的内容）
```

两个必写 helper：

- `escapeAttr`：转义 `" & < >`，否则某篇文章标题带引号会弄坏整页 head。
- `escapeJsonLd`：打断 JSON 里的 `</script>`，否则提前闭合标签。

实测对比：浏览器逐页渲染 383s vs 模板注入（webpack 40s + 271 页字符串替换 <5s）—— SEO 输出逐字节等价（同一个数据源）。

## 4. head 规格（每页恰好一份）

```html
<title>唯一标题（含站名，不与其它页重复）</title>
<meta name="description" content="…">
<link rel="canonical" href="<siteOrigin><route>">
<link rel="alternate" hreflang="zh-CN" href="<siteOrigin><route>">
<link rel="alternate" hreflang="en" href="<siteOrigin><route>?language=en">
<link rel="alternate" hreflang="x-default" href="<siteOrigin><route>">
<meta property="og:title" content="…">
<meta property="og:description" content="…">
<meta property="og:image" content="<siteOrigin>/resource/og-default.png">
<script type="application/ld+json">{ "@context": "https://schema.org", ... }</script>
```

常见结构化数据：

- 文章页 → `Article`（headline / datePublished / author / image）。
- 首页 / 关于页 → `Person`（name / alternateName（数组，放中英文名）/ url / sameAs / image）。
- 纯内容页 → `WebPage`。

## 5. 验收脚本的判据

逐页验（不要只看 `11/11 checks passed` 这类汇总）：

- title / description / canonical 各**恰好 1 个**。
- canonical **指向自身 URL**（全部指向根域也会被当成 PASS）。
- 指定页（首页 / 关于页）必须有对应 JSON-LD。
- 去标签可见文本 ≥ 阈值（内容页 ≥ 800）。
- 站内 `<a>` 数量 ≥ 4。
- sitemap 条数 == 路由数 == 库内已发布内容数（三方对账）。

**端到端造数据**：新建一篇 published 内容 → 重跑路由生成 → 路由条数 +1 且 sitemap 含该 slug → 删掉复原。这条才证明「后台发文章 → 搜索引擎能看到」。

## 6. sitemap / robots

- `robots.txt` 的 `Sitemap:` 行必须指向**规范域**（域名迁移后最容易忘）。
- `sitemap.xml` 必须 `Content-Type: application/xml`；返回 `200 + text/html` = 落到了兜底页。
- 新增板块要同步扩 sitemap 生成器与路由生成器；内容为空时也必须产出列表路由（不许 `process.exit(1)`）。
- 每个可直达 URL 都要有物理 `index.html`（静态托管通常没有 SPA fallback）。

## 7. 纯内容页（品牌词防守）

- 4 个纯静态 HTML 放包内 `seo-pages/`，构建复制到 dist 根，URL 用 `https://<domain>/about.html` 平铺形态（上传清单常只扫 `dist/static/**` + dist 根文件，子目录页面传不上去）。
- 纯 HTML + 内联 CSS，不引外部 JS/图片（爬虫读不到 JS 渲染）。
- 文案禁编造：给「唯一允许的事实清单」（名称/类型/玩法要点/角色/平台），明禁内部编号、commit hash、issue id、文件名；版本号不确定就不写。

## 8. 构建编排顺序

```text
export-cloud-content → 决定 CONTENT_SOURCE → webpack → gen-routes → prerender → gen-sitemap → check-seo → check-content-inventory
```

- `CONTENT_SOURCE` 由 webpack `DefinePlugin` 在编译期烧进产物，所以导库必须在 webpack 之前。
- 抽成 `scripts/build.cjs` 编排，别写在 `package.json` 的长 `&&` 链里。
- 失败语义：子进程输出要透传（`stdio: 'inherit'` 或 catch 后回显 stdout/stderr），单页失败记入 failures 继续跑完并末尾汇总。

## 9. 不要做的事

- 不要在生产 `dist` 上做模板注入前先 `rm -rf`（模板会被删）。
- 不要用浏览器去「顺便」产 head（慢，且给了「正文也进去了」的假象）。
- 不要承诺排名；技术 SEO 只解决「能被抓、能被理解」。
- 不要把 `check-seo` 全绿当成「线上每个 URL 都有物理文件」。
