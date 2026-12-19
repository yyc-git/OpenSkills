---
name: cloudbase-collection-data-forensics
description: Use when 线上 CloudBase 集合数据可疑（崩溃、类型错、没落库、读空）或要做全库体检与统计口径核查。给只读取证、分页扫全与判据校准方法。
license: MIT
tags: [cloudbase, database, forensics, acl, data-audit]
---

# 线上集合数据体检（只读）

触发：前端读库渲染时崩（`getExn: nullableValue should exist`）、字段类型怀疑不对、用户说「已经发布了但没生效」、需要知道「全库到底有几条脏数据」。

## 何时用

- 页面崩溃/白屏，怀疑库里文档字段缺失或类型不对。
- 「提交成功但刷新就没了」「在线人数不对」「统计数字比总数还大」这类数据可疑。
- 前端读空、后台管理端读有；或要核对云端集合与本地集合的差异。
- 要做全库数据体检，并判断哪些「问题」其实是判据误报。

## 怎么用

### 铁律

1. **只读**：只允许 `.where().get()` / `.count()`。`set` / `update` / `remove` 一律禁止 —— 线上写必须用户当次明确授权（「线上数据操作要小心」）。唯一例外：用户当次点名「线上建 `<集合>`」→ 允许 `createCollection` + 净零冒烟（写一条唯一 id 再删掉）。
2. **不猜数据**：用户贴的 JSON 可能只是**UI 预览**。下结论前必须有库里真实读数。
3. **扫全才算数**：单次 `get()` 上限 100 条，不翻页得出的「只有 N 条」是假结论。

### 步骤 1：找一个能匿名登录该环境的页面

本地 dev-server 页面最方便（多数前端包 bundle 已把 SDK 挂在 `window.cloudbase`）。

```js
typeof window.cloudbase   // 'object' / 'function' 直接用；'undefined' 就注入 CDN 脚本后重试
```

```js
const s = document.createElement('script');
s.src = 'https://static.cloudbase.net/cloudbase-js-sdk/2.7.1/cloudbase.full.js';
document.head.appendChild(s);
```

### 步骤 2：类型体检 + 分页全量扫描

```js
(async () => {
  const app = window.cloudbase.init({ env: '<envId>' });
  await app.auth({ persistence: 'local' }).anonymousAuthProvider().signIn();
  const db = app.database();
  const q = { protocolName: '<protocol>' };                       // ← 换过滤条件
  const total = (await db.collection('<coll>').where(q).count()).total;
  const bad = []; let scanned = 0;
  for (let skip = 0; skip <= total; skip += 100) {
    const r = await db.collection('<coll>').where(q).skip(skip).limit(100).get();
    scanned += r.data.length;
    for (const d of r.data) {
      if (typeof d.<field> !== 'number') {                       // ← 换期望类型/判据
        bad.push({ name: d.name, v: d.<field>, t: typeof d.<field>, openid: d._openid, t_: d.lastPublishTime });
      }
    }
    if (r.data.length < 100) break;
  }
  return { total, scanned, bad };
})()
```

**验收判据**：`scanned === total` 才算扫全；不等 = 翻页写错，结论作废。`bad` 为空 → 数据不是元凶，改查代码路径。

### 步骤 3：下结论 / 给处置

按 `bad` 里的 `_openid` + 写入时间判断脏记录是谁、何时写的，再给三选一（**不自己动线上数据**）：控制台手改成正确值 / 删掉该条 / 换新 key 重发。

处置推荐序（能走代码就不动库）：

1. **读端容错**（聚合排除异常日期 / 展示钳位 `min(脏值, 合法上限)`）—— 可逆、顺带防未来同类脏数据。
2. 改单条数据（不可逆，真实原值永久丢失）。
3. 删除。

「自动处理和修复」这种笼统授权不覆盖改库/删库。

## 关键判据

### 1. 类型体检 > 逐条看值

`typeof != 期望类型` 一次筛出全部异常。实战：658 条里唯一 1 条 `characterType` 是字符串（期望数字），其余全正常 —— 一眼排除「批量数据问题」，直接锁定单条历史脏数据。

