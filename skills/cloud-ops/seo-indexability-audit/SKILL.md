---
name: seo-indexability-audit
description: Use when 问线上站能否被搜索引擎搜到、SEO 做得怎样。给可执行的体检清单、SERP 取证、常见病灶、修法与「抓到 ≠ 收录」的判定。
license: MIT
tags: [seo, indexing, sitemap, robots, serp]
---

# 线上站点 SEO / 可索引性体检

只做**实测体检 + 分级修复清单**，不做 SEO 科普。所有示例里的 `<domain>` 都替换成你自己的域名。

## 何时用

- 用户问「线上地址能否被搜索引擎搜到」「SEO 做得怎么样」「为什么百度搜不到」。
- 品牌词搜出来全是第三方下载站/聚合站。
- 站点改了标题/描述/加了内容页，搜出来仍是老文案。
- 本地 `dist/` 里 SEO 文件齐全，但线上行为对不上。

## 怎么用

### 0. 铁律

1. **每条结论必须带实测证据**（命令 + 字面输出 + HTTP 码/字节数）。没跑过的不许写进报告。
2. **禁止只查 meta 标签就下结论**。meta 齐全 ≠ 能被收录：title/OG/JSON-LD/canonical 全齐，但站上没有 sitemap、robots 指旧域、404 兜底把旧页面当 200 返回，搜索引擎也只知道「这个域名有个叫 X 的页面」。
3. **多域名先归一**：`www` / 裸域 / http→https 逐个 `curl -sI` 看 301 方向，报告只针对最终规范域写。
4. **SERP 直读可能撞人机验证**：撞了就如实说「没验证到」并给自查路径，禁止用「大概率也被收录」冒充结论。Bing 常忽略 `site:` 算子/返回无关结果，不能当代理证据。
5. **修复边界**：代码层改到 commit 为止；托管侧配置由用户控制台改，要给「点哪一步」+ 判定证据。
6. **产物存在 ≠ 已上线**：本地有 `robots.txt` / `sitemap.xml` 不等于线上有 —— 发布工具「传哪些文件」是另一处代码（§8）。
7. **平台提交有账号门槛**：站长平台需要登录。给三条路而不是丢一句「你去提交」：① 让用户复一行 API 提交密钥（用 curl 推，不需要密码）；② 用户自己点（给精确路径 + 期望结果）；③ 免登录 IndexNow。
   - 老 ping 接口已死，别浪费轮次：百度 `ping.baidu.com/sitemap` → `[E1002] Fail to find method`；Bing `bing.com/ping?sitemap=` → `410 Gone`。
   - IndexNow 的 key 文件名**必须恰好等于 key**，放在站点根可访问。
   - 百度推送 API 的 `site` 参数必须传**未编码**的完整 URL，只有 token 该编码；编了 `site` 会返回 `{"error":400,"message":"site init fail"}`。
   - 百度主动推送有日配额，且重复推也扣；别用真实推送去「验证幂等」。
8. **托管侧操作要写到可照抄**：`控制台名 → 面板 → 字段/规则行原文 → 改前值→改后值 → 验证命令`。拿不准哪个控制台就请用户发配置面板截图再指位置。
9. **能代办的全代办**：代码、发布、curl 验证、API 推送都是你的活；只把真正靠账号/控制台的那一件留给用户，并留得越少越好。

### 1. 体检清单（按序跑）

