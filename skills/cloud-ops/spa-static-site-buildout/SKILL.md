---
name: spa-static-site-buildout
description: Use when 从零建静态站 / 个人品牌站 / 官网（monorepo 新前端包）。含镜像同类包、i18n、视觉硬规范、SEO 预渲染、内容/互动双开关、后台表单与发布门禁。
license: MIT
tags: [spa, static-site, seo, i18n, react, publishing]
---

# SPA 静态站从零搭建（个人站 / 官网 / 品牌站）

## 何时用

- 要在 monorepo 里新开一个面向公众的展示型前端包（个人站、官网、作品集、品牌页）。
- 站要双语、要 SEO 可索引、要后台能改内容。
- 站已上线，要补后台/分页/标签筛选/TOC/发布门禁。

## 怎么用

### 1. Step 0：先找「最近的同类包」镜像它，不要从零搭

新包的目录/构建/i18n/发布链一律照抄仓内**最近的同类包**，不自己发明目录结构。落地动作：`ls <repo>` → 读 1~2 个同名文件的真实内容（`src/i18n/language.ts`、`webpack.config.js`、`App.tsx`）→ 在 brief 里写「照 `<pkg>/<file>` 的同构写法」。**禁止凭经验写脚手架**（版本/别名/路径会全错）。

职责划分示例（两个都不能漏）：骨架模板包拿 `BrowserRouter` + `basename`、自研 i18n 单例、`navigator.language` 自动检测、`src/styles`、layout 组件、webpack/jest/tsconfig/cloudbaserc.json；带数据的包拿 SDK 匿名登录、`_local` 集合隔离、markdown 渲染、翻译云函数。

### 2. 技术栈基线（别涨版本）

React 18 + antd 5 + antd-mobile + react-router 6 + 云数据库 js-sdk + webpack 5 + TS/Sass。新包一律复用仓内已有依赖，**不新增依赖**；确实需要新依赖先停下来问。

照抄同类包时会撞上的环境偏差（不预先声明，编码代理会自作主张改形状）：

| 偏差 | 症状 | 正确做法 |
|---|---|---|
| `tsconfig.noEmit` | 照抄拿到 `true` → ts-loader 不产 JS，build 出空 bundle | 本包设 `noEmit: false`（类型检查另用 `--noEmit` 覆盖） |
| 生产 `devtool` | 照抄开 source-map → 根依赖版本冲突，插件直接崩 | 生产 `devtool: false` |
| `sass-loader` `quietDeps` | 写在 loader 顶层无效/报错 | 移到 `sassOptions: { quietDeps: true }` |
| `@testing-library/jest-dom` | 根 `node_modules` 没有 → `toBeInTheDocument()` 全红 | 断言改用 `toBeTruthy()` / 查 `textContent`，不加依赖 |
| `jest-cucumber` 3.x | 步骤文本里的 `{string}` 表达式解析异常 | jest 配置加 `testEnvironmentOptions.customExportConditions: ["node"]`；步骤文本避免 `{string}` |

合仓脚本的路径口径要自己 `ls` 验（从包目录跑是 `node ../../scripts/xxx` 还是 `../scripts`），写错 agent 会回一串「文件不存在」。

### 3. i18n：模块级单例 + 自动检测 + 显式切换

- `language.ts` 存单例（`zh-CN` / `en`），hook 读它，**不要引 i18next**（除非仓内既有模式就是它）。
- 首次进站用 `navigator.language` 检测；用户手动切换后本地持久化（刷新保持）。
- 双语 SEO 用 `?language=en` + `hreflang` 三档（`zh-CN`/`en`/`x-default`）；要路径式（`/en/...`）则预渲染要同步产出双语目录。
- 文案不硬编码在组件里：所有字符串走一份字典。
- **字典全覆盖 ≠ 双语全覆盖**：`config/*.ts` 里的常量数组也得是 `{ zh, en }`。判据：`grep -n "label:\s*'[^']*[\u4e00-\u9fa5]" src/config/*.ts` 命中即漏翻。任何会显示在页面上的字符串都算文案，不管住在 `i18n/` 还是 `config/`。

### 4. 视觉交付：不许让编码代理自由发挥「好看」

「好看」不可验收，派工前先固定成硬规范，否则会回一堆 emoji 卡片 + 渐变紫。

