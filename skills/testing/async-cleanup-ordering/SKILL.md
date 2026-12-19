---
name: async-cleanup-ordering
description: Use when 对象 / 资源该消失却没消失，或该释放没释放、handler 该注销没注销，而链前半段明明执行了。按形态定位清理点，逐层取证到「真的看不见 / 真的释放」。
license: MIT
tags: [debugging, lifecycle, cleanup, async, resources]
---

# async-cleanup-ordering — 清理动作不能挂在异步边界之后

> 触发：**「该消失的东西没消失 / 该释放的没释放 / handler 该注销没注销」**，而链前半段明明执行了（动画播了、日志打了、状态改了）。
> 也用于：评审时判断「这个清理点位置对不对」。

## 何时用

- 对象视觉残留、资源不释放、监听器重复挂载
- 清理代码明明写了、日志也打了，现场还是没清掉
- 清理修复上线后被「重新创建 / 重新进入」路径打回
- 资源计数只增不减（多轮后崩）
- 评审一个收口 / 销毁 / dispose 的改动

## 核心原理

清理 / 移除动作若挂在**异步边界之后**（`promise.then` / `Event.trigger(...).then` / 回调 / `setTimeout`），它就是**条件执行**的：

- 上游 **reject** → `.then` 被跳过 → 永不清除
- 上游 **hang**（pending 不 settle）→ 永不清除（**JS 内无法恢复**，reject-only 兜底对它完全无效）
- 上游抛错但被吞 → 同样跳过

结果 = **对象永久残留**，且通常**静默**（没有报错、没有日志），只有现场肉眼才看得见。

```ts
// 反例：移除点挂在事件触发之后
return Event.trigger(destroyedEvent, data)
  .then(state => disposeAllData(state, disposeData, name))   // 任一 handler reject/hang → 永不执行

// 反例：把清理塞进错误分支（吞异常 + 只在失败时清）
promise.then(null, () => { cleanup(); return state })

// 反例：清理放 try/finally 包函数体（return 求值后 finally 立即执行，promise 未 settle → 清理早于副作用完成）
try { return asyncWork() } finally { unlock() }
```

**修法（语义要求，不指定实现形状）**：

1. **清理前移到第一个 async 边界之前的同步段** —— 唯一同时覆盖 reject **和** hang 的位置。
2. 若清理本身必须异步（要从队列 / 数据库摘除）：把**同步可完成的部分**（标记失效、从索引摘除、解除注册）前移，异步部分留原链并保证异常可见。
3. **禁止**用 `.then(null, () => {清理})` / `.catch(() => {})` 把异常吞掉换取「至少清了」—— 清理与错误可见要同时成立。
4. **禁止**用「异步开始前的 state 快照」在清理时重建 state（会丢掉此间全部成功写入 = 半删除态 + 资源泄漏）。清理必须作用于**当前最新 state**。
5. 幂等守卫口诀：**置位要同步、解锁要全路径、复位不能挂在成败上**。

## 怎么用：形态清单（先按症状选形态，再读对应小节）

| # | 形态 | 10 秒判据 |
|---|---|---|
| 1 | 清理挂在异步边界之后（reject / hang 即跳过） | 清理点在 `.then` 内 |
| 2 | 延迟删除 + 一次性调度标志 | 清理 API 里有 `_pendingXxx` / `_isXxxScheduled` |
| 3 | 只清了一层（数据清、画面没清） | L1/L2 绿、L3 未验 |
| 4 | 视觉来源不止一处（队列 / 场景图 / 实例缓冲 / 渲染缓存 / 辅助队列） | 逐处摘了吗 |
| 5 | 注册 key ≠ 查找 key | 清理处打 `key=... queue=null` 出现 NOT-FOUND |
| 6 | 解绑引用不是注册时那个 | add / remove 第二个参数不是同一标识符 |
| 7 | 启动写进 cleanup 体（落点互换） | 启动行号 > cleanup 起始行号 |
| 8 | 清理条件引用了业务状态 | 生命周期路径里的 `if (...inGame...)` |
| 9 | 没释放（生命周期入口不对称 / 双 owner） | 单体 teardown 路径不调释放 |
| 10 | 早退把「移除」和「清理」绑在一起，返回 resolve | `grep "return Promise.resolve(state)"` 后面还有清理 |
| 11 | 登记 key 与释放 key 两套空间 | add 侧有 register、remove 侧没有 dispose |
| 12 | 迟到的延时回调没重核存活 | 回调参数夹着索引 / 槽位号 / 对象引用 |
| 13 | 清字段但保留条目（不变量破） | `grep "\.someObj = null"` 看有没有删条目 |