### 2. `_openid` 决定「能不能改」

安全规则若是「仅创建者可写」，浏览器匿名 uid 一变就**改不动别人建的记录**。最快的验证：换个**新 name** 发一条。能落库 → 写入链路正常，问题只在跨 openid 覆盖；不能落库 → 写入链路/权限有问题。

### 3. UI 显示的版本号 ≠ 落库结果

二次确认页里的 `version` 是算出来的**预览值**，`fileID` 是占位符（形如 `<上传后由云存储返回>`）。

| 用户贴的 JSON 特征 | 结论 |
|---|---|
| `fileID` 是占位符文本 | **预览**，不是库数据 |
| 有真实 `fileID: "cloud://..."` + `_id` + `_openid` | 是库数据 |

所以「发布成功：xxx v0.0.2」很可能只是预览页显示的版本号；必须查库比对 `version` / `lastPublishTime` 是否真的变了。

### 4. `doc().set()` 遇 payload 里的 `_id` = 静默不写入

症状：UI 提示「发表成功」、列表里也看得到（本地 state 插了一份），刷新/换设备就没了；计数类冗余字段却照样在涨。

四层链路（逐层读源码定位）：

```text
① UI 组件把整条记录（含 _id）当 payload 传下去
② 后端封装把 payload 原样交给 setData
③ setData → collection.doc(key).set({ ...data, key })
④ SDK：if (data.hasOwnProperty('_id')) return Promise.resolve({ code: 'INVALID_PARAM', message: '不能更新_id的值' })
```

`resolve` 不是 `reject`，且没人检查 `res.code` ⇒ 写失败被完全吞掉；后续 `updateData({ count: _.inc(1) })` 照常执行 ⇒ 计数虚增 + 数据不存在。

10 秒判据：`grep -n "_id" <写入 payload 的组件>` 命中就是嫌疑；再 `grep -n "res.code" <setData 封装>` 看有没有把 code 变成异常。

修法两侧都要：① 写入边界剥离 `delete payload._id`（封装层做，不只依赖调用方）；② `setData` 对 `res && res.code && res.code !== 0` 一律 `reject`。改第 2 条前先 `grep -rn "setData(" <src>` 列出全部调用方，确认 payload 不带 `_id`（否则从静默失败变成抛错中断）。

### 5. 客户端 SDK 能力边界（别凭直觉设计）

| 能力 | 结论 |
|---|---|
| `count()` 能否带 `where()` | 能，`.where(q).count()` → `res.total` |
| `runTransaction` / `startTransaction` | 匿名登录链路返回 `INVALID_ACTION`，不可用。别为「读旧值→写新值→改汇总要原子」设计事务方案 |
| `orderBy` 排序依据 | 只能排落库字段，排不了派生值。要按均分排序必须新增落库字段（如 `ratingAvg`） |
| `doc().set()` 与 `_id` | payload 带 `_id` → resolve `INVALID_PARAM`，静默不写 |

→ 无事务 ⇒ 跨文档「读→写→改汇总」必然有并发窗口。设计上必须留幂等/校准兜底（例：详情页打开时按 key 全量重算、每 session 每 key 只校准一次），并在方案里写成「已知限制」。

新增冗余统计字段后，必须 grep 出**全部写入点**是否都保留它 —— 发布流程若是 `doc(key).set(record)` 全量覆盖而 `record` 不含新字段 ⇒ 每次重新发布都会把统计抹掉。

### 6. 无凭据时：hook 页面 XHR 拿「原样文档」

页面上的 `formatTime` / 派生字段会把原值变形（未来时间戳被渲染成正常时间，读起来像「昨天下午」）。要对账必须拿原始字段。

在**已加载 SDK 的前端页**注入 hook，然后切 SPA 路由触发重新查询（这类页常只 mount 查一次），再读 `window.__reqs`：

