---
name: dist-artifact-staleness
description: "Use when 改了 src 运行时却没变（加载的是编译产物）。三步判定陈旧 dist 并强制重编译。"
license: MIT
tags: [webpack, dist, staleness, monorepo, debug]
---

# dist-artifact-staleness — 改了 src 却不生效（编译产物陈旧）

改了源码、测试也绿，但**运行时行为完全没变** / 「这个修复明明写了却没用」/ 发布后现象与修改前一致。典型载体：gulpfile、CLI 工具、发布脚本、跨包消费者 —— 它们 `require("<包名>")` 时拿到的是 **package.json `main` 指向的编译产物**，不是 `src/`。

## 何时用

- 改了源码，单测通过，但 dev-server / 线上表现与改前完全一致。
- dev-server 报类型错，而主仓 `tsc` 零错误。
- worktree 里构建成功、测试全绿，上传后线上行为没变。
- 探针 / 验收脚本直接读 `dist/`，断言全绿但其实是旧产物。
- 「一个测试套件里全红」，但看不出实现改坏了什么。

## 怎么用

### 一、30 秒判定（三步）

```bash
# 1) 消费方到底加载了什么
grep -rn 'require("<pkg>")' gulpfile.js scripts/     # gulpfile / 脚本里的 require 写法
cat <pkg>/package.json                                # 看 "main" 字段指向（常见 dist/ dist-test/ lib/）

# 2) 产物里有没有你新加的符号（决定性证据）
grep -c "<新函数名/新常量>" <pkg>/dist/src/.../file.js   # 0 命中 = 改动从未进执行链路

# 3) 产物时间戳 vs src 时间戳
ls -la <pkg>/dist/src/.../file.js
```

**判定**：产物时间戳 < src 修改时间 且 产物 grep 新符号 0 命中 → **确认陈旧产物**，不是业务逻辑问题。

### 二、dev-server 场景：先证明「代码在跑」再怀疑根因

用户实测「问题依旧」时，**第一动作不是重新归因，而是抓 bundle 证明新代码是否已在执行**。

```bash
# 1) 拿当前 dev-server 的 bundle hash
curl -s http://localhost:<port>/ | grep -oE 'static/js/main\.js\?[a-f0-9]+'
# 2) 直接 grep 新符号（不要落盘，几十 MB 走管道）
curl -s http://localhost:<port>/<那个 hash> | grep -c "<新导出的函数/常量名>"
# 3) 顺手确认探针已清（若本轮加过）
curl -s http://localhost:<port>/<那个 hash> | grep -c "__DIAG_"
```

- 新符号 1+ 命中 = 代码在跑 → 症状仍在 ⇒ **假设不完整**（换取证方向）。
- 0 命中 = 没进 bundle → 先查 watch / 编译，别改业务代码。
- dev bundle 未压缩，导出名会原样出现；`grep -c` 是「出现次数」不是「文件数」，够用作存在性判定。

### 三、dev-server 报类型错但 `tsc` 零错 → 类型检查缓存陈旧

形状：merge / 大批文件变更之后，dev-server 输出 `TS2339: Property 'X' does not exist on type ...` + `[webpack-dev-server] Errors while compiling. Reload prevented.`，而同时：

- 主仓 `tsc --noEmit -p <pkg>/tsconfig.json` 零输出（新代码类型是对的）
- dev bundle 里 grep 新符号 ≥1 命中（JS 产物已是新的）
- **重启 dev-server** → `webpack compiled successfully`、`ERROR in` 0 条

**判定**：JS 新 + 类型报错旧 = ts-loader / fork-ts-checker 的 program 缓存没跟上。**第一动作 = 重启 dev-server**，不许先去改代码、改 tsconfig 或回头重查 merge。重启后仍报错才回到代码排查。判据一句话：**类型报错与 JS 产物互相矛盾时，信 tsc + bundle，重启 dev-server。**

### 四、worktree 内跑构建：workspace 包解析到主仓 → 产物里 0 命中

**触发**：改动跨包（`app/` + `vendor/core`），在 worktree 里做；构建成功、测试绿、tsc 零新增，**上传后线上行为完全没变**。

**机制**：`<wt>/node_modules` 整树是 junction/symlink → 主仓 `node_modules`，其中每个 workspace 包又是**指向主仓的绝对 symlink**；webpack `resolve.symlinks: true` 沿链解析到**主仓副本** → 构建编译的是主仓那份源码，wt 里的改动一行都没进产物。tsc/jest 可能因 tsconfig `paths` 落到 wt 而全绿（假安心），只有真实构建暴露。