| # | 查什么 | 命令要点 | 失败意味着 |
|---|---|---|---|
| 1 | 规范域 / 跳转 | `curl -sI https://www.<domain>/` vs `https://<domain>/` | 两边都 200 且内容不同 = 重复站 |
| 2 | 首页状态与体积 | `curl -s -o f.html -w '%{http_code} %{size_download}\n'` | — |
| 3 | title / canonical / meta / OG / JSON-LD | 在下载的 html 上按 pattern 读，别用易碎的 `grep -o` 长管道 | 无 canonical = 多域权重分散 |
| 4 | **robots.txt** | `curl -s .../robots.txt` 看 `Sitemap:` 行的域名 | 指向旧域/CDN 直连域 = 迁移后没改（最高频） |
| 5 | **sitemap.xml** | `curl -s -o /dev/null -w '%{http_code} %{content_type}\n'` **必须看 content_type** | `200 + text/html` = 根本没 sitemap，落到兜底页 |
| 6 | **不存在路径的响应** | `curl .../no-such-path-xyz` 看 code + 比 title 与首页 | `200` = 软 404；同 title = catch-all 劫持 |
| 7 | **正文可抓取量** | 去 script/style/标签后算字节；查 `<h1>` / `<noscript>` | <200B + 无 h1 + 无 noscript = 不跑 JS 的爬虫看到空页 |
| 8 | 资源同源率 | 数首页 `src=`/`href=` 指向几个外域、`<base href>` 是哪个域 | 大量指向旧宿主 = 跨域 + 旧环境挂掉全站白屏 |
| 9 | 语言嗅探副作用 | 找按 `navigator.language` 改 title/meta 的脚本 | 同 URL 两套标题 = 收录错标题、近似 cloaking |
| 10 | 分享图 | `og:image` 是否静态大图（1200×630） | 用 loading.gif = 卡片糊 |
| 11 | SERP 实测 | 见 §3 | — |
| 12 | 站长平台验证 | 查 `google-site-verification` / `baidu-site-verification` | 无 = 未验证，收录全靠自然抓取 |
| 13 | **解析节点归属（加速区域）** | `nslookup <domain>` 拿全部 IP，`curl ip-api.com/json/<ip>?fields=country,isp,as` | 全在境外 = 没开大陆加速 → 大陆爬虫抓取不稳 |

### 2. 高频病灶（先怀疑前三条）

1. **域名迁移后配置没跟着走**：`robots.txt` 的 `Sitemap:` 行还写旧 CDN 直连域名；`<base href>` / 大量资源仍指旧宿主。
2. **SPA 托管层 catch-all + 200**：任意未知路径都返回某个旧 `index.html` 且状态 200 → `/sitemap.xml` 落兜底、搜索引擎把旧标题当本站摘要，还产生无限重复 URL。托管侧必须改真 404。
3. **没有 sitemap 生成器**：同仓别的包有就复制现成实现，别新造。
4. **纯 canvas CSR + 零文字节点**：`<body>` 只有 loading 层。Google 能渲染但慢，百度基本不执行 JS → `index.html` 补 `<h1>` + 100~200 字介绍 + `<noscript>` 静态文案。
5. **按语言 JS 改 title**：应改独立路径 `/en/` + `hreflang`。
6. **品牌词被下载站霸位**：官网只有一个 canvas，第三方下载站用游戏名建页反而排前面。唯一根治手段 = 做 `/about` `/guide` `/changelog` `/faq` 静态内容页。
   - 4 个纯静态 HTML 放包内 `seo-pages/`，构建复制到 dist 根，URL 用 `https://<domain>/about.html` **平铺**形态 —— 别用 `/about/index.html` 子目录：上传清单常只扫 `dist/static/**` + dist 根**文件**（§8），子目录页面传不上去。
   - 每页：唯一 `<title>`（含站名、不与首页重复）+ description + `canonical` 指向自身 + og + `WebPage` JSON-LD；去标签可见文本 ≥ 800 字符；站内 `<a>` ≥ 4（首页 + 其余三页）；纯 HTML + 内联 CSS，不引外部 JS/图片。
   - 同时改：`sitemap.xml` 1 条 → 5 条；首页 `<noscript>` 与 SEO 正文块各加一行 4 个站内链接（canvas 首页的站内 `<a>` 常是 0）；SEO 测试补断言（每页 title/description 唯一、canonical 指向自身、可见文本 ≥ 800、站内 a ≥ 4、sitemap 含 5 条、首页含内链）。
   - 文案**禁编造**：给「唯一允许的事实清单」（名称/类型/玩法要点/角色/平台）+ 明禁内部编号、commit hash、issue id、文件名；版本号不确定就不写版本号。
   - 更新日志条目要从官方版本说明逐条对得上，对不上的删掉或换掉。

