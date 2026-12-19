---
name: test-contract-mock-fidelity
description: Use when 测试全绿却仍漏 bug，或要审一份测试/RED 证据是否有效。六查契约与 mock 保真度：返回类型、参数元数、返回值语义、RED 有效性、断言可证伪、还原核验。
license: MIT
tags: [testing, mock, contract, red-green, review]
---

# 测试绿了仍漏 bug：契约与 mock 保真度六查

> 适用：集成测试 / 单元测试 / BDD 写完或审完，要回答「这套测试到底锁住了修复没有」。

## 何时用

- 测试全绿，线上或真实环境仍报错（典型：`xxx is not a function`、字段读成 `undefined`、能力缺失）
- 要审一份测试或 RED 证据：它证明的是「跑完了」还是「断言了行为」
- 新增或修改 mock / stub / fake / 测试夹具
- 修完 bug 要回答：「删掉这行修复，哪条用例会红？」
- 复审只看到 `Tests: N passed`，说不清断言了什么

## 为什么绿 ≠ 覆盖

真实案例（同轮复跑 8/8 passed + 类型检查零输出，仍有两个阻断级缺陷）：

| 缺陷 | 成因 |
|---|---|
| 入口守卫返回同步裸元组，真实调用方 `.then()` → `TypeError: then is not a function` | 测试只用 `await` —— `await 同步值` 与 `await Promise` 都成立，类型不匹配被抹平 |
| 被调函数需要 4 个参数，测试 mock 写成零参仍全绿 | 测试里少传参照样绿，只有真实调用点才崩 |

**结论：绿 ≠ 覆盖。** 这些盲区都来自「测试替身不忠实」或「断言不可证伪」，必须单独查。

## 怎么用：六查（写进 brief / 审核报告）

### 1. 返回契约断言（同步 vs 异步）

- 对有真实 `.then()` / `await` 消费方的入口，断言 `typeof result.then === "function"` 或 `expect(result).toBeInstanceOf(Promise)`。
- 更硬的做法：**照真实调用点的写法**跑一条用例（`entry(a, b).then(([s, r]) => ...)`），不要只用 `await` 包一切。
- 判据：函数体里既有 `Promise.resolve(...)` 分支又有裸值 `return` → 必查。

### 2. mock 签名 / 参数元数忠实度

- 逐个核对 mock 的参数个数与顺序 == 真实实现签名（真实调用点多传 / 少传即崩）。
- 做法：mock 改成**捕获实参**形态，断言 `captured.length === 4` 且顺序正确：

```ts
let captured: unknown[] = []
const getBox = (a: unknown, b: unknown, c: unknown, d: unknown) => {
  captured = [a, b, c, d]
  return new Box3()
}
```

- 禁止零参 / 少参简化 mock：它让「实参元数缺失」这类 bug 永不显形。

### 3. mock 返回值语义对齐生产

- 真实实现**恒返回非空**容器 / 元组时，mock 不得对「未知键」返回 `null` / 空 —— 否则测试依赖的是生产**不可达分支**。
- 做法：写 mock 前先读真实实现，照抄它的返回形态；把不可达分支在注释里标注，测试不要依赖它。

### 4. RED 有效性（测试是否真覆盖 bug 路径）

- RED 必须是**断言失败**（`Expected X / Received Y`、`toContain` 失败）。
- 输出出现 `is not a function` / `Cannot find module` / `Cannot find name` = **无效 RED**：这是符号缺失，不构成「覆盖了 bug 路径」的证据。

```bash
# 有效的回退法：备份 → 只注释被修复的那一行 → 跑出断言红 → 恢复 → 复跑绿
cp src/<file>.ts "$TMPDIR/<file>.ts.bak"
# 注释掉修复点（保留导出与全部 import），不要整文件 checkout
npx jest -t "<用例名>"        # 期望：AssertionError + Expected/Received 数值
cp "$TMPDIR/<file>.ts.bak" src/<file>.ts
npx jest -t "<用例名>"        # 期望：重新全绿
git diff --stat -- src/<file>.ts   # 无输出 = 零残留
```