1. **先写 `design-spec.md`**：设计 token（背景/正文/强调各一个色值、8px 基线网格、圆角/阴影/字号阶梯）、组件规格（高度/内距/字重/悬停态）、**反模式打回清单**（禁大面积渐变大字、禁 emoji 堆砌、禁三栏卡片塞满屏、禁无意义动效）。
2. **Hero 默认是单列文案区**，不要主动往 Hero 塞装饰卡片；想加先问。若用户明确要视觉块：内容必须是真实信息不是占位；形状做成数据驱动（一个数组 + `map`，不是 6 段手写 JSX）；「去掉」= 字面删干净（DOM 块 + 常量 + 死样式 + 断言它的测试）。
3. **验收 = 三视口截图**：每页 375 / 768 / 1440 各一张，逐张看对齐/溢出/空白/层级；**不看代理自报「已完成」**。
4. **先骨架后精修**：P1 只做基座 + 首页成品级，其余页先出结构骨架；视觉精修单独立一轮。

### 5. SEO / 可索引性（百度基本不跑 SPA 的 JS）

不预渲染 = 收录到的是一张空壳 HTML。要分清两件事：**生成 `<head>`** 和 **把正文渲进 HTML** 不是一回事。

- **默认用模板注入生成 head**（不启动浏览器，两百多页 0.2s）。
- Chrome `--headless --dump-dom` 那套只产 head、**正文一个字进不去**（`article` 标签 0 个），且慢一个量级。只有当用户明确要求「正文也要进 HTML」才考虑重武器，且要单独一轮 + CDP 等待正文节点。
- 两条必须先说清的口径：技术 SEO 只解决「能被抓、能被理解」，**位次不承诺**（看域名年龄/外链/内容量，新站通常数月）；302 跳到托管默认域的站，权重全记在默认域上 → 要自有域名排名，先把域名层改成回源重写。

#### 5.1 内容搬进数据库后，routes / sitemap 不能再生自 seed

判据（三行，交付前必跑）：

```bash
# ① 库里已发布内容数（云函数 invoke 或 count()）
# ② sitemap 实际条数
grep -c '<url>' dist/sitemap.xml
# ③ 路由生成器的数据源
grep -n "require.*seed\|from.*seed" scripts/gen-routes.cjs
```

① > ② 且 ③ 命中 seed → **功能残缺**（不是「等下次 build 就好」）。

修法 = 双源 + 降级不阻断：新增 `export-cloud-content.cjs` 在 build 时从云端拉 `status=published` 的 slug 清单写临时 JSON；`gen-routes` 优先读它，缺失/为空才回退 seed 并打一行 `[warn] 内容源降级为 seed（N 条）`；`gen-sitemap` / `prerender` 跟随 routes；凭据走环境变量，缺凭据只降级不报错。

验收：后台发一篇新文章 → 重新 build → sitemap 条数 +1 且 `dist/blog/<slug>/index.html` 存在。

**降级静默是第三层坑**：凭据过期 3 分钟就会「库里 271 篇、sitemap 12 条、所有门禁全绿，没有任何东西会响」。三件必须做：

1. 降级要显眼：build 结尾再打一条总结（`[build] ⚠️ 内容源=seed，库里应有 N 篇 → 本次产物不完整`），交付报告里主动写出来。
2. `check-seo` 加对账项：导出产物记录的库内容数 M > sitemap 条数 → **FAIL**。
3. 交付前读 build 日志第一段：`source=` 必须是 `cloudbase`；是 `seed` 而库里明明有内容 = 本次产物作废。

**凭据续期不用重新扫码**：CLI 会说「您已登录，无需再次登录」，但 `auth.json` 的 `tmpExpired` 仍是过期的 → 跑一次只读 CLI（`npx cloudbase env:list`）触发续期并回写；判据 `new Date(credential.tmpExpired) > Date.now()`。

**build 顺序**：`CONTENT_SOURCE` 是 webpack `DefinePlugin` 编译期烧进产物的，所以「导库」必须排在 webpack 之前：

```text
1) 删旧的内容清单缓存
2) export-cloud-content（失败静默降级，不阻断）
3) 有清单 ? CONTENT_SOURCE=cloudbase : local
4) webpack
5) gen-routes → prerender → gen-sitemap → check-seo
```

抽成 `scripts/build.cjs` 编排，别堆在 `package.json` 的长 `&&` 链里。口诀：**任何要读「运行时才知道的数据」的步骤，必须排在 webpack 之前或显式把值传进去**。

#### 5.2 SEO 依赖的集合必须逐个 `count()` 核对

