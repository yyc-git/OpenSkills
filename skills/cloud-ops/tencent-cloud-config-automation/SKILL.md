---
name: tencent-cloud-config-automation
description: Use when 用云 API 改 CloudBase / EdgeOne 配置（ACL、安全域名、加速域名、证书、缓存刷新、规则引擎）。含服务开通探测、调用形状、域名接入时序与验证纪律。
license: MIT
tags: [cloudbase, edgeone, tencent-cloud, api, automation]
---

# 腾讯云配置自动化（CloudBase + EdgeOne）

控制台上「点 5 步」的活，基本都能用仓库里现成的凭据跑 API 完成。「安全规则只能控制台设」「加速域名只能控制台加」这类说法已经过时，别拿它当理由让用户手点。

## 何时用

- 要批量/可复现地改集合 ACL、WEB 安全域名、加速域名、证书、缓存策略。
- 要给站点加媒体上传 / 播放能力，需要先确认桶、临时密钥、CORS 怎么配。
- 控制台操作找不到入口，或想验证「某个云服务到底开通了没有」。
- 改完配置要证明真的生效（读回而非看接口返回 OK）。

## 怎么用

### 0. 去哪张表查

| 要改的东西 | 入口 |
|---|---|
| 集合存在 / 安全规则（ACL） | `manager-node` → `commonService('tcb').call` |
| WEB 安全域名（js-sdk 匿名鉴权白名单） | 同上：`DescribeAuthDomains` / `CreateAuthDomain` |
| 静态托管上传 | `npx tcb hosting deploy <dir> <path> -e <envId>` |
| 云存储大文件上传（分片直传） | STS `GetFederationToken` 限前缀临时密钥 + 对象存储分片 API |
| 桶 ACL / 桶 CORS / 播放域 | 对象存储 `getBucketAcl` / `getBucketCors`；播放走平台 CDN 域 |
| 云函数部署/日志 | `npx tcb fn deploy`（见 [cloudbase-cloud-function-ops](../cloudbase-cloud-function-ops/SKILL.md)） |
| EdgeOne 站点 / 加速域名 / 规则 / 证书 | TEO `teo.tencentcloudapi.com` v2022-09-01，TC3 直签 |
| 数据搬迁（本地集合 → 生产） | `@cloudbase/node-sdk`（注意 `sessionToken` 而非 `token`） |

> 下文的 `tc3-call` / `cloudbase-call` / `teo-call` 都指一个几十行的薄封装（读环境变量里的凭据 + 签名 + 打印响应），本 skill 不附带脚本，按官方 SDK 示例自己封一个即可。

### 0.5 出方案前先探「这个云服务到底开通了吗」

选型类问题不要凭印象回答：同一账号上不同产品的开通状态差别很大。任意产品 API 都可探（未开通 → `Response.Error.Code = ServiceNotExist`）：

```bash
# 用官方 SDK 或 TC3 直签调一个只读 Action，看是否 ServiceNotExist
node tc3-call.cjs tc3 vod vod.tencentcloudapi.com DescribeSubAppIds 2018-07-17 '{}'
node tc3-call.cjs tc3 sts sts.tencentcloudapi.com GetCallerIdentity 2018-08-13 '{}'
```

判据：

- `ServiceNotExist` = **该产品没开通**（不是没权限、不是参数错）→ 方案里写明「需要先开通」或换已开通的同类服务。
- `GetCallerIdentity` 能返回 `Type:Root` + `AccountId` = 凭据是主账号，权限面最广，未开通基本就是真没开通。
- 桶清单能返回平台托管桶 = 站内已有上传链路可直接复用同一桶，不必新建。

探测结果要回流到需求确认：凡「加视频 / 加存储 / 加 CDN」这类涉及云资源的 feat，开工前必须钉死三件 —— ① 用哪个**已开通**的服务（不为「看起来专业」新开产品）；② 成本口径与上限（存储 + 流量怎么算、单文件上限多少）；③ 验收环境（默认**线上为准**，本地只算开发自测）。

### 0.6 云存储链路：设计前先实测三条