- 多点修复必须**分片回退**：整文件回退时先失败的断言会中断后面的断言，第二处修复在 RED 里零证据。做法 = 每处修复各自回退一次、各自取一次属于它自己语义的数值红。
- 测试 import 了本次新增的导出时，回退到旧版只能得到 `is not a function` → 改法：改实现前备份当前版本，用「上一轮版本」覆盖做 RED，报告里写明「回退到哪个版本」。

### 5. 断言必须能证伪：禁「二值映射」把非目标值折叠进目标值

```ts
// 反例：枚举只有几种取值，helper 却把「非 Character」全折叠成 "Rigid"
const kindName = (c: string) => (c === 'Character' ? 'Character' : 'Rigid')
expect(kindName(getUnitKind(...))).toBe('Rigid')   // 生产读成 undefined 也照样绿
```

- 做法：断言**直比真实枚举值**（`toBe('Rigid')` 与 `toBe(undefined)` 各一条）；映射 helper 只用于展示 / 日志。
- 看到 `a ? X : Y` 出现在断言两侧 = 红灯，审核判阻塞。

### 6. 「文件已恢复 / 已还原」不等于绿：先结构核验

别人（或 agent）回报「RED 实验把文件写坏了 → 我从备份恢复 → 测试全绿」时，那些测试数字发生在损坏**之前**，对恢复后的文件零证明力。

```bash
wc -l <f>; git show HEAD:<f> | wc -l            # 行数对得上基线
head -c 3 <f> | xxd -p                          # BOM
grep -c $'\uFFFD' <f>                           # 乱码符
grep -n '^//.*import .*from' <f>                # import 被吞进注释行
grep -c '^export let <符号>' <f>                # 重复导出（应为 1）
git diff --numstat -- <f>                       # 增删行数符合预期改动
git diff --ignore-all-space --numstat -- <f>    # 仍多 hunk = 真内容漂移
```

- 判据：预期 ±12 行 / 4 个 hunk，实际 30 个 hunk / 43+60- = 文件被换成了别的版本，不验收。
- 处置：不要修补损坏文件，`git checkout HEAD -- <f>` 回干净基线后重做最小改动。

## 进阶查：其余高频假绿形态

| # | 形态 | 一句话判据 |
|---|---|---|
| 7 | **端点选错**：测的是抽出来的纯内核 / 编排层，不是出 bug 的真实文件 | 把修复局部回退，测试必须红；不红 = 端点选错 |
| 8 | **自证绿**：`jest.mock` 掉了被测文件本身，或 mock 的转发层自己实现了业务逻辑 | 删掉生产里那行修复，测试仍绿 |
| 9 | **mock 提供生产不存在的成员**：mock 给了 `getModelQueue`，生产对象没这个 key | mock 的每个 key 都能在真实实现里 grep 到出处 |
| 10 | **mock 不复刻副作用语义** | 见下三小节 |
| 11 | **阈值 / 区分度** | 见下 |
| 12 | **读契约错**：只断言「字段写了」，没按消费端那行读取代码再读一遍 | 断言里出现消费端的读取表达式 |
| 13 | **harness 自己造了生产那一半**（输入由夹具产出） | 「删掉生产那 3 行写入，测试还绿吗」 |
| 14 | **接线错**：纯函数本身对，但生产传进来的实参来自错误来源（环境常量 / 不随用户操作变化的字段） | 每个入参给「生产侧这个值从哪来、会不会变」 |
| 15 | **绿的时效性**：只在当时那个 HEAD 绿；同仓别人又改了同一文件 | 交付前对最新 HEAD 重跑 suite + 类型检查 |
| 16 | **suite 级加载失败**：`Test Suites: N failed` 与 `Tests: M passed` 并存 | 看 `Test Suites` 行与有无 `Expected/Received`；有 = 断言型，无 = 加载型 |

