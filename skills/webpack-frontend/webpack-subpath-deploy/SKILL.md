---
name: webpack-subpath-deploy
description: Use when 把 webpack SPA 部署到 /<子路径>/，或 Worker 抛 SecurityError、页面上线后加载到别人的 JS / 资源 404。按层定位并给出配置。
license: MIT
tags: [webpack, deploy, subpath, worker, cdn]
---

# webpack SPA 子路径部署

把 webpack 构建的站点部署到 `https://<host>/<subpath>/`（静态托管 `hosting deploy dist/ <subpath>`、nginx 子目录等）时，**deploy 成功 ≠ 可用**。常见结果是「上传 106 文件 / 0 失败」但页面是坏的。

三层定位顺序不得跳：**源 → 产物 → 上传 → 托管 → CDN → 浏览器缓存**；跳层 = 把上传问题当 CDN 问题修一天。

## 何时用

- 部署后页面白屏 / 加载到别人的 JS（站点根返回主应用 HTML）。
- 资源（图片、模型）404 或被 SPA fallback 兜成 200 `text/html`。
- `publicPath` 改成绝对地址后浏览器抛 `SecurityError: Failed to construct 'Worker'`。
- 改了 bundle 但线上「没生效」，或发布后首页引用的 chunk 在 CDN 上是旧的。
- 发布脚本报 `MISSING_REFERENCES: N`，但本地文件看着是对的。

## 怎么用

### 坑 1：`publicPath` 不等于部署子路径 → 页面加载别人的 JS

`output.publicPath` 写 `"/"` → `index.html` 引 `/main.js` 打到站点根，根返回主应用 HTML（200 + `text/html`）→ 页面崩。

```js
// webpack.config.js
publicPath: isDev ? '/' : '/<subpath>/',
```

### 坑 2：源码手写根路径绕开 publicPath → 图片 / 静态资源全瞎

`const snapshot = (n) => \`/snapshots/${n}.png\``、`const iconRoot = "/unit-mod-icons"` 这类**字符串字面量不走 webpack 资源管线**，改 publicPath 对它们无效 → 请求打到根拿到 fallback HTML，`naturalWidth=0`。

```ts
// 按 NODE_ENV 加前缀（production 构建时 DefinePlugin 自动注入 process.env.NODE_ENV）
const ASSET_BASE = process.env.NODE_ENV === "production" ? "/<subpath>" : "";
const snapshot = (n: string) => `${ASSET_BASE}/snapshots/${n}.png`;
```

部署前扫描：grep src 里 `` `/ `` 与 `"/` 开头的静态资源引用（png/jpg/glb/fbx/目录），逐处判定。

**favicon 同族坑**：模板里手写 `<link rel="icon" href="favicon.ico">` **不会**被 html-webpack-plugin 按 publicPath 改写（插件只处理自己注入的标签）→ 线上仍打根路径。改用插件选项 `new HtmlWebpackPlugin({ favicon: 'public/favicon.ico' })`，由它注入带 publicPath 的 link；模板手写 link 删掉防重复；CopyWebpackPlugin 不要再复制同一文件（双写冲突）。验收 = `dist/favicon.ico` 存在 + index.html 里引用带子路径前缀。

### 坑 3：固定 bundle 文件名 + CDN 缓存 → 「改了没生效」

`filename: "main.js"` + `Cache-Control: max-age=3600` → 部署新 bundle 后浏览器 1 小时内仍用旧的。

**修法**：`filename: "main.[contenthash].js"`（HtmlWebpackPlugin 自动更新 index 引用；src/test 里 grep 确认无硬编码 `main.js` 引用）。

### 坑 4：改了「产物怎么被加载」→ 下游消费脚本的隐式契约失效（无声故障）

`publicPath` 改绝对地址 + `index.html` 加 `<base href="https://<hosting-domain>/<subpath>/">`（让资源直连托管、省掉每资源一次 302）：发布成功、页面正常，但**入口 chunk 的文件名从此永不变化** —— 无人报障，却让 CDN 缓存永远破不掉。