1. **桶 ACL 私有 ≠ 播放不了**。桶 `ACL=private` 时对象存储直链匿名 403；但平台 CDN 域匿名可读 200，且支持 `Range`（206 + `content-range`）、尊重对象上的 `Cache-Control`。→ 播放 URL 用 CDN 域；「桶是 private」只能推出「直链不可用」，**推不出**「必须每次签临时 URL」。
2. **浏览器直传必须补桶 CORS，且只能「合并」不能「替换」**。桶 CORS 默认只放行云厂商自家来源，不含你的站点域名。`putBucketCors` 是**整体替换**（不是增量），只传自己那条规则会把控制台/预览域的既有规则一起删掉 → 一律「`getBucketCors` 读全量 → 只往匹配的规则里追加 origins → 写回」，写完再 `getBucketCors` 把**全部 origins 平铺打印**核对（旧来源与新站点域都在才算成功，只看规则条数会被骗）。补的形态：`AllowedOrigins` 含站点域 + `http://localhost:<dev端口>`，`AllowedMethods: PUT,GET,HEAD`，`ExposeHeaders: ETag`。
3. **临时密钥要「最小权限 + 负向验证」**。`sts GetFederationToken` 的 policy 只授目标前缀的 PutObject / InitiateMultipartUpload / UploadPart / CompleteMultipartUpload / AbortMultipartUpload / GetObject，有效期 ≤30min。验完**必须再做一次越权写测试**（往桶里别的已有前缀写一个小对象，必须 403）：正向 200 只证明「能授出去」，负向 403 才证明「权限真收紧了」。

配套铁律：

- **探针不要手写对象存储/TC3 签名**（手写会反复 `SignatureDoesNotMatch`，一次失败看不出真因）→ 用官方 SDK，装到 scratch 目录，别往仓库加依赖，探完即弃。
- **临时密钥请求必须带 session token 头**（SDK 传 `SecurityToken`）。漏了会报 `InvalidAccessKeyId`（"The Access Key Id you provided does not exist"），看着像密钥写错，实际是没带 token。
- **判「云函数有没有部署」不要看 SCF 的 `ListFunctions`**（CloudBase 环境的函数不在那个列表里）→ 用 `npx --no-install tcb fn list -e <envId>`。任何写接口返回 OK 都不算数，`tcb fn detail` 读回才算。
- **写 STS 联邦 policy 时必须同时给 `name/cos:ListMultipartUploads` / `ListParts`**：分片上传第一步就发 `GET /?uploads`（列未完成分片），少这两条 → 403，分片一个字节都发不出去。另两个同族致命点：① policy 的 `version` 必须是 `'2.0'`（照抄别的云厂商的 `'2012-10-17'` 报 `StrategyInvalid`）；② 云函数手写 TC3 时漏 `require('https')` → 线上只返 `https is not defined`。这三种错单测（云函数被 mock）+ 类型检查都测不出，只能靠线上真跑。

### 0.7 云函数调云 API 的凭据与授权

凭据按**安全度从高到低**取，全缺才抛错：

1. **运行时角色临时密钥（首选，零配置零落库）**：SCF 运行时注入一组以 `TENCENTCLOUD_` 开头的环境变量（临时密钥三件套：id / key / session token，变量名以官方文档为准）。临时密钥必须带 token，TC3 用 `X-TC-Token` 头。函数跑在 `cloudbaserc.json` 的 `functions[].role` 指定角色下 → 给那个角色加权限即可，仓库与函数配置里都不出现密钥。
2. 回落环境变量（密钥落进函数配置，泄露面更大）。注入前先 `tcb fn detail <fn> -e <envId>` 读出已有变量，合并写回 —— deploy 会整体覆盖 env，把后台密码/token 签名密钥冲掉 = 登录直接挂。
3. 全缺 → `throw new Error('..._UNCONFIGURED')`，**禁止静默降级**成空密钥或跳过鉴权。

CAM 授权三处实测边界：

