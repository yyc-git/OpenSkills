---
name: cloudbase-cdn-compression-limits
description: Use when 线上静态资源没被 gzip/br 压缩或大文件裸传时排查。给默认 2MB 上限、四步取证、修法阶梯与防回归门禁。
license: MIT
tags: [cdn, gzip, brotli, cloudbase, performance]
---

# 云 CDN 压缩阈值与发布门禁

## 何时用

- 「线上 js 好像没开 gzip」「首屏下载特别大」「为什么 CSS 有压缩、JS 没有」。
- 换托管、换 CDN，或给静态站做性能优化前估算收益。
- 线上某次改动后压缩突然没了（被非发布档的构建产物覆盖）。

## 怎么用

### 1. 先记住默认值

腾讯云 CDN 智能压缩默认只覆盖 **256 Byte ~ 2MB**，后缀 `.js .html .css .xml .json .shtml .htm`。超出 2MB 的文件**静默不压缩**（响应头只是少一行 `Content-Encoding`，不报错、无告警）。

能否改规则取决于域名归属：

| 场景 | 能否改压缩规则 |
|---|---|
| CloudBase 静态托管**默认域名** `*.tcloudbaseapp.com` | ❌ 加速域名在平台 CDN 账号里，自己的 CDN/COS 控制台都看不到 |
| 给 CloudBase **绑自定义域名** | ✅ 绑了才进自己 CDN 控制台，但域名必须备案 |
| 自建 COS + CDN（自有域名） | ✅ 同样要备案 |

所以「大文件没压缩」在**域名未备案**的项目里，唯一可行的修法是**把每个 chunk 压到 2MB 以下**，不是去控制台拧开关。

### 2. 排查四步（都能自证，别猜）

```bash
# 1) 逐个文件看响应头（带 Accept-Encoding 才有压缩，缺 Content-Encoding = 裸传）
curl -sS --noproxy '*' -o /dev/null -D - -H 'Accept-Encoding: gzip, br' <url> \
  | grep -iE 'content-encoding|content-length|content-type'

# 2) 强制回源，排除「缓存了旧的未压缩副本」
curl -sS -o /dev/null -D - -H 'Cache-Control: no-cache' -H 'Accept-Encoding: gzip, br' '<url>'

# 3) 只带 gzip / 只带 br 各试一次，排除请求头不匹配
# 4) 判断域名归属（决定「去控制台改」是不是死路）
#    CDN 域名列表接口 TotalNumber=0 → 域名不在自己账号
#    托管域名接口 DomainSet 空 → 只有平台默认域名
```

两个必注意：

- ⚠️ **同一 URL 请求 2~3 次**：智能压缩仅对已缓存到节点的资源生效 —— 首次未命中缓存的请求可能返回未压缩内容，只测一次会误判成「没开压缩」。
- ⚠️ `Content-Encoding` 存在但 `Content-Length` 等于原始大小这种自相矛盾，先核本地文件真实大小再下结论。

### 3. 修法（按可行性排序）

1. **拆 chunk 到 <2MB**（不备案项目的唯一解）：webpack `splitChunks.cacheGroups` 按来源细分。实测一例：首屏 3 个包 4.31 / 4.06 / 2.66MB 拆成 24 个 chunk（最大 1.49MB）后，首屏实传 10.6MB → 1.92MB（**-82%**）。
   - 顺带收益：被 `chunks:'all'` 单一 vendor 组吸进同步包的**异步库**会独立成异步 chunk，首屏少拉。
2. 备案域名 + 自建 CDN，把智能压缩上限调到 30MB（文档配置上限）。
3. 换用有 Brotli 且无 2MB 限制的边缘（如 EdgeOne），但注意境外节点回源慢，先量 TTFB 再决定。

### 4. 判「线上为什么突然又不压了」：先看产物是不是被别的档覆盖

构建期门禁只守得住「我们自己构建的产物」。线上被**非发布档的 dist** 覆盖时，构建期一条都不会红，但用户拿到的就是裸传大包。

