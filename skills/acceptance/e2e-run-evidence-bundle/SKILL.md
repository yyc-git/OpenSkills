---
name: e2e-run-evidence-bundle
description: Use when E2E 失败证据跨 run 混放、或要设计失败证据包。一次运行一个目录 + 内容哈希清单 + 校验器，且负例必须能跑红。
license: MIT
tags: [e2e, evidence, verification, incident]
---

# E2E 运行证据包（e2e-run-evidence-bundle）

一句话：**一次运行 = 一个目录**，目录自带内容哈希清单 + 校验器，**负例必须能跑红**；否则等于没有校验器。

## 何时用

- E2E 跑挂后要拼日志 / 截图 / DOM，才发现三者版本不一致。
- 日志、截图平铺在同一目录，堆积成百上千份、跨 run 混放。
- 要把失败证据喂给编码智能体让它自己修，而它需要知道证据属于同一次运行。
- 被问「失败证据怎么证明是同一次的」。

## 怎么用

### 为什么必须做

真实形态：某包的日志目录 260 份日志、截图目录 278 张截图，同一目录平铺跨 run 混放，全仓没有「运行 ID」概念。后果不是「不方便」，而是**有害**：读证据的人（人或智能体）极易拿到「上次的截图 + 这次的日志」这种缝合上下文，然后对着它一本正经地编根因 —— 比不做验证更糟。

### 目录结构

```text
<e2e-dir>/__runs__/<runId>/
├── meta.json          # schemaVersion / runId / package / scenario{sourcePath,sha256,copy} / url
│                      # startedAt / endedAt / status / exitCode / result{passed,failedBlock} / blocks / counts
├── manifest.json      # 每个产物 {path, bytes, sha256} + counts
├── scenario.json      # 本次场景文件的逐字节副本
├── logs/              # 第一行固定 "# runId=<runId> scenario=<name> startedAt=<iso>"
├── screenshots/
├── state/             # 可选
└── perf/              # 可选
```

- `__runs__/` 进 `.gitignore`；旧目录停写不双写，历史文件留盘并在文档标 `[历史]`。
- **runId** = `<UTC yyyyMMdd-HHmmss-SSS>-<scenarioSlug>-<6hex>`：字典序 = 时间序；并发靠 `fs.mkdirSync(runDir)`（非 recursive，`EEXIST` 换后缀重试）天然排他，禁止「先 exists 再 mkdir」的竞态。
- **不做 `latest` 指针**：并发下互相覆盖，且会把读证据的人引导到「最新一次」而不是指定 runId。
- 清单里 `path` 一律相对 runDir（跨机可用）；场景存 `sha256` 而不是依赖绝对路径。

### 校验器的 10 项（照抄当验收表）

```text
[PASS] meta.schema
[PASS] meta.status passed
[PASS] meta.runId
[PASS] scenario.copy
[PASS] manifest.integrity artifacts=N        # 每个文件 sha256 与 manifest 一致
[PASS] manifest.no-undeclared                # 磁盘上不许有 manifest 没登记的文件
[PASS] counts.screenshots declared=1 actual=1
[PASS] time.window artifacts=N skew=2000ms
[PASS] logs.runId-header
[PASS] no.foreign-refs scanned=N
[PASS] meta.status-consistency               # status==='passed' ⇔ exitCode===0
RESULT: PASS   EXIT=0
```

### 设计时必须避开的 6 个缺陷

1. **`require(block)` / 依赖检查放在内层 try/catch 之外** → 崩溃的 run 被写成 `status=passed`，校验器全 PASS。机制：`require` 抛错跳过 `exitCode` 赋值，`finally` 里仍按 `undefined` 的失败标记写成 `passed`。修法：整段纳入 try/catch，catch 里置失败标记 + 记录失败块；`result.passed` 改成 `!ctx.failed && exitCode === 0`；加 `status ⇔ exitCode` 交叉校验。
2. **校验器只信 `meta.status`，不交叉校验 `exitCode`** → 上一条那种坏包直接放过。
3. **共享块保留旧路径回退**（`ctx.screenshotsDir || path.join(__dirname,'..','screenshots')`）→ 没有自有块的包会写进共享目录，完全绕开证据包。判据：回退一律删，缺 ctx 直接 throw。
4. **异常路径不 finalize**：正常路径 finalize，`catch → process.exit(1)` 直接退 → meta 永远 `running`、无 manifest → 失败 run 不能当证据。修法：异常路径先 finalize 再 exit，或主体用 try/finally 兜。
5. **手工 run 的 `scenario.sourcePath` 指向 `runDir/scenario.json` 自身** → 哈希恒等 → source-drift 分支是死代码。修法：meta 加 `scenario.origin='manual'`，校验时跳过 source 比对。
6. **`time.window` 只证明 mtime**：证不了内容，但它是「只改 mtime 必须红」这条负例的唯一判据，不能删。副作用：`cp -r` / 解压 / 迁移目录会刷新 mtime → 合法还原也判红。