```js
// 1) 策略文档：action 名的合法写法与「桶 policy」不同
{ version: '2.0', statement: [
  { effect: 'allow', action: ['sts:*'], resource: ['*'] },   // 写成具体 action 名可能 ActionNotExist
  { effect: 'allow',
    action: ['cos:PutObject', 'cos:InitiateMultipartUpload', 'cos:UploadPart',
             'cos:CompleteMultipartUpload', 'cos:AbortMultipartUpload',
             'cos:GetObject', 'cos:HeadObject', 'cos:DeleteObject'],
    resource: ['qcs::cos:<region>:uid/<appid>:<bucket>/<prefix>/*'] },   // 不带 name/ 前缀
] }
// 2) 附加：PolicyId 必须是 number，参数名是 AttachRoleName
await cam.AttachRolePolicy({ AttachRoleName: '<SCF_ROLE_NAME>', PolicyId: Number(policyId) });
// 3) CreatePolicy 后立刻按名字 ListPolicies 可能查不到 → 直接用 CreatePolicy 返回的 PolicyId
```

CLI 的两处能力空白：`tcb fn config update` 没有 `--envVariables`；`tcb db` 只有数据模型（`list/pull/push`），没有建集合（用 `manager-node` 的 `database().createCollection(name)`；`listCollections()` 返回 `{RequestId, Pager, Collections}`，**不是数组**，直接 `.map` 会 TypeError）。

### 1. 凭据从哪来（不要打印）

- CloudBase：CLI 登录后的 `~/.config/.cloudbase/auth.json` 的 `credential` 字段；或环境变量。
- EdgeOne 走**同一个**账号的密钥（TEO 与 tcb 同账号即可）。
- 打印/回显里一律 `[REDACTED]`，脚本只回响应体；密钥值不进仓库、不进日志、不进报告。

```js
// 读法示意：永远从环境或 auth.json 读，不写死
const cred = process.env.TCB_SID
  ? { id: process.env.TCB_SID, key: process.env.TCB_SKEY }
  : JSON.parse(fs.readFileSync(process.env.HOME + '/.config/.cloudbase/auth.json', 'utf8')).credential;
```

### 2. manager-node 的正确调用形状

```js
const mgr = require('@cloudbase/manager-node');
const app = mgr({ ...credsFromEnv(), envId: process.env.TCB_ENV });
const res = await app.commonService('tcb').call({
  Action: 'ModifyDatabaseACL',
  Param: { CollectionName: '<collection>', AclTag: 'READONLY' },   // 必须包在 Param 里
});
```

要点：`Param` 必填，平铺参数直接无效；`flexdb` 服务上 `InvalidAction` 是发错了服务；ACL 四种取值（`PRIVATE` / `READONLY` / `CUSTOM` / 默认）语义先读文档再改。`manager-node` 用 `token` 字段，`node-sdk` 用 `sessionToken`，别混。

### 3. EdgeOne TEO 直签

```bash
node teo-call.cjs DescribeZones '{}'
node teo-call.cjs CreateZone '{"ZoneName":"<your-domain>","Type":"partial","Area":"overseas"}'
```

七条硬事实：

1. **未备案域名**只能 `Type:'partial' + Area:'overseas'`（全球不含中国大陆）。
2. **新建 zone 在归属验证前不能建加速域名**（会报 zone 状态不合法）→ 先 `CreateZone` 拿验证串，等 DNS TXT/NS 生效后再建。
3. **免费套餐「自定义源站组」配额常常是 0** → 直接 `OriginType:'IP_DOMAIN'` 直连源站域名。
4. **判 zone 能不能用看 `ActiveStatus` / `CnameStatus`，不看 `Status`**：已接好的站 `Status=pending` 但 `ActiveStatus=active`。且激活期间 `<zone>.eo.dnse0.com` 不解析 → 整条 DNS 链路 ENOTFOUND，看起来像「用户 DNS 配错了」，实际是还在开通，别让他回去改记录。
5. **一个账号只有「套餐站点名额」这么多域名**：`DescribePlans` 看 `Bindable`，`DescribeAvailablePlans` 看 `SiteNumber`。名额占满时 `BindZoneToPlan` 报 `LimitExceeded` —— 没有技术绕法，只能再买套餐。
6. **`Price` 单位是「分」**：`Price: 990` = ¥9.90/月，不是 990 元。涉及花钱的外部数值，先确认单位再开口。
7. 同名三档同价：`personal`（全球不含大陆）/ `personal_cm`（含大陆，需备案）/ `personal_global`。未备案只能选不含大陆那档。

