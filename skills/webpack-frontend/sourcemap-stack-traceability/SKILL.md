---
name: sourcemap-stack-traceability
description: Use when 压缩发布产物后还要把线上堆栈反查到 src 行列。发布档、map 归档、反查脚本三条判据与本地冒烟。
license: MIT
tags: [sourcemap, webpack, stack-trace, debugging]
---

# 压缩发布产物 + 堆栈可反查

适用：问「JS 体积太大要压」「压缩后还能定位代码吗」「map 会丢」「给你一段线上堆栈查一下」。

## 何时用

- 要同时拿「体积尽量小」和「堆栈能落到 `src/*.ts:行:列`」。
- 已有 sourcemap，但只活到下一次构建（`clean:true` 或发布脚本 `rmSync(dist)` 把它清了）。
- 反查脚本对 iOS/WebKit 堆栈无效，或命中 `node_modules` 里的源码却 exit 0。
- 想在本地冒烟发布产物，但 `publicPath` 是 CDN 绝对地址。

## 怎么用

### 0. 先把三件事分清（顺序不能换）

| 事 | 判据 |
|---|---|
| 构建档 | 体积从哪来：`devtool:'eval'` / `concatenateModules:false` 这类 debug 档被发布任务复用 |
| map 生命周期 | map 写在哪、谁清掉它（`clean:true`、发布脚本 `rmSync(dist)`） |
| 反查精度 | 拿到堆栈能否落到**真实存在**的 `src/*.ts:行:列` |

体积压下来但反查落到不存在的路径 = 没完成；反查对了但 map 只活到下次构建 = 半成品。

### 1. 发布档：新增独立档，不改现有档

- 新增 `NODE_ENV=publish` 档，内部**复用** production 的构建函数（复用 ≠ 修改），另加一个 `webpack_publish` script。
- 验收硬指标：`git diff` 里 debug / fast / production 三档**零删除行**。
- 用 `new webpack.SourceMapDevToolPlugin({ filename:'[file].map', append:false, test:/\.m?js$/ })`，不要 `devtool:'hidden-source-map'`：`test` 必须只认 js（css 产物是 `ConcatSource`，混进 map 生成会抛错）。`append:false` = 不写 `sourceMappingURL`。
- `chunkIds: 'named'` 要强制：数字 chunk id 会让发布期的改名脚本认不出 chunk 形态。
- terser：`keep_fnames: true` / `keep_classnames: true` / `compress.passes: 3`。函数名保留是「堆栈里能看到函数名」的前提，压掉就只剩列号。

体积参考（实测）：js 33MB → 11.3MB，main 17.5MB → 4.0MB（-77%），gzip-9 ≈ 0.92MB。

### 2. map 不上 CDN，但上传必须先过滤

- 需求常见是「map 不传线上」（本地反查用就够）。
- 过滤**不能只在一条上传路径**：发布通常有 `updateHostFiles` / `updateStaticHostFiles` 两条（甚至更多）。把判定下沉成**单一 `filterUploadable(files)`**，所有上传入口都调；只在一处加 = 另一条路把 map 全传上去。
- 改名脚本（`fix-index-hashcode` 这类）要同步三处：`*.map` 文件本身、js 尾部的 `sourceMappingURL`、map 里的 `file` 字段。
- 门禁不要用「dist 里存在任一 map」当代理判断：插件整体失效、产零 map 时它仍然放行。要显式 `options.requireSourcemaps` 严格模式，缺 map 直接 fail（并配一条宽松模式测试证明不误报）。

### 3. map 生命周期：归档到 dist 之外

dist 会被清两次以上：

1. `webpack.config.js` 的 `clean: true`（多档共用）
2. 发布脚本里的 `fs.rmSync(dist)`

→ 旧版本的 map 必然丢，必须在**改名定稿之后**（chunk 名已含 hash）复制到 dist 之外：

```text
app/.sourcemaps/<YYYYMMDD-HHmmss>/
  manifest.json   { buildTime, gitHead, publishTask, jsTotalBytes, jsCount, mapCount, pairs:[{js,map,jsBytes}] }
  *.map
```

- 保留最近 N 份（如 5 份 ≈ 200MB），更早按目录名排序删。
- `.gitignore` 加 `.sourcemaps/`（每份几十 MB）。**加 ignore 项直接改，不用问用户。**
- 反查脚本默认**先扫归档、再回退 dist**；按 basename 匹配（chunk 名带 hash，天然命中正确版本）。

核心不变量（必须写成测试 + 亲手验）：**把整个 dist 移走，反查仍 `exit 0` 且命中 src 行号。**

### 4. 反查脚本的三条判据