**对有 Worker 的站点：默认别直接上；已经有一套跑通的解，三件套缺一即挂。**

- 为什么炸：`new Worker(new URL("./x.worker.ts", import.meta.url))` 的 URL 由 `output.publicPath` 拼成。publicPath 改成托管绝对地址（或 `<base href>` 生效）后 worker URL 变成 `https://<hosting-domain>/…` → 浏览器直接抛
  `SecurityError: Failed to construct 'Worker': Script at '…' cannot be accessed from origin 'https://<domain>'`，连请求都不发。
- 两条不会变的硬限制：
  - **`importScripts` 跨域可用 ≠ `new Worker` 跨域可用**。后者是硬性同源要求，目标站回 `Access-Control-Allow-Origin` 也救不了。
  - Worker 脚本 fetch 是 **`same-origin` mode** → 「同源 URL → 跨域 302 redirect」同样被拒。

跑通的解（三件套）：

| # | 配置 | 为什么必须这样 |
|---|---|---|
| ① 资源直连 | `output.publicPath` = 托管绝对地址 + `index.html` 加 `<base href>` | 每资源省一次 302（实测 3~9× 差距） |
| ② worker 指同源 | `output.workerPublicPath = 'https://<your-domain>/'` | webpack 5 `WorkerAndWorkletPlugin` 用它生成 `new Worker(new URL("<该值>" + chunk, import.meta.url))` |
| ③ CDN 回源重写 | HOST `<your-domain>` → 回源 URL 重写加前缀 `/<subpath>` | 同源请求要真的拿到 **200**，不能是 301 |

**`workerPublicPath` 写 `'/'` 一定错**：webpack 生成 `new URL("/" + chunk, import.meta.url)`，`/` 开头路径相对 `<base href>` 的 origin 解析 → 实测报错 URL 变成 `https://<hosting-domain>/static/js/…`（既跨域、又丢了子路径前缀）。**必须写完整同源绝对 URL**。

#### 同源是四元组，协议也是其中一维

`http://` 页面 + `https://` worker URL 同样是跨域。`workerPublicPath` 写 `https://<your-domain>/` 之后：页面若还能用 http 打开（旧书签 / 劫持 / CDN 未强制跳转），worker 立刻跨域。

- **协议相对地址 `//<domain>/` 治不了这个问题**：它的协议取自当前文档，http 页面下仍解析成 `http://`；放进 `new URL(x, base)` 时取的又变成 base 的协议。
- 修法：`index.html` 最前面加 http→https 跳转（必须在任何资源 / worker 创建之前执行）：

```js
if (location.protocol === 'http:') {
  location.replace('https://' + location.host + location.pathname + location.search + location.hash)
}
```

判据：浏览器控制台 `location.protocol` 与报错里 worker URL 的协议必须一致；`curl -sI http://<domain>/ | head -1` 对比 https 版本。

#### 第二个入口：托管默认域名直连 → worker 的 origin 判定反向失败

worker URL 是编译期写死的自有域名，同源判定取决于**玩家从哪个入口进站**：

| 玩家从哪进 | 页面 origin | worker URL origin | 结果 |
|---|---|---|---|
| `https://<your-domain>/` | 自有域名 | 自有域名 | ✅ |
| `https://<hosting-domain>/<subpath>/index.html` | 托管域名 | 自有域名 | ❌ |

**报错文本里的 origin 是反过来的 —— 别据此断定「workerPublicPath 又配错了」**。先看报错里 origin 是哪一个域名，再决定修入口还是修 worker URL。治标：`index.html` 最前把非规范入口收回主域：

```js
if (location.hostname === '<hosting-domain>') {
  var p = location.pathname.replace(/^\/<subpath>\//, '/')
  location.replace('https://<your-domain>' + p + location.search + location.hash)
}
```

验证：从托管默认域名进站，控制台不应再出现 `SecurityError`；且要在**无痕窗口**验（普通窗口会被 301 / 跳转缓存骗）。

**验收三条都要**：