> 测负例时不要在唯一的真 run 目录上「备份-破坏-还原」（还原后时间窗项会假红）。做法：另跑一次新 run 做正例，或在副本上做破坏。搬迁证据包请保留时间戳或保留原始目录。

### 负例必须能跑红

| 负例 | 期望判据 |
|---|---|
| 塞入另一个 run 的截图 | `manifest.no-undeclared` + `counts.screenshots declared=1 actual=2` → exit 1 |
| 覆盖同名截图 | `manifest.integrity ... sha256/size mismatch` → exit 1 |
| 用旧 run 的日志替换 | `sha256 mismatch` + `logs.runId-header` → exit 1 |
| **语法错误块（crash-status）** | runner 报 FAILED、meta `status=failed`/`exitCode=1`、校验器 `meta.status-consistency` FAIL → exit 1 |

固化成一个可复跑脚本（打印 `PASS n/n`）—— **crash-status 这条最容易被遗忘，也最致命**（防假绿工具自己假绿）。

### 验收方独立复验 7 组

1. 正例：自己起一次真实场景 → 校验器 exit 0。
2. 三个负例 → 每个 exit 1，且**红在预期那一项**（不是笼统报错）。
3. crash-status 负例 → status 必须 failed、校验必须红。
4. 泛化：每个跑 E2E 的包各一次，均 exit 0。
5. 旧路径停写：`grep -rn "__logs__" <各包 test/e2e>` 零命中（读历史文件处逐条说明）。
6. 类型检查零输出。
7. 失败 run 也有 `meta.json`（`status=failed`）。

### 让审核真的抓到 bug 的写法

- 把自己怀疑的点交给审核者（「我 `cp -r` 还原后时间窗假红，你判这是预期还是过度校验」），并写明「先核实前提再判定，不要直接采信」。
- 要求审核者**自己造最小复现**（临时场景 + 坏块），而不是只看 diff —— 静态阅读看不见「代码在、运行时分支走错」。
- 强制输出「同类清单 + 逐个判定矩阵」（成员 `file:line` / 改没改 / 理由），否则只改被点名几处 = 假泛化。
- 产出后验收方再自己跑一遍：正例 + 每个负例 + 所有包，只认字面输出。

### 泛化铁律：共享 runner 被 N 个包复用

共享 `runScenario` 被多个包 require → 只改一个包 = 只修 1/N。写任务说明前先 grep 所有消费方 + 所有写盘点（`writeFileSync` / `appendFileSync` / `createWriteStream`）+ 所有读产物方，输出「同类清单 + 逐个判定矩阵」。常见隐写点：某侧写死旧日志目录；某侧截图块忽略传入的目录；「扫目录取最新文件」= 跨 run 拼接的现成 bug；多个采集脚本各自硬写旧目录。

### 取证纪律：别让自己的取证方式毁掉证据

1. **禁止把 runner 的 stdout 接 `head`/`tail`**（管道提前关闭 → 进程被杀）：现象是目录里只有 `manifest/meta/scenario`、没有 `logs/`，步骤根本没跑完；声称「跑了 5 次」实际只有 3 次完整。正法：重定向到文件再 grep 文件。注意汇总时 `grep ... >> "$LOG"` 而 `$LOG` 同时是输入会报 `input file is also the output`，汇总写另一个文件。
2. **统计次数必须逐 run 核 `logs/` + 结果行**：

```bash
for d in $(ls -dt __runs__/*<scenario>* | head -5); do
  echo "--- $d"; ls "$d"/logs 2>/dev/null || echo "(无 logs = 本次未完成，不计入次数)"
  grep -hoE "^Result: (PASSED|FAILED)|Total: [0-9]+ \| Passed: [0-9]+" "$d"/logs/*.log 2>/dev/null | tail -2
done
```