### 3. SERP 验证（可用/不可用的组合）

- **Bing 先当对照组验通道**：`cn.bing.com` 对 `site:` 算子经常直接忽略并回落首页，还出现过 `site:x` 返回完全无关结果。判据：拿「必有结果」的对照组（`site:baidu.com`）先打一条，对照组答非所问 = 通道废了，目标查询一律不作数。
- **品牌词三件对照（必跑，用来区分「被降权」和「内容量打不过下载站」）**：

  | 查询 | 实测样子 | 结论 |
  |---|---|---|
  | 裸品牌词 | 前 20 无官网（前排 = 下载站×N + 问答站） | 品牌词霸位成立 |
  | 品牌词 + `官网` | 官网第 1 | 站点没被降权 → 问题在内容量/相关性，补内容页才是解 |
  | `site:<domain>` | 页面字面「找到相关结果数约 N 个」 | 收录条数 ≈ 你给爬虫的 URL 条数；sitemap 只有 1 条就只会有 1 条 |

- **百度验证码后可恢复直读**：请用户在他常用的浏览器过一次验证，再用同 profile 的浏览器会话重开搜索页 → 可拿到完整结果页。提取 `[...document.querySelectorAll('h3')].map(h => h.innerText.trim())` 取标题列表；`site:` 读正文里「找到相关结果数约 N 个」原文（只当量级）。仍拿不到就转 §4，不许猜。

### 4. 用户侧自查路径（写进报告）

- 百度搜索资源平台 → 抓取诊断 → 输入**裸域**首页 → 抓取。这是唯一能正面证明「百度实际看到什么」的证据，请用户把结果整段复制（比截图好：能用 grep 对 title/正文）。判读：`200 + RefreshHit` = 新内容、「网站IP 报错」= 境外节点、`301` = 域名跳转、旧 title = 兜底页。
- Google Search Console → 网址检查 → 「抓取到的 HTML」。
- 两边补 `verification` meta + 提交 sitemap；JSON-LD 补 `sameAs`。

### 5. 报告骨架（照这个顺序写）

1. **能不能被搜到** — 一句话结论 + SERP 铁证（引用条目原文），再补「品牌词首页有没有官网」。
2. **实测体检表** — `项 / 实测结果 / ✅🟡🔴`，每条都是跑出来的数字。
3. **根因** — 每条落到 `file:line` 或「托管侧配置（仓内 grep 零命中）」。
4. **修复优先级 P0/P1/P2** — P0 = 影响收录正确性且代码层可改；托管配置单列并标注「需你控制台改」。
5. **未验证项 + 自查路径** — 明说哪几家没验证到、为什么。
6. **收尾一句** — 建议现在动哪几条，以及发布由谁做。

### 6. 坑

- Windows/MSYS 下 curl 不能写 `/tmp`（原生程序不做路径转换）→ 输出目录用 `$LOCALAPPDATA/Temp/...` 或 scratch 目录。
- 别用 `grep -o -E '<link rel="canonical"[^>]*>|...'` 这种长管道读 html（引号易断、静默失败）→ 下载后按 pattern 读。
- 仓内搜索 `(sitemap|robots)\.(xml|txt)` 可能 0 命中（dist 被 ignore）→ 直读已知路径确认，别凭 0 命中判「没有」。
- 结论别跨包套用：主站、论坛、个人站各有自己的 sitemap 生成器与 robots。
- **首屏文案改完必须视觉复核**：文字压在高对比度杂背景上读不清 → 加底部渐变遮罩 + 加深 `text-shadow`。
- **首屏新加的站内链接被 loading 图盖住**：loading 图容器 `position:absolute`、尺寸巨大且无 pointer-events/z-index → img 加 `pointer-events:none`，链接块加 `position:relative; z-index:1`。
- **断言/注入的正则别假设属性顺序** → 用属性解析或 `[^>]*` 宽松匹配；生产压缩后属性还可能没有引号。