### 2. 延迟删除 + 一次性调度标志 = 此后永久不再调度

清理 API **同步返回成功**，但只把目标推进「待删除列表」，真正的删除 defer 到下一帧的 Flow，并用一次性标志防重入：

```ts
remove(state, ext) {
  this._pendingRemoveExts.push(ext)
  if (!this._isRemoveFlushScheduled) {        // one-shot
    this._isRemoveFlushScheduled = true
    this._scheduleFlushNextFrame()             // 依赖下一帧 tick / state 被提交
  }
  return state
}
```

- 调度上下文若是 async 回调，返回的 state 不保证写回 → 下一帧 flush 永不执行；且标志卡在 `true` → **此后任何 remove 都不再调度**，比单次漏删严重一个量级。
- 修法：提供**同步 flush 入口**（`flushPendingRemoves()`），在调度上下文不可靠时当场调用；flush 结束**必须复位** one-shot 标志；销毁 / 清理调用点显式调它，不依赖「下一帧恰好 tick」。

### 3. 分层验证：数据层「已清」≠ 视觉「消失」

| 层 | 证据形态 | 绿了只代表 |
|---|---|---|
| L0 判据 / 门控 | 守卫返回 `gone=false`、条件通过 | 允许继续往下走 |
| L1 数据 / 状态 | dispose 执行、map 清空、标志为 false | **数据**没了 |
| L2 队列 | `queue.getIndex(name) === null`、count 减少 | **队列**没了 |
| L3 渲染 | 现场实测 / 画面里真的不在了 | **只有这一层 = 「消失」** |

- **禁止**拿 L1 的「done」宣称「修好了」。定位手法：**每层各布一个独立探针**，缺哪层补哪层；不要在同一层反复加日志。

### 4. 「从队列摘掉」≠「从场景消失」：先问这个对象的视觉由谁负责

对象可能同时存在于五处，清理时**逐处摘**：

1. **数据队列**（注意抓取 / 换装后可能换队列）
2. **场景图父节点**（被 reparent 到动画骨骼跟随手 / 头时，队列摘了 mesh 仍挂在骨上）
3. **实例缓冲**（instanced 渲染的 `count` / `instanceMatrix`）
4. **渲染缓存**（`setCacheDirty` 常只重建逻辑缓存，不碰实例）
5. **辅助 / 装饰队列**（decal / 残骸 / 粒子挂点 —— 这类队列里装的**可能是本体形状的整块 mesh**，肉眼看不出区别）

诊断顺序：先确认视觉来源是 1~5 中的哪一种（各打一条探针），再改。对每个候选辅助队列各做一次 `queue.getIndex(本体名)`，非空 ⇒ 它也在画那个东西。

### 5. 注册 key ≠ 查找 key

注册时名字经前缀 / 分类函数重写（`${prefix}_${name}`），清理时用原名查 → 永远 null。后果：**清理代码从落地那天起一次都没执行过**。

- 判据：在清理函数里打一行 `key=... queue=null|对象`，出现 NOT-FOUND ⇒ key 不一致，别再往渲染层猜。
- 排查顺序：① 注册点传的是哪个名字 → ② map 的 key 是哪个 → ③ 最后才看清理点用什么名字查。
- 修法：优先用重写后的名字查，同时保留原名回退；抽一个 `_getXxxQueueEntryNullable(state, name)` 统一产出 `[真实 key, queue]`，隐藏档与真移除档都走它。

### 6. 解绑用的不是注册时那个引用（清理从没生效过）

```ts
// 反例：注册匿名箭头，解绑拿的是另一个函数
window.addEventListener("blur", () => { if (document.hidden) clearKeys() })
return () => { window.removeEventListener("blur", clearKeys) }   // 引用不同，永远移不掉

// 正解：提具名，add / remove 同引用
let onVisibilityChange = () => { if (document.hidden) clearKeys() }
window.addEventListener("visibilitychange", onVisibilityChange)
return () => { window.removeEventListener("visibilitychange", onVisibilityChange) }
```

