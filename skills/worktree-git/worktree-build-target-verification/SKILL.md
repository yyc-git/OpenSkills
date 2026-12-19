---
name: worktree-build-target-verification
description: Use when 在 worktree 里构建/发布后线上行为没变，或「已实现」但产物里 grep 不到新符号。三步判「解析目标 / 产物符号 / 运行目标」，缺一不可。
license: MIT
tags: [worktree, junction, build, verification]
---

# worktree 构建目标验证（改了代码但产物没变）

## 何时用

- 在 worktree 改了代码、构建成功、发布后行为没变。
- 编码智能体自报「已实现」，但产物里 grep 不到新符号。
- dev-server / 打包器 / 测试框架加载的模块解析到了**主仓**路径。
- worktree 里 `tsc` 报错路径指向主仓，或测试套件 `Tests: 0 total`。

## 怎么用

### 1. 根因：共享依赖时链接是两段

```text
<wt>/node_modules                      -> <主仓>/node_modules        （整目录软链）
<主仓>/node_modules/<workspace 包>     -> <主仓>/pkgs/<包>           （workspace 包又链回主仓源码）
```

⇒ 在 wt 里构建，`<workspace 包>` 解析到**主仓源码**。主仓那份还没合并你的改动 → 产物是旧代码，而**构建照常成功、没有任何报错**。

### 2. 判据三步（缺一不可）

```bash
# ① 解析目标：必须指向 wt 内的包
ls -la <wt>/node_modules/<包>
cd <wt> && node -e "console.log(require.resolve('<包>/package.json'))"

# ② 产物符号：0 = 构建没读到新代码，别急着发布
grep -c "<本次新符号>" <构建产物>

# ③ 运行目标：dev-server 端口 / 测试场景的 URL 必须是你想验的那份
#    端口在听 ≠ 服务你的工作区 —— 查监听进程的命令行确认起在哪个 checkout
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"ProcessId=<pid>\" | Select-Object CommandLine"
```

- ③ 的典型坑：测试场景不写 url 时默认打主仓的端口 → 测的是主仓代码、断言全红还查不出所以然。

### 3. 修法：就近建立链接（局部覆盖）

在**使用方包内**建子包链接指回 wt（就近优先于根 `node_modules`）：

```powershell
New-Item -ItemType Junction `
  -Path   "<wt>\<app>\node_modules\<包>" `
  -Target "<wt>\pkgs\<包>"
```

建完用判据 ① 复核一次。要整棵树都指向 wt（含全部 workspace 包），用「实体目录 + 逐项 junction」的完整形态，见 `git-worktree-junction`。

### 4. 同族的另外两种「跑过了但验的不是它」

**a) tsc 报错路径指主仓 = 链接导致的假红，不是代码错**

跨包 import 会顺着上面的链解析到主仓源码 → 「wt 新增的 export 在主仓不存在」→ `TS2339 Property 'x' does not exist on type 'typeof import("<主仓>/…")'`。

- **判据就看报错里的路径**：指主仓 = 环境假红；指 wt = 真错。
- 证伪配方（验完删临时文件）：在 wt 的包目录建临时 tsconfig，`extends` 原配置并只覆盖 `paths`，把跨包前缀映射回 wt 自身（注意 `extends` 会整体替换 `paths` 对象，漏抄原有项会引出新错）；跑一遍：本任务文件 0 命中 = 假红。
- 真是错的一种：手写的 `.d.ts` 漏同步。仓库跟踪的 `Main.d.ts` 这类声明文件里新增的导出必须同步声明（判据：`grep -c '<新符号>' <包>/src/Main.d.ts` 与 `Main.ts` 同时命中）。

**b) 测试框架 `Tests: 0 total` = 套件根本没加载**

- `Test Suites: N failed` 配 `Tests: 0 total` = **加载期失败**（找不到 feature、模块解析失败、语法错），不是「这个套件本来就没用例」。看到 0 total 先读失败原因，别解释成基线差异。
- 既有 BDD 套件里 `loadFeature("test/integration/<topic>/x.feature")` 是**相对 cwd** 的 → 必须在那个包目录下跑；在仓根跑就全员找不到文件。判据：报错路径里出现 `<wt>/test/...`（少了包目录一层）= cwd 错，不是文件丢了。
- 新建套件用 `__dirname` 定位 feature，不要跟着写 cwd 相对。

### 5. 铁律

- **不要在主仓构建**：主仓常带其他工作流的在途改动（`git status` 非空）→ 会把别人半成品一起打包上线。
- **「构建成功」≠「代码进去了」**：每次构建完先 grep 产物符号，再谈发布。
- 汇报「已上线/已修复」前必须能贴出「产物 grep 命中」那一行证据。

## 判据

- 判据 ①②③ 三条同时成立：`require.resolve` 落 wt、产物含新符号 ≥1、运行进程命令行含 wt 路径。
- tsc 假红：报错路径在另一份检出，且临时 `paths` 映射后本任务文件 0 命中。
- 测试套件：`Tests: N passed` 且 `N > 0`，且套件里含本次改动触发的断言。

## 常见坑

- **在主仓构建** → 别人的在途改动一起上线 → 构建/发布只在干净 wt 里做。
- **看到「构建成功」就发布** → 产物是旧代码 → 先 grep 产物符号。
- **只看端口在听就说服务是你的** → 可能是主仓的 dev-server → 查进程命令行。
- **把 `Tests: 0 total` 当「本来没用例」** → 加载期失败被掩盖 → 读失败原因。
- **在仓根跑需要 cwd 的 BDD 套件** → 全员找不到 feature → `cd` 到包目录，或改 `__dirname` 定位。
- **把 tsc 报错路径指主仓当真错** → 改代码补 `as any` / 改 import → 按路径判定，假红不修代码。
- **只给被测库包建链接，忘了测试框架自身解析的那个包** → `Invalid transformer module` → 凡工具链会去解析依赖的包都要建链。

## 相关

- worktree 建立与完整依赖布局：[git-worktree-junction](../git-worktree-junction/SKILL.md)
- 链接与解析验证：[symlinked-monorepo-change-verification](../symlinked-monorepo-change-verification/SKILL.md)