### 4. 域名接入标准时序（域名级序列一次过）

**归属验证与证书验证都是「每个加速域名一份」**，apex + www = 两套 TXT + 两套 `_dnsauth` CNAME。**一轮把 4 条记录全给用户**，别挤牙膏。

```text
CreateZone → 轮询 ActiveStatus 直到 active
  → CreateAccelerationDomain(apex, OriginInfo.HostHeader = 源站域名)
  → CreateAccelerationDomain(www, 同上)
  → 逐域名读回 OwnershipVerification → 【用户动作】每个域名一条 TXT
  → 证书签发（见 §5.5）→ 【用户动作】每个域名一条 CNAME `_dnsauth`
  → 轮询 DescribeDefaultCertificates / DescribeAccelerationDomains 到 deployed
  → ModifyHostsCertificate（Mode:'eofreecert', Hosts）  ← 关键，见 §5.5
  → CreateL7AccRules（不带 RulePriority）
  → curl 验证
```

DNS 这一步只有用户能做（没域名商凭据时），但**其余全部自动化**；给用户的清单必须精确到「类型/主机记录/记录值」三列，并提醒 `@` 上已有 MX 时 CNAME 会冲突。每加完一批就自己 `dns.resolveTxt` / `dns.resolveCname` 复核，别只信「加了」。

### 5. 症状 → 根因速查

| 症状 | 根因 | 处置 |
|---|---|---|
| HTTPS 握手失败 / 证书一直 `applying` | 走了「先申请免费证书再挂载」这条死路 | 直接 `ModifyHostsCertificate({Mode:'eofreecert', Hosts})` |
| 控制台弹「CNAME 配置异常」但站点可用 | www 的 CNAME 指到了 apex 的调度域名（都能工作） | 不是故障；按官方值改更干净 |
| 集合里明明有 1 条，前端读空且不报错 | ACL = `PRIVATE`，匿名读被静默过滤成 `[]` | 改 `READONLY` / `CUSTOM read:true` |
| ACL 修好后页面报 `Cannot read properties of undefined (reading 'map')` | 字段漂移（库里字段名与代码不一致） | 以代码/类型为准改数据 |
| 域名下 js-sdk 鉴权失败 / CORS | WEB 安全域名没加该域名 | `CreateAuthDomain {Domains:['a.cn','www.a.cn']}`（**字符串数组**） |
| `doc(id).set(row)` 报「不能更新 _id 的值」 | payload 带了 `_id` / `_openid` | `toPayload()` 剥掉再 set |
| 初始化报 `token` 字段不认 | node-sdk 要 `sessionToken`，manager-node 要 `token` | 按 SDK 分开写 |
| 控制台两个域名都显示待验证归属权 | 归属验证是逐加速域名的（www 有独立 TXT） | 逐域名读 `OwnershipVerification`，每个域名的 TXT 一次全给 |
| `ApplyFreeCertificate` → `MissingParameter VerificationMethod` | 该参数必填，取值只有 `http_challenge` / `dns_challenge` | 用 `dns_challenge` |
| `CreateL7AccRules` → `rule priority not allowed to set` | 这个 API 不接受 `RulePriority` | 删掉该字段，只留 `RuleName/Status/Branches` |
| 域名能解析但访问 502（`Content-Length: 0`） | 加速域名的 `OriginDetail.HostHeader` 仍是加速域名自己，回源 Host 不被源站认 | `ModifyAccelerationDomain` 把 `HostHeader` 改成源站域名；域名 `DomainStatus=process` 时会拒绝改，所以建域名那一刻就要给对 |

### 5.5 证书的正解：`ModifyHostsCertificate({Mode:'eofreecert', Hosts})`

「申请免费证书 → 等 deployed → `ModifyHostsCertificate(ServerCertInfo)`」这条路实测会永久停在 `applying`。一句话正解：