profile / timeline 这类单例集合**可能压根没建** → 首页和关于页的结构化数据一直是空的，但没有任何测试会响。交付前逐个 count，任何一个是「集合不存在」= 功能缺口，不是「还没数据」。建集合不能用 SDK 写入自动创建，也不能用 CLI（用 manager SDK 的 `createCollection`）。

#### 5.3 内容从几十篇变几百篇时会同时打断三处

1. **迁移脚本必须 `dry-run → 备份 → 清空（含关联表）→ 分批写入`**：清空要连评论/点赞/浏览一起（slug 重新生成 → 旧评论立刻变孤儿且不会报错）。
2. **列表接口一律投影掉正文**（`.field({ content: false })`），详情页单篇拉全文；全文搜索上移云函数（正则要 `escapeRegExp` + 多字段并行 + limit 上限）。
3. **预渲染耗时先断言工作量再谈优化**：「路由数 × 单次 spawn 秒数」只是估算，不能当派工依据（实测常常因为降级只渲染了十几页，计时无效）。计时前必做 `grep -E 'source=|generated|prerendered' <build.log>` + `find dist -name index.html | wc -l` 两条断言。
4. **批量预渲染的失败语义比速度更该先修**：一页失败 = 整轮 exit 1，而编排层 `execSync` 会吞掉子进程输出。判据：`stdio: 'inherit'` 或 catch 后回显 stdout/stderr；单页失败重试后记入 failures 继续跑完并末尾汇总；slug 生成必须过滤 `< > : " / \ | ? *` 与控制字符。

#### 5.4 内容过百篇后的第二波坑

- **`get()` 单次只返回 100 条，静默截断**：271 篇只拿前 100，标签筛选/排序/计数全在这 100 条里做，页面看着完全正常。需要全量的接口一律循环拉：

  ```ts
  const PAGE = 100;
  const all: T[] = [];
  for (let offset = 0; ; offset += PAGE) {
    const r = await q().skip(offset).limit(PAGE).get();
    const rows = r?.data || [];
    all.push(...rows);
    if (rows.length < PAGE) break;
  }
  ```

  `skip` 必须配 `orderBy` 才稳定。**反过来**：只要当前页够用（后台列表、搜索结果）就走服务端分页，别「先拉全量再 slice」。`aggregate().end()` 默认只返 20 条，聚合必须显式 `.limit(10000)`。
- **第三方图床 Referer 防盗链** → 迁移来的图片全部 403，浏览器里 `<img>` 存在但 `naturalWidth: 0`。修法：正文内所有 img 加 `referrerpolicy="no-referrer"`（渲染器支持自定义 img 就传组件，否则 `useEffect` 批量设且依赖内容变化重跑）。验收：`article img` 里 `naturalWidth > 0` 的占比。
- **长文缺自动目录**：左侧 sticky TOC + 点击滚动 + 稳定 id（中文标题去标点，重名加 `-2`）。迁移文章 h1 特别多，TOC 要按 h1→h2→h3 分级吃满整篇。
- **迁移内容不要填 `translationStatus: 'pending'`**：会让后台每行都挂「翻译中」标签。存量内容一律 `'none'`，并同步改导入脚本默认值。
- **动手优化预渲染之前先审计产物**：拆开一页看 head 字节 vs body 字节 vs `<article>` 数；`article === 0` = 只产出了 head，此时讨论「并发几路」是错的问题。修法：读 `dist/index.html` 作模板（先备份到内存，写 `/` 会覆盖模板自身）→ 每条 route 清掉模板里已有 title/description/canonical/hreflang/ld+json → 注入该 route 的完整 head → 写 `dist/<path>/index.html`；body 原样保留。两个必写 helper：`escapeAttr`（转义 `" & < >`）、`escapeJsonLd`（打断 `</script>`）。

### 6. 内容源与互动源必须是两个开关

```js
// ❌ 互动与内容共用一个开关 → 内容还留在 local 时互动永远进不去 cloudbase 分支
if (CONTENT_SOURCE === 'cloudbase') { await callCloudFunction('<fn>', ...); }
```

正确形状：`__CONTENT_SOURCE__`（默认 `local`，后台+数据齐了再切）与 `__INTERACTION_SOURCE__`（dev → local，生产 → cloudbase），用 DefinePlugin 编译期内联。

