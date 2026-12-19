---
name: webpack-worker-chunk-loading
description: Use when worker 打包后 importScripts 失败或降级主线程、new Worker 抛 SecurityError。按变体定位 worker chunk 加载与 hash/跨域/COEP 问题。
license: MIT
tags: [webpack, worker, importscripts, coep, chunk]
---

# webpack Worker chunk 加载故障诊断

一类高频问题：**dev-server 正常，打包部署后 worker 全挂**。典型触发是 `[worker-fallback] X: 降级到主线程计算 | reason=invalid-result` 或 `Uncaught NetworkError: Failed to execute 'importScripts' on 'WorkerGlobalScope': ... failed to load`。

worker 打包后有 7 种已知变体（下文 A~G），**先按诊断路径定性，再对号入座**；跳过定性直接改代码会连错方向。

## 何时用

- 打包后 worker 降级主线程 / 控制台出现 `importScripts ... failed to load`。
- `new Worker` 抛 `SecurityError: Failed to construct 'Worker'`。
- 线上只有部分 worker 能用，或「主脚本进来了、功能还是缺」。
- 浏览器报 `Refused to execute script from '.../<hash>.ts' because its MIME type ('video/mp2t') is not executable`。

## 怎么用

### 诊断路径（Step 0 + 4 步，全是命令级数据收集）

#### Step 0 — 先判报错 URL 的 origin（10 秒）

| 报错 URL 形态 | 含义 | 走哪个方向 |
|---|---|---|
| **跨源**（CDN 域名） | worker 依赖 chunk 还在走 `output.publicPath` 绝对地址 | 变体 E/F/G |
| **同源**（`<主域>/static/js/...`） | `.p` 已被改写为同源基址，失败发生在改写之后的同源链路 | 见下方同源三查 |
| `blob:` | 失败在 blob 主脚本自身（fetch 拿到的文本坏/空） | 查 fetch 链路与 CDN 响应体 |

**同源 URL 仍报 `failed to load` 时按序三查**（每条 curl 就能定）：

1. **3xx**：`curl -sS -D - -o /dev/null <该同源URL>` —— 看到 301/302 就去查边缘规则优先级。重定向 = 浏览器自己再发一次请求，终请求若落到跨源 → 照样被拦。
2. **响应体**：`Content-Type: text/html` = 拿到 SPA fallback / 404 兜底（回源没接上），回到 Step 1。
3. **体积与瞬断**：200 + JS + 大文件（MB 级 vendor）→ 候选「客户端网络中断」（`importScripts` 同步阻塞、无重试无进度）。

#### Step 1 — 报错 URL curl 三件套：区分「文件不存在」vs「服务器问题」

```bash
BASE="https://<domain>/<app>/dist/static/js"
curl -sS -o /dev/null -D - --max-time 20 "$BASE/<报错里的文件名>.js" | head -12
```

| 响应特征 | 含义 |
|---|---|
| `Content-Type: text/html` + 小体积（≈index.html）+ 多个缺失文件 **ETag 完全相同** | **404 被 SPA fallback 接住** → 文件真的不存在（变体 A 主场景） |
| `Content-Type: application/javascript` + 正常体积 | 文件存在 → 问题在别处（CSP / 并发 / 缓存 / 版本错配） |
| 403 / 429 | 鉴权或限流，另查 |

**SPA fallback 是 404 侦探**：静态托管把任何缺失文件兜成 index.html，`curl` 看到 200 不代表文件存在。`importScripts` 对 MIME 严格（必须 JS），拿到 fallback 的 `text/html` 直接抛 NetworkError —— 这就是「HTTP 200 却报 failed to load」的原因。

#### Step 2 — 对照法：index.html 引用的文件 vs 报错的文件

```bash
curl -sS "<site>/index.html" | grep -oE 'src="[^"]*\.js"'   # 主线程引用（正常加载的那套 hash）
ls app/dist/static/js/                                       # 本地实际产物
```

主线程正常 + 只有 worker 挂 + worker 引用的 hash ≠ 产物 hash = **worker 子编译 chunk map 与父编译产物文件名失配**（dev 无 contenthash 所以 dev 永远没事）。

