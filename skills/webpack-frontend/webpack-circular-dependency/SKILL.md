---
name: webpack-circular-dependency
description: Use when webpack 启动即抛 Cannot access 'x' before initialization（循环依赖 TDZ）。定位顶层立即求值的 re-export 转发层并给出改法。
license: MIT
tags: [webpack, circular-dependency, tdz, esm, bundler]
---

# webpack 循环依赖 TDZ 崩溃修复

开发或线上启动就崩 `ReferenceError: Cannot access 'xxx' before initialization`，栈顶落在某个「转发文件」上。根因几乎总是同一种：`export let x = Foo.y` 这类**顶层立即求值**的转发，在循环依赖链里读到了尚未初始化的绑定。

## 何时用

- 控制台抛 `Uncaught ReferenceError: Cannot access 'createState' before initialization`，报错位置是一个只有几行 `export let ...` 的转发层。
- 循环依赖链里新增 import 之后开始偶发崩溃（业务模块增长把依赖链拉长）。
- 想批量排查全仓的 `export let x = 某表达式` 形式的转发。
- 只修了一个报错符号、发布后立刻崩下一个符号 —— 说明只清了单点，没做全量清点。

## 怎么用

### 1. 读症状定位转发层

```text
State.ts:3 Uncaught ReferenceError: Cannot access 'createState' before initialization
    at Module.createState (State.ts:3:58)
    at eval (State.ts:11:75)
    at .../business_layer/State.ts (main.js)
    at __webpack_require__ ...
    at eval (AssetLib.ts:23:80)
    at .../scene3d_layer/asset-lib/AssetLib.ts
```

- 报错位置 = 转发层里 `export let createState = State.createState` 的**右侧访问点**（第 3 行第 58 列）。
- 栈底通常是某条入口链（例如 `AssetLib → business_layer/State`）。
- 同一符号在多个地方命名导入（`import { createState }`）且只在函数体内用 → 调用方没问题，问题在**导出层**。

### 2. 机制（一句话版本）

1. `export let x = Foo.y` 是**顶层立即求值**：模块初始化时就访问 `Foo.y`。
2. webpack 的 harmony 模块对 `export let` 生成 TDZ 绑定：赋值完成前访问 = `Cannot access 'x' before initialization`。
3. 循环链中，若被依赖方（`Foo`）尚未初始化完成（它的依赖链又反向 import 了本模块），`Foo.y` 处于 TDZ → 抛错。

### 3. 危险形态有四种，只扫一种必然连爆

| 形态 | 长什么样 | 顶层立即求值 | 改法 |
|---|---|---|---|
| **A 命名空间属性** | `export let X = Ns.prop`（`import * as Ns from "path"`） | 是（读 `Ns.prop`） | `export { prop as X } from "path"`；若同文件内还引用 `X` → `import { prop as X } from "path"` + `export { X }` |
| **B 裸标识符别名** | `export let X = ident`（`ident` 来自 `import { prop as ident } from "path"`） | 是（读 import 绑定） | `export { ident as X }` —— 一行搞定，不动 import 行 |
| **C 顶层调用工厂** | `export let X = Ns.fn(args)` | 是，且**最严重**：初始化期就执行对方模块的函数 | `export let X = (...args: Args) => Ns.fn(args)(...args)`（改成惰性包装，签名对齐） |
| D 同文件局部对象属性 | `export let X = _localObj.prop` | 是，但**不是模块边界** | 不能 re-export（无模块可指），保留或改 `export function` 包装 |

**判定口诀**：`export let <名> = <表达式>` 只要右侧**不是**函数 / 箭头函数字面量，几乎都是顶层立即求值，都要查。
**显式豁免**：`export let X = lazy(() => Ns.fn(...))` 本来就是延迟求值，是正确写法，不要动。

### 4. 全量清点（一条命令，别手写正则）

```bash
# 先粗筛所有 export let = 非函数字面量；再逐个看右侧形态
grep -rnE '^[[:space:]]*export[[:space:]]+let[[:space:]]+[A-Za-z_$][A-Za-z0-9_$]*[[:space:]]*=' app/src \
  --include='*.ts' --include='*.tsx' \
  | grep -vE '=>|function|lazy\('
```

对每个命中，按上表判定形态并写出替换文本。**必须扫所有被消费的 workspace 包**，不只主应用：

```bash
for d in app/src vendor/engine/src mods; do
  echo "== $d"
  grep -rnE '^[[:space:]]*export[[:space:]]+let[[:space:]]+[A-Za-z_$][A-Za-z0-9_$]*[[:space:]]*=' "$d" \
    --include='*.ts' --include='*.tsx' | grep -vE '=>|function|lazy\('
done
```

只扫主包会漏掉依赖包里的同类（实测：依赖包里有 33 处，而产物里能数出 43 处）。

量级大时（上百处）**先生成精确清单再改**：把 `{file, line, old, newLines}` 写成 JSON 落盘，替换时按 `old` 文本匹配（行号会漂移），匹配不到就停下报告；不要让执行者「按规则自由发挥」。

