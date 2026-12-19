---
name: git-worktree-junction
description: Use when 用 worktree 并行开发 monorepo：建立 wt、用目录链接共享依赖、判「wt 到底在读谁的代码」、合回主分支与清理。包括真实踩过的坑与判据。
license: MIT
tags: [worktree, junction, monorepo, nodejs, git]
---

# git worktree + 目录链接（junction）实战手册

用 `git worktree` 隔离并行开发，但**不重新 install 依赖**：用目录链接（Windows junction / 目录 symlink）让每个 wt 共享主仓的 `node_modules`，同时保证「wt 里改的 workspace 包，构建和测试真的读 wt 那份」。

核心命题：**wt 里跑出来的绿和红，只有在「解析归属正确」的前提下才算数。** 判据永远落在「谁解析到了谁」上，不落在「命令有没有成功退出」上。

## 何时用

- 要在同一仓库并行做两条以上的改动（多个会话 / 多个任务），需要分支级隔离。
- 仓库很大、`yarn install` 很慢，建一个 wt 就要重装一遍依赖不可接受。
- 已经在 wt 里改了 workspace 内的库包，但构建/测试结果看起来还是主仓旧代码。
- 需要一条机械判据回答「这个 wt 现在到底在读谁的代码」。

## 怎么用

### 1. 建 wt：后台跑、绝对路径、建完立刻验

```bash
# 路径必须绝对：相对路径按 -C 目录解析，会把 wt 建进主仓内部
git -C <repo> worktree add <abs>/wt-<task> -b wt-<task> <base-ref>
```

- **大仓必须后台跑**：前台 120s 超时会杀掉进程，留下半成品 + git 锁。用后台执行 + 完成通知，别轮询。
- 超时被杀后报 `Another git process seems to be running`：worktree 的 git 元数据在 `.git/worktrees/<worktree 目录名>/`（注意是**目录名**，不是分支名）→ 删那里的 `index.lock`。
- 建完立刻验：`git -C <wt 绝对路径> log --oneline -1`。原生 git 不认 MSYS 风格路径（`/d/...`），会报 `cannot change to`。
- 独立 install 慢的一个常见原因：`yarn.lock` 被 ignore 了 → 新 wt 没有 lock → 全量解析被 registry 限流。要么先 `Copy-Item` 主仓 lock 再装，要么走下面 §2 的链接方案。
- 删 wt 前先删链接本身（只删链接、不递归），再 `git worktree remove --force`，否则 Windows 报 Permission denied；之后 `git worktree prune`。**手工 `rm -rf` 会跟随链接删主仓 `node_modules`。**

### 2. 依赖布局：两种形态，只有一种是对的

**坏形态：整树 junction（wt 的 `node_modules` 直接链主仓）**

```text
<wt>/node_modules                   -> <repo>/node_modules
<repo>/node_modules/<workspace 包>  -> <repo>/pkgs/<包>
```

`realpath` 与主仓完全同一目录 ⇒ 里面每个 workspace 链接都指向主仓绝对路径 ⇒ 在 wt 里改 `src`，打包器 / 测试框架 / 类型检查**全部解析回主仓旧副本**（而 tsc 干净、测试照绿）。实测这种 wt：三百多个 workspace 包里指向主仓 357 / 指向自己 0。

**好形态：实体目录 + 逐项 junction**

```text
<wt>/node_modules/                 （wt 内的实体目录）
  ├─ <workspace 包> -> <wt>/pkgs/<同一包>     ← 指向本仓自己的副本
  ├─ <第三方依赖>    -> <repo>/node_modules/<同名>  ← 共享主仓，只读使用
  └─ 文件项（如 .yarn-integrity）→ 复制，不能建链接
```

做法（脚本化，一次到位）：① 若根 `node_modules` 是 junction，只删链接本身（不递归、不碰主仓）；② 建实体目录，遍历主仓 `node_modules` 的每个条目，目标属于 workspace 的指到 wt 对应路径、其余指主仓原路径；③ 文件项复制。上千个条目、三百多个 workspace 包，耗时几分钟。

**还要级联嵌套 junction**：只链根会在跑脚本时报 `Cannot find module '.../<pkg>/node_modules/webpack-dev-server/bin/...'` —— yarn 1 的 bin 解析走**各包自己的嵌套 `node_modules`**（通常被 ignore 排除，wt 检出后不存在）。把主仓每个 workspace 下的 `node_modules` 也逐项链过来。

**再补包级 junction**（工具链很强地依赖它）：

```powershell
New-Item -ItemType Junction -Path '<wt>\<app>\node_modules' -Target '<repo>\<app>\node_modules'
```