```js
await call('ModifyHostsCertificate', {
  ZoneId, Mode: 'eofreecert', Hosts: ['<domain>', 'www.<domain>'],   // 不要 ServerCertInfo / CertId
});
// 几秒后 DescribeAccelerationDomains 里 Certificate.Mode = 'eofreecert'、List[0].Status = applying → deployed
```

判据：`Certificate.Mode` 必须是 `eofreecert`；`List[0].Status` 必须是 `deployed`。`Mode=disable` / `List=[]` = 根本没挂（此时 curl https 必 TLS 失败，别去查 DNS）。

配套：回源协议顺手改 HTTPS（`OriginProtocol:'HTTPS'`, `HttpOriginPort:443`, `HttpsOriginPort:443`）；别被 `DescribeDefaultCertificates` 误导（它列的是申请过的证书池），看 `DescribeAccelerationDomains[].Certificate` 才知道挂没挂。教训：**先看对照组**（同账号已上线站点的 `Certificate.Mode`），照它的形态调接口，比读文档试参数快一个数量级。

### 5.6 缓存 TTL：站点级 API 只有全局一个开关

`DescribeZoneSetting.CacheConfig` 只有全局 `Cache` / `FollowOrigin` / `NoCache`，`ModifyZoneSetting` 能改，但**没有按路径/按后缀粒度** —— 一开就是全站。后果：固定路径的图片也会被缓存，换图后 10 分钟看不到新图。

- 想只放大 HTML TTL：只能在控制台按文件后缀设，API 侧做不到。
- 规则引擎的 `Cache` 动作 `CacheParameters` 在当前 API 版本不认任何字段（全部 `UnknownParameter`），别在这上面继续试。
- 改之前先问「有没有唯一路径的静态资源」。有就别开全局 TTL；开了就**当轮回滚**。
- 观察口径：响应头 `age` 只反映 CDN 命中时长，`cache-control` 仍显示源站给的 `max-age` —— 不能用 `cache-control` 判断边缘自己设没设 TTL。

### 5.7 规则引擎条件语法的真实边界

| 想表达 | 写成 | 结果 |
|---|---|---|
| 否定正则 | `A matches '^/x/[^/]+$' and not A matches '^/x/(a|b)$'` | 唯一可用形状 |
| 否定列表 | `A and not ${x} in ['a','b']` | 可用（`not` 后**不加括号**） |
| `not (A in [...])` / `!=` / `eq` / `contains` / 括号包裹 | — | 全部 `ConfigConditionSyntaxError` |
| 动作 `UpstreamURLRewrite` | `Action:'addPrefix'` / `Action:'replace'` | 可用 |
| 同上 | `Action:'regex'` / `'custom'` | `ConfigParamValidateErrors` |

**正则长度硬上限 ≈ 1024 字符**（实测 140 个 slug/1021 字符 OK、141 个/1029 报 `ErrInvalidConditionValueTooLongRegular`）→ 任何「枚举 N 个 URL」的白名单/黑名单都撑不过约 100 条。另两条封死「404 才兜底」：`ErrorPage` 动作参数不认、`Cache` 动作全参数不认。

### 5.8 发布完必须刷边缘缓存

症状：发布脚本全绿，但裸域 `index.html` 仍引用旧 `main.<hash>.js`，响应头 `EO-Cache-Status: HIT` + `Age: 1762`。

```bash
curl -sI https://<domain>/index.html | grep -iE 'EO-Cache-Status|^Age|Cache-Control'
node teo-call.cjs CreatePurgeTask '{"ZoneId":"<zone>","Type":"purge_url","Targets":["https://<domain>/","https://<domain>/index.html"]}'
# → { RequestId, FailedList: [], JobId: "..." }   FailedList 非空 = 部分 URL 未提交
```

- 刷新脚本默认 dry-run（写外部状态的脚本都必须这样），`--confirm` 才真刷；凭据取环境变量，不回显。
- 只刷入口页：chunk 名带 hash，新 chunk 天然无旧缓存。
- 轮询完成度：`DescribePurgeTasks` **不接受 `JobId`** 也**不接受 `Type`**，只给 ZoneId 又报参数缺失 → 唯一可行形 `{ZoneId, StartTime, EndTime, Limit}` 再自己按 JobId 匹配；任务状态返回是**小写** `success`。
- 刷新后判据三条全中：裸域 index 指向本次新 hash；`EO-Cache-Status: MISS` 或 `Age: 0`；新主包字节数与本地一致。