- 默认值口径：dev → local（测试无需云）、生产 → cloudbase（云函数已部署）。`build` 脚本必须带 `NODE_ENV=production`，否则 `isDev=true` → 生产也走 local。
- 验证：产物里必须还有云函数名字面量（被 tree-shake 掉 = 分支死了）；`grep -o '"cloudbase"' dist/js/main.*.js | wc -l` > 0。
- 上线顺序：建集合 → 部署云函数 → **先 invoke 拿到 `ok:true`** → 生产构建才指向它。集合为空就切 = 白页。
- 本地/云端隔离：集合名加 `_local` 后缀（本地构建），由调用方显式传后缀，云函数无脑拼；**别用 envId 字符串猜环境**。
- dev 态开关「改了没生效」三查：变量注入必须发生在 `require` 主配置之前（devserver 配置顶部显式兜底）；端口被旧进程占着时 HTTP 200 是旧进程的回答；判「真的生效」看行为证据（`performance.getEntriesByType('resource')` 里有没有云函数请求）。

### 7. 管理后台：只暴露「必须由人决定」的字段

用户问「X 是什么」= X 根本不该出现在界面上。能自动算、能按约定默认、能推导的字段出现在表单里 = 让人替机器做决定。

| 字段 | 表单里 | 实际来源 |
|---|---|---|
| 英文标题 / 摘要 / 正文 | 不显示 | 保存时调翻译云函数自动生成 |
| `slug` | 不显示（字段本身要留） | 按标题自动生成（小写、非 `[a-z0-9]` → `-`、去重加后缀） |
| `author` | 不显示 | 固定站长名 |
| `readingMinutes` | 不显示 | `Math.max(1, Math.ceil(中文字符数 / 300))` |
| `publishedAt` | 不显示 | 首次发布时补时间戳 |
| 「保存后自动翻译」 | 不显示 | 恒 true |

配套：翻译状态要可见（`done`/`partial`/`failed` 标 + 重试按钮）；登录态存 `localStorage` 且按产品要求设有效期；列表渲染一律可选链（`record.title?.zh || record.slug || '(未命名)'`）—— 云函数早期写入契约 bug 留下的空文档会让列表直接崩。

- **库里有字段 ≠ 前台有渲染**：交付前把数据模型里所有图片/媒体类字段列出来，逐个 grep 消费点；0 命中 = 要么实现渲染，要么明说「暂无渲染点」。有值才渲染、空值不渲染、`loading="lazy"`、尺寸写进 scss。
- **列表标题要能点进去看**（published 才给链接，草稿纯文本）。
- **标签/分类**：`Select mode="tags"` 不传 `options` 就只有一个空输入框 → 从真实数据聚合出 options。
- **后台列表必须服务端分页 + 搜索**（云函数加 `admin.*.list` action：`page/pageSize/keyword` 入参，返回 `{items, total, page, pageSize}`；`total` 是筛选后总数；`keyword` 只搜 title/slug 且正则转义；列表投影掉正文）。
- **`Input.TextArea` 的 ref 不是原生 `<textarea>`**：要 `resizableTextArea.textArea`；别 `as never` 强转。
- **多轮改同一个文件**：后续 brief 要求「按现状增量改，不要凭上一版 brief 重写整段」；删过两次以上的字段补断言；每轮先核「历史上删过的字段」还在不在。
- **封面图「自适应」先问是变形还是裁剪**：容器锁死高度是病根，正解 = 有图时让容器高度交给图片（`height: auto` + `object-fit: contain`），验收算 `naturalWidth/naturalHeight` vs 渲染比例。
- **「只展示了 N 个」先 grep `slice(0, N)`**；「最多 N 字」是字符度量 → 拆掉 `-webkit-line-clamp` 改按 `length` 截断。
- **SSG 站里随机展示要放 `useEffect`**（首屏沿用预渲染顺序，否则 hydration mismatch）；精华必须全进，只有补位才随机。

### 8. 部署 / 域名

子路径部署三坑、边缘回源重写、验证命令见 [domain-reachability-diagnostics](../domain-reachability-diagnostics/SKILL.md) 与 [tencent-cloud-config-automation](../tencent-cloud-config-automation/SKILL.md)。记住两条：静态托管根路径可能被旧站占着（新站只能落子目录并配重写）；加速区域「全球（不含中国大陆）」不需要 ICP 备案。

上线当天必跑的四条：

