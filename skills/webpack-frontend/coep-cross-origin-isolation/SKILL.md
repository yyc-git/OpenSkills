---
name: coep-cross-origin-isolation
description: Use when 要给站点开 COOP/COEP（SharedArrayBuffer 前提）或排查 COEP 拦资源、worker importScripts 跨源失败。
license: MIT
tags: [coep, coop, cross-origin-isolation, sharedarraybuffer, worker]
---

# COEP 跨源隔离上线 playbook

`SharedArrayBuffer` / `Atomics` 的硬前提是 `crossOriginIsolated === true`，它靠响应头 `Cross-Origin-Opener-Policy` + `Cross-Origin-Embedder-Policy` 达成。开这两个头会把所有跨源子资源变成「必须 CORS 化或带 CORP」，代价集中在资源侧与 worker 加载。

## 何时用

- 要启用 `SharedArrayBuffer` / `Atomics`。
- 控制台出现 `ERR_BLOCKED_BY_RESPONSE.NotSameOriginAfterDefaultedToSameOriginByCoep`。
- 要判断某端浏览器能不能拿到隔离（iOS / 微信内置浏览器）。
- COEP 开起来后跨源 `importScripts` 报 `failed to load`，或首屏脚本在移动端内置浏览器里被拦。

## 怎么用

### 0. 先定 COEP 取值（决定工作量，别先改代码）

| 环境 | `credentialless` | `require-corp` |
|---|---|---|
| PC Chrome/Edge 96+、Firefox 119+ | ✅ | ✅ |
| **Safari / iOS Safari 15.2+** | ❌ **不支持该值** | ✅ |
| 微信 X5 / 部分国产内置浏览器 | ❌ | ❌ 实测拿不到隔离 |

- 要覆盖 iOS → **只能 `require-corp`**，代价是所有跨源子资源必须 CORS 化。
- 只要 PC + Android 官方 Chrome → `credentialless` 零改造（但 iOS 用户拿不到）。
- 微信 / 部分内置浏览器无论哪个值都拿不到 → 设计上必须有 fallback。

### 1. 零风险探路（永远先做这步）

在独立子路径（如 `/sab-check/`）**只给该路径**注入 COOP/COEP，部署一个自检页逐项实测：`crossOriginIsolated` / `typeof SharedArrayBuffer` / SAB 构造 + Atomics / 跨线程真共享 / 同源 worker / 跨源 importScripts / 裸 img / CORS img / CSS `url()` / 跨源 fetch。真机打开看表格，一次定掉全部未知项，**完全不碰主站**。

两个必须写对的点：

1. **所有资源用绝对路径** `/sab-check/x.js` —— 文档 URL 无尾斜杠时 `./x.js` 会解析到站点根 → 404。
2. **判据必须查 `status===200` + mime** —— 只判 `fetch` 有没有 reject 的话，404 也判 PASS（假绿）。

### 2. CDN / 边缘规则（实测限制）

- **每条规则最多 1 个 branch**：多 branch 报 `Branches must contain at maximum 1 item` → 要匹配多条路径时**建多条规则**。
- **正则不允许空匹配**：`^/(index\.html|sab-check.*)?$` 报 `ConfigConditionValueEmptyError` → `/` 用 `in ['/', '/index.html']`，前缀用 `matches '^/sab-check.*$'`。
- 运算符：`matches '<正则>'` ✅ / `like` ❌ 语法错。
- **多条规则的响应头动作会叠加**（不是「命中一条就停」）→ 可以一条规则加头、另一条规则照旧做回源重写，不必合并动作。
- 新建规则自动拿 **prio=1**，会挤占原有规则优先级。
- 判据：`curl -sI "https://<site>/?nc=$RANDOM"` 看两枚头；`EO-Cache-Status: MISS` = 回源（排除缓存问题）；规则生效有**分钟级**延迟，别急着判失败。

### 3. 资源 CORS 化清单（`require-corp` 必做，逐项验）