```js
window.__reqs = [];
const _o = XMLHttpRequest.prototype.open, _s = XMLHttpRequest.prototype.send;
XMLHttpRequest.prototype.open = function (m, u) { this.__u = u; this.__m = m; return _o.apply(this, arguments); };
XMLHttpRequest.prototype.send = function (b) {
  const self = this;
  this.addEventListener('load', function () { window.__reqs.push({ u: self.__u, m: self.__m, body: b, resp: self.responseText }); });
  return _s.apply(this, arguments);
};
```

优点：零凭据、零部署，拿到的是 SDK 真实返回（含 `_id` / `_openid` / 原始类型）。限制：只覆盖页面正好查过的那部分，**不能代替** `count()` 全量扫描。

### 7. 「最近 N 分钟」过滤挡不住未来时间戳

`where({ lastSeen: _.gte(now - WINDOW) })` 数学上包含未来值。时钟偏快的设备写进未来时间戳后会在这段时间内持续命中 → 用户看到「在线一堆、心跳却是几个小时后」。

10 秒判据：对列表算 `Math.round((ts - Date.now()) / 60000)`，出现**正值** = 时钟偏移或脏数据。

修法：窗口过滤补上界（`ts <= now + 容差`，容差按心跳间隔定，如 60s），超出上界的标「时钟异常」。
区分「设备还在但时钟快」与「设备早已离开、lastSeen 冻结」：隔一段时间再算一次偏移 —— 恒定 = 在线；等量递减 = 已离开。

### 8. 状态字段只写不兜底 = 永久残留

判据：展示端只读布尔（`closed ? 已结束 : 进行中`）而不看 `startAt` 超时，写入端又只在某个分支才置 true ⇒ 崩溃、断网、未进游戏就关页的记录永远停在「进行中」。

排查顺序：① 查清谁写 true、覆盖哪几条退出路径；② 列出没覆盖的路径（关标签 / 崩溃 / 断网 / 切后台 / 从未开始）；③ 修复两侧都要：写侧补齐（`pagehide` + `visibilitychange` 都结算）+ 读侧加超时兜底。

### 9. 复核别人交回的 dump：先打印结构，再分桶

加工过的 dump 常改结构（顶层变成 `{now, presenceCount, presence, session}`，每条文档的 `type` 被剥掉）。按旧字段分桶会得到 `total 0`。

```js
console.log(Array.isArray(d) ? 'ARRAY' : Object.keys(d).join(','));
console.log(JSON.stringify(d.presence[0]).slice(0, 400));
```

统计出 0 条先怀疑字段名/结构，不要下「没有数据」的结论；关键数字必须自己写脚本从 dump 复算。

### 10. 修「口径」类 bug：用真实全量 dump 回放，不是构造 case

```js
const d = require('<fixture>/dump.json');        // {now, presence[], session[]}
assert(onlineAfterFix(d.presence, d.now) === 11);   // 总量
assert(futureCount(d.presence, d.now) === 0);       // 边界：未来时间戳不入在线
```

- **改前必红**：先拿旧判定跑出字面数，再换新判定；数字不变 = 没改到判定。
- 只认数值字面量，`Tests: N passed` 不算验收。
- `now` 必须冻在 dump 里，别用 `Date.now()`。
- 回放夹具必须提交进仓库（放在测试 fixtures 目录，别放 scratch/gitignore 目录），否则干净 checkout 必炸。

### 11. 「前端读空、admin 读有」= 安全规则静默过滤

同一次页面加载里集合 A 读到数据、集合 B 返回**空数组且无报错** → 不是命名/字段问题，是 B 的安全规则没开读。规则不匹配时静默过滤文档、不抛错。