### 10. mock 的副作用语义必须对齐（时间量纲 / 原地修改 / 缺失态）

- **时间 / 距离 / 阈值参数**：mock 只把回调收进数组、不真的递减或比较 → 「单位是秒还是毫秒」这条契约从未被验证。做法：断言量级护栏（`expect(t).toBeLessThan(10)`）+ 语义正确值；期望值必须从**真实语义**推导，不能从当前（可能错的）实现抄下来。
- **原地修改 vs 返回新对象**：真实是 `multiplyScalar / add / sub / normalize / set / copy` 这类原地改，mock 就必须也原地改（`v.x = ...; return v`），并在 stub 里注释「与生产同为原地修改，勿改 clone」。mock 写成 `.clone()` 链 = 污染型 bug 在测试里物理上不可能出现。
- **缺失态**：本次改动**新增了读取**时，要查真实读法是「返回空」还是「抛」（`getExn` 家族通常抛）。fake 对缺失返回 `undefined` 而生产抛 = 新抛点零覆盖。
- **守卫谓词本身会不会抛**：`!isNullable(getData(key).field)` 这类谓词在 key 不存在时可能直接抛 → 守卫等于没守卫，而 mock 把它重实现成安全版就恒绿。

### 11. 阈值 / 区分度：fixture 量级撑不到阈值 = 白测

| 要证明 | fixture 量级必须 | 错误实现下的失败形态 |
|---|---|---|
| 「不会误判超限」 | 错误实现下实际超过阈值（≥ 阈值的 1.2~1.5 倍），正确实现下低于阈值 | `Expected: no error / Received: too_long` |
| 「会正确判超限」 | 达到阈值（同量级但**不含**会被剔除的部分） | 删掉阈值判断 → 请求仍发出 |
| 「按 X 而非 Y 计数」 | 两个候选值相差可观测倍数 | 换实现 → 数值跳变 |

- 候选值必须**显著不同**：断言「结果等于 A 而非 B」时，A 与 B 不能恰好相等（同族：两个时间点取同一个快照、两个 mock 返回同一对象引用）。写成双向断言：

```ts
expect(landed).toEqual(ORIGIN)
expect(landed).not.toEqual(INITIAL)   // 这一条才能区分「被覆盖」
```

- 写任何断言前问一句：**「实现走错分支时，这条断言会不会给出不同的值？」** 答不出 = 假绿候选。

### 15. 绿的时效性与「加载失败 ≠ 通过」

- 你的 suite 绿只对**跑的那一刻的 HEAD** 成立。同仓可能有人在你在途时改了同一文件并提交 → 收尾前按序核：`git log --oneline -5` → `git show --stat <sha>` → 对最新 HEAD 重跑本 suite + 相关 suite + 类型检查 → 双侧 grep 自己新增的符号（工作区 vs `git show HEAD:<file>`）。
- 「工作区突然全 clean / 文件不见了」也可能是 HEAD 被切到了别的分支：`git rev-parse --abbrev-ref HEAD` → `git log --oneline -3` → `git stash list` + `git stash show --stat stash@{0}`。
- `Test Suites: N failed` + `Tests: M passed` 并存 = **suite 级加载失败**（如 feature 加了 step 但 steps 没注册、`# language:` 与关键字方言不一致、stub 在模块顶层读不存在的成员）。这类失败整套用例一条都没跑，别拿 `Tests: M passed` 当「大部分绿了」。
- 既有 suite 失败要归因到「我引入 / 存量如此 / 环境变了」：在**改动前的版本**上跑同一条命令，两组字面数字并列写进汇报（`2 failed / 11 passed` vs 同）；同因同数 = pre-existing，不修。
- `No tests found, exiting with code 1` = 空 suite，既不是失败也不是回归，写明即可。

## 判据