- 后果不是「泄漏一次」而是**累积**：每调一次 setup 就多挂一个回调，而传错引用**不报错、不打日志**。
- 10 秒判据：`grep -n "addEventListener\|removeEventListener" <file>`，同一事件名两侧第二个参数必须是**同一标识符**；add 侧出现 `(` 或 `function` ⇒ 必然移不掉。
- 三档判定别一刀切：① 具名配对 = OK ② 匿名但生命周期只挂一次（根组件 + 空依赖、模块级单例）= 低危，记录不修 ③ 匿名 **且** cleanup 里有对应 remove = 真泄漏，必修。交付时给三档清单。
- 查不清就别写「已修」：要先拿到「会重复调用」的调用次数证据。

### 7. 启动与清理互换位置（启动写进 cleanup 体）

```tsx
// 反例：卸载时才启动
useEffect(() => {
    let cancelled = false
    queryList().then(r => { if (!cancelled) { setRows(r) } })
    return () => {
        cancelled = true
        startOnlineRefresh({ onTick: setNow })   // ← 卸载时才启动
    }
}, [])

// 正解：body 启动，cleanup 只负责 stop
useEffect(() => {
    let cancelled = false
    queryList().then(r => { if (!cancelled) { setRows(r); setNow(Date.now()) } })
    let stop = startOnlineRefresh({ onTick: setNow })
    return () => { cancelled = true; stop() }
}, [])
```

- 后果：挂载期永不启动（页面「有数据但永不刷新」，验收易误判通过）+ 卸载时才启动且从不 stop（每进一次泄漏一个 timer + 监听器）。
- 10 秒判据：`grep -n 'useEffect\|return () =>\|setInterval\|addEventListener\|start[A-Z]' <file>`，启动动作行号 > cleanup 起始行号 ⇒ 落点错。
- 同类文件对照是第二道闸：贴出两处完整代码块对比，而不是自述「已改成一致」。
- 组件无用例时 jest 全绿毫无意义：凡是修「页面 / 组件里的副作用落点、依赖数组、清理时机」→ 必须人工逐行读源码核，并贴修后完整代码块。
- 同模式相邻文件要一起收口：改「失败态复位 / banner 清除 / loading 收尾」前先 grep 全部同类页面，一次改完并列清单。

### 8. 清理条件引用了**业务状态** → 状态为假时没人收尾

```ts
// 反例：只有「关页面那一刻正好在战斗中」才结算
let handlePageHide = (event?: any): void => {
    stopHeartbeat(deps)
    if (event && event.persisted === true) { return }
    if (VM.trackingState.inGame) {          // ← 拿业务状态当守卫
        markGameEnd("unload")
    }
    decrementTabCount(deps)
}
```

- 会话是初始化时**无条件**创建的，与「有没有进战斗」无关；关页面时绝大多数 `inGame === false` ⇒ 永远不结算，静默。
- 10 秒判据：`grep -nE "if \(.*(inGame|picked|holding|attacking|isPlaying|hasStarted|state\??\.\w+ === true)" <file>`。生命周期 / 卸载 / 结算路径里的条件若引用业务态，追问：**该态为假时，这个资源谁收尾？**
- 正解：条件改成**持有关系**（`if (VM.trackingState.currentSession)`），不是业务状态。
- 三语义别混：类型判断（它是什么）/ 完成标记（做完了没）/ 成员资格（还持有它吗）。结束与清理由**成员资格**决定。
- 验收必须配一条**前置状态为假**的反向用例，并把条件改回旧值验 RED（`Expected: true / Received: false`）。
- 修完要主动告知：历史数据不自愈，修复只影响未来写入；是否清洗历史属于改生产数据，必须用户点头。

### 9. 不是「看不见」而是「没释放」—— 生命周期入口不对称

画面干净但 geometry / material / texture / bufferAttribute 没 dispose → 渲染器内存只增不减 → 多轮后崩。

