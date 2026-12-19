---
name: cloudbase-cloud-function-ops
description: Use when 部署或排查 CloudBase 云函数。含创建失败（CLS）、runtime 继承、环境变量被覆盖、日志缺失、node-sdk 读写契约与端到端验收。
license: MIT
tags: [cloudbase, cloud-function, scf, node-sdk, deploy]
---

# CloudBase 云函数运维

适用于 `tcb` / `cloudbase` CLI 管理云函数时的新建、更新、环境变量、日志与可观测性，以及 `@cloudbase/node-sdk` 的读写契约。

## 何时用

- 新建或更新 CloudBase 云函数，部署报 `InvalidParameter.Cls`、`Entryfile did not find`、`Runtime不支持修改`。
- 部署成功但线上功能不生效、静默失败，或者「测试全绿、真环境坏」。
- 每次 `tcb fn deploy` 之后手配环境变量就消失。
- 函数没有运行日志，任何失败都是黑盒。

## 怎么用

### 部署 checklist（顺序不要换）

1. 函数目录放到 `<cwd>/functions/<fn>`（与 `cloudbaserc.json` 同级的包根）。不给 `--dir` 时 CLI 只在这里找，放错位置的报错是 `函数代码打包失败：路径不存在：…/functions/<fn>` 或 `Entryfile did not find`。目录名不同就显式 `--dir <dir>/<fn>`。
2. runtime 必须在**创建时**就正确。CLI 没有 `--runtime`，默认 `Nodejs10.15`；实际生效的是 `cloudbaserc.json` 的 `functions[].runtime`。SCF 不允许事后改 runtime。
3. 新函数先 `fn copy` 一个**已存在且健康**的函数，再 deploy（绕过 CLS 创建坑）。源函数要挑 runtime 已经对的那个。
4. deploy 完成后立刻补敏感环境变量，并数一遍变量个数核对。
5. 调用方（前端 / 另一个函数）重新构建并发布，校验线上产物与本地一致（哈希/字节数）。
6. 端到端冒烟 + 查业务库里的日志集合确认落地（云函数日志很可能根本没有）。
7. 加了定时触发器：先手动 invoke 验扫描、再 invoke 验幂等，最后才 `fn trigger create`。

### 坑 1：新建函数报 CLS 日志集不匹配 → 用 `fn copy` 绕开

症状：

```text
[InvalidParameter.Cls] ClsLogSetId & ClsTopicId not matched
BadCmqMsgError ... failed to write meta
```

或先报 `AuthFailure.UnauthorizedOperation: cls:DescribeTopics`，函数状态停在**创建失败**，之后反复 `deploy` 也救不回来。

根因：官方 CLI 的创建路径读环境里存的默认日志服务（`@cloudbase/cli` 打包产物里搜 `customLogServices`）。若该环境记录的日志集/主题 ID 已失效，创建即失败；`customLogServices` 非空又不会回退到 `logServices[0]`。

30 秒判定「是创建路径坏了还是整个环境坏了」：**拿一个已存在的函数重新 deploy，代码一个字不改**。

- 重部署成功 → 环境健康，只是 create 路径坏了 → 用 `fn copy`，别去控制台乱改环境。
- 重部署也失败 → 才是环境级问题。

```bash
# 复制健康函数拿到日志配置 → 再覆盖代码
tcb fn copy <healthy-fn> <new-fn> -e <envId>
tcb fn deploy <new-fn> --dir functions/<new-fn> -e <envId> --force
tcb fn detail <new-fn> -e <envId>          # 核 runtime / 状态 / 环境变量
```

### 坑 1.1：`fn copy` 会连 runtime 一起继承

报错：`[UpdateFunctionConfiguration] 函数Runtime不支持修改（Nodejs10.15）`。
判定：deploy 报「函数Runtime不支持修改」= 函数实际 runtime 与你以为的不一致，不是配置写错。只能挑 runtime 已合适的源函数复制，并在 `cloudbaserc.json` 填**与源函数完全一致**的值。