- 1 分钟验证：把该集合规则设 `{"read": true, "write": false}`，刷新页面看是否出现。
- **admin 通道不受 ACL 限制** → 「admin 读到 1 条」证明不了前端能读；对账必须两个视角都看。
- ACL 能用 API 读也能改：manager-node 的 `tcb`(2018-06-08) 服务支持 `DescribeDatabaseACL` / `ModifyDatabaseACL`；`const svc = manager.commonService('tcb')` → `svc.call({ Action: 'DescribeDatabaseACL', Param: { EnvId, CollectionName } })`（**参数必须包在 `Param` 里**）；改规则同形状 + `Param.AclTag`（`PRIVATE` / `READONLY` / `CUSTOM`）与 `Param.Rule`。
- 诊断别猜哪个集合规则错 → 一次 `DescribeDatabaseACL` 全量导出（20 个集合几秒），对比「能读 vs 读空」的集合。
- 改完 ACL 必须立刻复测全站页面：ACL 修好 = 一批此前被 `null` 短路、从未执行过的分支第一次跑起来，会暴露字段漂移类崩溃。判据：`grep` 出该字段的全部消费点，逐个确认库里真有该字段；**改数据不改代码**（以代码/类型为准）。
- 写规则前先问清口径：哪些集合前端只读（`READONLY`）、哪些必须保 `CUSTOM read:true,write:true`、哪些只走云函数（`PRIVATE`）。别一律收紧成 `READONLY`。

### 12. node-sdk 探针通道：临时凭据约 2h 过期

```js
const cred = JSON.parse(require('fs').readFileSync(<home> + '/.config/.cloudbase/auth.json', 'utf8')).credential;
const app = require('@cloudbase/node-sdk').init({ ...mapCredential(cred), sessionToken: cred.tmpToken, env: '<envId>' });
// 全量翻页照上文：skip/limit(1000)，末页 < limit 终止
```

报错含 `expire` / `SIGN_PARAM_INVALID` = 凭据过期（看着像 where/字段写错）→ 先跑一次只读 CLI（`tcb env list`）刷新 auth.json，`Number(credential.tmpExpired) > Date.now()` 再重跑。

### 13. 全库体检：判据先校准再报数

体检脚本每条判据在汇报前过三问，否则一千多个「问题」里九成是假的：

- **年代**：「缺字段」是不是字段引入前的老文档？按时间分日统计缺失分布，集中在字段上线前 = 存量（读端通常已处理）。
- **枚举**：被判「异常值」的取值是不是合法态？先打该字段**全量取值分布**（含「无字段」桶），与写入端分支对照 —— 自己枚举的两个值常漏第四态。
- **设计**：被判「重复」的是不是设计内唯一键？（如 DAU = `<day>-<deviceId>` 每人每天一条，必然重复。）先看一条样本文档的完整键结构再写判据。

**报数格式 = 三层**：真问题（明细 + 规模）、误报类（判据 + 为何不成立）、观察项。三选一没做完，禁止把扫描总数当问题数汇报。

### 14. 主文档冻结：用旁路心跳做时间窗交叉

会话/任务类主文档停在首写（`lastSeen == startAt`）时，用**同设备的旁路心跳**判死活：

```js
// 窗口 = (主文档.startAt, 同设备下一个主文档.startAt)
inWindow = p.lastSeen > s.startAt && p.lastSeen < nextStart;
```

- `inWindow` = 页面在主文档创建后仍活着、旁路写成功而主写没落 → **写入通道问题**（串行链卡死/单 key 堵塞），不是页面死亡。
- 不 `inWindow` = 页面在首写后很快死亡（崩溃/被杀/pagehide 未触发），客户端不可控，别当写入 bug 修。
- 旁路心跳只证明「设备活着」，不证明「页面那个 tab 活着」——结论写「ALIVE 签名」而非「确定卡死」。
- 观测 0 条 ≠ 链没堵：先确认观测代码真的在线上 bundle（grep 特征串），再拿观测数据定性（全 `network request error` 且 0 条 timeout = 请求直接失败而非挂起）。

### 15. 授权后的「删线上记录 + 清对象存储文件」顺序

只读铁律不变：删除/改写必须用户当次明确授权（「可直接把测试数据删掉」这种原话才算）。授权后的安全顺序：