```bash
curl -s -o /dev/null -w "%{http_code} %{content_type} %{size_download}\n" "https://<your-domain>/static/js/…_worker_ts.<hash>.js"
#   期望 200 application/javascript <bytes>；-D - 里不能有 Location 行
curl -s -o /dev/null -w "%{http_code} %{size_download}\n" "https://<hosting-domain>/<subpath>/static/js/…_worker_ts.<hash>.js"
#   期望字节数与上一条完全一致（证明同源那份是真文件，不是 SPA 兜底页、也不是另一份产物）
```

> 顺序不能颠倒：**CDN 侧先把 worker 路径弄成同源 200，代码侧 `workerPublicPath` 才有意义**。规则还是 301 时别在代码里加兜底（改 `type:'module'`、换文件名映射都救不了）。

**动手前预检**：

```bash
grep -rn "new Worker(new URL" <src>   # 命中 = 有 worker，绝对 publicPath / <base href> 一律不能用
grep -rn "import.meta.url" <src>      # 间接写法也在这里
```

**回退（1 分钟）**：删 `<base href>` + 删 `publicPath`（回 webpack 5 默认 `'auto'`）→ worker URL 同源构造正常，资源回到「CDN 302 → 托管」链路，慢但功能正确。回退后核验：`publicPath: 'https` 命中 0、`<base href` 命中 0。

#### 「回源重写配得完全正确，却一次都没执行过」—— 规则互相拦截

写好回源重写、发布、等生效，worker 仍 301。逐条看：**前面的「文件后缀 ∈ {js,png,fbx,glb…} → 访问 URL 重定向 301」规则把请求全截走了**，回源重写序号靠后，永远轮不到。

规则优先级口径：**序号小者先命中、命中即停**，不叠加。「后缀 301」和「HOST 回源重写」是二选一关系。

判定方法（看路径类型的 200/301 分布）：

```bash
for p in / /index.html /about /static/js/runtime.<hash>.js /resource/x.png /random-not-exist-xyz; do
  printf "%-40s " "$p"; curl -s -o /dev/null -w "%{http_code}\n" "https://<domain>$p"
done
```

| 分布 | 结论 |
|---|---|
| `/` `/about` `/random-xxx` = 200，**带后缀的资源 = 301** | 后缀类规则在拦截，回源重写没生效 |
| 全 200 | 回源重写在跑（正常态） |
| 全 301 | www 归一或通配 301 规则在拦 |

⚠️ **被停用的那条规则里的路径可能一直是错的**（多一个字母之类），它一直在 301 到错误路径，**被 SPA fallback 兜成 200 text/html** → 既不 404 也没人报障。停用前先逐字符读一眼替换串里的目录名。别一次删多条：只停那一条冲突的，停完立刻重跑分布命令，并带随机 query 再验一次（`?v=$TS`）——「停用 → 仍 301」= 没发布到边缘，不是缓存。

#### `<base href>` / 环境绝对地址必须由生产构建注入，不许写进共享模板

现象：本地 dev-server 打开页面，`main.js` 却从线上拉，本地改代码完全看不到效果。根因：生产与 devserver 两个配置**共用同一个 `index.html` 模板**，为线上资源直连托管往模板里写了 `<base href>` → dev-server 也照抄 → 所有相对路径被解析到线上域名。

```js
// webpack.config.js —— 只有生产配置注入
new HtmlWebpackPlugin({
  template: 'index.html',
  base: 'https://<hosting-domain>/<subpath>/',   // html-webpack-plugin ≥ 5.6.x 支持
})
// webpack.config.devserver.js —— 不传 base，模板原样输出
```

判据：`grep -c '<base href' index.html` 必须 **0**；dev-server 起来后 `curl -s http://localhost:<port>/ | grep -oE 'static/js/main\.js[^"]*'` 必须是相对路径；仍指向线上 → 浏览器缓存旧 HTML，`Ctrl+Shift+R` 或清 site data（改配置不会热加载，必须重启 dev-server）。