| 资源 | 改法 |
|---|---|
| 主 bundle / 异步 chunk | `output.crossOriginLoading='anonymous'` + 给注入的 script/link 补 `crossorigin`（自定义 processAssets 插件） |
| 裸 `<img>` | `crossOrigin="anonymous"` |
| UI 组件库 `<Image>` | 它**支持透传**（组件内部有 `crossOrigin: props.crossOrigin`），但每个都要显式给 |
| 第三方内部自建 img（如 rc-image 的 `isImageValid`） | 改不了库 → **全局 patch `HTMLImageElement.prototype.src`**：赋值前若「跨源 + 未设 crossOrigin」自动补 anonymous。只在 `crossOriginIsolated===true` 时启用 |
| CSS `url()` | 无 CORS 模式可用 → base64 内联，或运行时 `el.style.backgroundImage = url(location.origin + path)` |
| **favicon** | **Chrome 忽略 `<link rel="icon">` 的 crossorigin**（请求恒 `sec-fetch-mode: no-cors`）→ 只能走**同源路径** + `location.origin` 运行时注入 |
| `<base href>` 指向 CDN 时 | 相对路径被改写到 CDN origin（`/x` → `https://cdn/x`，跨源且丢前缀）→ 全部用 `location.origin` 拼 |

排错技巧：图片显示异常但 `naturalWidth>0` 时，看父元素有没有图片错误态类名 —— **error 态会挡住点击**，表现为「点了没反应」，容易误判成事件绑定问题。

抓调用栈定位「谁在创建跨源 img」：CDP `Page.addScriptToEvaluateOnNewDocument` 注入 hook，包住 `HTMLImageElement.prototype.src` 的 setter，打印 `new Error().stack`。

### 4. worker 加载（跨源 `importScripts` 在 COEP 下必失败）

`importScripts` 是 no-cors 且无属性可改 → COEP 下跨源必拦。方案：

```js
fetch(url, { mode: 'cors', credentials: 'omit' })  // → text() → new Blob → new Worker(blobURL)
```

- `new Worker` 必须同步返回 → 用**延迟代理**（ready 前排队 postMessage / 登记监听器，ready 后 flush；`terminate` 置空真 worker 引用）。
- 失败事件必须 **`error === null`** + 带 message（消费方常靠 `event.error == null` 判 load-failure 决定是否降级）。
- **还要改 worker 内部 publicPath**：webpack worker chunk 里 `.p` 硬编码指向 CDN，依赖 chunk 的 `importScripts` 仍然跨源 → 把 `.p="<cdn>"` 改写成同源基址。判据：`grep -c importScripts <chunk>` 非 0 就说明它有内部依赖，必须处理。

### 5. 验证顺序

1. curl：两枚头只出在 HTML 文档路径，普通资源路径**不加**。
2. 页面：`crossOriginIsolated===true` + 所有 img `naturalWidth>0` + 图片错误态 = 0 + 首屏背景图正常（非白底）。
3. 交互：能点进下一层界面（验证没有 error 态挡点击）。
4. 真机三端各一次：iOS Safari / Android Chrome / 微信（微信 FAIL 属预期，必须仍可玩）。

### 6. COEP 下跨源首屏脚本被拦的运行时兜底

部分移动端 / 内置浏览器（低端机）在 COEP 页面下会直接拦掉带 `crossorigin` 的跨源 `<script>`（资源错误、`st=0`）→ 入口脚本根本不执行 → 加载标志永远 true，页面死卡「加载中」。

两层兜底必须都有：

1. **首屏脚本同源回退（内联进 index.html，零开销）**：
   - `window.addEventListener('error', ..., true)` 捕获 `tagName==='SCRIPT'` 且 `src` 含 `/static/js/` 的失败 URL；
   - 3s 定时：只有 `failed.length>0 && globalThis.startLoadJs===true` 才动手（否则可能误伤已成功的页面）；
   - 按依赖顺序（`vendor-react < vendor-common < main`）排序，`src = location.origin + '/static/js/' + basename + '?fb=1'`，`async=false` 保证顺序；同时置 `globalThis.__firstScriptFallback = true`。
2. **懒加载 chunk 也走同源**：入口模块开头

