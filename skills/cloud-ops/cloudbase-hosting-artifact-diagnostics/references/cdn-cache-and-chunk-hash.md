# 缓存键、chunk 改名与引用改写

## 1. 边缘缓存的两层语义

| 响应头 | 含义 | 判读 |
|---|---|---|
| `Age` | 边缘已缓存时长 | `Age` 已远超源站 `Cache-Control` 的 `max-age` 却仍 `HIT` = 边缘不回源，需刷缓存 |
| `EO-Cache-Status: HIT` | 命中边缘 | 内容旧不代表源站旧 |
| `EO-Cache-Status: RefreshHit` | 带 `Cache-Control: no-cache` 打出来的回源命中 | 这时内容还是旧的 = **源站真的旧** |
| `EO-Cache-Status: MISS` | 边缘未命中，拿到源站实时响应 | 最可信 |
| `X-Cache-Lookup: Cache Hit` | 中间层缓存命中 | 此时 CORS 头等结论不可信 |

### 绕缓存的正确顺序

1. `?cb=<ts>` 常常**无效** —— 某些 CDN 的缓存键不含 query，看到 `HIT` 说明没绕过。
2. 加请求头 `-H 'Cache-Control: no-cache' -H 'Pragma: no-cache'` → 边缘会回源，看 `EO-Cache-Status` 变 `RefreshHit`/`MISS`。这一步就足以定源站真身。
3. 备用：直接打托管默认域名绕开自有域 CDN（注意默认域自己也有缓存，仍以第 2 步为准）。

### 刷新前置：哪些响应会被缓存

- HTML 默认往往 `max-age=120`（源站给的），刷新只刷入口页与 `/index.html` 即可；带 hash 的 chunk 天然无旧缓存。
- 旧 generation 的 chunk 被发布流程按代删掉，访问 404 正常，不要误判为「发布不完整」。
- 别随手加长 HTML 的 `max-age`：构建 `output.clean: true` 会删旧 chunk，HTML 一加长 → 旧 HTML 请求已删 chunk = 404 白屏。要加长必须同时改「发版保留旧版 N 分钟」。

### 刷新任务轮询的坑

- 查询接口**不接受 `JobId`**、也**不接受 `Type`**；只给 ZoneId 又会报参数缺失 → 唯一可行形 `{ZoneId, StartTime, EndTime, Limit}`，再自己按 `JobId` 匹配。
- 任务状态返回是**小写** `success`（按 `Success` / `Done` 判会永远不命中）→ 比较一律 `String(status).toLowerCase()`。
- `FailedList` 非空 = 部分 URL 未提交。

## 2. 改 chunk 名的改写器：引号被压缩器去掉会导致悬空引用

### 症状

worker chunk 内嵌的 `__webpack_require__.u` 字典指向已被改名掉的旧 hash：

```js
__webpack_require__.u = e => "static/js/" + e + "." +
  { "vendor-common": "3274", pathfinding_index_js: "d56b6211" }[e] + ".js";
```

同一字典里 `"vendor-common":"3274"` 是对的、`pathfinding_index_js:"d56b6211"` 是悬空的。

30 秒判据：两个 URL 各 `curl -I` 比 Content-Type —— 新 hash = `application/javascript`；旧 hash = `text/html`（SPA 回退 = 文件不存在）。`index.html` 引用的正是新 hash ⇒ 改名成功，只有 worker 侧引用没同步。

### 根因类：改写正则要求「键名带引号」

- 改名器的 `rewriteChunkReferences` 用 `(["'])cleanBase\1(\s*:\s*)(["'])oldHash\3` 匹配字典项。
- 压缩器（Terser）对对象键做标准优化：合法标识符（`pathfinding_index_js`）**去引号**；含 `-` 等非法字符（`vendor-common`）**必须留引号**。
- ⇒ 只要 chunk 名是合法标识符，字典项就漏改；另两条分支（完整文件名 / `.hash.js` 常量后缀）都不匹配「只有 `name:hash`」的字典 ⇒ 该 chunk 必然悬空。
- 这是机制问题：任何无连字符 chunk 名都中招，不是个别 chunk 的偶然。

### 修复方向

