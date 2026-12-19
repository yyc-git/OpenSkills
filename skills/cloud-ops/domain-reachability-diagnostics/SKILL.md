---
name: domain-reachability-diagnostics
description: Use when 网站打不开、部分人打不开、被 CORS 拦或线上资源没 gzip。分层查 DNS→CDN→TLS→CORS→压缩，并识别本机代理/假 DNS/证书吊销检查等误判。
license: MIT
tags: [dns, cdn, tls, cors, diagnostics, reachability]
---

# 域名可达性分层诊断

## 何时用

- 用户报「打不开这个网址」「换浏览器才能开」「我手机不行、别人可以」「国内访问不了」。
- 开发者自己测得通，但部分用户/部分地区打不开。
- 浏览器报 CORS preflight 失败，只有上传/下载类请求挂，页面本身正常。
- 能打开但传得大：「线上 JS 好像没开 gzip」。

## 怎么用

### 0. 先分层：连接层 vs 内容层（决定后面所有路径）

| 用户看到的 | 层 | 含义 |
|---|---|---|
| 「无法连接到服务器」/ `ERR_CONNECTION_RESET` / 转圈后超时 | **连接层** | DNS/TCP/TLS 没建起来，内容一个字节都还没下载 |
| 边缘 5xx / `Checking your browser` / 403 页 | 已连上边缘 | 边缘拒绝或挑战 |
| 白屏 / chunk 解析错 / 资源 404 | 内容层 | 转 [cloudbase-hosting-artifact-diagnostics](../cloudbase-hosting-artifact-diagnostics/SKILL.md) |

连接层失败时，「首屏太大 / 首访慢 / 资源没发上去」这些假设全部不成立 —— 别查产物、别查发布日志，先查链路。

### 1. 六步取证

1. **DNS**：系统解析器 + 第三方 DoH（阿里 `223.5.5.5/resolve`、腾讯 `doh.pub`）查 **A 和 AAAA**。三方 IP 一致 = 解析没问题，故障在路由/连接。
2. **首跳响应头 → 认出真实源站**：

   | 头 | 含义 |
   |---|---|
   | `x-cos-request-id` / `x-cos-hash-crc64` / `x-nws-log-uuid` | 对象存储 / 静态托管 |
   | `server: cloudflare` / `CF-Ray` / `CF-Cache-Status` | 链上有 Cloudflare 代理 |
   | `x-vercel-*` / `server: Vercel` | Vercel |
   | `x-cache-lookup` | CDN 中间层 |
   | `server: TCB` + **418** + `X-Cache-Lookup: Return Directly` | Host/SNI 未在该 CDN 绑定，外来域名被直接拒 —— 别指望 CNAME 白嫖 |

3. **跳转在哪一层**：`curl -I` 看有没有 3xx（服务端/边缘规则）；`curl -L -w '%{num_redirects}'` 看跳了几次。没有 3xx 但地址栏会变 → 跳转在**页面 JS**（`grep location.href`）。这决定「第一跳能不能砍掉」。
4. **边缘落点**：`https://<domain>/cdn-cgi/trace` → 看 `ip / loc / colo / http / tls`。`loc=CN` + `colo=LAX/SJC` = 大陆流量被绕美西 → 劣质路径的直接证据。
5. **内容同一性**：`md5sum` 比对「域名入口」与「直链」的 HTML。相同 = 边缘回源同一份产物；不同 = 中间有中转/跳转。
6. **TLS 兼容**：`openssl s_client -tls1_2 / -tls1_1 / -tls1`。只协商 1.2/1.3 → 老设备握手失败，这与 DNS/IPv6 是独立病因。

### 2. 七个高频误判（每条都真实踩过）

**1. 本机 curl 走了代理 → 结论不代表用户**
`curl -w '%{remote_ip}'` 返回 `127.0.0.1` = 本地代理在接管，此时「我这边能打开」毫无意义。对照：`cdn-cgi/trace` 里的 `ip=` 才是真正出口；`curl --noproxy '*'` 再比一次。