### 7. SPA 内容来自数据库时，「路由有、页面空」的收录断链

触发判据（两条同时成立就必须查这里）：① 站点是 SPA + 构建期预渲染；② 正文/标题来自数据库，不是编译期 `import` 的 seed。

| 层 | 常见错法 | 正确做法 |
|---|---|---|
| 路由生成 | 只 `require('../src/data/seed.ts')` 推导 → 后台新发内容永不进 sitemap | 双源：先读构建期导出的库清单，空或失败才回退 seed |
| 预渲染取数 | 靠 Chrome `--virtual-time-budget --dump-dom` 抓 head | 该参数**只加速定时器，等不到真实网络 I/O** → 数据依赖的 meta / JSON-LD 必空 |
| head 注入 | 只注入 title/canonical/hreflang，description 与 JSON-LD 交给运行时组件 | 构建期按数据静态写全，每页恰好 1 份 |

症状对照：

```text
依赖数据的详情页 desc=0，纯静态页 desc=46/54   ← 运行时取数没等到
多个详情页 title 长度完全相同                  ← title 是按 URL 拼的
check-seo: N unique / M routes，且 sitemap 条数 == seed 条数   ← 路由没读库
详情页 head 全绿但 grep -c markdown-content dist/blog/*/index.html 全是 0
```

**构建顺序是独立的一条坑**：`CONTENT_SOURCE` 由 webpack **编译期**注入，所以「导库」必须排在 webpack **之前**：

```text
导库 → 按结果决定 CONTENT_SOURCE → webpack → gen-routes → prerender → gen-sitemap → check-seo
```

抽成 `scripts/build.cjs` 编排，别写在 package.json 的长 `&&` 链里。

**验收 ≠ 跑 check-seo**（`11/11 checks passed` 仍可能是「自己和自己对账」）。必须补两条：

1. 逐页验 head：每页 title/description/canonical 各恰好 1 个、canonical 指向自身 URL、指定页必须有结构化数据。
2. 端到端造数据：新建一篇 published 内容 → 重跑路由生成 → 路由条数 +1 且 sitemap 含该 slug → 删掉复原。

顺带必查数据缺口：profile / timeline 这类单例集合**可能压根没建**（JSON-LD 因此永远为空，门禁 PASS 不代表有数据）。建集合用 `@cloudbase/manager-node`，注意 init 字段是 `token` 而非 `sessionToken`。

内容量一上来（十几条 → 两百多条）最容易把「慢」当本质问题去优化并发。**先审计产物**：Chrome 预渲染只产出了 `<head>`，正文一个字没进去（`grep -c '<article' dist/blog/*/index.html` = 0），几百秒买到的只是一份 head；而 head 全是路由数据派生的，模板注入 0.2s 就能生成两百多页。

### 8. 发布链路：上传清单是独立一层

判据：本地 `dist/` 有文件 + 线上没有 → **先查发布工具传了哪些文件**，别先怀疑 CDN 缓存。换 cache key 重打仍拿到旧内容，就证明是源站缺文件。

典型形态：`updateStaticHostFiles` 只扫 `dist/static/**` + `dist/index.html` → `robots.txt` / `sitemap.xml` 从来不上传。线上那份 robots.txt 是历史遗留（删除任务只删 `dist/static/`，根文件删不到），所以「title 已更新」和「robots 还是旧的」能同时成立。

修法三层，缺一就有假绿：