#### Step 3 — worker chunk 内部 grep（Hash 失配的直接证据）

```bash
cd app/dist/static/js
# 每个 worker 是否需要动态加载外部 chunk（= 是否踩失配雷）
for f in *worker*.js; do echo "$(grep -c importScripts "$f")  $f"; done
# 该 worker 记录的 chunk 名→hash 字典（写死在子编译产物里）
grep -oE '__webpack_require__\.u=[^;]{0,300}' <worker文件>
# 确认字典里的 hash 在产物里是否真实存在
ls | grep <hash>
```

#### Step 4 — 分类：哪些 worker 会炸、哪些天生免疫

worker chunk 内 `importScripts` 计数 = 0 → 自包含单文件 → 不走 chunk map → 不受失配影响；≥1 → 依赖被 `splitChunks` 拆走的共享库（vendor 等）→ 走失配 map → 必炸。

### 变体 A：chunk map 与父产物 hash 失配（首例）

**根因**：worker 内嵌 `chunk名→contenthash` 映射在代码生成阶段静态写死，必须与父编译落盘文件名逐字节一致。线上 dist 是**跨构建污染**：旧 Clean 插件在 Windows 上 `ENOTEMPTY` 清不干净 + 部署增量上传累积 + `cache.name` 不带构建模式 → 旧构建 worker chunk 与新构建父 chunk 混在同一 dist。

**修复三层闭环**：

1. 构建侧：移除旧 CleanWebpackPlugin → `output.clean: true`；显式 `chunkFilename` / `workerChunkFilename` 与 `filename` 同模板（抽 `JS_BUNDLE_FILENAME` 常量）；`cache.name: default-${nodeEnv}` 按模式隔离。
2. 部署侧（只修 webpack 不闭环）：改名脚本在入口文件改名后同步改写 dist 内所有 js 对旧文件名的引用（完整名 / 常量后缀 / `__webpack_require__.u` 字典三种形式）+ 兼容短 hash（2 位如 `.14`）；上传前清远端 `static/js` + `css`（接进所有 publish series）。
3. 疫苗：`test/integration/worker-build/`（污染检测 / 改名脚本后自洽 / 真实产物 / 配置结构化断言）。

**二次爆炸补充**：webpack 对 worker chunk 文件名算 contenthash 时**不覆盖运行时注入的 chunk map** → 两次构建 worker 文件名可能完全相同但内嵌 map 变了 → 同名 URL 被 CDN `max-age=3600` 和浏览器 disk cache 命中不回源 → 部署后仍 404。**修复**：改名脚本主动扫描全部 `*_worker_*.js` 强制改名 + 改写 runtime `u` 字典 → 文件名每次部署必变。诊断口诀：「HTML/vendor 新 + worker 旧 = worker 文件名没变，缓存吃旧」；区分「没传」vs「CDN 不回源」看 `Age` / `Last-Modified` 头。

**疫苗思路**：构建后扫描 `dist/static/js/*worker*.js`，提取每个 worker 引用的文件名（`u` 字典 + 硬编码 hash），断言**全部在 dist 真实存在**；修复前必须 RED；读真实产物，禁 mock。

### 变体 B：**全量** chunk 报 `Unexpected token '<'`（index.html × chunk 版本错配）

- 触发：runtime + 全部 vendor + main（**不止 worker**）同时报 `Uncaught SyntaxError: Unexpected token '<'`。
- 判据：报错文件名里的 hash ≠ 本地 dist 的 hash；`ls dist/static/js` 里**根本没有**那批 hash 的文件 → 浏览器拿的是**旧 index.html**，它引用的 chunk 已被删除；SPA fallback 把 404 兜成 index.html（首字符 `<`）。
- 机制链：每次发布给入口 / worker chunk 换新随机 hash + 发布前删远端 `static/js` → **删源站对象 ≠ CDN 缓存失效**（对象存储操作不触发任何 purge）→ 「边缘/浏览器持旧 index.html」+「源站旧 hash 已删」= 全量 404。
- 修法：上传后 `PurgeUrlsCache` 刷新**本次实际上传的文件 URL**（含 index.html）；发布工具要确认真的执行了刷新（grep 消费方加载的编译产物，别只看源码）。二次发布后恢复 ≠ 修好（可能是 TTL 过期，也可能发的是另一个环境）。
- 不要去掉随机 hash（worker 内嵌 chunk map 依赖它）。