- **判据：同一类对象有几个 teardown 入口？逐个核「都清了吗」。** 「整场景 teardown 兜住了」≠「单体销毁也清」；两条路径并存时，单体路径在验收场景里永久隐身。
- **三层修法**：① owner registry（创建即登记，owner 销毁时按 ownerKey 统一 dispose + 关卡级兜底）② 按 key 清理**必须同时删 Map 条目**（只删对象不 delete key → 后续复用拿到已销毁对象重新加回场景）③ 登记点要泛化（grep 登记函数拿全清单，别只修被点名的那几个）。
- **`object.dispose()` 二次调用会崩** → 幂等守卫必须加；但判空守卫只是兜底，**不是修复**：同一对象被两处登记（双 owner）才是根因 → 正确修法是**单一 owner**（已有显式 dispose 链持有的对象不再登记进 registry），并给每条登记点做「这个对象还有别的 dispose 链吗」判定矩阵。
- **验收**：同时给两个口径（实时粗计数包含已 dispose 未 GC 的实例；场景聚合按 `material.type` / 纹理尺寸统计），两者都涨才是真泄漏；改善幅度小于噪声量级时必须多轮取斜率或改写确定性用例。

### 10. 早退把「移除」和「清理」绑在一起，返回 resolve 伪装成功

```ts
// 反例：释放链整段跳过，且返回 resolve
if (isNullable(entity) || isNullable(entity.parent)) {
    return Promise.resolve(state)
}
// 下面全走不到：unregister / scene.remove / disposeSceneResources / disposeHullResources
```

- 后果三重：释放链全跳过；返回 resolve 看起来成功；调用方还无条件 `killed.push(name)` ⇒ 报告成功、实际零操作。
- 10 秒判据：`grep -n "return Promise.resolve(state)" <file>`，逐个看这个 return 后面是否还有清理动作。
- 修法：① 早退条件收窄到「数据根本不存在」而不是「不在场景里」② 数据不存在分支先做确定性清理再返回 ③ `parent == null` 不早退，直接走完整流程（`scene.remove` 对已在场景外的对象是 no-op）。
- 早退里的 `isNullable(x)` 守卫可能本身就是死代码（getter 对缺失会抛，永远拿不到 null）→ 换成不抛的 `hasXxx(state, key)`。
- **诊断必须打「实际效果」而不是「函数返回」**：同时记录 `registeredBefore/After`、`mesh.parent before/after`。
- **元教训**：修对了函数 ≠ 修好了 bug —— 先证它真被调到（谁调它、调用点是否可达、只 import 直接调的用例不证明接线）。

### 11. 登记 key 与释放 key 是两套空间

- **形态 A**：`addXxx` 登记了 registry 资源，对应 `removeXxx` 只 `scene.remove` + 解绑事件，没有 dispose → `scene.remove` 只解父节点，不释放 GPU 资源。判据：`grep -n "registerSceneResource\|disposeSceneResources" <成对函数>`，add 侧有 register、remove 侧没有 dispose ⇒ 命中。
- **形态 B**：同一实体有两套 key（数据 key 与派生的显示名 key），只清了一套 → 两个 key 各调一次 dispose（幂等安全），并注释说明。
- 症状：`Line` / `LineBasicMaterial` 每轮稳定 +N，其余材质零增长；定位按 `material.type` 聚合最有效。

### 12. 迟到的延时回调没重核存活

销毁清得很对，但销毁前排下的周期 / 分时回调在实体消失后继续跑，用旧槽位号读已 remove 的队列 → 每帧 `getExn` 抛 → 异常冒泡 → 主循环停摆。

- 10 秒判据：回调参数里夹着索引 / 槽位号 / 对象引用吗？有 ⇒ 回调入口必须按 name 重查（`queue.getIndex(name)`）+ 查槽位存在（`hasIndex`）；失效 = 终止后续链（不再排下一轮、不调 `onComplete`）。
- 同族必查：所有 `getWorldMatrix(捕获 index)` 的消费口 + 分时多发 + 循环重排回调。

### 13. 「清字段但保留条目」—— 不变量破了

清理把实体数据里的字段置空，却**保留外层 map 的条目**。原不变量「条目在 ⇒ 字段非空」被打破，移除链中途仍读该字段的路径全部 `getExn` 抛，而报错文案是通用的，会被误当多族新 bug。