```bash
tcb fn list -e <envId>                       # 找 runtime 合适的现有函数
tcb fn copy <fn-with-good-runtime> <new-fn> -e <envId>
tcb fn deploy <new-fn> -e <envId> --force
tcb fn detail <new-fn> -e <envId> | grep -i 运行环境
```

选 runtime 的判据（扫源码语法，不凭印象）：

- `?.`、`??` → Node 14+（`Nodejs10.15` 会直接 SyntaxError）
- `Array.prototype.at`、`structuredClone`、`Object.hasOwn`、`.flatMap`、`Promise.allSettled` → Node 16+

```bash
grep -cE "\.at\(|structuredClone|Object\.hasOwn|\.flatMap|Promise\.allSettled" <fn>/index.js   # 应接近 0
```

本机 `node --check` 不算判据（本机 Node 版本比云函数高）。

### 坑 1.2：删除是异步的，删完立刻 copy 报名称已存在

报错 `[CopyFunction] 复制函数失败：指定的FunctionName已存在`，而上一行刚打印删除成功。

做法：`delete` 后 `sleep 10~12` 再 `copy`；仍报就再等一轮，别去控制台手删。

### 坑 1.3：`invoke --params` 的层级要对上 `main(event)`

函数是 `const payload = event.payload || {}` 时，平铺字段传到 `main` 里的 `payload` 是 `{}`：

```bash
# ❌ 参数没进 payload，业务层报 invalid targetType
npx cloudbase functions:invoke <fn> -e <env> --params '{"action":"comment.list","targetType":"post"}'
# ✅
npx cloudbase functions:invoke <fn> -e <env> --params '{"action":"comment.list","payload":{"targetType":"post"}}'
```

判据：任何「参数校验失败」先核对 invoke 的 JSON 层级与 `main(event)` 的取参路径，再看业务代码（`undefined !== 'post'` 这类报错最常见）。

### 坑 2：`tcb fn deploy` 会用 cloudbaserc 整体覆盖云端环境变量

deploy 以 `cloudbaserc.json` 的 `envVariables` 为准**整体同步**，不在文件里的变量被视为「应删除」。而敏感值绝不能进仓库 → 必然被冲掉；缺凭据分支只 `console.error`，所以从库里看不出异常，功能是静默降级。

排查定式：`tcb fn invoke <fn> --params '{"action":"__probe_unknown__"}'`，返回体里 `reason=missing_credentials` 就是凭据丢了（不是触发器、不是代码）。SCF 没有 env 历史版本可回滚，值丢了只能重新生成。

三种做法，按安全性排序：

```bash
# ① 只想换代码：完全不碰环境变量（首选）
tcb fn code update <fn> -e <envId>
tcb fn detail <fn> -e <envId> | grep -i 环境变量   # 必须与改之前完全一致
```

```js
// ② 要改环境污染时：用 manager SDK 精确写（CLI 没有 --envVariables 参数）
const CloudBase = require('@cloudbase/manager-node');
// 凭据从环境变量组装（字段名按 SDK 文档，值是 camelCase 的两个密钥 + envId），绝不写进脚本
const app = new CloudBase({ ...credsFromEnv(), envId: process.env.TCB_ENV });
// 注意：envVariables 是整体替换，不是 merge → 先读全量旧值再合并写回
const detail = await app.functions.getFunctionDetail('<fn>');
await app.functions.updateFunctionConfig({ name: '<fn>', envVariables: { ...existing, NEW_KEY: value } });
```

```bash
# ③ 最后手段：临时写进 cloudbaserc → deploy → 立即恢复原文件 → git status 干净
```

铁规：**清空 cloudbaserc 的 `envVariables: {}` 与 deploy 不要连着做**。`{}` 的语义是「部署后为空」，不是「保持线上原样」。顺序二选一：先 `code update` 再注变量；或 `deploy` 后立刻回注并数个数。

验收（必做，不靠印象）：

```bash
tcb fn detail <fn> -e <envId> | grep -i 环境变量   # 数个数 == 预期；少一个就是又被冲了
```

### 坑 3：没绑日志集 = 完全没有运行日志 → 可观测性落到业务库

