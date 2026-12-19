---
name: webpack-release-bundle-tuning
description: "Use when 线上 bundle 太大或堆栈定位不到源码。分档构建 + hidden sourcemap + 反查脚本 + 体积门禁。"
license: MIT
tags: [webpack, bundle, sourcemap, release, cdn]
---

# webpack 发布包压缩 + 堆栈可追溯

两个目标同时成立：字节尽量小，**且**线上截图的一个堆栈帧能落到源码行列。只压不保可读、或只保 map 不压体积，都算没做完。

## 何时用

- 「线上 js 太大 / 压缩一下但要能定位代码 / 发布包体积」。
- 给定线上堆栈要反查到 `src/*.ts:行:列`。
- 发布包首屏脚本数不降、或 CDN 不给你压缩（`content-encoding` 空）。
- 存量 dev / fast 档被发布任务复用导致包体巨大。

## 怎么用

### 0. 先量再改（禁止凭感觉）

| 口径 | 怎么看 |
|---|---|
| 本地产物 | `du -sk app/dist/static/js` + `ls -lS app/dist/static/js/*.js \| head` 找大头 chunk |
| 线上真实下载 | `curl -sI <cdn-base>/static/js/main.<hash>.js` → `content-length` **和 `content-encoding`** |

`content-encoding` 空 = 玩家下载的是原始文本。但**先判这条 CDN 规则你能不能改**：静态托管的默认域名（玩家实际走的那条）智能压缩常只覆盖 256B~2MB 且**用户侧不可配** → 空头**不等于**「去控制台开一下」，多数情况下唯一出路是把每个 chunk 压进压缩区间（§2.5）。收益一律按「线上真实字节」算，不按本地目录算。

### 1. 分档，不动既有档

既有 `webpack` / `webpack_fast` / `webpack_demo` 是**开发语义**（如 `devtool:'eval'` + `concatenateModules:false`），改它们 = 动所有人的调试体验，还会让「改了 src 却没变化」的陈旧产物排查变复杂 → **一律新增发布档**（如 `NODE_ENV=publish`），发布任务只切新档，旧档一行不改。

切档后第一件事核 `optimization.chunkIds`：数字 chunk id 会把 `__webpack_require__.u` 渲染成条件表达式 `e=>(361===e?"vendor-common":e)`，发布改名管线直接解析不到（见 `publish-artifact-rewrite-gate`）。用 `'named'`。

### 2. 「尽量压 + 可定位」的参数组合

- `devtool: false` + `new webpack.SourceMapDevToolPlugin({ filename: '[file].map', append: false, test: /\.m?js$/ })`
  - `append:false` = 不写 `//# sourceMappingURL=` = hidden-source-map 语义：运行时零开销、不暴露源码、map 可单独留存。
  - `test` **必须限定 js**：webpack 5 默认 test 含 css，配合 MiniCssExtractPlugin 会抛 `this._source.clearCache is not a function`。真实报错，不是理论风险。
- Terser：`mangle:true` + **`keep_fnames:true` + `keep_classnames:true`** → 堆栈里函数名 / 类名保留，截图可直接 grep；体积代价很小。
- `splitChunks` 直接复用 production 分组，别为压缩另起一套（两份配置必然漂移）。

实测量级（单机项目，仅作参考）：`eval` 档 33.4MB → publish 档 **11.3MB（-66%）**；主 chunk 17.5MB → **4.3MB（-75%）**，gzip-9 后 916KB。

### 2.5 CDN 压缩区间是硬约束 → 「每个 chunk 落进区间」比「调压缩参数」更有效

当 CDN 的压缩策略**不可改**（默认域只压 256B~2MB），webpack 侧能做的不是「压得更狠」，而是**把每个 chunk 的原始字节压进区间**。目标换算：阈值 2MB → 判据取 **< 1.8MB**（留 200KB 余量；超线后 CDN 只是静默不压，响应头不报错，只有门禁能拦住）。

**手段优先级（按实测有效性）**

1. **显式 cacheGroups 细分**（可靠）：库里再分（three / UI 组件库 + rc / 云 SDK / 日期库 / 重型子模块及其 assets）、业务按目录分（场景域、3D 层、UI 层、表驱动模块、业务包）。分组用目录正则 + `priority` 分层，**不动 `chunkIds`**。
2. **`splitChunks.maxSize` 只当辅助**：它是**软限制**，配了也常不拆到位 → 必须构建后逐个文件量字节，不能只看配置写了。

**两个必须一起说明的副作用**