- 10 秒判据：`grep -rn "\.someObj = null\|: null," <清理函数>`，问「同一次清理里删了条目没有？」删了 = 安全；只清字段 = 不变量破。
- 修法：① 同步段保留不可逆动作（注销 / `scene.remove` / dispose / 通知），把「字段置空」推迟到移除链终态，并加终态兜底 ② 事件去重要配 flag（`afterRemoveXxxFired`，第二次跳过），并断言「两路径恰好 1 次」 ③ watchdog 不许提前清字段，只上报。

## 收口前移的边界：别把「资源注销」一起前移

| 前移到同步前缀 | 留在原异步链 / 幂等延后 |
|---|---|
| 可见性（hide / `visible=false`） | 资源注销（从渲染 / 角色注册表摘除） |
| 状态 UI 清除（状态名 / 血条来源字段） | `scene.remove` / 从场景图摘除 |
| 从「活跃列表」移除 | 释放几何 / 材质 / 骨骼缓存、注销事件监听 |
| 让其它系统停止作用（清目标表等） | **任何「重建路径」会重新读取的初始化数据** |

判据一句话：**前移的只能是「让人看不见 / 让逻辑不再认为它活着」；凡是「后续重建会依赖的注册与缓存」，一律留在链上。**

- **验收必须加一条「同 key 重建」回归**：销毁 → 重新创建 / 召唤同一实体 → 新实体动画正常、无 console 报错。只验「消失」不算验完。
- **动「从活跃列表移除」前必查**：grep 成员资格谓词的全部调用点，分类「类型判断 / 存在判断 / 完成判断」；类型谓词尾部挂存在判断的（`isXxx = ... && isUseGirl(...)`）提前摘成员**一定**打坏它 → 修法只有两个方向：A 延后移除时机；B 剥离存在判断，在调用处显式补成员断言（并核查组合谓词、内部调用了被剥离谓词的谓词、UI 可用性门控 `isDisable` / `disabled`）。
- 守卫里 `throw` 不是闸门：对「已注销 / 已销毁」目标，正确语义是**安全 no-op（早退）**；外部传错对象才保留抛错。
- **修好「被跳过的路径」= 立刻暴露这条路上一直没跑过的坏代码**（占位 `throw new Error("err")`、空实现、大段注释掉的旧逻辑）→ 交付前 grep 一遍并主动告知风险项。

## 验收判据

- 每层（数据 / 队列 / 渲染 / 资源计数）各有独立探针证据，缺层不算验完。
- 「消失」类：`T-reject`（链某段 reject → 收口仍发生 + 错误被上报）、`T-hang`（链某段永不 settle → 收口仍发生，用永不 resolve 的 fake promise + 同步断言）、`T-idem`（收口函数连续调 2 次不抛错、副作用不重复）。
- 「释放」类：多轮采样且改善幅度大于噪声量级；三档泄漏清单（OK / 低危记录 / 必修）都给出。
- 「同 key 重建」回归通过；反向用例（不该消失的不消失 / 该保留的仍保留）通过。
- 破坏验证：删掉生产拦截行 → 目标用例必须红（断言值，不是 `is not a function`）→ 还原 → 绿。
- 运维结论只信自己的数字：agent 自报的用例数常错（把 suite 数当用例数），只采信自己跑出的 `Tests: N passed` 行。

## 常见坑

- **拿 L1 done 报「已修」** → 数据清、画面没清 → 分层探针。
- **在错误的层上修** → 日志全绿、画面不变 → 先确认视觉来源。
- **「有清代码」= 「清执行过」** → key 不一致导致从没执行 → 打 key 日志。
- **清理用旧快照重建 state** → 半删除态 → 作用于最新 state。
- **只补 catch / 加超时** → 没改变「消失不是不变量」 → 收口前移。
- **把「资源注销」一起前移** → 重建拿到空缓存（默认姿势 / 不更新）→ 按分档表留链上。
- **匿名注册 + 具名解绑** → 累积泄漏 → 同一标识符。
- **启动写进 cleanup** → 挂载期不生效、卸载即泄漏 → 比行号。
- **`isNullable` 守卫当早退条件** → 守卫本身会抛 → 换不抛的存在判断。
- **一条断言只断言「调用发生了」** → 被调方静默丢字段全盲 → 断言副作用与返回值。
- **只修报错那一处** → 同族消费点漏改 → grep 全族消费口逐个判定。
- **子任务自报的「同类点 file:line」不核** → 行号可能不存在 → `wc -l` + grep 计数自己定案。