### 变体 C：文件线上真实存在、MIME 正确、版本一致，仍报 `failed to load`

- 先排除 A/B/E：报错文件 `200 application/javascript`、字节数与本地一致；对照一个确定不存在的文件名返回 `200 text/html ≈1853B`（SPA 兜底指纹）；`index.html` 引用的 hash 家族一致。
- 剩下候选：(a) 客户端网络中断/超时（大 vendor 单文件，`importScripts` 同步阻塞、无重试）；(b) 客户端缓存/拦截。`Age` / `Last-Modified` 只能证明源站有这份文件，**不能证明玩家失败那一刻拿到了它**。
- 真正值得修的是代码缺陷：worker 加载失败**本应降级主线程继续跑**，却表现为全局致命面板 + 游戏停摆。链路：超时兜底 → error 事件 → pending 回 `worker-error` → `onFatalError`；重建动作不抛错；故障最后被 window 级 `error` / `unhandledrejection` 上报通道接走。
- **根因**：`onWorkerError` 里没有 `event.preventDefault()`。按 HTML 规范，worker 内异常先在 `WorkerGlobalScope` fire，再在 Worker 对象上 fire **可取消**的 `ErrorEvent`；未被取消 → 继续上报到 owner Window 的 `error` → 全局错误面板打死主循环。
- 取消事件的唯一可靠形态（实测 6 种 handler）：

| 写法 | 能否阻止 window 上报 |
|---|---|
| `addEventListener('error', fn)` 不取消 | ❌ |
| `addEventListener` + `return true` | ❌（return 值对 addEventListener 无效） |
| `worker.onerror = () => true` | ❌ |
| **`event.preventDefault()`** | ✅（首选） |
| **`worker.onerror = () => false`** | ✅（仅非 addEventListener 分支可用） |

- 修复三件套：① `onWorkerError` 首行 `event?.preventDefault?.()` + 可 grep 的 `[worker-fatal]` 日志；② 非 `addEventListener` 分支补 `worker.onerror` 并 `return false`；③ **冷却**：load-failure 后置 30s `retryAfter`，窗口内返回 `null` 走主线程（防每帧 `new Worker` 风暴），各 `disposeXxxWorker` 复位；④ 缓存 handle 查 `disposed`（`client.sync = client.sync ?? getSync()` 在 fatal 后仍指向已 dispose 的 handle → `??` 永不重查 → 请求塞死、pending 永挂且不走主线程）。
- 判据陷阱：**`messageerror` 不是加载失败**（同样没有 `event.error`，一刀切会把单条坏消息白冷 30s）；用「事件是否带真实 `error`」区分 load-failure 与执行期抛错；jsdom 里「window 没收到」是恒真假绿，真实冒泡交给真实浏览器探针。

### 变体 D：`.ts` 被当静态资源发射 → `MIME type ('video/mp2t') is not executable`

- 触发：`Refused to execute script from 'http://.../<20位hex>.ts' because its MIME type ('video/mp2t') is not executable` + `[worker-fatal] undefined` + 各 worker 全部降级。
- 30 秒定性：`curl -s -D - -o /tmp/x <该 .ts URL>` 看 `Content-Type: video/mp2t`，`head -c 120` 正文是 TypeScript 源码 = 坐实。`.ts` 的 MIME 在 Express/IIS/nginx 默认就是 `video/mp2t`。
- **根因**：webpack 的 WorkerPlugin 靠**字面 AST 形状**识别 worker 入口：`new Worker(new URL("./x.worker.ts", import.meta.url))`。把 URL 先算出来再传参（哪怕只是抽个 helper 加 try/catch），识别就失效 → `.ts` 退化成 webpack 5 的 URL 资源，按 `[contenthash][ext]` 发射 → 运行时 `new Worker("/<hash>.ts")` 拉源文件 → 被拒执行。
- 正反例：