**1b. 代理开着时 `--resolve` 彻底失效（而且会给你假绿）**
`--resolve host:443:IP` 只改本进程 DNS；**HTTP 代理按 Host 转发，压根不打你指定的 IP**。实测拿到别家 CDN 的 200，据此写下「CDN 认外来 Host」的错误结论。判定：看响应头 `Server:` 是否是你期望的那一家。顺序永远是：先 `--noproxy '*'` → 再 `--resolve` → 再核 `Server:`。另：`curl -I` 首行出现 `HTTP/1.1 200 Connection established` 是代理隧道握手，不是源站状态行。`curl -o /dev/null` 在 Windows 下常报 `curl: (23) client returned ERROR on write`，请求其实成功了，看 `%{http_code}` 或落盘再看字节。

**1c. 本机系统 DNS 可能整个是假的（代理软件 fake-ip）**
`nslookup <domain>` 不加服务器时返回一组不相干的境外 IP，而公共 DNS 三家一致给出正确 IP ⇒ 本机代理的 fake-ip / DNS 劫持，不是域名被污染。判据：只有默认解析器一家异常、公共 DNS 全一致 ⇒ 本机问题。后果：所有不带 `--resolve` 的直连测试打的是假 IP → 必须 `--noproxy '*'` + `--resolve host:port:真实IP` + 核 `Server:` 三重确认。开发机的 nslookup 不代表用户，用户侧要用手机流量实测。

**1d. Windows curl 的 schannel 吊销检查 → 所有 HTTPS 检查假红灯**
现象：一批 `curl https://…` 全 `code=000`，报 `schannel: next InitializeSecurityContext failed: CRYPT_E_REVOCATION_OFFLINE`。根因：Windows 自带 curl 走 schannel，握手后要联网查 CRL/OCSP；代理关掉或外网抖动时查不到 → 整个握手失败，与站点无关（同刻 `openssl s_client` 正常）。解法：加 `--ssl-no-revoke`。加上立刻恢复 ⇒ 本机能力问题，报告里不许写成站点故障。

**1e. 端到端 `-L` 测试别把「落地域名」也 `--resolve` 到边缘 IP**
`--resolve` 只该给链上经过边缘的那几个域名。把最终落地 host（托管默认域这类异源 CDN/存储域名）也指到边缘 IP，边缘按 Host 不认识它 → `Connection was reset`，看着像站点崩了，其实是测试自伤。最后一跳交给真实 DNS（只保留前两跳的 `--resolve`）。

**2. AAAA 优先 + 弱浏览器没有 Happy Eyeballs**
域名同时有 A/AAAA 时，部分移动浏览器先试 IPv6 且**不回退**；国内到境外 CDN 的 IPv6 路由质量极差 → 超时即「无法连接到服务器」。Chrome/Edge 并发回退所以能开。→ 这是「只有某浏览器打不开」的第一嫌疑。
但代理模式（橙色云朵）下 AAAA 删不掉 —— 那两条是 CF 按 A 记录自动合成的虚拟记录，不在 `DNS → Records` 列表里。正确开关：`Network → IPv6` → 关闭。对国外用户代价可忽略（IPv4 anycast 与 IPv6 同一批机房；纯 IPv6-only 网络靠 DNS64/NAT64）。

**3. 旧架构笔记会过期**：响应头是事实，记忆/笔记是假设。纠正用户描述时要把证据摆出来。

**4. 免费版 Cloudflare 无大陆节点**：国内可达性是结构性的。删 AAAA / 关 QUIC / 关 Bot Fight 只能提高命中率，不叫修复。别把开关调整包装成「根因已解」。

**5. 域名只做跳转时，第一跳是纯负担**：能在服务器层 301 就在服务器层做；301 落地后把页面里的 JS 跳转删掉，避免双跳。

**6. `chrome-error://chromewebdata/` + `localStorage SecurityError` = 页面根本没加载**
错误页没有正常 origin，自然取不到 localStorage。真因是 URL 打错了，典型形态：脚本打的是源站带路径 URL，边缘 301 到入口裸域，裸域上该路径不存在 = 404；同一时刻 `curl` 打源站 URL 一直 200，据此误判「站点好好的，是 E2E 玄学」。

```bash
curl -sL -o /dev/null -w '%{url_effective} %{http_code}\n' <URL>   # 最终落地 URL + 状态
curl -sL <URL> | grep -o '<title>[^<]*</title>'                    # 落地内容对不对
```

只看首跳状态码会被 200/301 骗过 —— 必须跟随跳转看 `url_effective`。浏览器/E2E/截图场景一律打**玩家入口**（裸域）。