### 5. 三个改法怎么选

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| A. ES re-export 惰性绑定（默认推荐） | `export { createState, readState } from "./state/State"` | webpack 生成 getter，初始化不立即求值；语义零变化；调用方全兼容；类型自动继承；引用同一性保持（`===` 成立） | 循环链仍存在（只是不再初始化期访问） |
| B. 函数声明提升 | `export function createState() { return State.createState() }` | 函数声明 hoisted，不立即求值 | 每个函数包一层；只对「函数值」导出有效；包装函数引用身份 ≠ 原函数（`===` / `.name` / `.length` 变化），签名需手写易漂移 |
| C. 改定义方 `export let` → `export function` | 在定义方把导出改成声明式 | 从源头消除 TDZ 窗口 | 改动面大：所有 import 方都要回归；箭头函数体需改写 |

- 两种方案对调用方都是**行为零变化**。
- 适用边界：「re-export 层提前取值」用 A（有更自然的 ESM 语法）；「定义方在自己文件内被循环踩 TDZ」用 B（function 提升是最小可行解）。两者不矛盾，先判断问题出在哪一层。

### 6. 验收（构建产物级 + 反向验证）

```bash
# ① 源码侧：上面那条 grep 在两个形态上都必须归零（只查一个 = 假绿）
# ② 构建产物里不应再有「顶层取命名空间属性」的转发
grep -oE 'let [A-Za-z_$][A-Za-z0-9_$]* = _[A-Za-z0-9_$]+__WEBPACK_IMPORTED_MODULE_[0-9]+__\.[A-Za-z0-9_$]+;' dist/static/js/main.*.js | head
# 期望空输出
```

- 🔴 **反向验证**：任挑 1 处改回 `export let` → 重新构建 → 上面的命令**必须**重新打印出该行 → 改回 → 再构建确认空。两次输出都要留证，否则判据是假绿。
- tsc 无错（在目标包目录跑，不在仓库根跑）；dev-server 启动页面无 `before initialization` 报错。

### 7. 集成测试写法（TDD RED → GREEN）

- 位置：`test/integration/<流程名>/`（repo 根，非包内），如 `state-circular-init.test.ts`。
- **核心行为契约**：模块加载不抛 `ReferenceError`，且导出可用（是函数）。不是「无报错」就算。
- **模拟循环的 import 顺序**：先 import 定义方、后 import 转发层 —— 加载定义方时其链条中途反向 require 业务层，此刻业务层还未执行到赋值行 → 旧实现（`export let`）捕获 undefined 或抛错 = RED；新实现（惰性 getter）加载完成后再访问即读到真实函数 = GREEN。
- **引用同一性断言**（方案 A 的特性）：`BusinessState.createState === SceneState.createState`，多个导出逐一断言。
- **行为断言**：`createState()` 返回完整根状态；读写 roundtrip；局部 get/set。
- 🔴 修复前必须 RED：不红 = 测试没覆盖 bug 路径，重写测试。
- 跑测试的人自己看 `Tests: N passed, 0 failed`，不信「已完成」自报。

**node 环境里不可加载的子树**：子树若引用了依赖 `self`/`document` 的 UMD 包或 UI 框架，在 jest/node 下不可直接加载 → 用 **stub 替换该子树**，但**保留真实循环桥**（两个相互引用的状态模块仍被真实加载），RED 机制才真实。stub 的原因写进测试文件头注释，避免后人误删。

## 判据

- 源码 grep（A/B/C 三种形态）归零；构建产物里不再出现「顶层取命名空间属性」的转发。
- 反向验证：把一处改回旧写法后重新构建，检查命令能重新报出该行，改回后重新归零。
- 集成测试修复前 RED、修复后 GREEN，且断言覆盖「模块加载不抛错 + 导出是函数 + 引用同一性」。
- tsc exit 0；页面启动控制台无 `before initialization`。

## 常见坑

- **只修一个报错点** → 发布后立刻崩下一个符号（形态 A 修完还有 B、C）。一次把 `export let` 右侧所有非函数字面量形态列全。
- **只扫主应用目录** → 漏掉依赖包里的同类（产物里能看到更多处）。扫描根目录必须覆盖所有被依赖的 workspace 包。
- **把 `lazy(...)` 当危险项改掉** → 它本来就是延迟求值，是正确写法；扫描时要排除。
- **被注释掉的 `// export let dispose = ...` 误报** → 会让人误判「改只读不安全」。扫描前先剥注释。
- **B 方案破坏引用同一性** → 包装函数 `!==` 原函数，`.name` / `.length` 也变了；有 `===` 断言的场景改用 A。
- **测试只断言「不抛错」** → 覆盖不到导出可用；且修复前若不红，说明测试根本没走到循环路径。
- **在 jest/node 下硬加载带 DOM/UMD 依赖的子树** → 直接崩；stub 该子树但保留真实循环桥。
- **改完不重新构建就验证** → 加载的还是旧产物，结论无效。

## 相关

- 发布产物改名 / 引用校验：`publish-artifact-rewrite-gate`
- 改了 src 却像没生效：`dist-artifact-staleness`
