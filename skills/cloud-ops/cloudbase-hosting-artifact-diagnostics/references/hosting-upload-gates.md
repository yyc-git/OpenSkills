# 上传门禁：两种「报成功但线上没有」的假绿

静态站发布链里，`tcb hosting deploy`（或任何上传工具）的汇总行**不是线上可访问性证据**。两种失败形态互相独立，需要两道门禁分别守住。

## 门禁一：逐目录 HEAD 回验（防整目录漏传）

### 真实形态

```text
✔ 文件共计 579 个
✔ 文件上传成功 579 个
✖ 文件上传失败 0 个
```

但某个内容目录（`/projects/<slug>/`）线上 404，其余同批目录全 200。再单目录补传一次 → 立即 200。

同类还有 `ECONNRESET / socket hang up`（PUT 到对象存储时整批失败）：重试一次通常能过，但前提是**失败要能被看见** —— 老流程会静默降级成「报成功」然后线上缺页。

### 实现形状（Node，接在上传之后，失败即阻断发布）

```js
// 1) 从本地 dist 推导「必须有 index.html」的目录清单（不要手写清单）
const dirs = [];
for (const section of ['projects', 'blog']) {
  for (const e of fs.readdirSync(path.join(distDir, section), { withFileTypes: true })) {
    if (e.isDirectory() && fs.existsSync(path.join(distDir, section, e.name, 'index.html'))) {
      dirs.push(`${section}/${e.name}`);
    }
  }
}
// 后台子路由（admin / admin/posts / …）同理展开
// 2) 逐个 HEAD 线上 index.html
const missing = [];
for (const dir of dirs) {
  if (await status(`${BASE}/${dir}/index.html`) !== 200) missing.push(dir);
}
// 3) 缺的逐个补传 → 复验 → 仍有缺失则 exit 1（不要继续刷缓存）
```

实测输出示例：

```text
[verify-upload] 本地内容目录 285 个，逐个核对线上
[verify-upload] PASS 全部 285 个目录线上可访问
```

### 判据

- 本地目录集合 − 线上返回 200 的目录集合 = 空集。
- 这一步只看「路径存在」，**抓不到内容过期**（见门禁二）。

## 门禁二：逐文件内容比对 + 强制覆盖（防同名旧内容）

### 真实形态

`tcb hosting deploy` 按路径判断「是否已存在」，**不比对内容**，CLI 2.11.6 没有 `--force` / 覆盖开关（`npx tcb hosting deploy --help` 只有 `-e / -h`）：

```text
blog/<slug>/index.html      ← 每次构建内容都变（引用新 hash 的 JS），但文件名永远同名
js/main.<contenthash>.js    ← 变了就换名，上传会正常覆盖
```

于是所有「文件名稳定、内容会变」的产物（预渲染 HTML、`sitemap.xml`、`robots.txt`）永久停在第一次上传的版本。表现为「一半新一半旧」，线上会直接崩：

```text
Error: Minified React error #31
  args[]=object%20with%20keys%20%7Ben%2C%20zh%7D
```

= 把对象当 React child 渲染。出现这个错先别怀疑渲染代码：如果数据刚改成 `{zh, en}` 结构而后端照常返回，最可能是**线上跑的是旧 JS**。

### 一条命令定生死（比读堆栈快得多）

```bash
grep -o 'js/main\.[a-f0-9]*\.js' dist/index.html          # 本地 entry
grep -o 'js/main\.[a-f0-9]*\.js' <scratch>/live.html      # 线上 HTML（带 ?t=<ts> 取）
```

本地与线上 hash 不同 ⇒ 源站 HTML 是旧构建。

### 修法：本地 md5 vs 源站 ETag，用对象存储 `putObject` 强制覆盖

对象存储对**简单 PUT**（非分块）返回的 `ETag` 就是内容 md5（带引号，需 strip + lowercase），可直接当内容指纹：

```js
function remoteEtag(relPath) {
  return new Promise((resolve) => {
    const url = `${CDN_BASE}/${relPath.split('/').map(encodeURIComponent).join('/')}?t=${Date.now()}`;
    https.get(url, { headers: { 'user-agent': 'upload-force' } }, (res) => {
      res.resume();
      res.on('end', () => resolve({
        status: res.statusCode,
        etag: (res.headers.etag || '').replace(/"/g, '').toLowerCase(),
      }));
    });
  });
}
// 不一致 → cos.putObject({ Bucket, Region, Key: `<prefix>/${rel}`, Body, ContentType })
// 覆盖后必须复验 md5，仍不一致则 exit 1
```

Bucket / Region 可以从上传失败时报错 URL 里读出来（`https://<bucket>-<envId>-<appid>.cos.<region>.tencentcos.cn/<prefix>/...`），也可以从项目配置读；**不要写死在脚本里**。

实测基线：

```text
[upload-force] dist 文件 621 个，逐个比对源站 ETag
[upload-force] 内容不一致/缺失：38 / 621（其中缺失 0）
[upload-force] 覆盖完成：成功 38 / 失败 0
[upload-force] 复验通过：源站内容已与本地一致
```

38 个「不一致」全是 HTML（文件名不带 hash）。覆盖后崩溃页立即恢复。

### 高危文件类型

- JS / CSS 带 contenthash → 天然安全。
- HTML / sitemap / robots / 图片 / 任何「文件名稳定」的产物 → 高危，必须走内容比对。

## 两道门禁都要在

```text
1/5 构建
2/5 上传到静态托管                 ← tcb hosting deploy
2.5/5 核对目录可访问               ← 防 404（门禁一）
3/5 内容级校验与强制覆盖           ← 防旧内容（门禁二）
4/5 刷新边缘缓存
```

内容级校验失败即 `throw` 阻断发布，绝不允许「新旧混杂的产物」上线。

## 上传清单：别只扫 `static/**`

发布代码若只做两件事：

```ts
let allFiles = getFilesRecursively(localStaticDir)   // 只扫 dist/static/**
allFiles.push(localIndexPath)                        // 只额外加 dist/index.html
```

→ `robots.txt` / `sitemap.xml` / `favicon.ico` 从来不上传。更隐蔽的是：删除任务只删 `dist/static/`，根级旧文件删不到，于是线上那份 `robots.txt` 是**历史遗留**、永远停在旧内容。

修法（别逐个点名文件，下一个根级文件又得改一次）：

```ts
for (const rootFileName of fs.readdirSync(localDir)) {
  const rootFilePath = path.join(localDir, rootFileName);
  if (!fs.statSync(rootFilePath).isFile()) { continue; }
  if (rootFilePath === localIndexPath) { continue; }   // 已单独 push，别重复
  allFiles.push(rootFilePath);
}
```

判据：发布日志 `找到 N 个文件` 的 N 随根级文件增加而变大；探活要**核对内容**（`Sitemap:` 指向主域、sitemap 含 `<urlset>`），只看状态码抓不到「文件在线但内容旧」。

## 探活脚本的输入必须是「发布那一刻的 dist」

发布链里常有改写 chunk hash 的步骤（构建出 `vendor.8e405759.js`，线上是 `vendor.6083.js`）。拿另一个工作副本构建的 dist 去探线上 → 一片 `[fallback→html]` 全是误报。判定法：先抓线上 `index.html`，用它引用的真实 chunk 名再探；或直接用发布时的 dist。报告里把误报和真 FAIL 分开说明。