```ts
// ❌ 破坏识别
const createWorker = (kind: string, url: URL) => { try { return new Worker(url) } catch (e) { throw e } };
createWorker("hull", new URL("./hull-compute.worker.ts", import.meta.url));

// ✅ 包装层只收「工厂闭包」，字面形状留在调用点
const createWorkerSafe = (kind: string, factory: () => Worker) => { try { return factory() } catch (e) { throw e } };
createWorkerSafe("hull", () => new Worker(new URL("./hull-compute.worker.ts", import.meta.url)));
```

- **构建级验收（唯一判据）**：`npx webpack --config webpack.config.devserver.js --mode development --json > stats.json`，再读 `stats.assets[].name`：`TS_ASSETS: 0` 且 worker 入口都是 `.js`。修复前留一次 `TS_ASSETS: 5` 的证据（并与浏览器报错里的 hash 对齐），这才叫 RED。
- BDD 抓不到：测试里 `globalThis.Worker` 是 fake 类，不经过 webpack 的 WorkerPlugin —— 发射层问题只有 `stats.json` 或真实浏览器能暴露。**任何改 worker 构造路径的重构，验收必须加构建级断言。**

```js
// 读 stats 判 worker 入口（退出码非 0 = 有 .ts 资产 / 缺入口）
const s = require(process.argv[2]);
const a = s.assets.map(x => x.name);
console.log("TS_ASSETS:", a.filter(n => n.endsWith(".ts")).length);
console.log(a.filter(n => /worker/i.test(n) && n.endsWith(".js")).join("\n"));
```

### 变体 E：跨域 `publicPath` 下 `new Worker` 抛 `SecurityError`

- 触发：`SecurityError: Failed to construct 'Worker': Script at 'https://<cdn>/..._worker_ts.NNNN.js' cannot be accessed from origin 'https://<your-domain>'`。
- 根因：`new Worker(new URL("./x.worker.ts", import.meta.url))` 的 URL 由 **`output.publicPath`** 拼出。publicPath 指向 CDN 绝对地址后，worker URL 就是跨域脚本。
- **`importScripts` 跨域可用 ≠ `new Worker` 跨域可用**：`new Worker(url)` 是硬性**同源**要求，源站返回 `Access-Control-Allow-Origin` 无效（浏览器构造即拒）。
- 解法：`output.workerPublicPath`（webpack 5 字段，与 publicPath 各管一摊）：

```js
output: {
  publicPath: 'https://<cdn>/<app>/dist/',   // 普通 chunk/css/图片 → CDN 直连
  workerPublicPath: 'https://<your-domain>/', // worker → 同源（必须写完整同源绝对 URL）
}
```

- **`workerPublicPath: '/'` 在子路径部署时一定错**：`new URL("/x", base)` 以 base 的 **origin 根**解析，`/` 开头的路径会丢掉 base 的全部路径段 → 变成 `https://<cdn>/static/js/...`（既跨域又丢 `/<app>/dist/` 前缀）。三种写法的实测矩阵：

| 写法 | 结果 | 机制 |
|---|---|---|
| `workerPublicPath: '/'` | ❌ 丢子路径前缀 → 404 | `new URL('/x', base)` 以 base 的 origin 根解析 |
| `workerPublicPath: '//<主域>/'` | ❌ 协议取自 base | 协议相对地址继承 base 的协议，写它等于没改协议 |
| `workerPublicPath: 'https://<主域>/'` | ✅ 同源 + 协议写明 + 不丢前缀 | 全字段显式，无继承 |

- **同源是四元组，协议也是一维**：`http://` 页面 + `https://` worker URL 同样跨域。修法是页面层做协议升级，且**只匹配自有域名**（别把 localhost / 局域网 IP 也跳掉）：

```js
if (location.protocol === 'http:' && /(^|\.)example\.cn$/i.test(location.hostname)) {
  location.replace('https://' + location.host + location.pathname + location.search + location.hash);
}
```