```ts
declare let __webpack_public_path__: string;
if (globalThis.__firstScriptFallback === true) __webpack_public_path__ = location.origin + '/';
```

（webpack 把它编成 `__webpack_require__.p = location.origin + "/"`；注意 import 会被提升到它之前，但不能放在异步回调里 —— 必须在模块顶层同步执行。）判据：`grep -o 'p=location.origin' dist/static/js/main.*.js`。

**只做同源回退还不够**：webpack 懒加载 `Promise.all([t.e(chunkA), t.e(chunkB), t.e(chunkC)])` 里任意一个 chunk 失败，整个 App import 直接 reject → 卡在新的一层（加载标志已是 false，所以「刷新重试」覆盖层不会出现，只见「加载中」）。

- 修法 A：`React.lazy(loadApp)` 里给 `import()` 包重试（2 次，600 / 1200ms 退避；webpack 加载失败会清 loading 状态，可直接重发）。
- 修法 B：错误边界 `componentDidCatch` 里自动带 `_r=<ts>` `location.replace` 刷新一次（`sessionStorage` 标志防无限循环），之后交「重试」按钮。
- 诊断：`?diag=1` 面板（默认零行为）每 2s 打 `tick N rs= startLoadJs= rootKids= overlay= gif=` + `js n= name:ms/st`，并用捕获阶段 error 监听打 `RES_ERR <SCRIPT> <完整 src>`（**打完整 URL，不要只打 basename**，否则分不清是同源还是哪个 CDN 地址）；`window.onerror` / `unhandledrejection` 也打。
- 卡住判据一眼分类：`startLoadJs=true` 且 3 个脚本 st=0 → 还在第 1 层（跨源被拦 / 兜底未生效）；`startLoadJs=false` 但 `rootKids` 卡在 1 且不再变 → 第 2 层（chunk 失败）。

## 判据

- 探路页：`crossOriginIsolated === true`，且 `status===200` + mime 判定下资源项全通过。
- 响应头只注入在 HTML 文档路径；普通资源路径不带 COEP。
- 页面：所有 img `naturalWidth > 0`、图片错误态为 0、能点进下一层界面。
- 真机三端跑过一次；拿不到隔离的端仍能玩（有 fallback）。
- worker 跨源加载走 `fetch(CORS) → Blob`，`grep -c importScripts <chunk>` 非 0 的内部依赖已改同源基址。

## 常见坑

- **不先定取值就改代码** → 要覆盖 iOS 只能用 `require-corp`，工作量差一个量级。
- **探路页用相对路径** → 无尾斜杠时解析到站点根 404；且只判 `fetch` 是否 reject 会把 404 当 PASS。
- **一条规则写多个分支 / 空匹配正则** → 平台校验直接报错；拆多条规则、用 `in [...]` 或 `matches`。
- **以为「命中一条规则就停」** → 响应头动作会叠加，可以分开配。
- **以为 `favicon` 加 crossorigin 就行** → Chrome 忽略它，只能走同源。
- **`<base href>` 指 CDN 时用相对路径** → 被改写到 CDN origin，跨源且丢前缀。
- **图片错误态挡点击** → 被误判成事件绑定问题；看父元素错误态类名。
- **只改 `importScripts` 跨域** → worker 内部 `.p` 还是 CDN，依赖 chunk 仍被拦；要改 `.p` 为同源基址。
- **失败事件塞真 `Error`** → 消费方靠 `event.error == null` 判 load-failure，冷却/重建不生效。
- **只做首屏脚本同源回退** → 懒加载 `Promise.all` 里任一 chunk 失败会导致整个 App import reject，界面停在新的一层。
- **把 `__webpack_public_path__` 放到异步回调** → 必须在模块顶层同步执行，否则懒加载已用旧路径。

## 回退

线上响应头是唯一开关：把注入规则 `Status` 改 `disable` 即恢复改造前状态（代码改动保留但不生效）。

## 相关

- `webpack-worker-chunk-loading`：worker 跨域 / COEP 变体（fetch+Blob 延迟代理细节）
- `webpack-subpath-deploy`：publicPath 与 CDN 规则