- **红利**：只被异步路径用的库会被从同步 vendor 里分离出去 → 首屏 raw 直接降（实测重型子模块三块 2.9MB 从同步 vendor 分离成异步 chunk，首屏 raw 11.5MB → 7.97MB）。要在汇报里讲清楚，否则会疑惑「总量没怎么变为什么说变快了」。
- **成本**：首屏 `<script>` 数增加（7 → 16）。HTTP/2 下正常，判据看**总字节**不看请求数；但汇报必须把请求数一起写出来。

### 2.6 首屏 `<script>` 数降不下来（做了 lazy 也没少一个）= named cacheGroup 把 async-only 模块吸回 initial

`splitChunks.cacheGroups` 里带固定 `name` 的组（例如一个 `test` 正则匹配到 `ui_layer` 或 `resource` 目录、并给了 `name:'app-ui-resource'`）在 `chunks:'all'` 下：某模块只要**被 named 组命中**，即便只在 async 路径里用，也会被合并进**同名 initial chunk** → 构建后 initial script 数不降。

- **判据**：构建后数 `dist/index.html` 的 `<script src>` 个数（不是 `dist/static/js` 文件数）。
- **正解（不动 cacheGroups）**：让 initial 依赖图不触碰任何 named cacheGroup —— 首帧轻壳 / 入口放**不被任何 cacheGroup regex 命中的路径**（如 `src/AppShell.tsx`）。实测 16 script / 2.01MB → **3 script / 352.7KB**。
- **拆文件前先 grep「静态读源码」的既有测试**：有测试是 `fs.readFileSync(<某文件>)` 再正则断言源码文本，逻辑搬走文件后这些断言必红 → 同一 commit 把读取路径改指新文件（并校验新文件里确有该正则）。
- **首帧壳里不加 UI 层**：旧实现里 Loading/Info 已由各子页面各渲染一份；壳里再无条件渲一份 = 双份 `100%` 高度组件把内容顶下去。首帧占位用小的 Suspense fallback 即可。
- 拆分给 `React.lazy` 加一层错误边界（chunk 404 / COEP 异常时 `import()` reject 会抛到 React 树外）——轻量 `ChunkErrorBoundary`：可见提示 + 重试按钮（`location.reload()`）。

**改完立刻核四件（少一件就是隐患）**

```bash
# ① 每个 chunk 原始字节（与门禁同一判据）
ls -lS app/dist/static/js/*.js | head
# ② 发布改名链路仍认得 chunk URL 形态（必须是 param+dict，不能退化成数字 id 映射）
grep -o '__webpack_require__.u=[^;]\{0,120\}' app/dist/static/js/main.*.js
# ③ worker chunk 数量与改动前一致（worker 走 output.workerPublicPath，另一条路径）
ls app/dist/static/js/*_worker_*.js | wc -l
# ④ 改名 / 引用校验真跑一次（别只说「应该没问题」）——见 publish-artifact-rewrite-gate
```

**把判据做成发布门禁，别靠人工看**：`app/scripts/check-bundle-size.cjs` 形态 —— 扫 `dist/static/js/*.js`，任一 ≥1.8MB 即 `exit 1`；带 `--dir <dist>` 参数是为了能**造一个 2.1MB 的假 dist 跑反例**，证明它真会红（退出码要真取，别用 `| tail` 吞掉）；再在发布 gulp 里加 `check_bundle_size` task，串进静态发布 series 的 **`fix_index_hashcode` 之后、上传之前**（此时文件名已定稿，检查的就是要上传的东西）。

**发布后验收（必须在玩家走的直连域上做）**：拉当次 `index.html` 的 script 清单 → 逐个 `curl -sS --noproxy '*' -D - -o /dev/null -H 'Accept-Encoding: gzip, br'` 看 `Content-Encoding`；**同一 URL 至少请求两次再判**（新 hash 首次可能未命中节点缓存，按 CDN 规则首请求不压）。实测收口：24 个 chunk 最大 1.49MB，首屏 raw 7.60MB → gzip **1.92MB**（改动前 ≈10.6MB，降 82%）。

> 在 worktree 里就要发布上线时的要点：发布链路的 `build` 用 `cwd: "../app"`，**在哪个仓跑就构建哪个仓**；用 `./node_modules/.bin/gulp <task>` 而不是 `npx gulp`（wt 的 node_modules 常是 junction，`npx` 会解析到盘根报 `Cannot find module`，看着像依赖没装）；上线后**必须把改动合回 master**，否则下一次从 master 发布会把这次的上线内容退回去。

### 3. map 不上传是正确默认

**可定位性 = 本地 map + 反查脚本**。上传只影响浏览器 devtools 自动映射；不上传还省 CDN 流量、不泄露源码。