- **第二个入口**：worker URL 是编译期写死的自有域名，若玩家从托管默认域名进站 → 页面 origin ≠ worker origin → 同一句 `SecurityError`。**报错文本里的 origin 是反过来的**，别据此断定 `workerPublicPath` 配错了：先看报错里 origin 是哪个域名，再决定修入口还是修 worker URL。治标做法：`index.html` 最前把非规范入口收回主域。
- **同源 URL 必须由边缘「回源重写」（200 原地转发）交付，不能由「访问 URL 重定向 301/302」交付**（后者等于让 worker 再发一次跨域请求，same-origin mode 直接拒）。诊断口诀：worker 报跨域时先 `curl -I` 那个同源 URL —— **看到 3xx 就去找边缘规则优先级，不要去看 publicPath**。
- 验收（看产物不看文档）：

```bash
cd app && NODE_ENV=debug yarn webpack_demo
grep -hoE 'new Worker\(new URL\([^)]{0,120}' dist/static/js/main*.js   # 期望 "/" + __webpack_require__.u(
grep -oE '\.p="[^"]*"' dist/static/js/runtime*.js                      # 期望仍是 CDN 绝对地址
```

- 回退（1 分钟）：删 `index.html` 的 `<base href>` + 删 `publicPath`（回 webpack 5 默认 `'auto'`）→ worker URL 变为同源构造正常。

### 变体 F：同源了但跨境加载极慢 → Blob + `importScripts` 把脚本搬到国内 CDN

- 触发：变体 E 已修好（无 `SecurityError`、无 fallback），但首次用某 worker 卡 4.5~16.9s。
- 原因：`workerPublicPath` 解决了同源，但该域名托管在境外节点 → **同源 ≠ 快**；普通 JS chunk 能靠 `publicPath` 直连国内 CDN，worker 因同源限制不能。
- 判据（先量再改，双路计时，按「一轮全拉完」的总量级拍）：单 worker 快不代表连续拉 5 个不排队。实测 5 个 worker 合计 85.8KB：境外 47.5s vs 国内 CDN 0.61s（78×）。
- 解法：**保 AST，只改运行时**。`new Worker` 的目标改成 blob（继承页面 origin = 同源），blob 内容一行 `importScripts(<国内 CDN 同路径>)`：

```ts
export function installWorkerCdnShim(cdnBase: string) {
  const NativeWorker = globalThis.Worker;
  class CdnWorker extends NativeWorker {
    constructor(url: string | URL, opts?: WorkerOptions) {
      const u = new URL(String(url), document.baseURI);
      const segs = u.pathname.split("/");
      if (u.origin === location.origin && segs[1] === "static" && segs[2] === "js") {
        const rel = "." + u.pathname;               // 保留 /<app>/dist 前缀（丢掉会 404）
        const src = new URL(rel, cdnBase).href;
        const blob = new Blob([`importScripts(${JSON.stringify(src)});`], { type: "text/javascript" });
        super(URL.createObjectURL(blob), opts);     // blob 继承页面 origin → 同源
        return;
      }
      super(url as string, opts);                    // 其他（含 type:'module'）原样放行
    }
  }
  globalThis.Worker = CdnWorker as unknown as typeof Worker;
}
```

三条硬约束（缺一即白干或更坏）：

1. 调用点的 `new Worker(new URL("./x.worker.ts", import.meta.url))` **字面 AST 一字不许动**（变体 D）。只在运行时包 `globalThis.Worker`。
2. 入口文件必须**具名 import + 显式调用** `installWorkerCdnShim()`。若 `package.json` 的 `sideEffects` 是白名单（如只列 `*.css`），纯副作用 `import "./workerCdnShim"` 会被 webpack **整模块 tree-shake 删除**：构建成功、测试全绿、产物里 `importScripts: 0`。
3. shim 里不许出现 `"static/js/"` 连续字面量（含注释）—— 会触发改名门禁的 `UNPARSED_U_REFERENCE` 误报。用 `pathname.split("/")` 分段比较。

验收（产物 grep + 浏览器双证）：

```bash
grep -c importScripts dist/static/js/main.*.js    # ≥1；=0 就是被 tree-shake 了
grep -c 'new Worker'   dist/static/js/main.*.js   # 5（AST 未被破坏）
ls dist/static/js/*_worker_* | wc -l              # 5（入口仍正常生成）
```

