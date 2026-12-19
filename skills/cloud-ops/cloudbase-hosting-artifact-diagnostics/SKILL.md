---
name: cloudbase-hosting-artifact-diagnostics
description: Use when 发布后线上 chunk 报错、白屏、资源 404 或看不到新功能。按「产物层 / 上传层 / 缓存层 / 路由层」定位，含 200 假绿与同名文件被跳过两个高频坑。
license: MIT
tags: [cloudbase, static-hosting, cdn, cache, release-diagnostics]
---

# 发布后线上产物异常诊断（CloudBase 静态托管）

适用：**已经发布过**，但线上表现异常（chunk 报错 / 白屏 / 资源 404 / 看不到新功能），怀疑「产物没上去 / 上去的不是这一版 / 缓存没失效」。

不适用：**根本连不上**（「无法连接到服务器」这类连接层失败）→ 那是连接层，连不上还没开始下载产物，别查发布日志。

## 何时用

- 控制台报 `Uncaught SyntaxError: Unexpected token '<'`，一屏全是 chunk 报错。
- 发布脚本绿了、上传显示 0 失败，但线上还是旧页面 / 404 / 报 React 渲染错误。
- 探测线上「文件是否存在」时，`curl -w %{http_code}` 全 200，拿不到可信结论。
- 改了 src 构建也跑了，线上行为没变。

## 怎么用

### 1. 招牌症状：全量 chunk `Unexpected token '<'`

**机制一句话**：每个文件首字符是 `<` = 服务器返回的是 **HTML**（SPA fallback / 错误文档），不是 JS。→ 请求的 `.js` 在远端不存在 → 静态托管回退返回 HTML → 浏览器按 JS 解析炸掉。**不是 JS 内容损坏，是路径不存在**；不要浪费轮次读 chunk 内容。

### 2. 30 秒定性（三条只读命令）

```bash
# ① index.html 引用的是哪一版 hash
grep -o "static/js/[a-zA-Z0-9_.-]*\.js" <dist>/index.html
# ② 本地实际存在的 chunk 名（报错里的 hash 在不在里面？）
ls <dist>/static/js
# ③ 本地产物时间戳（是不是本轮构建的）
ls -la <dist>/index.html
```

判定：报错 URL 的 hash **不在** ② 里，而 ① 引用的是另一个 hash → **旧 index.html × 新 chunk 错配**。

反向分支：若 ① ② 的 hash **完全一致**，且报错 URL 实测回 `200 / application/javascript / 字节数与本地 dist 相同`（配一个对照路径回 `200 text/html` 回退页）⇒ 不是产物层问题，停手别查发布/CDN。此时去看 worker `importScripts` 依赖加载失败 + 错误被升级为全局错误面板这条路径（弱网下大文件 importScripts 无重试）。

### 3. 四种组合矩阵（先定位是哪一种）

| index.html 来源 | chunk 来源 | 表现 |
|---|---|---|
| 旧（边缘/浏览器缓存） | 新（本轮上传） | 全量 `Unexpected token '<'` |
| 新 | 旧（上传失败 / 被远端清理删掉） | 同上（全量 404） |
| 旧 | 旧 | 正常（只是旧版本） |
| 新 | 新 | 正常 |

### 4. 候选根因（逐条取证，禁止只取一条就下结论）

1. **CDN 边缘缓存旧 index.html**：源站已更新，边缘在 TTL 内不回源。取证 `curl -sI <url>` 看 `X-Cache` / `Age` / `EO-Cache-Status`；加查询串能绕开 = 查询串参与缓存键、缓存未命中。
2. **浏览器本地缓存**：与 1 的区分 = 无痕窗口 / 换浏览器是否复现。
3. **发布工具产物未编译**：见 §5。
4. **远端删除与上传不同步**：发布前删远端 `static/js` + `static/css` 的动作**不会**触发 CDN 边缘失效。
5. **index.html 本身没被上传 / 被跳过**：查上传实现对该文件的处理（覆盖 vs 跳过），见 §7。

### 5. 发布工具「改了 src 但跑的还是旧产物」

典型形态：发布器 `package.json` 的 `main` 指向编译产物目录（`dist-*/src/Main.js`），而构建链 `require` 的是包名 → 加载编译产物，不是 `src/`；该产物目录未纳入 git，`tsc --noEmit` 不会更新它。

```bash
ls -la <publish-pkg>/dist/src/Main.js                           # 时间戳是否 ≥ 本次改动
grep -rl "<本次新增的标识符>" <publish-pkg>/dist                 # 0 命中 = 未落地
```

推论：只跑 `tsc --noEmit` 是**假绿**（类型通过 ≠ 发布流程用上了新代码）。

### 6. 探测「线上某文件是否存在」时 200 可能是假绿

> 先分清两种静态托管：**配了 SPA 回退**的托管，对任何不存在路径返回 200 + index.html；**默认精确路径匹配**的托管未命中直接 404。
> 判据：**先拿一个确定不存在的路径打一次**，回 404 = 无回退（200 就说明存在）；回 200 = 有回退（必须上三件套）。