**7. `curl` 200 推不出「浏览器能打开」**
同一分钟内 `curl --noproxy '*'` 200，而 E2E Chrome 全 `ERR_CONNECTION_CLOSED` —— curl 走系统代理设置，Chrome 可能走 TUN 或自带 QUIC。浏览器侧失败时不许写「站点挂了」，也不许拿 curl 的 200 宣布「能打开」。同一客户端复测才有效；仍失败就写「本机浏览器到该域名不可达（TUN/QUIC 待查）」，把真实浏览器验证交给用户并给具体动作。

### 3. 必须让用户提供的信息（拿不到，别猜）

1. 失败时地址栏显示什么：原域名，还是已变成目标域？→ 一步二分出哪一跳死的。
2. 直链能不能打开 → 二分「链路问题」vs「源站问题」。
3. 浏览器 + 系统版本、运营商、地区 → 拿去和 AAAA / TLS 假设对账。
4. 若链上有 CDN：DNS 里有没有 AAAA、Security Events 里该 UA 是否被 challenge/block、有没有配 Redirect Rule。

### 4. 修复优先级

| 层级 | 动作 | 定位 |
|---|---|---|
| 立刻缓解 | 给用户直链 / 二维码（先验证直链可用） | 止疼，不修 |
| 边缘改善 | 删 AAAA / 关 HTTP3 / 关 Bot Fight / 最低 TLS 降 1.1 | 只提高命中率 |
| **根治** | 域名脱离劣质边缘：NS 迁国内 DNS + 落地一个国内可达、免备案的 302/301 点 → 真源 | 改结构 |
| 收尾 | 删页面里重复的 JS 跳转 | 防双跳 |

「301 点」别一上来就买服务器：只做跳转时 3KB 静态页就够 —— 优先境外地域的对象存储（免备案，流量近乎 0）。按需求最小化，别给一个跳转配一台机器。

落地过的 301 点：免费版边缘加速（流量/请求不限、证书自动签发、边缘 302 不靠页面 JS）。免备案的唯一条件 = 建站点时加速区域选「全球可用区（不含中国大陆）」。四个必须点对的开关：

1. **CF 里那条 CNAME 必须点成灰色云朵（DNS only）** —— 留橙色等于整套没做。
2. **规则引擎的重定向必须勾「保留查询参数」** —— 否则 `?mod` 这类参数全丢，对应模式直接坏。
3. **先用 302，不要 301** —— 301 被浏览器永久缓存。
4. **证书签发前不能对外** —— 此时 443 返回 CDN 的默认证书，移动端表现仍是「无法连接到服务器」。

加子域（www）时四个坑：

1. **源站地址填「最终落地 host」**（不能填 apex，也不能填边缘 IP，都会回环）。
2. **回源协议选 HTTPS**；**回源 HOST 头必须选「使用源站域名」** —— 选「使用加速域名」会把 `Host: www.<domain>` 发给 CloudBase，它只认自己的域名 → 404/默认页。
3. **调度 CNAME `*.eo.dnse0.com` 在部分公共 DNS 上是 NXDOMAIN** → 通用判据：任何新 DNS 记录落地前，先在 ≥3 家公共 DNS 查目标可解析。
4. **子域证书要单独签发**（apex 证书 SAN 只含 apex）；「自动验证」按 CNAME 生效判定，子域走 A 记录时会卡在验证中 → 换 DNS 委派验证。
5. **判进展只看 `Server:` 头**：`Server: tencent-cos` + 源站内容 = 已接入且回源成功；`Server: TencentEdgeOne` + 3xx = 边缘规则生效；443 拿默认证书 = 证书未部署。

### 5. 交付纪律

- 报告里区分三类：**已实测**（给命令与输出）、**用户口述**、**我的推断**。禁止混写成一条因果链。
- 本机复现不了时明说「我测不到用户那条网络」，并给出需要对方执行的二分动作 —— 不要用一条能通的链路宣布问题不存在。
- 控制台操作指引必须写到「页面 + Tab + 按钮」，并给每个字段的取值表 + 「保存后怎么自检」的判据。被问「某功能在哪」时先查官方文档拿准确路径。
- 控制台配置类改动当轮落决策记录：DNS / CDN / 证书的状态不在仓库里。最小集 = 域名 → 边缘 → 落点，每条 DNS 记录的类型/值/云朵状态，证书 SAN + 到期日，301/302 配在哪一层，回滚动作。

### 6. CORS preflight：「只有这个 origin 打不开」