1. **上传清单**补根级文件（存在则传，缺失只告警 —— 别让 SEO 文件卡停发布）。别逐个点名，直接扫 dist 根的非目录项：

   ```ts
   for (const rootFileName of fs.readdirSync(localDir)) {
     const rootFilePath = path.join(localDir, rootFileName);
     if (!fs.statSync(rootFilePath).isFile()) { continue; }
     if (rootFilePath === localIndexPath) { continue; }   // 已单独 push
     allFiles.push(rootFilePath);
   }
   ```

   判据：发布日志 `找到 N 个文件` 的 N 变大。
2. **发布末尾的线上探活**加这两个 URL，且必须**核对内容**（`Sitemap:` 指向主域、sitemap 含 `<urlset>`），只看状态码抓不到「文件在线但内容旧」。
3. **本地产物测试**保持不动，它只管产物对不对。

**探活脚本的输入必须是「发布那一刻的 dist」**：发布链常有改写 chunk hash 的步骤，拿另一个工作副本构建的 dist 去探线上 → 一片 `[fallback→html]` 全是误报。判定法：先抓线上 `index.html`，用它引用的真实 chunk 名再探。

**线上产物目录不要主动建议删**：先读依赖面（`workerPublicPath`、`<base href>`、上传目标目录）。要让搜索引擎别收旧页，用不删文件的手段：托管侧错误文档换成自己的 404、加 `X-Robots-Tag: noindex`、或 `robots.txt` `Disallow: /old-prefix/`。

**同一信息的多处副本必查全量**：`og:image` 与 JSON-LD `image` 是两份；文案口径在 `<title>` / `description` / `og:*` / `twitter:*` / JSON-LD / 语言嗅探脚本 / 首屏 `<h1>`+段 / `<noscript>` 全都有。把要点做成断言，否则下次改文案又漂回老口径。

### 9. 兜底页的归属：先判定「谁回的」，再让用户改

先分清是 CDN 边缘、源站对象存储还是应用，否则会让用户去错的控制台。

| 观察到 | 结论 |
|---|---|
| `Server: tencent-cos` + `x-cos-request-id` + `Location: http://<bucket>.cos-website.<region>.myqcloud.com/index.html` | 对象存储静态网站回的 301（但配置入口可能在 CloudBase 控制台） |
| `EO-Cache-Status: HIT` 且 `Age` 远小于 TTL、内容旧 | 边缘缓存 —— 等 TTL / 刷缓存 |
| `EO-Cache-Status: RefreshHit`（带 `Cache-Control: no-cache`） | 已回源，内容还是旧的 = 源站真的旧 |
| `EO-Cache-Status: MISS` | 边缘没命中，拿到源站实时响应 |

`Location` 里是 **http**（不是 https）+ website 域名 = 静态网站重定向规则的典型产物。

绕缓存的正确顺序：① `?cb=` 常常无效（缓存键可能不含 query）；② 加 `-H 'Cache-Control: no-cache' -H 'Pragma: no-cache'` 让边缘回源看 `RefreshHit`/`MISS`，这一步就足以定源站真身；③ 备用打托管默认域名绕开自有域 CDN。

修法（先去 CloudBase 控制台，不是先去桶面板 —— 别按 `Server: tencent-cos` 就指去桶面板）：

**位置 A（首选）：CloudBase 控制台 → 静态网站托管 → 基础配置**，路由配置里删掉这一行：

```text
重定向规则
  错误码    404                 替换路径  index.html        ← 删它
  前缀匹配  /<other-subsite>/dist/*  替换路径  /<other-subsite>/dist/index.html   ← 别的业务线，别动
```

这里「替换路径」不是 rewrite，而是 **301 跳转**（这就是未知路径拿到 `301 → cos-website…/index.html` 的来源）。删掉「错误码 404 → index.html」保存即可。

**位置 B（A 里没有才查）**：对象存储控制台 → 桶 → 基础配置 → 静态网站。
**位置 C（A/B 都没有才怀疑）**：EdgeOne → 规则引擎 → 重定向动作。

验收：