浏览器侧：Network 里 worker 脚本来源应为 `<国内 CDN>/<app>/dist/static/js/...`、耗时 <2s，控制台无 `[worker-fatal]` / `[worker-fallback]`。

已知边界：① blob worker 的 `importScripts` 是 **no-cors**（无 COEP 时跨源可拉；一开 COEP 整条链失效，见变体 G）；② `type: 'module'` 的 module worker 不走 `importScripts`，必须原样放行；③ blob 形态下 stack trace 文件名是 `blob:`，调试定位不到行号。

### 变体 G：开了 `COEP: require-corp` 后，变体 F 的 CDN 加速链整条失效

- 触发：变体 F 已上线，页面加 COOP/COEP 后出现 `importScripts ... The script at 'https://<cdn>/...' failed to load`。
- 30 秒定性：控制台 `crossOriginIsolated === true` → 就是本变体；目标 URL 自身 200 + `application/javascript` + ACAO 反射也要失败。
- 机制：`importScripts()` 是 **no-cors** 请求，不接受 `crossorigin` 参数也没有 CORS 模式；`COEP: require-corp` 要求跨源子资源带 `Cross-Origin-Resource-Policy` 或走 CORS 模式加载；对象存储类托管侧不返回 CORP → 两头都堵。**ACAO 反射 ≠ importScripts 可用**（同批实测「跨源 importScripts FAIL / 跨源 fetch PASS」）。
- 解法：`fetch(CORS) → text → Blob → new Worker(blobURL)`。难点是 `new Worker` 必须**同步**返回：

  - 返回「延迟 Worker 代理」：`postMessage` 先入队（保序）、`addEventListener` / `removeEventListener` 先登记，fetch 就绪后挂到真 worker 并 flush。
  - 必须提供 `addEventListener` / `removeEventListener` 方法（消费方用 `typeof worker.addEventListener === 'function'` 探测分支）。
  - 失败事件必须是 `{ type:'error', error: null, message }` —— 消费方靠 `event.error == null` 判 load-failure 才进冷却 / 重建。
  - `Object.setPrototypeOf(proxy, NativeWorker.prototype)` 保 `instanceof Worker` 语义。
  - 降级链：CDN fetch 失败 → 同源直连 → 派 error 事件；同一 URL 只 fetch 一次（contenthash 安全）。
  - 验收硬门禁：worker chunk 数量必须仍为 5（参考变体 D 的 `TS_ASSETS: 0 / WORKER_JS: 5`）。

- **光换主脚本不够**：worker 脚本自身是 webpack 子编译产物，带运行时 chunk 加载器：

```js
__webpack_require__.f.i = (n, r) => { e[n] || importScripts(__webpack_require__.p + __webpack_require__.u(n)) };
__webpack_require__.p = "https://<cdn>/<app>/dist/";   // 取自 output.publicPath
```

  blob worker 启动时预加载依赖 chunk → 又走 `importScripts` → 仍跨源 no-cors → COEP 照拦。症状是「主脚本进来了、功能还是缺」或「只有一部分 worker 能用」，控制台不再报主脚本加载错，极具误导性。

- **先逐 worker 量真实形态，别假设「都自包含」**（历史结论会过期）：

```bash
cd app/dist/static/js
for f in *worker*.js; do
  printf "%-45s importScripts=%s e()=%s " "$f" "$(grep -c importScripts "$f")" "$(grep -o '__webpack_require__\.e(' "$f" | wc -l)"
  grep -o '\.p="[^"]*"' "$f" | head -1
done
```

- 改法：blob 化时把 `.p` 改写为同源基址（前提：边缘已有回源 URL 重写加 `/<app>/dist` 前缀）：

```ts
const SAME_ORIGIN_BASE = location.origin + "/";
const patched = code.replace(/(\.p\s*=\s*)"https?:\/\/[^"]*"/g, (_m, head) => head + '"' + SAME_ORIGIN_BASE + '"');
```

  - 效果：主 worker 走 CDN（快），内部依赖 chunk 走同源边缘（慢一点、只首次 + 有缓存），每帧用的自包含 worker 全速不受影响。
  - 改写生效后，依赖 chunk 加载失败会变成「同源 URL 报 failed to load」→ 后续排查走 Step 0 的同源三查。
  - 防误伤测试两条：「不含 publicPath 的脚本逐字节原样返回」+「无关字段 `.q="https://…"` 保持原样」。
  - 改写结果要跟着「同 URL 只 fetch 一次」的缓存走，别每次构造都重写。