**泛化铁律**：任何「模板 + 多环境」构建（`index.html` 模板、Dockerfile、nginx.conf 模板、`.env` 注入），**域名 / 端口 / 绝对地址一律由各自环境构建注入，模板只留占位**。判断口诀：**这份文件被几个环境共用？>1 就永远不许出现环境值。**

### 坑 5：改名脚本的正则假设「路径以相对路径开头」→ 入口 chunk 永不改名

`buildRenameMap` 的正则写成 `(static\/js\/...)`，而 `<base>` + 绝对 publicPath 之后 index.html 里的 src 已是 `https://.../static/js/runtime.<hash>.js` → **命中 0 条** → 只有 worker chunk 被改名，入口 `runtime.*` / `main.*` 纹丝不动 → index 引用旧名 → CDN 永远命中旧 bundle。

- 判据：连跑两次发布，`curl -s https://<domain>/ | grep -oE 'runtime\.[a-z0-9]+\.js'` **两次结果必须不同**；相同 = 改名链已死。干净 dist 上跑改名脚本，打印的 map size 必须 > worker 文件数。
- 修法：正则容忍 origin 前缀 → `(?:[^"\s]*/)?(static\/js\/...)`。
- **泛化铁律**：任何「改构建产物形态」的改动（publicPath / base href / 输出目录 / 文件名模板），必须 `grep -rn` 出**所有消费该产物的脚本**（改名、指纹、校验、上传清单、E2E 断言），逐个判定其隐式假设是否还成立。

### 坑 6：build 不清 dist → 上次改名残留 + 本次 contenthash 文件叠加 → 发布被自己挡住

`publish` 连报 `MISSING_REFERENCES: 5`，报的后缀在磁盘上都不存在，实际文件是别的前缀。两个独立成因：

1. 上次发布的改名残留与本次 build 新增的 contenthash 文件共存 → `runtime.*.js` 内嵌的 `u` 字典指向新后缀、旧文件还躺着。
2. `build` task **本身不 clean**，`output.clean` 在某些链路下不生效（dev-server 占着 `dist/static/js` 时 `rm` 直接 `Device or resource busy`，clean 静默失败）。

**对照实验（一次定性）**：`rm -rf dist` → 干净重建 → 重跑改名脚本。通过 = 残留问题（加 clean）；仍失败 = 脚本逻辑问题。
**修法**：发布 series 最前强制 `fs.rmSync(dist, {recursive:true, force:true})`，失败即 `done(error)` 阻断；别手动补编译掩盖。
**发布前查占用**：`netstat -ano | grep :<dev-port> | grep LISTENING` —— dev-server 会锁 `dist/`，先停它。

### 坑 7：gulp 4 `gulp.series` 在**定义时**解析 task 名 → 新 task 必须写在 series 之前

给发布链加 task，`gulp.task("verify_online_assets")` 写在了使用它的两个 series **之后** → 加载期直接 `AssertionError: Task never defined`。

- 栈帧不落在你改的那一行上（指向 gulp 内部），容易看错方向。
- **`node --check gulpfile.js` 抓不到这类错**（语法合法，只有真正加载任务表时才解析）→ 别拿它当验证。
- **唯一验收**：`npx gulp --tasks-simple`，输出里必须同时有新 task 名 + 原有全部 task 名。
- 改 task 名时 `old_string` 要带足唯一上下文（匹配位置偏移会把 `publish_demo_static` 误改名为 `publish_demo` → 两个同名 task）。改完数一遍名字，不能只看 diff。

### 坑 8：`deploy` 报「失败 0」也可能跳过「内容已变」的同名文件

最危险的一种：上传器说全部成功，但 HTML 还是上一版的。

```text
✔ 文件共计 579 个 / 上传成功 579 个 / 失败 0 个      ← 全是假象
本地 dist  blog/x/index.html → js/main.98152f38.js  （新）
源站       blog/x/index.html → js/main.e2318d27.js  （旧）
```