```bash
curl -sI "https://<domain>/no-such-path-$(date +%s)" | head -1          # 期望 404（不是 301/200）
curl -s  "https://<domain>/no-such-path-$(date +%s)" | grep -o "<title>[^<]*</title>"   # 期望自家 404 页
curl -s -o /dev/null -w '%{http_code} %{content_type}\n' https://<domain>/sitemap.xml    # 200 application/xml
curl -s https://<domain>/robots.txt | tail -1                             # Sitemap 指向主域
```

### 10. 可达性：先确认「爬虫能不能连上」，再谈收录

- bot 的 curl 不代表大陆视角：`remote_ip` 是 `127.0.0.1` 就说明走了本机代理，**你的 200 只能证明境外可达**。让用户关 WiFi 用 4G/5G 打开：秒开 = 大陆 OK。
- 解析节点归属：`nslookup <domain>` 拿全部 IP，再查归属。**所有节点都在境外 = 该域没开中国大陆加速**。后果连锁：大陆用户与蜘蛛都绕境外 → 首屏慢、站长验证偶发「无法连接」、抓取频次低。
- 修复二选一交给用户：A 开大陆加速（需 ICP 备案，通常要付费套餐）；B 保持现状。
- 排除 UA 拦截：用 `-A "Mozilla/5.0 (compatible; Baiduspider/2.0; ...)"` 打首页，境外视角也 200 且 title 正常 → 不是 WAF，纯网络可达性。
- 本机 DNS 给出假 IP：`curl` 整域瞬间 `000`、报证书 revoked，而同机其它域正常 → 双 DNS 对照后用 `--resolve <domain>:443:<真IP>` 复测。**整域不可达而默认域可达时，先双 DNS 对照再判「发布把站发坏了」**。

### 11. 抓取 ≠ 索引更新：搜出来还是老文案

三份证据，缺一不许下结论：

| 证据 | 怎么拿 | 说明什么 |
|---|---|---|
| 抓取侧 | 站长平台「抓取诊断」返回的 HTML 原文 | 新 title/description 在里面 = 爬虫已拿到新页面 |
| 索引侧 | curl 搜索页原始 HTML，数标记命中 | 旧标记还在 = 索引库快照没重算 |
| 兜底层 | 站点自身 curl 一遍 title/robots/sitemap | 排除「其实抓到了兜底页」 |

结论固定写成：**抓取 ≠ 更新索引**。摘要来自索引库历史快照，要等重算；新站通常 3–14 天。不要承诺时间，不要建议「再发布一次」。

判定必须用「整串唯一标题 + 旧标记互斥」，别用短词判（页面里别的站摘要片段命中会误报）：

```js
const newHits = (html.match(/<唯一标题整串>/g) || []).length;
const oldHits = (html.match(/<旧标记>/g) || []).length;
if (html.length < 20000)   { /* 验证码/空页 → 静默 */ }
else if (newHits > 0)      { /* 已换新 */ }
else if (oldHits === 0)    { /* 掉出索引或未收录 → 值得说一句 */ }
```

常态化巡检：

- **巡检不能用 curl**：本机 curl 走系统代理，会被 CDN 限流成「200 + 空 body」。用 Node 全局 `fetch`（直连），失败判据里把 `status===200 && bytes<50` 单独识别成 `limited`，请求间隔不小于 2s、递增重试。
- 空 stdout = 静默 watchdog（平时不弹窗，只有故障/摘要变新才通知）。桌面形态下定时任务的 deliver 可能没有 live channel → 自己调桌面通知脚本，且通知进程要 detached + unref 才不会卡死。
- 验收双向：正常时输出为空；往状态基线注入异常（如把 sitemap 条数改成 8888）后必须报警。
- 发布后自检接在发布链里（`--today` 只查今天 lastmod 的页），失败只 `console.error` 不阻断（CDN 有缓存延迟）。
- 成果落盘让脚本自己 append，别指望 agent 记得写笔记。
- IndexNow 持续 403：先验 key 文件对多种 UA 都 200 且内容正确 → 不是 key 问题；连续失败 3 次才报警，改走站长平台手动提交。