### 页面内快速验证（不必真的开局）

在控制台直接构造两个代表性 worker（一个自包含 + 一个带依赖）。**必须传同源 URL**（`https://<主域>/static/js/<chunk>`）才会命中 shim；传 CDN 绝对 URL 得到的是原生 `SecurityError`，拿它判「shim 坏了」是误判。判据：3~4 秒内 `onerror` 未触发 = 链路通；再核 `performance.getEntriesByType('resource')` 里该 chunk 以 CDN 形式出现。

自动化探针注意：单次 `Runtime.evaluate` 有约 5s 响应上限，多 worker 各等 3s 必超时 → 改成「触发 → sleep → 读」：第一次只 `new Worker` 并把结果 push 到 `window.__probe`（立即返回），几秒后第二次读 `window.__probe.results`。

## 判据

- 报错 URL 的 origin 与类型已定（跨源 / 同源 / blob），并与某一变体对上 —— 未定性不许改代码。
- 变体 A：`dist` 里 worker chunk map 的所有 hash 都真实存在；污染前置下疫苗 RED、修复后 GREEN。
- 变体 D：`stats.json` 里 `TS_ASSETS: 0` 且每个 worker 入口都是 `.js`；修复前留 `TS_ASSETS: 5` 的证据。
- 变体 E：产物里 `new Worker(new URL("/" + __webpack_require__.u(...)` 与 `.p="https://<cdn>/..."` 同时成立。
- 变体 F：产物 `importScripts` 计数 ≥1、`new Worker` 计数不变、worker 入口数量不变；浏览器 Network 显示 worker 来自 CDN 且 <2s。
- 变体 G：`crossOriginIsolated === true` 时 `onerror` 不触发；同源 URL 一律 200 无 3xx。

## 常见坑

- **跳过 Step 0 直接改代码** → 同源失败套跨源结论，一路查错方向。
- **把 `curl` 的 200 当文件存在** → 静态托管把缺失文件兜成 index.html；必须看 `Content-Type`。
- **只测单个 worker 快就收工** → 首次连续拉 5 个会排队，要按一轮总量级拍。
- **改 worker 构造路径（抽 helper / 加 try-catch）** → 字面 AST 被破坏，worker 入口根本不生成，dev 和线上同时坏；包装层只许收工厂闭包。
- **用源码文本 grep 当疫苗**（grep `new Worker(new URL`）→ 重构换写法就失效；必须用 `stats.json` 断言资产名。
- **BDD 绿就以为没问题** → 测试里的 Worker 是 fake 类，webpack 发射层完全不在测试路径上。
- **`event.error == null` 一刀切** → `messageerror` 同样没有 `error`，会把单条坏消息误判成加载失败；且失败事件塞真 Error 会让冷却不生效。
- **`workerPublicPath: '/'` 或协议相对写法** → 丢子路径前缀 / 继承错误协议；必须写完整同源绝对 URL。
- **`type: 'module'` 的 worker 被 shim 硬包** → 它不走 `importScripts`，会静默坏掉；原样放行。
- **纯副作用 `import "./shim"`** → 模块被 tree-shake 整个删掉，构建测试全绿但产物里 `importScripts: 0`。
- **类字段 / 缓存 handle 不查 `disposed`** → fatal 后 `??` 永不重查，请求塞死且不走主线程，线上只有错误面板、零 `[worker-fallback]` 日志。
- **假定「历史结论现在还成立」**（哪些 worker 自包含）→ 每次动手前重跑那段 grep。

## 相关

- `coep-cross-origin-isolation`：COEP 头注入与资源 CORS 化清单
- `webpack-subpath-deploy`：子路径部署下 worker URL / 边缘规则
- `publish-artifact-rewrite-gate`：改名脚本与引用门禁