**根因**：`hosting deploy` 以**路径**判重、不比对内容。SSG 的 `index.html` / `blog/<slug>/index.html` 文件名永远不变（不带 contenthash）→ 每次构建内容都变、每次都被当成「已存在」跳过；带 contenthash 的 js/css 反而正常。HTML 引旧 chunk → 旧 JS 配新数据 → 运行时崩（曾表现为 React 把对象当子节点渲染的报错，看着像前端代码错，实际是部署层）。

**判据（别猜缓存，直接比 chunk 名）**：

```bash
curl -s "https://<hosting-domain>/<subpath>/index.html?t=$(date +%s)" | grep -oE 'js/main\.[a-f0-9]+\.js'
grep -oE 'js/main\.[a-f0-9]+\.js' <site>/dist/index.html
# 两份不一致 = 命中本坑（?t= 必加，源站有 max-age=120）
```

**修法**：发布链加内容级校验：逐文件比「本地 md5」vs「源站 ETag」（对象存储简单 PUT 的 ETag 就是内容 md5），不一致就覆盖，覆盖后再复验一遍。实测一次发布抓到 42/621 个文件内容不一致。发布门的判据必须是**内容级**；`HTTP 200` / 「失败 0 个」这类状态码级判据一律不算通过。目录可访问核对（防 404）和内容级校验（防旧内容）是两道独立门。

### 验证：HTTP 状态会骗人，必须看 content-type

```bash
curl -s -D - -o /dev/null https://<domain>/                                  # 200 且无 Location 行
curl -s -o /dev/null -w "%{http_code} %{content_type} %{size_download}\n" https://<domain>/static/js/runtime.<hash>.js
curl -s -o /dev/null -w "%{http_code} %{content_type}\n" https://<domain>/resource/x.gif
curl -s https://<domain>/ | grep -c '<hosting-domain>'                       # 期望 0
```

浏览器侧（curl 三重之外必做）：`document.images` 全部 `naturalWidth > 0`；`performance.getEntriesByType('resource')` 里的图片请求 `transferSize < 3KB` 或 content-type `text/html` = 打到了 SPA fallback；`curl` 必须看 `content_type`（错路径返回 200）。

**验证命令本身也会骗你**：

| 假信号 | 现象 | 正确写法 |
|---|---|---|
| `grep -o "a\|b"` 漏了 `-E` | `\|` 当字面量 → 命中 0 → 误判「脚本已删」 | 模式含 `\|` 一律 `grep -oE`，或 `grep -e a -e b` |
| `curl -o /dev/null -w %{size_download}` | git-bash 下报 `bytes=0`，资源其实存在 | `curl -r 0-220 <url> \| head -c 220` 看内容，或 `-o <文件>` 后 `wc -c` |
| `curl -sI`（HEAD） | 走代理时只回 `Connection established` 然后空 | 改用 GET：`-s -D - -o /dev/null`；HEAD 结论不可当证据 |
| 探活 HEAD 不带 `Origin` | 所有资源 ACAO 判成 MISSING → 假报警 | CORS 头只在请求带 `Origin` 时返回；探活必须 `-H "Origin: https://<domain>"` |
| grep 产物判「引用不存在」返回空 | 产物是压缩 HTML，属性无引号 → 精确串命中 0 | 先 `cat dist/index.html` 看真实形态，或换宽松词（`favicon`）；grep 空先怀疑 pattern 本身 |

**判「新代码上没上线」永远看内容不看状态码**：`curl -s <url> | grep -oE '<本次新增符号>'` —— grep 到新符号才算上线。

### 域名层：CDN 302 跳转 vs 回源重写（地址栏能不能不变）

诊断先定性质：

```bash
curl -sI https://<domain>/                                   # 看 Status / Location / Server
grep -n "location.href\|shouldRedirect" <site>/index.html    # 页面层有没有第二层跳转
```

**跳转常常是两层**：CDN 的重定向规则 + `index.html` 内联 JS。只改 CDN，页面加载后 JS 照样把你踹走。动手前两处都要 grep。