症状：`tcb fn log` 提示「当前版本不支持更多日志检索」；`GetFunctionLogs` 返回空。

根因：函数的 `ClsLogSetId` 为空（与坑 1 同源）→ SCF 不往日志服务落记录。

正确做法是**把失败原因写进业务库**，不依赖云函数日志：

- 每个 skip / fail 分支写一条 `{ status, stage, reason, attempts, createdAt }`。
- `_id` 用通知 ID / 事件键派生 → 幂等，重复执行只更新不重复插入。
- `duplicate` 这类 skip 不许覆盖已有的 `sent` 状态。
- 排障顺序：先看库里有没有记录 → 有 = 逻辑走到了，看 `reason`；**一行都没有 = 请求根本没到云端**（问题在调用方）。

这条是唯一能在「日志全黑」时把怀疑面从云函数逻辑切到客户端调用的手段。

### 坑 4：临时凭据初始化 node-sdk 用 `sessionToken`

```js
const CloudBase = require('@cloudbase/node-sdk');
const app = CloudBase.init({
  ...mapCredential(cred),        // 把 auth.json 里的 3 个临时字段映射成 SDK 的字段名
  sessionToken: cred.tmpToken,   // 第三个字段必须叫 sessionToken
  env: '<envId>',
});
```

凭据来自 CLI 登录后的 `~/.config/.cloudbase/auth.json` 的 `credential.tmp*`（两个密钥 + 一个临时 token）。写成 `token` 的报错是 `secret id error` —— 看着像 key 错，其实是字段名错。临时凭据约 2 小时过期，报 `expire` / `SIGN_PARAM_INVALID` 时先跑一次只读 CLI（`tcb env list`）刷新，再改查询。

### 坑 5：CLI 能力缺口 → 自己签 TC3 直调 API

`tcb` 2.x 覆盖不全：触发器、监控指标、部分日志 API、**建集合**。缺能力时不要停在「CLI 不支持」：

- 建集合 = 控制台或 `@cloudbase/node-sdk` 的 `db.createCollection(name)`（`cloudbase db` 只管数据模型 schema）。
- 其他接口用 TC3-HMAC-SHA256 签名直调 `scf` / `cls` / `monitor` 等（签名步骤与临时 token 头别手猜，按官方 SDK 示例）。

### 坑 6：定时触发器的两个必踩点

`tcb fn trigger create` 只接受函数名，没有 `--name` / `--type` / `--config`：

```bash
tcb fn trigger create <fn> -e <envId>
tcb fn trigger delete <fn> <triggerName> -e <envId>
```

```json
{ "name": "<fn>", "triggers": [
    { "name": "<fn>-sweep", "type": "timer", "config": "0 * * * * * *" }
] }
```

- `config` 是 **7 段 cron**（秒 分 时 日 月 周 年），`0 * * * * * *` = 每分钟第 0 秒。
- `tcb fn deploy` 不会自动建触发器，必须部署后单独 create。
- 上线顺序：① deploy → ② 回注敏感 env 并数条数 → ③ invoke 验扫描模式 → ④ 再 invoke 验幂等（必须 `sent=0`）→ ⑤ 都过了才 create。
- 反例：部署完顺手建触发器 → 第一次扫描把此前已发送的邮件全重发。
- 止损动作是**第一时 `tcb fn trigger delete`**，不是改代码。

「必须送达」类副作用的兜底形态 = 双通道：客户端即时触发 + 定时扫描补发，共用同一个幂等键。扫描要两道闸：批量读幂等表，`status=sent` 直接跳过；写前先 `get`，读到 `sent` 返回 `false`（裸 `set()` 会覆盖已 `sent` 记录）。

### 坑 7：`@cloudbase/node-sdk` 写入 API 不接受 `{data: ...}` 包装

| API | 正确写法 | 错误写法 `{data: ...}` 的真实结果 |
|---|---|---|
| `add` | `add(doc)` | 写出一条空文档（只有 `_id`） |
| `set` | `set(doc)` | 写成 `{_id, data: {...}}`，业务字段被塞进 `data` 子对象 |
| `update` | `update(doc)` | 写进嵌套 `data`，原字段一动不动（计数永不加） |