1. **改写通用化**：不按形态枚举，解析 u 映射条目时键取「引号组 or 标识符组」，只换 hash 字面量、保留原引号形态。
2. **改名后校验门**：扫 dist 内所有含 `__webpack_require__.u` 的 js，重建 `name.hash.js` 断言存在，输出 `MISSING_REFERENCES: N`，**N>0 直接 throw**（位置在删远端/上传之前 → 不留半新半旧部署）。
3. **校验门要防「未知形态」**：与改写共用同一套解析正则时，出现未预料的发射形态（模板串 / 数值 chunkId / 前缀）会「一起解析不到」→ 报 `MISSING_REFERENCES: 0` 而实际仍有悬空。补充：
   - 文件含 `__webpack_require__.u` 且含 `static/js/`，但「字典条目数 + 常量后缀命中数 = 0」→ 计 `UNPARSED_U_REFERENCE` 并 throw。
   - 常量后缀校验必须断言「后缀 hash == 本次发布 hash」（所有改名文件共享同一个新 hash 时 `endsWith('.新hash.js')` 过宽）。
   - 常量后缀改写不能全局 `split('.oldHash.js').join(...)`（无 chunk 名锚定会改到业务字符串）→ 只在 `__webpack_require__.u` 形状内替换 hash 段。
   - `hashIndex` 以 cleanBase 为键时同名不同 oldHash 要 throw（别静默覆盖）；随机 hash 撞已有文件名要重取（有限次后 throw）。
4. **测试侧**：fixture 必须补「无引号键」scenario（历史 fixture 全写带引号键，这正是 latent bug 没被抓住的原因）；测试的正则必须 `require` 实现导出，不要复制（实现改了检测器不变 = 疫苗假绿）。

### 验收的诚实口径

补 N 个 scenario 后，只有少数能打到旧实现缺口（无引号键、校验门 throw），其余是防回归 —— 报告里必须分开写，别把 `12 passed` 读成「12 条覆盖了本 bug」。

## 3. 内容级验收：md5 + grep 不是终点

改的是 UI 元素（链接 / 文案 / 按钮）时，需要四重证据：

| 重 | 证明什么 | 命令 |
|---|---|---|
| ① 线上 bundle md5 = 本地 | 上传的就是你构建的文件 | `curl -o x "…/js/main.<hash>.js?cb=$RANDOM" && md5sum x` |
| ② 线上 index.html md5 = 本地 + 引用新 hash | 入口没被 CDN 发旧版 | `curl -o i "…/index.html?cb=$RANDOM" && md5sum i && grep -o 'js/main\.[a-f0-9]*\.js' i` |
| ③ 线上 bundle 内新字面量 > 0、旧字面量 = 0 | 新代码在包里 | `grep -c '<新值>'` / `grep -o '<旧值>' \| wc -l` |
| ④ 真浏览器读 DOM | 渲染出来的元素真的指向新值 | `Array.from(document.querySelectorAll('<选择器>')).map(a=>({text:a.textContent.trim(), href:a.getAttribute('href')}))` |

- ④ 是 UI 改动的**唯一直接判据**：md5/grep 全绿也可能「改到了没被渲染的分支」「asset 对了但路由没走到」「选错了同构元素」。
- DOM 选择器优先取类名而不是文案（避免切换语言后取不到）。
- bundle 是超长单行，用 `grep -c` / `grep -o … | wc -l`，别用 `grep -n`（会把 1.9MB 单行吐满窗口）。
- `grep -o '<类名>.\{0,200\}'` 这类截断输出不能当判据（会误判「组件渲染成空」）。

## 4. 首屏脚本加载失败（`responseStatus = 0`）的判读

- resource timing 里 **`responseStatus === 0` + 瞬时 duration + 有 `error` 事件** = 被拦/被拒（CORS / COEP / 拦截器），别写成「网络慢 / 首屏太大」。
- 先逐 Origin 验 `Access-Control-Allow-Origin`（见 `domain-reachability-diagnostics`），再谈 COEP。
- 覆盖层/超时提示的判据通常是「入口 bundle 是否真的执行了」——在 `index.html` 内联脚本里用一个全局标志（模块顶层一执行就置 false），覆盖层出现 = 入口 script 还没执行，不是「渲染慢」。