三件套（缺一不可）：

1. **对照路径**：先拿一个确定不存在的路径（如 `__no_such_9f3a.png`）跑一遍，取回退响应指纹。
2. **Content-Type**：真文件 = `image/png` / `application/javascript`；缺失 = `text/html`。
3. **魔数 / 大小**：`head -c 8 | od -An -tx1`（PNG=`89504e470d0a1a0a`、HTML=`3c21444f`）；回退页大小恒定。

```bash
for p in __no_such_9f3a.png static/js/main.<hash>.js; do
  printf '%-34s ' "$p"
  curl -sS --noproxy '*' -o /dev/null -D - "https://<host>/$p" | tr -d '\r' | awk '
    /^HTTP\//{c=$2} tolower($1)=="content-type:"{t=$2} END{print c, t}'
done
```

### 7. 「发布工具说成功」永远不等于「线上有」

三种失败形态，判据各不相同：

**① 整目录漏传**：`tcb hosting deploy` 汇总「文件 579 / 成功 579 / 失败 0」，线上某目录 404。→ 上传后必须**拿本地目录清单逐个 HEAD 线上 index.html**，差集非空就补传并复验，仍缺则 exit 1。

**② 同名文件内容变了却被跳过**：`tcb hosting deploy` 按路径判断是否已存在，**不比对内容**，且 CLI 2.11.6 没有 `--force`/覆盖开关。所有「文件名稳定、内容会变」的产物（预渲染 HTML、`sitemap.xml`、`robots.txt`）会永久停在第一次上传的版本，而带 contenthash 的 JS/CSS 每次正常 → 「一半新一半旧」。招牌症状：线上崩 `Minified React error #31`（旧 JS 仍在按字符串渲染新数据结构）。→ 逐文件比本地 md5 与源站 ETag，不一致用对象存储 `putObject` 强制覆盖并复验。

**③ 上传清单本身有盲区**：发布代码只扫 `dist/static/**` + `dist/index.html` → `robots.txt` / `sitemap.xml` / `favicon.ico` 从未上线，且删除任务只删 `dist/static/`，根文件永远停在历史版本。修法：扫 dist 根的非目录项（`isFile()` 且排除已单独 push 的 index.html），别逐个点名文件。

门禁顺序（内容级校验失败即阻断发布）：

```text
1/5 构建
2/5 上传到静态托管
2.5/5 逐目录 HEAD 回验（防 404）
3/5 逐文件 md5 vs 源站 ETag + 强制覆盖（防旧内容）
4/5 刷边缘缓存
```

细节见 [references/hosting-upload-gates.md](references/hosting-upload-gates.md)。

### 8. 证明「线上跑的就是这次修复」（用户仍报错时的第 0 步）

修复已上线、用户仍报同一错时，**先证明包里有这次修复，再谈根因**：

```bash
H="<env>.tcloudbaseapp.com"
curl -s -m 25 --noproxy '*' -o <scratch>/index.html -w "http=%{http_code}\n" "https://$H/<prefix>/index.html"
grep -o 'static/js/[a-zA-Z0-9._-]*\.js' <scratch>/index.html          # 拿 main.<hash>.js
curl -s -m 90 --noproxy '*' -o <scratch>/main.js "https://$H/<prefix>/static/js/main.<hash>.js"
for k in <新属性名> <新中文字面量> <探针串>; do printf "%-22s %s\n" "$k" "$(grep -c "$k" <scratch>/main.js)"; done
```

- 判据：本地 src 能 grep 到的**属性名 / 字面量 / 探针串**在线上 bundle 命中 > 0 ⇒ 新代码在跑。别只拿局部函数名当唯一判据（minify 会改名）。
- 反面：只核 index.html 的 hash 变了 ≠ 内容含新代码（hash 可能只是重新计算）。

```bash
# 比哈希最硬：同 URL 加 cache-buster，避免读到边缘旧副本
curl -s "https://<domain>/<path>?t=$RANDOM" -o <scratch>/live.html && md5sum <scratch>/live.html
```

### 9. 缓存层：源站已新、边缘还旧

- 源站 HTML 常见 `Cache-Control: max-age=120` 的 CDN 层；`DELETE` 掉再上传、带 `cache-control: no-cache` 都可能仍读到旧内容。**唯一稳定绕法 = 加 `?t=<timestamp>` 查询串**（查询串参与缓存键）。
- 上传只改源站对象，边缘仍持上一边缘副本（`Age` 已超 `max-age` 却 `HIT`）→ 必须调刷新接口（如 `CreatePurgeTask`，`Type: "purge_url"`，只刷入口页与 `/index.html` 即可；chunk 名带 hash，天然无旧缓存）。
- 刷新后判据三条全中：裸域 index 指向本次新 `main.<hash>.js`；`EO-Cache-Status: MISS` 或 `Age: 0`；新主包字节数与本地构建一致。
- 轮询刷新任务时注意：查询接口可能不接受 `JobId` / `Type`，只接受 `{ZoneId, StartTime, EndTime, Limit}`，要自己按 JobId 匹配；任务状态返回是小写 `success`，比较前统一 `toLowerCase()`。