### 5.9 CDN 智能压缩：默认 2MB 上限

默认只覆盖 256B~2MB，超过就裸传。铁律：查压缩必须查**直连域**且请求带 `-H 'Accept-Encoding: gzip, br'`；见到「大文件不压」先做尺寸矩阵 + 强制回源；不备案时唯一解 = 让产物原始字节 < 2MB（拆包）。详见 [cloudbase-cdn-compression-limits](../cloudbase-cdn-compression-limits/SKILL.md)。

## 判据

### 先核实前提，再报「需要你手动」

- 说「你去控制台点 X」之前，先证明那个对象在你账号里（域名列表能列到 / 有自定义域名 / 桶能 `HeadBucket`）。查不到就把「为什么查不到」一并汇报。
- 说「做不到」之前，把同一信息的另一个入口试过（站点级 setting ↔ 规则引擎 ↔ CLI ↔ manager-node 四层）。
- 数字类（价格 / 配额 / 流量）先确认单位再开口。

### 写接口返回成功 ≠ 生效

每步改完都**读回**：

```bash
node cloudbase-call.cjs DescribeAuthDomains '{}'
node teo-call.cjs DescribeAccelerationDomains '{"ZoneId":"<zone>","Limit":10}'
```

数据类改动读回 count + 抽样 content；DNS 类改动 `curl -I https://<domain>/<path>` 看 200 且无 `Location`。

- **HTTPS 卡在 `applying` 时，先用 HTTP 证明链路通再谈证书**：`curl -sS -o /dev/null -D - http://<domain>/` 返回 200 + 无 `Location` = 回源重写/域名/规则全对，剩下只是证书。汇报时把两件事分开写。
- **等异步开通（zone 激活 / 证书签发）别用前台循环死等**：写成轮询脚本后台跑（每 45s 查一次、激活即退出），期间继续干别的。
- 探针脚本一律基于官方 SDK 不手写签名；COS 对象级操作（CORS/ACL/分片/PUT）用官方 SDK 装到 scratch 跑。
- 多行 node 逻辑一律写成 `.cjs` 再跑，改完先 `node --check`；bash 下跑 node 遇 `stdin is not a tty` 时追加 `< /dev/null`。

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| `SignatureDoesNotMatch` 反复 | 手写签名（query 进签名、header 排序、拼法差一字节） | 用官方 SDK |
| `InvalidAccessKeyId` | 临时密钥没带 session token 头 | SDK 传 `SecurityToken` |
| 分片上传 403 | STS policy 少 `ListMultipartUploads` / `ListParts` | 补这两条 |
| `StrategyInvalid` | policy `version` 抄成了别家格式 | 用 `'2.0'` |
| `ServiceNotExist` | 产品没开通 | 写明需开通或换服务，别当权限问题查 |
| `ListFunctions` 查不到函数 | CloudBase 函数不在 SCF 列表 | `tcb fn list -e <envId>` |
| 域名 502 | 回源 HostHeader 没设成源站域名 | 建域名时就给对；`process` 状态改不了 |
| 证书永远 applying | 走了申请再挂载的死路 | `ModifyHostsCertificate({Mode:'eofreecert'})` |
| 刷新任务查不到 | 查询接口不认 JobId/Type | 用时间窗 + Limit 再按 JobId 匹配 |
| 规则建不上 | 括号 / `!=` / 正则超长 | 用 `and not` 形状；清单控制在 ~100 条内 |

## 相关

- 集合数据取证（ACL 对比、只读体检）：[cloudbase-collection-data-forensics](../cloudbase-collection-data-forensics/SKILL.md)
- 连接层与域名诊断：[domain-reachability-diagnostics](../domain-reachability-diagnostics/SKILL.md)
- 压缩阈值与门禁：[cloudbase-cdn-compression-limits](../cloudbase-cdn-compression-limits/SKILL.md)