正确解法（源站直连 + 回源 URL 重写，地址栏全程 = 自有域名）：

1. 源站 = 静态托管默认域名（443/HTTPS），别开「回源跟随 301/302」。
2. 找到旧的重定向规则，**先停用不要删**（回滚只要 1 分钟）。
3. 加**回源 URL 重写**：`^/(.*)$` → `/<subpath>/$1`。
4. 再加一条**更高优先级的排除**：路径匹配 `^/<subpath>/` → 不重写（否则已带前缀的请求被二次叠加）。
5. 缓存先采样 `Age` 再决定：源站不返回 `Cache-Control` 时 `index.html` 常 `Age: 0`（健康），hash 化静态资源 `Age` 很大（靠 `Last-Modified` 启发式）。隔 30 秒跑两次 `curl -sI https://<domain>/index.html | grep -i age`，两次都 0 = 不用配。
6. 代码侧收尾：删掉「访问根就跳子路径」的内联 JS，并把 `canonical` / `og:url` / `og:image` / `twitter:image` / JSON-LD `url`+`image` 全部改成自有域名。

**规则改了但行为没变：三问按序排除**

1. **随机 query 先排缓存**：不带 query 301 / 带 query 200 = 301 被边缘缓存（规则已生效，清缓存或等 TTL）；两者都 301 = 规则根本没生效。
2. **要规则「列表页」截图**，不要详情页 —— 详情页看不出启没启用，也看不出是不是还有第 4/5 条。
3. **确认「发布」这一步**：改完配置还要发布到边缘；「改没改 ≠ 发没发」。

拿到「列表页状态 + 已发布」两个确证之前，不要往缓存方向排查，也不要让对方重复操作同一条规则 —— 换信息源，不是换措辞再问一次。

### 首次落地一个子路径站的完整顺序

| # | 动作 | 判据 / 坑 |
|---|---|---|
| 1 | 构建 → SEO / 产物门禁全绿 | 产物在 `dist/` |
| 2 | `publicPath` 改生产绝对地址 | 只改生产分支 `isDev ? '/' : PROD_ASSET_BASE`；dev 留 `'/'` 否则本地改代码不生效 |
| 3 | `hosting deploy dist <subpath>` | 覆盖式；改 publicPath 后**必须重新构建 + 重新上传** |
| 4 | 静态托管的 WEB 安全域名加 apex + www | 否则域名下 js-sdk 鉴权 CORS 挂 |
| 5 | 域名 CNAME 指向 CDN；CDN 建加速域名（源站=托管域名，**回源 HostHeader 必填托管域名**） | 漏 HostHeader → 整站 502 |
| 6 | 证书 | 卡住了先 `curl http://` 证明链路已通，别把「TLS 没证书」报成「站点没上线」 |
| 7 | 规则：`HOST=apex` 回源重写加前缀 `/<subpath>`；`HOST=www` 301 到 apex | **只建这两条**，别加路径/后缀类 301（会拦死回源重写） |
| 8 | 全链路 curl | HTTP 全绿 + 无 `Location` + 资源 200 |

**上传顺序有隐含依赖**：先生成产物 → 上传；**再**改 publicPath 重建会得到「线上旧产物 + 本地新产物」的不一致 —— 每次改 publicPath 都当成一次新发布（构建 → 上传 → 验证三步连做）。

### CORS：只反射「白名单内」的 Origin

302 到托管域名后跨域 XHR/fetch 会看到 `Access-Control-Allow-Origin`，但**只对白名单里的 Origin** 回。判据必须逐 Origin 对比：

```bash
curl -sI -H "Origin: https://<domain>"      <hosting-url> | grep -i access-control   # apex
curl -sI -H "Origin: https://www.<domain>"  <hosting-url> | grep -i access-control   # 有 www 时必测
```

同一站点有 apex + www 两个入口时，下面三层是彼此独立的三套配置：