### 10. SPA 子路由 404：静态托管可能没有 fallback

`/admin`、`/projects/<slug>` 这类**可直达 URL 必须有物理 `index.html`**。构建期展开路由（每条内容一条详情页 + 每个后台子页一个目录），否则线上 `NoSuchKey 404`，而本地 dev-server 因为自带 fallback 一切正常。

- 「门禁全绿」不等于「线上每个 URL 都有物理 index.html」：只校验 sitemap 里 URL 能打开的门禁抓不到「没进 sitemap 的新板块」。
- 新增内容类型时同步扩对账门禁（库内已发布条数 vs 产物目录数 vs sitemap 条数）。

### 11. 云函数（SCF）侧「发布后功能不生效」是另一条链路

前端 bundle + 云函数只部署一边 = 功能半死，且两边都静默：

| 只做了 | 线上表现 | 判据 |
|---|---|---|
| 只部署云函数、没重新构建前端 | 老前端不调用新函数 → 完全不生效 | `ls -la dist/index.html` 早于本次改动；线上 bundle `grep -c '<新函数名>'` = 0 |
| 只部署前端、没部署云函数 | `callFunction` 打旧函数 / 打空 | `tcb fn list` 看是否存在/更新时间；`tcb fn detail` 看环境变量条数 |

铁律：`git status` 里有 `src/**` 改动 → 必须构建并重新上传；只有云函数改动才能只部署云函数。详见 [cloudbase-cloud-function-ops](../cloudbase-cloud-function-ops/SKILL.md)。

### 12. 构建门禁全绿但线上缺页

三个独立断点：① 托管无 SPA fallback；② CLI 登录态 2h 过期 → 内容导出静默降级到内置 seed（产物少了大半内容但门禁不响）；③ 构建用了过期快照。判据：构建日志第一段必须有 `source=cloudbase` / `N published`；是降级就作废本次产物，别继续验收。

## 判据

| 要证明 | 判据（可执行） |
|---|---|
| 线上是本次构建 | 线上 index 的 entry hash == 本地 `dist/index.html` 的 entry hash（带 cache-buster 取） |
| 新代码在包里 | 线上 bundle 内属性名/字面量/探针串命中 > 0，旧字面量为 0 |
| 文件真的存在（非回退页） | 对照路径 + Content-Type + 魔数/字节数 三件套 |
| 上传没漏 | 本地目录清单 vs 线上 HEAD 200 的差集为空 |
| 内容是最新的 | 本地 md5 == 源站 ETag（逐个「文件名稳定」的文件） |
| 缓存已刷 | 裸域 index 引用新 hash + `EO-Cache-Status: MISS` / `Age: 0` |
| UI 改动真渲染 | 真浏览器读 DOM 的实测输出（不是 grep 片段推断） |

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 全量 `Unexpected token '<'` | 远端缺该 chunk，回退返回 HTML | 比 index 与 chunk 的 hash；按矩阵定位 |
| `curl -I` 全 200 | 托管有 SPA 回退 | 三件套；先打一个确定不存在的路径建立对照 |
| `tcb hosting deploy` 报 0 失败但 404 | 整目录漏传 / 上传被静默降级 | 逐目录 HEAD 回验并补传 |
| 上传成功但页面崩 React #31 | 同名 HTML 被跳过，仍是旧构建 | 逐文件 md5 vs ETag，`putObject` 强制覆盖 |
| `robots.txt`/`sitemap.xml` 永远是旧的 | 上传清单只扫 `static/**`，删除也只删 `static/` | 扫 dist 根的非目录项 |
| 测出来能打开、用户说没变 | 读到了边缘旧副本 | 一律带 `?t=<ts>`；要生效就刷缓存 |
| 本机 `curl` 全 `http=000` 或 schannel 报错 | 系统代理 / Windows 证书吊销检查 | `--noproxy '*'`；加 `--ssl-no-revoke`；别据此判站故障 |
| `curl -o /dev/null` 报写入错误 | 原生 curl 与 MSYS 路径不通 | 输出落到仓内相对目录或 scratch 目录 |
| 改了 UI 说没生效 | 改到了没被渲染的分支 | 真浏览器读 DOM，别用 `grep` 截断片段推断 |

## 相关

- 上传门禁与假绿三件套：[references/hosting-upload-gates.md](references/hosting-upload-gates.md)
- 缓存键、chunk hash 与引用改写：[references/cdn-cache-and-chunk-hash.md](references/cdn-cache-and-chunk-hash.md)
- 连接层（打不开 / CORS / 压缩）：[domain-reachability-diagnostics](../domain-reachability-diagnostics/SKILL.md)
- 云函数部署与运维：[cloudbase-function-deploy-pitfalls](../cloudbase-function-deploy-pitfalls/SKILL.md)