- 为什么要包级：集成测试 config 常写 `require.resolve("ts-jest", { paths: ["<repo>/<app>"] })` —— 该目录不存在时静默回落到根上的老版本 → `Invalid transformer module`；tsconfig 的 `types: ["jest"]` 同理回落到根上的旧 `@types` → 一堆 `TS2339`（只在 wt 出现、主仓 0 条）。
- 建链成本 1 秒，比「判定环境坏了、门禁跑不了」便宜一个量级。**别把这种红写成「环境坏」上报**：补链后再跑。
- 修法二（换对入口）：用该包自己的 `jest` bin，`node <app>/node_modules/jest/bin/jest.js -c <config> --no-cache --forceExit`。
- ❌ 禁止为绕开它改 jest config（放宽 transform / 关 diagnostics / 换 runner）—— 拿测试迁就环境。

### 3. 判「这个 wt 在读谁的代码」：只认归属计数

```bash
# 单包解析归属（注意必须传 paths，否则按脚本自身目录解析 → 全量 FAIL 像「找不到包」）
node -e "console.log(require.resolve('<包>/package.json', { paths: ['<wt>'] }))"
# 抽样看链接目标
powershell -NoProfile -Command "Get-ChildItem '<wt>\node_modules' -Force | Where-Object LinkType | Select-Object -First 5 Name,Target"
```

三条同时成立才算过：

1. **归属计数**：指向自己的数量 = 分母 − 失败数（分母固定；不接受「裸计数 0」—— `node_modules` 根本不存在时类型检查也能报 0 条主仓路径）。
2. **抽样 Target**：挑 3 个 workspace 包（含一个你正在改的库包）看 Target 指 wt 自己；再抽 1 个第三方依赖确认指主仓。
3. **真跑一条测试**：且断言落在这轮改动的包上（能跑通 ≠ 跑的是新代码）。

细节（都踩过）：
- 有些包因 `exports` 限制永远 `require.resolve` 失败（典型是只导出 `/browser`、`/node` 子路径的框架包）→ 分母固定扣除，**禁把失败当污染**；需要它们时用 `fs.realpath(node_modules/<name>)` 兜底。
- 「改了一半」最难查：实测有 wt 是「→自己 350 / →主仓 7」（缺的包在 wt 基线里没有）→ 症状是新 API 报 `TS2554 Expected N arguments, but got N+1`。
- 判据语义：命中路径的**归属**比裸计数重要。落在 `<repo>/<包>/node_modules/` 下的第三方 `.d.ts` 是可接受的（经包级 junction 的 realpath）；出现 `<repo>/pkgs/` 或 `<repo>/<包>/src` 这类 workspace 源码路径才算污染。
- **应然态只有一种**：任意仓 R 的 `node_modules/<workspace 包>` 的 realpath 必须落在 R 自己内；唯一例外是跨仓共享包白名单（按「包名 + 绝对 target」精确登记）。「wt 指向主仓」不是可接受状态，是缺陷。
- 首次用体检脚本先**自检基线**：在干净主仓跑，应得「指向自己 = 全部、指向主仓 0」；若主仓都报污染，先查它扫的根目录对不对。
- **同一件事别造第 5 个脚本**：管「workspace 链接指向」的脚本一旦口径各异，每出问题就临时再造一个，这才是同类事故反复重演的机制原因。改现有那一个，并保证 `--check` 只读、输出计数、不与安全闸互相抵消。

### 4. wt 里跑类型检查：两个假红源

`tsc --noEmit` 在 wt 里可能给两套路径：

- **双份源码**：主仓副本经链接进了编译图 → 同名类型互不兼容（`import("<wt>/...")` 不是 `import("<repo>/...")`）。
- **缺包级 junction**：报 `TS2339 Property 'setSystemTime' does not exist on type 'typeof jest'` 这类「类型不存在」。

判据与做法：
- 先按 §2 补齐包级 junction，再跑；**补后仍有的**才分析。
- 判据 = **本次改动文件 0 命中** + 改动文件在 `--listFiles` 里（≥1 命中）。只看「改动文件 0 命中」不算：主仓那份是旧代码，它 0 命中不说明任何事。
- 不要拿总错误行数当基线（两套副本会让总数浮动）；不要为消音去重指链接（会把解析拉回主仓）。
- 想把噪音收敛：临时 tsconfig `extends` 真配置并只覆盖 `paths`（`extends` 整体替换 `paths`，漏抄原有项会引出新错），把裸包名映射到 wt 自己 —— 常能把几十条类型不兼容压到个位数既有错误，这时总条数可以当基线。
- 归因「本次新增几个错」在 wt 内做选择性回退：备份改动文件 → 只 `git checkout -- <该文件>`（禁 `checkout -- .`）→ 跑一次记条数 → 还原再跑。