没有 `logs/` 或没有结果行的 run 不计入次数；结论里逐 run 贴结果行 + 关键数值，不只给汇总百分比。

3. **E2E 必须与「正在改码的会话」串行**（否则假失败）：`Execution context was destroyed` 或只跑一两步就 FAILED、单独重跑全过 → 根因是另一个会话在改源码 → 热更新重载销毁了页面上下文。判据：出现该报错先排除编译/导航因素，再判是否代码回归。
4. **持久产物带仓库指纹时：先全部 commit，再采产物**：产物内嵌 `gitSha` 并有断言盯着它 → 每多一个 commit 产物就过期，整批假红。顺序锁死 = 代码全部 commit 完 → 跑 E2E 采产物 → 之后不再有代码 commit。provenance 类失败先看「当前 HEAD vs 产物内 sha」是否一致。

### 失败归因：按失败块类型分层，不按报错文本

- 字段路径以实际 dump 为准：详情在 `meta.result.failedBlock`（`{type, args, error, durationMs}`），归因主键用 `type`，`error` 文本只做二级细分。OTHER 占比 > 10% 时先怀疑「字段没读到」而不是「规则不够多」。
- **故意失败的测试单列不计进分母**：`zz-*`、`*-smoke`、名字带 `crash|boom|fail` 的场景单独成类；报告同时给「含故意失败」与「真实」两个数。
- 再做一层：`failedBlock.type` 只告诉你哪个块挂了，业务根因看 `error` 前缀：

| error 前缀/形态 | 归属 | 处置 |
|---|---|---|
| `Execution context was destroyed` | 导航/重编译竞态 | 不是业务回归，查是否有会话在改源码 |
| `FAIL: …`（业务断言） | 真回归 | 可派工 |
| `SyntaxError` / `undefined[0]` | 场景 JS 自身 bug | 先修场景 |

### 优化/删改场景前的两道前置门

改任何场景前先查两个事实：① 这个场景跑过吗（`grep -rl "<场景名>" __runs__/*/meta.json | wc -l`）② 它的 url 端口真的在跑吗（与全仓唯一端口事实源比对）。实测：花一整轮把 5 个「最耗时」场景的等待时间从 1035s 降到 249s，结果这 5 个场景 url 指向一个从未跑过的端口（runs=0），省下的是不存在的时间。优先级 = `runs × 单次耗时`。

### 等待超时：先 dump 页面 DOM，再改谓词

谓词 120s 内重试 225 次全 false，第一反应是「谓词写错了」；dump 首页实际按钮才发现根本没有目标按钮 —— 根因是一个配置开关让页面直接进了调试模式。判据：等待超时先证明目标元素在不在 DOM 里，再判谓词对错。泛化：登录类场景集体失败时，先查页面是否被配置/开关改了首屏。

## 判据

- 每个 run 目录都有 `meta.json` + `manifest.json` + `scenario.json` + `logs/`；失败 run 也有 `status=failed`。
- 校验器 11 项全 PASS（含 `status ⇔ exitCode`）；exit 0。
- 四个负例都能 exit 1 且红在预期那一项。
- 每个跑 E2E 的包都过校验器；旧日志目录 grep 零命中。
- 任何「成功率」「跑了 N 次」的数字能逐 run 核到 `logs/` 与结果行。

## 常见坑

- **把 `meta.json` 里不存在的字段当事实** → 全是 undefined → 归因OTHER 占大头 → 先 dump 结构。
- **只改 `ctx.failed` 不改 `exitCode`** → 元数据写 failed、调用方拿 0 → 假绿。
- **杀掉的旧 run 的 FAIL 当新结论** → 先核 runId 是否当前窗口。
- **在唯一的真 run 目录上做破坏性负例测试** → 时间窗项假红 → 在副本或新 run 上做。
- **`cp -r` 搬迁证据包后校验红** → mtime 被刷新 → 保留时间戳或原目录。
- **拿 `ls -t | head -1` 当「这次」的 run** → 批量跑时拿错证据 → 按场景名 grep。

## 相关

- E2E 执行纪律：[e2e-testing-workflow](../e2e-testing-workflow/SKILL.md)
- 套件卫生：[e2e-suite-hygiene](../e2e-suite-hygiene/SKILL.md)
- 验收严格度：[acceptance-rigor](../acceptance-rigor/SKILL.md)