三者都不抛错、不警告。后果：评论变空文档（前端显示空白）、账本变嵌套（第二次 `get()` 读不到 `targetType` → 幂等失效）、计数永不动。

为什么测试拦不住：mock 照抄了错误契约（`async add({ data })` 会把 `data` 拆开当业务数据），于是写错全绿、写对反而红。mock 要对齐真实契约并加守卫：

```ts
function unwrapContract(payload: any, api: string) {
  if (payload && typeof payload === 'object' && Object.keys(payload).length === 1 && 'data' in payload) {
    throw new Error('CONTRACT VIOLATION: node-sdk ' + api + '(doc) 不接受 { data: ... } 包装');
  }
  return payload;
}
```

验收两条都要：静态 `grep -rn "\.\(add\|set\|update\)({\s*data:" <dir> --include=*.js` 为 0；动态必须真环境 invoke 并**把文档 `get()` 回来看字段**，不看 `ok:true`。

### 坑 8：读侧形状 —— `doc(id).get()` 返回 `{ data: [ ... ] }`（数组）

`collection().where().get()` 和 `doc(id).get()` 都返回 `{ data: [...] }`。按对象取 `.data._id` 永远 `undefined` → 每个按 id 的操作都报「目标不存在」。

```js
const list = existing && existing.data;
const row = Array.isArray(list) ? list[0] : list;
if (!row || !row._id) throw new Error('TARGET_NOT_FOUND');
```

更进一步：对**不存在**的文档 `doc(id).get()` 返回 `{data: []}` 且**不抛错**，`if (!existing.data)` 是 truthy 假 → 「不存在」被判成「已存在」→ 幂等逻辑永不创建，巡检类任务「什么都没建却把源数据标成已处理」。

```js
function docExists(result) {
  return Boolean(result && Array.isArray(result.data) && result.data.length > 0);
}
```

判据：任何 `TARGET_NOT_FOUND` / `NOT_FOUND` 类业务错误，先在一行里打形状（`Array.isArray(existing.data)`），再看业务；fake db 也要对缺失文档返回 `{ data: [] }`。

### 坑 9：`update()` 是深合并，`set()` 带 `_id` 会被拒

- `doc(id).update({ detail: merged })` 是**深合并**：新 key 写进去了，旧 key 原封不动留着（不报错）。整字段替换用 `command.set({ zh, en })`，删字段用 `command.remove()`。
- `doc(id).set(payload)` 的 payload 带 `_id` → 返回 `不能更新_id的值`。set 前解构掉：`const { _id, ...docPayload } = next;`。改完立刻 `grep -n '\.set(' <fn>/index.js` 逐处判定（「只修被点名的那一处」会让下一条路径 100% 失效）。
- `set()` 是**全量覆盖**：只产出它认识的字段 → 导入元数据这类字段被静默抹掉。要保留就把已有文档合进来（去掉 `_id`/`_openid`）。
- `aggregate().end()` 默认只返回 20 条（`get()` 上限 100）→ 聚合必须显式 `.limit(10000)`，`count()` 才是真值。

数据迁移四步：全量备份 → 整字段 `command.set()` → 复验 `Object.keys` 与目标契约逐项比对 → 不符就重跑（别「再 update 一次补一下」）。成功日志只证明写动作发出去了，不证明结果形状对。

### 坑 10：`uploadFile` 是实例方法，不是模块方法

```js
require('@cloudbase/node-sdk').uploadFile   // undefined
cloud.init({...}).uploadFile                // function
```

反例：守卫写成 `if (typeof ctx.cloud.uploadFile !== 'function') throw new Error('IMAGE_UPLOAD_UNAVAILABLE')` —— 把「API 用错」包装成业务错误码，排查方向直接带去查环境配置。正确是 `ctx.app.uploadFile({ cloudPath, fileContent })`。

判据：任何 `*_UNAVAILABLE` / `not supported` 类错误，先核方法挂在哪个对象上：`node-sdk` 的 `init()` 返回值才是客户端（`uploadFile` / `getTempFileURL` / `deleteFile` / `callFunction` / `database`）。