实锤形态：index 里 9 个 script 中 4 个超 2MB 全裸传（2.2 / 6.2 / 7.6 / 20.9MB），首屏实传 35.9MB，而拆包版只要 2.33MB。三条同时出现基本就是这一类：

| 特征 | 含义 |
|---|---|
| chunk 名是 8 位 contenthash 而非发布链产出的短名 | 该 dist 没跑发布链的改名步骤 |
| 出现 `vendor-antd.*.js` 且 main 单体 20MB 级 | 走的是普通生产/debug 档，不是发布档 |
| 托管上没有 `.sourcemaps/<时间戳>` 归档 | 没走发布链 |

定位手段：把线上 index 的 chunk 清单与各工作副本的 `dist/static/js` 逐个文件名/字节比对，能一秒锁定是哪次构建被传上去（mtime 与上传时间吻合）。注意：在 worktree 里跑发布链构建的是「它旁边的 frontend」—— 分支落后于主干时，拆包/门禁/改名都会缺席。

### 5. 必须配机械门禁

拆包是一次性的，阈值是永久的坑：某次加依赖就会悄悄顶过 2MB，然后 CDN **静默停止压缩**，没人会发现。

- **构建期**：扫 `dist/static/js/*.js`，每个必须 < **1.8MB**（给 2MB 留余量），超标 `exit 1`。
- **发布后（守线上，唯一能抓「被手工/别的档上传覆盖」的一条）**：index 引用逐个请求（默认 5 次带 1.5s 间隔，排除边缘未缓存）→ 非 200、原始 ≥2MB 且无 `Content-Encoding`、线上字节 ≠ 本次构建产物，任一即 exit 1；小文件未压只告警。接在发布链的资产校验之后，FAIL 抛错阻断发布。
- 退出码要用真退出码验证（`cmd | tail; echo $?` 拿到的是 tail 的 0，会假绿）。
- 自体检验：拿一份谁都看得出的坏产物（如 2.66MB 的旧包）跑门禁，必须 `exit 1`，否则门禁是摆设。
- 自证样本：仓库里放一份引用真实大未压缩包的 HTML fixture，门禁必须对它 exit 1。

## 判据

| 要证明 | 判据 |
|---|---|
| 这个文件被压缩了 | 带 `Accept-Encoding` 请求 2~3 次后，响应头有 `Content-Encoding: gzip\|br` 且 `Content-Length` 明显小于原始字节 |
| 不是压缩坏了，是规则 | 小文件都压、大文件都不压（按体积排序二分） |
| 平台不能改 | 该加速域名不在自己账号的域名列表里（接口返回 0 个） |
| 拆包达标 | `dist/static/js` 每个文件 < 1.8MB，且线上逐文件复测有 `Content-Encoding` |
| 门禁有效 | 坏产物 fixture 让它 exit 1（通过则门禁无效） |

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 只测一次说没压缩 | 智能压缩只对已缓存副本生效 | 同 URL 请求 2~3 次再判 |
| 只带 gzip 头、站点只开 br | 请求头与策略不匹配 | 分 gzip / br 各测一次 |
| 页面域测出压缩、用户那头没有 | 资源实际从另一个域拉（`<base href>` / `publicPath`） | 按 `<base href>` 指向的域复测 |
| 改了拆包但线上还是大包 | 线上被别的档/别的构建覆盖 | 比 chunk 清单找来源；加发布后门禁 |
| 门禁永远 PASS | 只验证自己的产物，或没做过坏样本自证 | 两道门禁 + 坏产物 fixture |
| 管道拿退出码是 0 | 拿了管道最后一个命令的码 | 用真退出码或 `set -o pipefail` |

## 相关

- 连接层与 CORS：[domain-reachability-diagnostics](../domain-reachability-diagnostics/SKILL.md)
- 发布后线上产物异常：[cloudbase-hosting-artifact-diagnostics](../cloudbase-hosting-artifact-diagnostics/SKILL.md)
- 构建体积裁剪与 sourcemap：[tencent-cloud-config-automation](../tencent-cloud-config-automation/SKILL.md)