| # | 步骤 | 不可省的理由 |
|---|---|---|
| ① | 查记录并校验名单：只允许点名的固定 key，出现任何意外记录立即中止 | 防误删别人的数据 |
| ② | 逐个 `fileID` 下载到**非 gitignore 的目录** | gitignore 目录删完找不回来；备份要能被 `git status` 看见 |
| ③ | 写 `manifest.json`（`_id/key/name/version/fileID` + 每文件 sha256 + 字节数）+ `README.md`（恢复步骤） | 无 sha256 的备份无法证明备的是当时那份 |
| ④ | 备份完整性校验通过才允许删：文件存在 + 字节数相等 + sha256 全等，任一不符即中止 | 备份残缺时删 = 不可恢复 |
| ⑤ | 默认 dry-run，显式 `--apply` 才写 | 脚本自己先跑一遍给用户看 |
| ⑥ | **先删数据库记录，再删对象存储对象** | 反过来会让记录指向已删文件 |
| ⑦ | 对象删除失败 → 列出孤儿 key 并非 0 退出，**不回滚数据库删除** | 备份还在；回滚会让用户重新看到坏记录 |

删除「运行时依赖的线上记录」前，先把「不依赖它」的兜底发布上线：顺序固定为 `兜底代码上线 → 删数据`。

实现细节：

- `downloadFile()` 返回的 `fileContent` 是 **Buffer**，不是临时文件路径（当路径用会得到 `ENOENT open '{"name":...}'`）。
- `deleteFile()` 的返回形状与 types 声明不一致：`fileList` 实测可能不是数组 → 直接 `.filter` 会在**文件已删成功之后**抛 `TypeError`。删后先归一化：`Array.isArray(r?.fileList) ? r.fileList : Object.values(r?.fileList ?? {})`。
- 幂等靠成功码表：把「文件不存在」与 `SUCCESS` 一起计入成功，否则重复执行会被判失败。
- 出现「记录已删、文件删除报错」时先查是不是文件本就不存在，别急着回滚。
- 删后两端各验一次：`where({...}).count()` 归零 + 逐 key 查询为空；再去消费侧验降级路径（查无记录 → 返回 null 而非崩溃）。

## 判据

| 要证明 | 判据（可执行） |
|---|---|
| 扫全了 | `scanned === total`（`total` 来自 `.where().count()`） |
| 是类型脏数据 | `typeof` 体检命中，且 `bad` 里能定位到写入者/时间 |
| 写入成功 | 刷新/换设备后仍能读到，且字段齐全（不是只看 UI 提示） |
| 修的是判定不是展示 | 旧判定与新判定在同一份 dump 上输出不同数字 |
| 读空是 ACL | 同一次加载里 admin 读有、前端读空且无报错；`DescribeDatabaseACL` 显示 `PRIVATE` |
| 删除可恢复 | manifest 的 sha256/字节数与备份文件逐个相等 |

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 「只有 N 条」 | 单次 `get()` 上限 100 | 循环 `skip/limit` 并断言 `scanned === total` |
| UI 显示有、库里没有 | `set()` 收到 `_id` 静默 resolve 错误 | 写前剥离 `_id`，封装层检查 `res.code` |
| 计数涨了、数据不在 | 同上，后续 `inc` 照常执行 | 同上 |
| 前端读空、无报错 | 安全规则静默过滤 | 全量导出 ACL 对比，改完复测全站 |
| ACL 修好后页面又崩 | 首次执行的分支暴露字段漂移 | 以代码为准改数据 |
| 在线数比总数大 | 窗口过滤没有上界，未来时间戳命中 | 补上界 + 标时钟异常 |
| 提交了但后台看不到 | 集合不存在 / 文档根本没进去 | 先查集合存在 + 有没有那条文档 |
| 统计页「进行中」一堆 | 状态字段只在部分退出路径写 | 写侧补齐 + 读侧超时兜底 |
| 扫描报几百个问题 | 判据没校准（存量/合法枚举/设计内重复） | 三问校准后按三层格式报数 |
| 统计数字比子集还小 | 聚合默认条数上限截断 | 聚合显式 `.limit()`，与 `count()` 对账 |

## 相关

- 云函数写入契约与部署：[cloudbase-cloud-function-ops](../cloudbase-cloud-function-ops/SKILL.md)
- 云配置 API 自动化（ACL / 域名 / 规则）：[tencent-cloud-config-automation](../tencent-cloud-config-automation/SKILL.md)