```bash
ls -la <wt>/node_modules | grep <pkg>          # target 是主仓路径 = 中招
grep -c "<新符号>" <wt>/app/dist/static/js/main.*.js   # 0 = 改动从未进产物
```

（压缩后 bundle 常是单行，`grep -c` 判有/无够用；要计数用 `grep -o '<pat>' | wc -l`）

**修法：在消费包自己的 `node_modules` 里建就近 junction 指回 wt 副本**（就近优先于根 `node_modules`）：

```powershell
New-Item -ItemType Junction -Path "<wt>\app\node_modules\<pkg>" -Target "<wt>\vendor\<pkg>"
```

- **本次改动涉及的每一个 workspace 包都要覆盖**：漏一个就变成「一部分改动进了产物、一部分没进」，比全没进更难查。
- **不要改成「回主仓构建」绕过**：主仓大概率有未提交改动，会把别人的半成品一起打包上线。
- 修完清一次 `node_modules/.cache/webpack` 再构建：缓存按文件路径建键，换了解析目标后旧缓存可能仍命中。

**门禁（最重要）**：**构建成功 + 测试全绿 ≠ 改动进了产物**。凡是要上传 / 发布产物，上传前必须 `grep` 产物里的新符号 ≥1 命中再动手。

### 五、自起静态服务读 `dist/` 的探针要加 stale mtime 守卫

CDP 探针 / 验收脚本不跑 webpack，只把现有 `dist/` 吐给浏览器 → 改了 `src/` 没重打包 = 测的是旧产物，断言「全绿」是假绿（变异自证时也会错）。

```js
// 探针 main() 首行：dist 产物时脉早于 src 最新时脉 → 直接 throw（不是 warn）
const maxSrc = maxMtime("src/**/*.ts");
if (mtime("dist/bundle.js") < maxSrc) throw new Error("dist/bundle.js is stale — run webpack first");
```

配套：独立复验的**固定顺序 = 先 build 再 jest/probe**。探针的 stale 守卫在 jest 里会表现成**整套件 0 passed / 全 failed**，极易被当成「实现方把代码改坏了」。收到「一个套件里全红」先 grep 探针 stderr 里的 `stale` 关键词：命中 = 只是没重编译 → 重新构建后原样重跑即绿，别去改断言、别回头怀疑实现。落多步复验脚本时把 webpack 放第一段，jest/probe 放后面；wt 里用 `node ../../node_modules/webpack/bin/webpack.js --mode production`（不写 `npm run` / `npx`）；变异自证同样「改 src → 构建 → 跑探针应红 → 备份写回 → 再构建」。

### 六、修复方向（机制化，别手动补编译）

1. **把编译前置到使用方流程**：在发布 / 执行任务序列的**最前**（状态标记任务之后）执行包自身已有的 `yarn build` / `tsc`，**编译失败必须阻断后续动作**（`done(error)`），禁止继续用陈旧产物。
2. **消除逐任务硬拷贝**：多入口时抽一个统一 helper（如 `_publishSeries(steps)`），在 helper 内统一插入编译步骤；`mark_test` / `not_mark_test` 这类状态标记任务保持首步。
3. **不要改 package.json 的 main 去指 src**（会把编译链引入运行时，且发布包消费者拿不到）。

### 七、全量覆盖原则，但用户明确收窄时按用户说的做

**同类消费入口默认应一次性全量接入**，不能只修「用户报的那一个」。

- 做法：`grep` 出**所有**调用被消费包导出的任务 → 逐个判定「是否消费 dist 产物」→ 是则接入；**确实不消费的必须在交付说明里给出逐个判断理由**（任务名 + 依据行号）。
- 口诀：**改了「怎么加载产物」，就得覆盖所有加载产物的人**。
- 🔴 但用户明确要求收窄范围时一律按用户说的做：泛化后若被要求收窄，必须回退其余入口，并让**点名范围之外零痕迹**。
  - 证明基准必须是**改动前的 commit**：`git diff <改动前commit> -- <文件>` 里点名外的任务名 `grep -c` 应为 **0**；
  - 不能用 `git diff HEAD`（那是你自己的 commit，证明不了「没影响其他」）；
  - 收窄后要**如实告知**「哪些入口仍可能消费陈旧产物」，由用户决定。
  - 口诀：**全量覆盖是默认建议，用户要求优先。**