### 5. wt 里跑测试的假绿源

- `Tests: 0 total` 配 `Test Suites: N failed` = **套件加载期失败**，不是「没用例」。既有 BDD 套件常按 cwd 找 feature → 必须在那个包目录下跑。
- 测试框架 config 借外部/别的包版本时，复现它的字面之前先读那份 config：必须是仓库标准 config 的展开（继承 testMatch / moduleNameMapper / 断言面，只换 transform / runner 路径）。若 testMatch 或断言相关配置被改过，数字不可信，用标准 config 复跑。
- 拿不到 shim 时的绕行：用 `createRequire` 直指版本确定的 `jest-cli`，config 里 runner / transform / environment 写绝对路径；临时 runner 留在 `<scratch>/`（验收复跑要同一把尺）。
- 退出码：`| tail` / `| head` 会把失败吞成 0，判据只认字面 `Tests: N passed` 或重定向后读 `$?`。
- 基线对比（主分支的 master 被主仓占着时）：不要 `git checkout <main>`（同一分支不能在两个 wt checkout，会报 already checked out）→ 在 wt 里 checkout **分叉点**的 detached HEAD：`BASE=$(git merge-base <main> wt-<task>); git checkout "$BASE"` 跑基线 → **务必切回**。基线数字与本次数字逐位相同 = 预存红；本次更红 = 本次引入。

### 6. wt 的 dev-server 生命周期

- **起**：`cd <wt>/<app> && DEVSERVER_PORT=<空闲端口> yarn <dev-server 脚本>`。
  - 该脚本通常定义在**子包的 `package.json`**，不在仓根（在根跑报 `Command "webpack:dev-server" not found`，yarn 仍可能 exit 0，日志里只有一行 error）。
  - **「进程起来了」≠「服务就绪」**：`netstat -ano | grep ":<port> "` 有 LISTENING，且日志出现 dev-server 的 `Project is running at`。只看后台有 pid 就汇报「正在编译」= 把一个失败的服务当成在跑。
  - 起之前确认端口空；wt 用独立端口和独立打包缓存（共享缓存会互相干扰）。
- **归属必核**：由端口取 pid → 进程命令行必须含你的 **wt 绝对路径**。只有端口能连不算就绪。
- **关**：任务结束立刻关。收尾判据 = netstat 该端口无 LISTENING（不是 stop 命令 exit 0；stop 报「没找到进程」≠ 已停）。
- 收尾汇报里 dev-server 数必须为 0；wt 目录可留，**进程不许留**。
- 改了构建配置必须重启服务（配置在进程启动时加载，watch 只热更源码）。

### 7. 合回主分支

```bash
cd <wt> && git add <点名路径> && git commit -m "..."          # 禁 git add -A
cd <repo> && git cherry-pick <sha>                            # 或 wt 内 rebase 后 merge --ff-only
git show --name-only --format= HEAD                           # 恰好本任务文件
```

- **禁 `git merge wt-xxx` 整条分支进主分支**（有实测删掉数千文件的案例）、**禁 `git stash pop` 当合并手段**、**禁 `git reset --hard`**。
- 小改也一样走这条流程：建 wt → 改 → wt 内 tsc → wt 内点名 commit → 主分支 cherry-pick（主分支索引干净时不会被挡，不必 stash）。
- 主分支索引里有别人已 staged 的文件时，merge 会把整个索引提交 → 用 cherry-pick 或先把别人条目留着只点自己的路径。
- 主分支已经在同一批文件上被推进：wt 内 `git merge <main> --no-edit` → 重跑 key suite → 主分支 `git merge --ff-only <wt-branch>`，不 cherry-pick 同批 hunk。
- cherry-pick 失败会留 sequencer，下一条报 `already in progress` → `git cherry-pick --quit`（已 `--continue` 过）或 `--abort` → `git status --porcelain | wc -l` = 0 → 重跑。
- 出错恢复不用 `reset --hard`：`git revert --no-commit HEAD` 或 `git checkout HEAD -- <path>` 都保留历史。

### 8. 清理

- 不要手工递归删 wt 目录（会跟随链接删主仓 `node_modules`）。
- 顺序：删 wt 内的链接本身（只删链接）→ `git worktree remove --force <wt>` → `git worktree prune` → 需要时删分支。
- 批量清理用脚本并先 dry-run；带未提交改动的 wt 先把 patch 存档再删。

### 9. 自己写建链脚本时的三条坑（血泪）