症状：console 报 `has been blocked by CORS policy: Response to preflight request doesn't pass access control check: No 'Access-Control-Allow-Origin' header` —— 只有上传/PUT/POST 类请求失败，GET 与页面本身正常；换个端口又能传。

一层命令定位（不起服务、不真上传）：

```bash
curl -s -o /dev/null -D - -X OPTIONS "https://<bucket>.cos.<region>.myqcloud.com/<any-key>" \
  -H "Origin: http://localhost:<port>" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: content-type" --max-time 15 \
  | grep -E "HTTP|Access-Control-Allow-Origin"
```

| 返回 | 判定 |
|---|---|
| `200` + `Access-Control-Allow-Origin: <该origin>` 回显 | 白名单有它 → CORS 不是病因 |
| `403` 且无任何 ACAO | 白名单缺该 origin → 云端配置问题，不是代码 |

逐 origin 对比定位到端口：同命令换「能用那方」的 Origin → 一个过一个不过 = 白名单精确缺该端口。铁则：代码通道与「能传的一方」完全一致时，先怀疑云端配置。

- **`node` / `curl` 不受 CORS 约束** → 「我脚本能下」不能反驳「浏览器下不了」。
- **GET 下载被 CORS 拦**（upload 正常）：三层判据 —— 服务端健康（`curl -w '%{http_code} %{size_download}'`）= 200 + 正确字节；`curl -D - -H "Origin: http://localhost:<port>" <URL>` 一条 ACAO 都没有；浏览器同源页 `fetch(url)` → `Failed to fetch`，而 `fetch('https://api.github.com/zen')` 能拿到响应（区分「没网」与「CORS」的干净对照）。
- **`localhost` 与 `127.0.0.1` 是两个 origin**：白名单按完整字符串匹配，只放了一个就是假白名单。逐条测，两个 host 变体都要放行。
- **验证必带新 `?cachebust=<random>`**：边缘缓存按 URL 存响应，命中旧副本时可能不带 ACAO 头。`X-Cache-Lookup: Cache Hit` 时结论不可信。
- **`--fix` 打印「已补齐」也要自己回读**：`getBucketCors` 逐条确认该 origin 真在 `AllowedOrigins` 里，再用带 `Origin:` 头（新 cachebust）的 curl 拿到回显头才算过；顺手验一条 `OPTIONS` 回 200+ACAO。
- 给用户的本地地址写 `http://localhost:<port>/`，不写 `127.0.0.1`（白名单历史常只放 localhost）。
- 修 CORS 是多层独立配置：CloudBase「WEB 安全域名」管 `tcb-api` 鉴权 preflight；静态托管 CORS 允许列表（底层桶）管资源 fetch/XHR；EdgeOne 规则只转发不产生 ACAO。**处置选「归一到单一 origin」**（301 www → apex）而不是逐层补白名单（N 层 × M 个域名，配漏一层就复现）。
- 配 301 时的高频自伤：目标 Hostname 选「跟随请求」= 保持原 Hostname = 无限 301。必须选「自定义」并显式填 apex。流程：先 302 建规则 → 无痕窗口验通 → 再改 301。
- 跨域首屏脚本 `responseStatus=0`：先逐 Origin 验 ACAO（`Origin: null` vs 主域），若两次返回同一个固定值且不是 `*`，白名单外的 Origin 直接被拒；此时 `crossorigin="anonymous"` 的脚本表现为瞬时失败。修法 = 给静态 js/css 追加 `{AllowedOrigins:['*'],AllowedMethods:['GET','HEAD']}`（读全量 → 追加 → 写回 → 回读），或给首屏 script 加 `?v=<build>` 换缓存键。

### 7. worker 打不开：同源硬约束

`Failed to construct 'Worker': Script at 'https://A/…' cannot be accessed from origin 'https://B'`

1. `new Worker()` 是**硬同源**，目标站返回 CORS 头救不了（`importScripts` 跨域可用 ≠ worker 跨域可用）。
2. origin 含 scheme：`http://` 页面 + `https://` worker = 跨域；而 `http://` 在边缘上常返回 200 不跳转 → 页面层强制跳。
3. 边缘用「回源 URL 重写（加路径前缀）」而不是「访问 URL 重定向 301」—— 重定向后浏览器落到跨域 URL，worker 仍被拒。
4. **规则序号小的先命中、命中即停**：一条旧规则能把后面的重写规则完全挡住。判据要拿带后缀的真实资源去 `curl -D -`。
5. **拉不动就 blob 化**：worker 必须同源，但内容可以从 CDN 取再转 blob —— 先 `grep -c importScripts <chunk>` 确认自包含（= 0），再 `fetch(CDN) → new Blob([code]) → new Worker(URL.createObjectURL(blob))`。