### 坑 11：调用另一个云函数时，白名单外的字段被静默丢弃

被调方常这样取参：`const keys = ['title', 'content']; ... typeof value !== 'string' → continue`。方案里写「一次调用传 `{fields:{title,summary}}`」，而 `summary` 不在白名单里 → 永远不翻译，接口照样返 ok。

```bash
grep -n "const keys\|allowedFields\|Object.keys(payload)\|payload\[" <callee>/index.js | head
```

判据：调用方用「按字段并行调用」而不是指望一次打包；BDD 逐字段断言产出（只断言 `ok:true` 抓不到缺失）。

### 坑 12：别用 envId 字符串猜环境

`process.env.TCB_ENV_ID?.includes('local')` 在生产 envId 字面含 `local` 时恒真 → 读到一个不存在的 `_local` 集合，返回成功但什么都没做（静默全挂）。正确是显式配置：`const dbEnv = process.env.DB_ENV || 'prod';`，本地用后缀隔离也要由**调用方显式传**（`collectionSuffix`），云函数无脑拼。

## 判据

| 要证明 | 判据（可执行） |
|---|---|
| 函数已创建且配置对 | `tcb fn detail <fn> -e <envId>` 的 runtime / 状态 / 环境变量个数与预期一致 |
| 代码已上新 | 新代码要求的 env 还没注入时，invoke 返回自定义配置类错误（如 `MISSING_API_KEY`）——这是「新代码已上线」的正确中间态 |
| 依赖装好了 | 返回体里有你自己的业务字段；出现 `Cannot find module` 就是没装（`code update` 不装依赖，要连 `node_modules` 一起传） |
| 参数真的传进去了 | 返回体的 `reason` 是业务原因而不是 `invalid targetType` / `undefined` |
| 写入契约对 | 再 `get()` 回来看文档字段齐全，不是只看 `ok:true` |
| 环境变量没被冲 | deploy / `code update` 前后 `tcb fn detail \| grep 环境变量` 个数相等 |
| 代码里没有明文密钥 | `git status` 干净 + `grep -c <凭据值> <配置路径>` 为 0 |

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 创建函数报 CLS 不匹配 | 环境的日志服务记录失效，CLI 创建路径硬用 `customLogServices[0]` | `fn copy` 一个健康函数再 deploy |
| `Runtime不支持修改` | 复制来的函数 runtime 是旧版 | 挑 runtime 已合适的源函数；runtime 创建后不可改 |
| `--dir` 传父目录报 Entryfile | 打包整目录，根下没有 index.js | `--dir` 指到函数目录本身 |
| `FetchError: socket hang up` | 本机代理拦截了腾讯云 API | 命令前 `unset HTTPS_PROXY HTTP_PROXY https_proxy http_proxy` |
| 部署后功能全挂、代码没错 | `envVariables` 被 cloudbaserc 覆盖成空 | 先 `code update`，再单独注 env；清空与 deploy 不要连着做 |
| 测试全绿、线上空文档 | mock 照抄了错误的 SDK 契约 | mock 对齐真实契约 + 加 `CONTRACT VIOLATION` 守卫 |
| 按 id 操作全报「目标不存在」 | `doc(id).get()` 的 `data` 是数组 | `Array.isArray(data) ? data[0] : data`，并把 mock 改回数组 |
| 删完立刻 copy 报已存在 | 删除是异步的 | `sleep 10~12` 再 copy |
| 定时任务重复发信 | 先建触发器再验幂等 | 先 invoke 验扫描与幂等，最后 create；止损是先 delete 触发器 |
| 改完一处又炸另一处 | 同类调用点没一次改完 | 改后 `grep` 全部同类调用点逐处判定 |

## 相关

- 部署踩坑清单与端到端验收：[cloudbase-function-deploy-pitfalls](../cloudbase-function-deploy-pitfalls/SKILL.md)
- 发布后线上产物异常：[cloudbase-hosting-artifact-diagnostics](../cloudbase-hosting-artifact-diagnostics/SKILL.md)