### 八、验证要求（独立实测，不信自报）

1. 真实执行一次编译，**grep 编译产物命中新符号**（贴字面输出）。
2. 新测试套件跑绿（断言任务序列含编译步骤 + 编译失败阻断）。
3. 相关已有 suite 全绿 + `tsc --noEmit` exit 0。
4. TDD 闭环：回滚消费方文件（如 gulpfile）→ 测试必须 **RED** → 恢复 → **GREEN**。

### 九、测试写法参考（可测的契约）

- 加载**真实 gulpfile** + `gulp.tree({deep:true})` 解析任务序列（不要正则解析源码），断言：序列含编译步骤、位置在所有 delete/upload 之前、状态标记任务仍在首步。
- 编译失败阻断：拦截 `child_process.exec` 注入失败 → 断言任务把 Error 回传 `done`，并用 `gulp.series(编译步骤, 探针task)` 断言**探针从未被调用**。
- 放 `test/integration/<主题>/`，并登记进项目的测试分层清单。

### 十、实例：目录里 `.ts` 与同名 `.js` 并存

`mods/x/src/**` 下每个 `.ts` 旁边都有一个**同名 `.js`**（`Data.js` / `Use.js` / `Utils.js` / `Event.js`），是 tsc 产物，且**被 git 跟踪**、长期陈旧。

**判定顺序（别直接下结论）**：

1. 先看 `webpack.config.js` 的 `resolve.extensions` —— 若是 `['.ts','.tsx','.js','.jsx',...]` ⇒ **`.ts` 优先**，构建走源码，改 `.ts` 就生效。
2. 再看入口 import 写的是 `"<mod>/src/Main"`（不带扩展名）还是 `main` 字段（`./dist/static/js/main.js`）。前者走 src，后者走产物。
3. **只有第 1、2 步都指向产物时才是「陈旧产物导致不生效」**；否则那堆 `.js` 是隐患而非当前故障。

仍要同步的原因：`.js` 被跟踪 + 内容陈旧 = 双重陷阱 —— 谁调整 resolve 顺序、或哪个工具直接 `require` 到 `.js`，就会静默跑旧逻辑且不报错。修 `.ts` 时一并同步（tsc 风格：加引号 / 分号、去掉类型 import），并写明「`.ts` 优先」这一事实，别把隐患说成当前 bug。核实手法：`ls -l --time-style=+%H:%M <x>.js <x>.ts` 看 mtime 差；`grep -c "<新符号>" <x>.js` 为 0 即陈旧；同步时**以 `.ts` 为准**整体对齐，别只贴本次改动。

## 判据

- 产物里 `grep -c "<新符号>"` ≥1（不是靠「构建成功」推断）。
- 产物时间戳晚于 src 最新时戳；探针 stale 守卫不命中。
- 发布 / 执行序列里编译步骤位于所有 delete / upload 之前，编译失败会阻断后续任务。
- 测试在回滚消费方后 RED、恢复后 GREEN；`tsc --noEmit` exit 0。

## 常见坑

- **看到「依旧」就重新归因** → 先抓 bundle 证明新代码是否在跑（新符号命中数），省掉两轮。
- **dev-server 类型错 + tsc 零错时去改代码** → 是类型检查缓存陈旧；先重启 dev-server。
- **以为测试绿就说明改动生效** → 编译产物可能根本没被 terser/build 重打；必须 grep 产物。
- **在 worktree 里构建但没建就近 junction** → webpack 解析到主仓副本，改动一行没进产物。
- **只给部分 workspace 包建 junction** → 部分改动进产物，比全没进更难查。
- **回主仓构建绕过** → 会把他人未提交的改动一起打包上线。
- **清缓存漏了 `node_modules/.cache/webpack`** → 换解析目标后旧缓存仍命中。
- **探针不加 stale 守卫** → 没重打包就断言全绿，是假绿；守卫要 throw 不是 warn。
- **套件全红时先怀疑实现** → 先 grep stderr 的 `stale`，可能只是没重编译。
- **把 `main` 改成指向 src** → 编译链进运行时，发布包消费者拿不到。
- **用户要求收窄后仍留其它入口改动** → 用改动前的 commit 做 diff 证明「点名范围外零痕迹」。

## 相关

- `webpack-release-bundle-tuning`：发布档与体积门禁
- `sourcemap-stack-traceability`：map 与反查
- `publish-artifact-rewrite-gate`：改名门禁