- 堆栈正则要覆盖三种：Chromium `at fn (url:l:c)`、Firefox/Safari `fn@url:l:c`、无列 `at fn (url:l)`。只写 Chromium 形态 → iOS/WebKit 全查不了。
- 命中判据用 `repoPath.startsWith('app/src/')`，**不要** `includes('/src/')`：后者让 `node_modules/<pkg>/src/x.ts` 假命中，exit 0 但零业务帧。
- **`trace-mapping` 会规范化 URL 形态的 source**：`webpack:///../backend/src/Main.ts` 经 `originalPositionFor` 返回时变成 `webpack:///backend/src/Main.ts` —— `../` 被按 URL 语义吃掉。任何「按前缀拼仓库路径」的推断都会拼出不存在的路径。

```js
// 正解：以文件系统为真相 —— 逐个候选前缀试，选第一个真实存在的
const candidates = [src, `app/${src}`, `vendor/${src}`, src.replace(/^\.\.\//, "")];
const hit = candidates.map(p => path.resolve(repoRoot, p)).find(p => fs.existsSync(p));
// 全都不中 → 保留原始 source 并标 [unresolved]；禁凭字段名/前缀推断编路径
```

### 5. 本地冒烟：dist 是给 CDN 用的，不能直接起静态服务

发布产物的 `publicPath` / `workerPublicPath` 常是 CDN 绝对地址，本地打开会去拉线上旧包 → 测的根本不是新代码。

做法（临时服务，只读 dist，不改磁盘产物）：

1. 服务端响应时把 CDN 基址 → 本地地址、`https://<prod-domain>/` → `http://localhost:<port>/`（同时覆盖 js 里的 worker URL）。
2. 还要**停用 index.html 里的域名跳转脚本**：生产 index 常有「非自有域名收回主域名」的 `location.replace(...)`，本地一打开就被踢去线上。把 `location.replace(` 整串替换成 `console.log('[blocked redirect]', `（参数不变，语法有效）。
3. 冒烟看四个数：`canvas` 存在、脚本全部走本地相对路径、`performance.getEntriesByType('resource')` 失败数 = 0、worker 请求 200；再看渲染统计（Programs / Geometries / Textures / Calls / Triangles）非零。
4. 控制台在主界面之后必须 0 error。

### 6. 交付前自检

```bash
# 1 体积
ls -lS dist/static/js/*.js | head -5 ; du -sk dist/static/js
# 2 旧档零删除
git diff <base> -- app/webpack.config.js | grep '^-' | grep -v '^---'
# 3 反查（含 dist 移走后）
mv dist dist.bak && node scripts/lookup-stack.cjs "    at f (…main.<hash>.js:1:2000000)" ; mv dist.bak dist
# 4 证伪：把归档查找改成 undefined → 断言必须变红 → 改回 → 全绿
```

- 证伪必须在**真实入口**上做（改生产代码里的判断，不是改测试）。
- 交付前自己复验 `du` / `ls` / 反查脚本 exit code 三类数字，不认「已完成」自报。

## 判据

- 发布档是新增的，`git diff` 里既有三档零删除行。
- js 与 map 成对（js 数 == map 数）；map 归档在 dist 之外且有 `manifest.json`。
- 把 dist 整个移走后，反查仍 `exit 0` 并输出存在的 `src/...:行:列`。
- 反查对 Chromium / Firefox-Safari / 无列三种堆栈都成立；`node_modules` 里的源码不产生假命中。
- 上传产物里没有任何 `.map`（过滤在唯一入口）。
- 本地冒烟：资源全走本地相对路径、资源失败数 0、控制台 0 error。

## 常见坑

- **直接用 `devtool:'hidden-source-map'`** → `test` 含 css，配合 MiniCssExtractPlugin 构建抛 `clearCache is not a function`。改用 `SourceMapDevToolPlugin` 且 `test` 限定 js。
- **在既有 debug/fast 档上改** → 所有人的调试体验被改，且回归面不可控。新增档。
- **map 只存在 dist** → `clean:true` 或发布脚本 `rmSync` 后旧版本 map 必丢；归档到 dist 之外。
- **过滤只在一条上传路径** → 另一条把 map 全传上去。
- **用「dist 里有 map」当门禁** → 插件失效时零 map 也放行；要 `requireSourcemaps` 严格模式 + 宽松模式不误报。
- **`includes('/src/')` 判业务帧** → `node_modules` 假命中，exit 0 但查不到真因。
- **只认 Chromium 堆栈** → iOS/WebKit 一条都查不了。
- **按前缀拼 source 路径** → `trace-mapping` 会规范化 `../`，拼出的路径不存在；以 `fs.existsSync` 为准。
- **本地直接起静态服务冒烟发布产物** → `publicPath` 指向 CDN，拉的是线上旧包；还要屏蔽 index 里的跳转脚本。
- **改测试来「证伪」** → 必须改生产代码里的判断，测试变红才算锁住。

## 相关

- `webpack-release-bundle-tuning`：发布档参数、体积门禁、CDN 压缩区间
- `publish-artifact-rewrite-gate`：改名与引用门禁
- `dist-artifact-staleness`：陈旧产物定位