| 层 | 管什么 | 缺了的报错 |
|---|---|---|
| 云平台「WEB 安全域名」 | 鉴权 preflight | `No 'Access-Control-Allow-Origin' header is present`（所有 POST 挂） |
| 静态托管 CORS 允许列表（底层存储桶） | 资源 fetch/XHR（png/glb/fbx/worker `importScripts`） | ACAO 值不等于请求 origin，或该头压根不存在 |
| CDN 回源 / 重定向规则 | 只转发，不产生 ACAO | — |

**选 301 把 www 归一到 apex**：origin 统一后 WEB 安全域名 / 静态托管 CORS / Cookie domain / SW scope 全部自动消失，要维护的白名单数量从「N 层 × M 个域名」降到 0。

### 边界

- **无 Worker 的纯静态 SPA：别照搬 `<base href>` 主路**。只有 webpack 打的 js/css 要直连 CDN 时，**一行 `output.publicPath` 就够**：

```js
const PROD_ASSET_BASE = 'https://<hosting-domain>/<subpath>/';
output: { publicPath: isDev ? '/' : PROD_ASSET_BASE }
```

  - 判据：`grep -rn "new Worker(new URL" src` **0 命中** 才可走这条；有 worker 回到三件套。
  - `<base>` 的额外风险：它会让 `document.baseURI` 变，手写的相对 `fetch('./x')`、相对 `<a href>` 也会被一起改掉；`publicPath` 只影响 webpack 产物，影响面小得多。
  - 此时 HTML 仍由自有域名回源（回源 URL 重写），资源直连 CDN —— 地址栏不变 + 资源不经境外节点。

## 判据

- 首页 200 且无 `Location` 行；入口资源 200 且 `content_type` 是 JS（不是 `text/html`）。
- 无 Worker 站：`publicPath` 生产值 = 托管绝对地址或子路径；有 Worker 站：三件套齐备且同源 worker URL 与直连托管 URL 字节一致。
- 连跑两次发布，`runtime.<hash>.js` 的名字必须变（改名链活着）；`MISSING_REFERENCES: 0`。
- 线上 `index.html` 引用的 chunk 名与本地 `dist/index.html` 一致（内容级，不看状态码）。
- 浏览器侧：所有 img `naturalWidth > 0`，resource 里无 `text/html` 的图片请求，控制台无 `SecurityError`。

## 常见坑

- **deploy 成功当可用** → 「上传 106 个 / 0 失败」照样白屏；必须验 content-type 与浏览器侧。
- **`publicPath` 写 `'/'` 部署到子路径** → 页面加载站点根的别人的 HTML。
- **手写字符串根路径 / 模板里手写 favicon link** → 绕开 publicPath，线上打根。用插件 `favicon` 选项。
- **有 Worker 却上绝对 publicPath / `<base href>`** → `SecurityError`，请求都不发。要么三件套，要么别用。
- **`workerPublicPath: '/'` 或协议相对写法** → 丢子路径前缀 / 协议取自 base。
- **往共享 HTML 模板写环境绝对地址** → dev-server 也从线上拉 `main.js`，本地改代码看不到效果。
- **改名正则假定相对路径** → `<base>`/绝对 publicPath 后入口 chunk 永不改名，CDN 缓存破不掉。
- **build 不 clean / dev-server 占着 dist** → 新旧产物叠加，`MISSING_REFERENCES` 报的都是不存在的文件。
- **拿 `node --check` 验 gulpfile** → 抓不到 `gulp.series` 定义顺序错；用 `gulp --tasks-simple`。
- **上传器「失败 0 个」当内容已更新** → 同名 HTML 被按路径判重跳过；门禁要内容级（md5 vs ETag）。
- **CDN 前缀/后缀 301 规则排在前** → 回源重写永远轮不到；看 200/301 分布定性，只停一条并重新发布。

## 相关

- `webpack-worker-chunk-loading`：worker chunk 加载 / 跨域 / COEP 变体
- `coep-cross-origin-isolation`：COOP/COEP 与资源 CORS 化
- `webpack-release-bundle-tuning`：发布档与体积门禁
- `publish-artifact-rewrite-gate`：产物改名与引用门禁