1. **静态托管没有 SPA fallback** —— `/admin` 线上直接 404；每个可直达 URL 都要有物理 `index.html`（构建期展开，含后台子路由）。
2. **库内容 ↔ 产物详情页 ↔ sitemap 三方对账** —— 曾出现「库里 1 个作品、产物 0 个详情页，而 12/12 全绿」。
3. **构建凭据 2h 过期静默降级 seed** —— 判据是构建日志必须有 `N published`。
4. **首屏性能先测 TTFB 再改代码** —— 经边缘的 HTML 慢 15~20 倍常是 CDN 回源（修不了，要如实说）；能修的是 SDK 按需 import / 路由 lazy + vendor 拆包 / 埋点延后。两者汇报分开写。

### 9. 发布链必须带内容级门禁

发布脚本形状（已跑通）：`build → 上传 → 逐目录 HEAD 回验 → 逐文件 md5 vs 源站 ETag（不一致强制覆盖）→ 刷边缘缓存`。任一门禁失败即阻断。

- **发布后必须逐 slug 验收**：`tcb hosting deploy` 汇总「599 文件 / 成功 599 / 失败 0」却漏传整个目录，线上 404。**「上传成功」永远不是上线判据**。
- **第二形态：报成功但内容是旧的**。HTML 文件名不带 contenthash，上传按「路径已存在」跳过、不比对内容 → 云端 HTML 引用旧构建的 JS，线上崩 `Minified React error #31`。用逐文件 md5 vs ETag + 强制覆盖修。
- 不要叫 `yarn publish`（yarn 内置 npm publish 会抢先解析并报 `Package marked as private`）→ 用 `node scripts/publish.cjs`；npm script 名用 `deploy`/`ship`。
- 预热默认关闭：源站 `max-age=120` 意味着全站预热 2 分钟就过期；`--warm` 只打几个验收入口。
- 发布中途报错先看线上再重试（顺序是「删远端 static → 再上传」），判断标准是线上探活不是退出码。

## 判据

| 要证明 | 判据 |
|---|---|
| 站能跑 | dev-server 首页 200 + 每个路由直达不 404（含 `/admin/*`） |
| 双语全 | 字典与 config 常量都无未翻译中文；切英文页面无中文残留 |
| 视觉达标 | 3 视口 × 每页截图逐张看过；移动端元素在视口内（不只看 `display`） |
| SEO 产物完整 | 每页 head 唯一 + canonical 自指 + sitemap 条数 == 路由数 == 库内容数（对账） |
| 内容源是库 | build 日志第一段 `source=cloudbase` 且 `N published` |
| 双开关生效 | 生产产物内联 cloudbase；`performance` 里真有云函数请求 |
| 发布真的上线 | 线上逐目录 200 + 逐文件 md5 一致 + 裸域 index 引用新 hash |
| 变更可回归 | 每条用户报过的 bug 都有断言锁住（删过的 UI 有 `toBeNull()` 断言） |

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| build 出空 bundle | 抄了 `noEmit: true` | 本包 `noEmit: false` |
| 英文版出现中文 | config 常量数组没走字典 | `label: { zh, en }`；grep 中文 |
| Hero 一堆装饰卡片 | 没写 design-spec | 先写硬规范；Hero 默认单列 |
| 后台发了文，搜不到 | routes/sitemap 仍读 seed | 双源 + 降级显式告警 + 对账门禁 |
| 门禁全绿但线上缺页 | 降级 seed / 无 fallback / 上传清单盲区 | 日志断言 + 目录 HEAD 回验 + 内容比对 |
| 详情页 head 全绿但正文空 | 预渲染只产 head | 先审计产物；head 用模板注入 |
| 刷新丢登录 | 存了 sessionStorage | 存 localStorage，按产品定有效期 |
| 多轮修完老问题又回来 | 后续轮重写了整个文件 | 增量改 + 断言锁死 |
| 移动端看不到按钮 | 只测了 `display`/`width` | 测 `getBoundingClientRect()` 是否在视口内 |
| 统计数字异常 | `get()` 100 上限 / 聚合 20 上限 | 循环分页；聚合显式 limit |

## 相关

- SEO 预渲染细节与 head 注入：[references/seo-prerender-and-head.md](references/seo-prerender-and-head.md)
- 视觉与窄屏验收方法：[references/visual-and-mobile-verification.md](references/visual-and-mobile-verification.md)
- 访问统计与后台鉴权：[cloudbase-cloud-function-ops](../cloudbase-cloud-function-ops/SKILL.md)
- 线上 SEO 体检：[seo-indexability-audit](../seo-indexability-audit/SKILL.md)
- 发布后异常诊断：[cloudbase-hosting-artifact-diagnostics](../cloudbase-hosting-artifact-diagnostics/SKILL.md)