配套：`workerPublicPath` 写 `'/'` 会按 `<base>` 的 origin 解析成 CDN 且丢路径前缀；协议相对 `//host/` 也无效 → 只能同源绝对 URL。`<base href>` 只能构建时注入（`HtmlWebpackPlugin` 的 `base`），写进共享 `index.html` 模板会把本地 dev-server 打挂。

### 8. GitHub Pages 子路径 404：先看文件名大小写

GitHub Pages 大小写敏感，且 `/repo/` 目录式访问**只认小写 `index.html`**：

```text
<user>.github.io/<repo>/Index.html   → 200
<user>.github.io/<repo>/index.html   → 404
<user>.github.io/<repo>/              → 404
```

`/repo/` 404 不等于部署挂了。四条事实核验（都不用 auth）：仓库元信息（`has_pages` / `default_branch` / `pushed_at`）、目录 contents 的 `name` 原样大小写、子目录最近 commit、`githubstatus` 的 Pages 组件状态。注意 `/repos/<o>/<r>/pages` 返回 404 不代表 Pages 停用；站点也可能在 user site repo 的子目录里而不是独立 repo。排除边缘单节点：对 4 个 Pages 边缘 IP 逐个 `--resolve` 请求。处置：在该目录补一个小写 `index.html`（meta refresh 到真实 `Index.html`）。对公开仓库的写操作（clone/commit/push）先等用户确认。

### 9. 跨境抖动：「每次 curl 都 200」但用户忽通忽不通

定量三件套（缺一件就会误判）：

```bash
# ① TTFB 分布：10 轮，看 min/avg/max，单次无意义
for i in $(seq 1 10); do curl -sS --noproxy '*' -o /dev/null -m 20 \
  -w "%{http_code} ttfb=%{time_starttransfer} connect=%{time_connect} ip=%{remote_ip}\n" https://<domain>/; sleep 2; done
# ② 边缘节点落地国
curl -sS --noproxy '*' "http://ip-api.com/json/<remote_ip>?fields=country,city,isp,as"
# ③ 跨境路径：跳数 / 国际出口 / 中间超时丢包
tracert -d -h 15 <remote_ip>
```

- **决定性判据：缓存 HIT 也慢 ⇒ 不是回源 / 不是产物 / 不是发布**（HIT 时 TTFB 仍 0.7~4.8s，正常应 <100ms）→ 慢点在「用户 → 边缘节点」。
- `connect` 0.1~0.3s + TTFB 高 + 偶发超时 = 握手正常、数据回程被拥塞/丢包限制。
- **高频真因：DNS 是固定 A 记录 → CDN 就近调度归零**。判据三条同时成立：`dig +short <domain> CNAME` 为空 + 两家公共 DNS 返回同一组境外 IP + `ip-api` 显示单一国家。**但这三条只证明现象** → 必须做归零测试：直接查 CDN 自己发放的调度域名，多家公共 DNS 全部返回同一 IP 且与自有域名一致 ⇒ 不是 flattening，迁 DNS 是白折腾；只有调度域名返回更近 IP 才是真 flattening。
- 剩余优化排序：HTTP/3（开了也未必改善延迟 —— 慢的是路不是车）；worker chunk 同源 → 只能从边缘拉（blob 化搬国内 CDN）；别加长 HTML 缓存（会 404 白屏）；备用入口（页面里 CDN → 主域的 JS 跳转有无例外开关）。

### 10. 浏览器测延迟先验出口 IP；协议用 CDP 验

- 浏览器默认继承 shell 的 `HTTP_PROXY`/`HTTPS_PROXY`，关掉系统代理也没用 → 在页面里 `fetch('https://api.ipify.org?format=json')` 确认出口 IP 与 `curl --noproxy '*'` 拿到的边缘 IP 在同一国家/AS，否则数据无效。
- h2/h3 只能读 CDP `Network.responseReceived` 的 `response.protocol`：头 1~2 轮一定是 h2（首次导航才拿 alt-svc），每轮换 query 强制走网络；Windows 自带 curl 常无 HTTP2/HTTP3，别拿它判 h3。
- 「协议优化了但没变快」的归因：h3 省握手轮次，救不了物理 RTT + 边缘排队 → 回去压资源体积 / 加载位置。