- 写进审核报告的六查每项都有内容：返回契约、参数元数、返回值语义、RED 形态、断言区分度、还原完整性。
- 每条修复都有属于它自己语义的 RED 证据：`Expected / Received` 数值对得上它自己的语义，且回退的是**修复点本身**（不是删文件、不是删导出）。
- 每条修复都能回答「删掉生产里哪一行会让哪条用例红」；答不出 = 该修复没有回归保护。
- mock 的每个 key 在真实实现里 grep 得到出处；mock 与被测实现的 `file:line` 对照在报告里。
- 测试文件顶部写明 `// bug-files: <出 bug 的真实文件>`，且该文件真被 import 并被调用。
- 交付前跑过**变异验证**：改错 → 必须红 → 恢复 → 全绿，两段字面输出都贴出来；变异改动不得留在工作区。

## 常见坑

- **`await` 掩盖同步返回** → 只测了「能 await」，没测「返回的是 Promise」→ 用真实调用点写法或断言 `.then` 是函数。
- **零参 mock** → 实参元数缺失永不显形 → mock 捕获实参并断言元数。
- **mock 比生产更安全**（未知键返回 null、谓词不抛、缺失态返回 undefined）→ 测试依赖生产不可达分支 → 照抄生产语义或把不可达分支注释掉。
- **`jest.mock` 掉被测文件 / 转发层自己实现业务** → 断言的是 mock 的实现 → 只 mock 数据来源 / 传输层，被测函数跑真身。
- **mock 多了生产没有的 key** → 把能力补给了实现，9 条全绿真实必挂 → 每个 key grep 出处；先按真实形状写 mock，用例先红再改实现。
- **测导出存在性当断言**（`expect(typeof fn).toBe("function")`）→ 回退时报的是符号缺失，属于无效 RED → 断言行为结果（数值 / 状态字段）。
- **整文件回退做多点修复的 RED** → 后面的修复被前面的断言掩盖 → 逐片回退，每片各取一次数值红。
- **harness 照抄类型不照抄别名关系** → 两个部件在生产共享同一个对象、夹具各造一份 → 错误实现与错误 harness 互相印证，比较次数再多也是 0 mismatch → 断言 `getBox(i) === getBox(j)`。
- **区间断言对「放大 k 倍 / 平方」型污染几乎免疫** → 关键量必须有严格等值断言（`|landed − stop| <= 0.1`）。
- **只看 `Tests: N passed`** → 必须抽查断言行；`passed` 只证明跑完了，不证明断言了行为。
- **测试端点选错后「测试写得浅」这种模糊归因** → 一律换成机器判据：局部回退修复，测试必须红。
- **为让新用例能跑而放宽共享 mock** → 旧 suite 断言语义可能整体失效 → 改 mock 前读生产实现体对齐语义，改后回测旧 suite。
- **修完审核发现后不再复审** → 修复轮自己会制造新的假绿 → 改生产代码/行为语义的修复必须再跑一轮独立复审（只审「修复是否到位 + 有没有引入新假绿」）。

## 输出模板

```text
## 契约与 mock 忠实度
| 对象 | 真实契约 | 测试断言方式 | mock 签名一致 | 结论 |
|------|---------|--------------|--------------|------|
| <入口> | Promise（调用方 .then） | await + typeof .then | — | OK |
| <被 mock 函数> | (state,queue,index,name) | 捕获实参 length=4 | 是 | OK |

## RED 有效性
| 套件 | 回退方式 | RED 输出类型 | 结论 |
|------|---------|-------------|------|
| <suite> | 注释入口调用点 | 断言失败（Expected/Received） | 有效 |
```

## 口诀

> 契约要断返回类型、mock 要断参数元数、mock 返回值照抄生产、mock 的副作用语义（时间量纲 / 原地改 / 缺失态）照抄生产、RED 必须是断言失败、绿要绑最终 HEAD、测试端点必须落在出 bug 的真实文件上（回退修复能红才算固化）。