### 12. 只有首页被收录的定位表

四引擎各自渠道都测一遍（Google 用本机浏览器、百度/360 直接 curl、Bing 加 `&ensearch=1` 走国际版）。技术面全绿（robots 允许 / sitemap 条数正常无重复 / 真 404 / 正文预渲染 / canonical 自指 / 结构化数据 / Googlebot UA 200）而 Google+百度+360 只有 1 条、Bing 有很多条 → **不是可索引性缺陷，是提交渠道缺口**：只有 Bing 侧被 IndexNow 推过；其它引擎没做站长验证 → sitemap 从未提交。

「没做过站长验证」的零成本判据：① 首页 HTML `grep -c verification` = 0；② DNS TXT 查不到 `google-site-verification`；③ `public/` 无 `google*.html` / `baidu_verify*` 文件。

账号类步骤跳过时，能自动做的只有一件：IndexNow 全量推（发布链默认只推最新 50 条，老文从未被推过）。

### 13. 门户是 HashRouter SPA 时：只做首页静态化，不做帖子页

- 判据：`/forum/` 200 但体积很小、可见文本 0 字符、`<title>` 0 个；仓里有 prerender 脚本但全仓无调用方。
- 修法：`index.html` 静态写 title/description/canonical/og/JSON-LD；正文放 `<div id="root">` 内（挂载替换，不是隐藏文字）；构建接 prerender 并验产物真注入；主域 sitemap 加该路径 + 首页加内链。
- 生产构建压缩 HTML 后属性无引号 → 注入/断言正则必须兼容 `id=root`、`name=description`。

## 判据

| 要证明 | 判据 |
|---|---|
| 真 404 | 未知路径回 404（不是 200 兜底页），且 sitemap 回 `200 application/xml` |
| 正文可抓 | 去标签后可见文本 ≥ 200 字（内容页 ≥ 800），有 `<h1>` 或 `<noscript>` |
| 收录正确 | `robots.txt` 的 `Sitemap:` 指向规范域；canonical 自指；每页 title/description 唯一 |
| 已上线 | 线上 robots/sitemap 的内容（不是只是状态码）与本地一致，带 cache-buster 复测 |
| 覆盖完整 | 库内已发布条数 vs 产物详情页目录数 vs sitemap 条数 三方相等 |
| 可抓可达 | 大陆视角实测能打开；蜘蛛 UA 200 |

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| meta 齐全但搜不到 | 没 sitemap / robots 指旧域 / 软 404 | 按 §1 清单逐项跑 |
| `/sitemap.xml` 返回 200 + HTML | catch-all 兜底 | 托管侧改真 404 |
| 本地 SEO 测试全绿、线上旧内容 | 线上未被上传（清单盲区 / 同名跳过） | 查上传清单 + 内容级比对 |
| 百度搜不到、Bing 能搜到 | 提交渠道缺口 / 境外节点 | 站长验证 + 提交 sitemap；考虑大陆加速 |
| 换了标题但搜索还是老文案 | 索引库快照未重算 | 按 §11 三份证据判，别重复发布 |
| 首页站内链接点不到 | 被 loading 图盖住 | `pointer-events:none` + 链接块 `z-index:1` |
| `site:` 查询结果荒谬 | Bing 通道被污染 | 先打对照组验证通道 |

## 相关

- 发布产物异常：[cloudbase-hosting-artifact-diagnostics](../cloudbase-hosting-artifact-diagnostics/SKILL.md)
- 静态站从零搭建（预渲染、双开关、后台）：[spa-static-site-buildout](../spa-static-site-buildout/SKILL.md)
- 域名/证书/加速区域：[tencent-cloud-config-automation](../tencent-cloud-config-automation/SKILL.md)