### 11. 压缩体检

1. 先定用户真实取资源的 origin：拉线上 `index.html` 读 `<base href>` —— script/link 是相对路径时，base 指向谁就从谁那拉。页面域上配的压缩对 base 指向的另一个域完全不生效。
2. 带压缩头直连探测：`curl -sS --noproxy '*' --ssl-no-revoke -D - -o /dev/null -H 'Accept-Encoding: gzip, br' <url>`，读 `Content-Encoding` 与 `Content-Length`，与本地同名文件原始大小对照。
3. 按体积二分：小的压了、大的没压 = CDN 规则有大小上限。
4. 两个排除：缓存旧副本（加 `?cb=` 复测；首次未命中可能回原文）；头不匹配（分别只带 gzip / 只带 br）。
5. Python 批量探针按 `\n` 切头，别按 `\r\n`（`subprocess.run(text=True)` 已把 `\r\n` 转成 `\n`，按 `\r\n` 切会全判成没压缩）。自检锚点：HTML 必压，若全 NONE 先怀疑解析再怀疑线上。

详见 [cloudbase-cdn-compression-limits](../cloudbase-cdn-compression-limits/SKILL.md)。

## 判据

| 要证明 | 判据 |
|---|---|
| 解析没问题 | 三家公共 DNS 返回一致 IP；只有默认解析器异常 = 本机 fake-ip |
| 链路是本站 | `Server:` 是你期望的那一家（`--noproxy '*'` + `--resolve` 后再看） |
| 用户看到的是哪一跳死的 | 失败时地址栏域名 vs 落地 URL（`curl -L -w '%{url_effective}'`） |
| 浏览器真能打开 | 同一客户端、关代理后实测；不用能通的链路宣布问题不存在 |
| CORS 是病因 | 逐 Origin 的 OPTIONS/GET 响应里无 ACAO 或值与 Origin 不等 |
| worker 同源问题 | `new Worker` 报 SecurityError 且目标站返回 CORS 头也没用 |
| 跨境慢 | 缓存 HIT 时 TTFB 仍 > 0.7s + 边缘为单一境外节点 |
| 压缩生效 | 带 `Accept-Encoding` 请求 2~3 次后 `Content-Encoding` 存在且字节数小于原始 |

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| `remote_ip=127.0.0.1` | 本地代理接管 | `--noproxy '*'`；先验出口 |
| `--resolve` 后拿到的 200 不是站点 | 代理按 Host 转发 | 先 `--noproxy '*'`，再核 `Server:` |
| 整域 `code=000`、schannel 报吊销 | Windows 证书吊销检查离线 | `--ssl-no-revoke`；别报成站点故障 |
| 只有某浏览器/手机打不开 | AAAA 优先且不回退 | 关 IPv6（CF 是 `Network → IPv6`；自行托管删 AAAA） |
| 控制台说 CNAME 异常但站点可用 | 指到了 apex 调度域 | 非故障；按官方值改 |
| 白名单「已放行」但浏览器 CORS 报错 | 只放了 `localhost` 没放 `127.0.0.1`；或命中旧缓存 | 两个变体都放；带新 cachebust 复测 |
| 301 无限循环 | 重定向目标选「跟随请求」 | 选「自定义」显式填 apex |
| 301 被浏览器永久记住 | 用了 301 | 先 302 验通再改 301 |
| 证书没签就对外 | 443 返回默认证书 | 证书 deployed 后再对外 |
| 子域行为异常 | 子域证书/源站 Host 头/调度 CNAME 任一没配 | 看 `Server:` 头分层判定；同 IP 换 Host 打 apex 自证节点 |
| 脚本 `responseStatus=0` | CORS 白名单或 COEP 拦截 | 先逐 Origin 验 ACAO，再谈 COEP |

## 相关

- 连接层通过后的产物问题：[cloudbase-hosting-artifact-diagnostics](../cloudbase-hosting-artifact-diagnostics/SKILL.md)
- 压缩阈值与门禁：[cloudbase-cdn-compression-limits](../cloudbase-cdn-compression-limits/SKILL.md)
- 云配置 API 自动化（域名/证书/规则）：[tencent-cloud-config-automation](../tencent-cloud-config-automation/SKILL.md)