落地要点：过滤必须**下沉到唯一入口**（一个纯函数 `filterUploadable(files)`），所有上传路径共用。
**只在名字带 `static` 的那两条路径加过滤 = 漏掉其它发布任务**。判定方法：grep 出所有调用上传函数的位置，逐个判「是否消费 dist」，不消费的也要给理由。

### 4. 堆栈反查脚本（`scripts/lookup-stack.cjs` 形态）

四条必做：

1. **双形态解析**：Chromium `at fn (url:l:c)` + Firefox/Safari `fn@url:l:c`。只认第一种 = iOS（全 WebKit）报的错一条都查不了。
2. **命中判据用前缀，不用包含**：`repoPath.startsWith('app/')` 或明确白名单；`includes('/src/')` 会把 `node_modules/<pkg>/src/x.ts` 判成业务帧 → 假命中 + exit 0。
3. **坏输入不炸整次**：坏 map 该帧标 `[bad-map]` 继续下一帧；`chrome-extension://` 等标 `[not-repo-chunk]`；`--list-maps` 列出 map 与健康度。反查脚本自身异常**不得**进玩家错误 UI。
4. **退出码语义明确**：命中业务 `src/` → 0；未命中 / 参数错 → 非 0（供 CI 判定，别一律 0）。

验收必须用**真实堆栈**跑一次：给定 `main.<hash>.js:行:列` → 输出 `src/....ts:行:列` 且 exit 0。手写字符串模拟不算完成。

### 5. 验收清单（缺一条不算交付）

- [ ] 体积三数：目录总量 / 主 chunk / gzip-9，并给相对基线的百分比
- [ ] 若目标含「吃上 CDN 压缩」：**每个** js 原始字节 < 1.8MB（给完整表格，最大那一行必须是达标项）+ 首屏 script 清单的 gzip 合计
- [ ] 拆包后：`__webpack_require__.u` 仍 param+dict、worker chunk 数量不变、改名门禁 `MISSING_REFERENCES: 0`
- [ ] 线上逐 chunk `Content-Encoding`（直连域，同一 URL 请求 ≥2 次，三次都是 gzip 才算稳）
- [ ] map 成对：js 数 == map 数；`MISSING_SOURCEMAPS: 0`
- [ ] 真实堆栈反查 exit 0，落到 `src/*.ts:行:列`
- [ ] **证伪**：把关键调用（如过滤）改成直通 → 对应用例必须变红 → 恢复变绿。只绿不变红 = 测试没锁住
- [ ] 既有开发档语义不变：`git diff` 里旧档分支一行未改（只有新增）

## 判据

- 发布档是**新增**的，`git diff` 里旧档零删除行。
- 各 chunk 原始字节达标（按 CDN 压缩区间换算，留 10% 余量），且线上直连域实测 gzip。
- 构建产物里 `__webpack_require__.u` 保持 param+dict 形态，worker chunk 数量未变。
- map 存本地、js 与 map 成对、改名门禁 `MISSING_REFERENCES: 0`。
- 真实堆栈反查 exit 0 且落到存在的源码行列；反例（把过滤改直通）必须变红。

## 常见坑

- **改既有 dev 档求快** → 动所有人的调试体验，且改动面不可控。新增档。
- **`SourceMapDevToolPlugin` 不限定 `test`** → css 的 `ConcatSource` 没有 `clearCache`，构建直接抛错。
- **`splitChunks.maxSize` 当硬限制** → 配了也不拆到位，必须以构建后逐文件字节为准。
- **named cacheGroup 把 async-only 模块吸回 initial** → 首屏 script 数不降；判据看 `index.html` 的 `<script src>` 个数。
- **搬走源码文件不管静态读源码的测试** → 正则断言 `match===null` 必红，同一 commit 改读取路径。
- **首屏壳里再渲染一份 Loading** → 双份全高组件把内容顶下去。
- **只在一条上传路径过滤 `.map`** → 另一条把 map 全传上去；过滤下沉到唯一入口。
- **用 `includes('/src/')` 判业务帧** → `node_modules` 里的源码假命中，exit 0 但查不到真因。
- **只认 Chromium 堆栈格式** → iOS 报错一条都反查不了。
- **门禁不跑反例 / 退出码被 `| tail` 吞掉** → 门禁名存实亡。

## 相关

- `publish-artifact-rewrite-gate`（改名改写 + 门禁：chunkIds 契约、`.map` 随改名）
- `sourcemap-stack-traceability`（map 生命周期 + 反查精度）
- `dist-artifact-staleness`（改了 src 不生效 / 陈旧编译产物）