1. **`.ps1` 文件必须纯 ASCII 或带 UTF-8 BOM**：无 BOM 的 UTF-8 中文注释被 PowerShell 5.1 按 ANSI 解码 → `ParserError`，而外面包一层 `| tail` 后 exit code 仍是 0，看着像「跑完了没输出」。
2. **别在 git-bash 里用 `powershell -Command "...\..."` 拼批量脚本**：转义被 bash 吃掉 → 所有链接的 Target 塌成根目录（实测两千个全废）。把 `.ps1` 写进文件再 `powershell -NoProfile -ExecutionPolicy Bypass -File <file>`；路径比较前归一化分隔符（反斜杠 vs 正斜杠用 `-like` 永不命中）。
3. **脚本打印「已创建」不算数**：判据只认 `Get-Item <wt>\node_modules -Force` 的 `LinkType=Junction`。实测脚本因「目录已存在走跳过分支」而根链接根本没建。
4. `mklink /J` 在某些 git-bash 里只打 cmd banner 不执行 → 一律用 `powershell -NoProfile -Command 'New-Item -ItemType Junction ...'`（外层单引号防 `$` 展开）。

## 判据

- **wt 建好**：`git -C <wt> log --oneline -1` 有输出（用绝对路径）。
- **解析归属**：抽样 3 个 workspace 包 Target 指 wt 自己、1 个第三方依赖指主仓；归属计数「指向自己 = 分母 − 失败数」；若干包因 `exports` 限制解析失败不计入污染。
- **类型检查**：本次改动文件 0 命中且该文件在 `--listFiles` 里。
- **测试**：字面 `Tests: N passed`（N>0），且 `Test Suites:` 无 `failed`；基线对比逐位相同才算预存红。
- **服务**：端口 LISTENING + HTTP 200 + 进程命令行含 wt 路径；收尾时监听数 0。
- **合回**：`git show --name-only --format= HEAD` == 本任务文件集；`git status --short | grep -c "^ D"` = 0。

## 常见坑

- **整树 junction 链主仓** → 改 wt 的库包，打包器/测试读主仓旧副本，而测试照绿、tsc 照干净 → 换「实体目录 + 逐项 junction」，并用归属计数验证。
- **只链根 `node_modules`** → 跑脚本报 `Cannot find module '.../<pkg>/node_modules/.../bin/...'` → 级联嵌套 junction（各包自己的 `node_modules`）。
- **只补被测库包的链接，漏了测试框架解析的那个包** → `Invalid transformer module` / `TS2339` 只在 wt 出现 → 凡工具链会解析依赖的包都建包级 junction。
- **node_modules 不存在时 tsc 也报 0 条主仓路径** → 裸计数 0 是假绿 → 看归属计数 + 抽样 Target + 真跑一条测试。
- **探测脚本不传 `{paths:[<wt>]}`** → 按脚本自身目录解析，看起来「全都找不到包」 → 显式传 paths。
- **`git worktree add` 用相对路径** → wt 建进主仓内部，后续另建一个无 git 的假目录，报 not a git repository → 用绝对路径。
- **前台建 wt 超时** → 半成品 + 锁残留 → 后台跑；锁在 `.git/worktrees/<目录名>/index.lock`。
- **手工 `rm -rf <wt>`** → 跟随链接删主仓依赖 → 先删链接本身再 `worktree remove --force`。
- **.ps1 里有中文注释** → PS 5.1 解析崩，包一层管道后 exit 0 看着像成功 → 纯 ASCII 或加 BOM。
- **信脚本 stdout「已创建」** → 实际没建 → 验 `LinkType`。
- **端口在听就以为服务是自己的** → 服务的是主仓旧代码 → 查进程命令行。
- **wt 里 `git merge <main>` 去补落后** → 有重叠时按 merge 语义重算两侧文件，删文件事故多起于此 → rebase + `--ff-only`，且先 grep 重叠文件。
- **cherry-pick 报 `already in progress`** → 上一次没收拾 → `--quit` 后重跑，别 `--abort`（会还原已清理的现场）。
- **在 wt 里 `git checkout <main>` 做基线** → 主分支已被主仓 checkout，报 already checked out → checkout 分叉点 detached HEAD，跑完切回。

## 相关

- 合回主分支的完整交付流程：[worktree-delivery-to-main](../worktree-delivery-to-main/SKILL.md)
- 体积与 install 慢：[node-modules-optimization](../node-modules-optimization/SKILL.md)
- 链接式 monorepo 的改动验证：[symlinked-monorepo-change-verification](../symlinked-monorepo-change-verification/SKILL.md)
