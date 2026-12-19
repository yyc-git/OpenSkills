---
name: symlinked-monorepo-change-verification
description: Use when 跨包改动报错路径指向别处，或 commit 里出现不是你要提交的文件。看错误路径判假错，用解析归属与 pathspec 自证。
license: MIT
tags: [monorepo, symlink, junction, verification, git]
---

# 链接式 monorepo 的改动验证与提交自证

`node_modules` 里的 workspace 包往往是指向**另一份源码**的符号链接 / junction / hoisted 副本。于是有两种病：改了代码但编译读的是别处（假错真旧代码），以及 `git commit` 把你没打算提交的文件一起带走。

## 何时用

- 在 worktree / 独立工作区里改了 workspace 内的库包或后端包，但 `tsc` / 打包器报的错**指向另一个目录**。
- 改了 A 包、B 包 import 它，报「导出不存在 / 类型不兼容」，代码看着没毛病。
- `git commit` 之后发现「提交里的文件不是我要提交的」；或同仓有多个会话并发提交。
- 主仓 dev-server 编译的新功能没生效，bundle 里新符号 grep 为 0。

## 怎么用

### 1. 核心认知：模块解析目录 ≠ 你的工作目录

```bash
ls -la node_modules | grep '^l' | grep -E '<pkg>'
# lrwxrwxrwx  backend -> <repo>/pkgs/backend        ← 指向别处，不是你手上这份
readlink -f node_modules/<pkg>                       # 解析后的绝对路径
cd <app> && node -e "console.log(require.resolve('<pkg>/package.json'))"
```

### 2. 假错判据：看**错误路径**，不看错误文案

| 报错路径指向 | 结论 | 动作 |
|---|---|---|
| 工作区**之外**（另一份检出 / 主仓 / 上游） | 假错（解析到了另一份源码） | 不改代码、不回退改动 |
| **当前**工作区路径 | 真错 | 修 |

### 3. 反向事故：主仓链接被并发改指到另一份检出

在 wt 里跑链接/重装脚本，可能把**主仓** `node_modules/*` 的 workspace 链接大面积改指到那个 wt（实测一次 355 个）。之后主仓编译读的是旧检出：i18n 文案在 bundle 里（走 `paths`），逻辑模块被摇树掉（走 `node_modules`）。

症状：改了 `src` 但新符号 grep 0、却能看到同包的字面量；`Cannot find module '<pkg>/src/新文件'`；打包器报两套检出类型互撞（几十个 `TS2345` 且类型来自两个根路径）。

```bash
# 30 秒判据：指向别处的链接
ls -la node_modules/ | grep -E '->' | grep -v '<repo 名>'
readlink node_modules/<pkg>          # 期望 <repo>/pkgs/<pkg>
```

修法：`cmd /c rmdir <link>` 只删链接（不递归、不碰目标）→ `New-Item -ItemType Junction -Path <link> -Target <repo>/pkgs/<pkg>`。前提：那个 wt 的改动已合进主仓（先 `git log` 确认，否则丢在途代码）。

**修完必须重启 dev-server**：打包器的模块图 / resolve 缓存不随链接变化重建（实测修完链接后 bundle 新符号仍为 0，甚至报一堆样式插件的假错）。但源码**文件**改动 watch 是正常触发的 —— 不要把「新符号 0」一律归因给 watch 盲区。

符号法验证 bundle 的两个小坑：`curl -o /tmp/x.js` 在 Windows curl 上不落盘（MSYS 路径被解释成 `C:\tmp`）→ 后续 grep 到不存在的文件 = 恒 0 假阴性 → 用 `curl -s <url> | grep -o '<符号>' | wc -l` 管道直连。符号 0 的三种解释：链接指错、异步 chunk（换特征串）、tree-shake 改名（用稳定的字面量串）—— 逐个排除。

### 4. 正解 A（首选）：落地到「解析一致」的环境后再验证

工作区里的 `pkgs/<lib>/**` 是你自己的真实文件；commit + 合回主干后它就是唯一那份，解析自然一致。

```bash
git add <点名路径>                          # 禁 git add -A
git reset -q <构建产物目录>                 # 产物不进库
git commit -m "..." -- <上面的路径>
cd <repo> && git merge <wt-branch>
git status --short | grep -c "^ D"           # 必须 0
cd <repo>/<pkg> && npx tsc --noEmit -p tsconfig.json > <scratch>/a.log 2>&1; echo EXIT=$?
```

- 判真过：**EXIT=0 且 0 行输出**。
- **取退出码别用管道**：`tsc ... | tail -5; echo $?` 拿到的是 `tail` 的退出码（恒 0）。

### 5. 正解 B：在工作区内临时自证（落地前就想看到绿）

建**临时**配置、跑完即弃：
- `<scratch>/tsconfig.verify.json` —— `extends` 真配置，用 `paths` 把包名映到工作区本地源码（`extends` 会整体替换 `paths` 对象，漏抄原有项会引出新错）。
- `<scratch>/webpack.verify.js` —— 复制真配置，加 `resolve.alias`。

### 6. 就建有近 junction（比临时配置更简、零污染）

先判据：从**被测包目录**跑一行，看 `require.resolve` 落在哪。

```bash
cd <wt>/<pkg> && node -e "console.log(require.resolve('<libpkg>/package.json'))"
# 期望含 wt 名；输出主仓路径 = 「在 wt 改 <libpkg>，测试仍读主仓旧副本」
```

根 `node_modules` 用 junction 共享后，所有 workspace 包都解析到主仓 → wt 里改库包，wt 的测试读的仍是主仓旧副本（不报错）。正解 = **只给被测包建就近 `node_modules`**：

```powershell
New-Item -ItemType Directory -Path '<wt>\<pkg>\node_modules' -Force | Out-Null
New-Item -ItemType Junction -Path '<wt>\<pkg>\node_modules\<libpkg>' -Target '<wt>\pkgs\<libpkg>' | Out-Null
```

- Node 解析顺序「就近 > 根」→ 该包内 `<libpkg>` 走 wt，其余依赖仍落根 junction（免二次 install）。
- 这是**局部**重指；与「重指全局让测试变绿」方向相反（全局重指会把解析拉回主仓、wt 改动失效），别混用。

**开工前四项自检**（缺一项 = 白跑一轮）：
1. `require.resolve` 落到 wt；
2. 被测包 suite 先跑一次基线，把字面数字写进计划（才有「改前绿」对照）；
3. **未跟踪夹具手动拷入**：`git worktree add` 不带任何未跟踪文件（导出的 dump、生成脚本、规格文档等）；
4. 任何 brief/预算类门禁在 wt 内跑（脚本是 tracked，wt 里有）。

### 7. 根 junction 不够：工具链按「被调包」解析

现象（根 `node_modules` 已链接到主仓）：`Invalid transformer module: "<repo>/node_modules/ts-jest/..."`、`Cannot read properties of undefined (reading 'testEnvironmentOptions')`、`Cannot find module '<别的包>/node_modules/jest-cli/bin/jest.js'`。

机制：集成测试 config 常写 `require.resolve("ts-jest", { paths: ["<repo>/<app>"] })`；该目录在 wt 里没有自己的 `node_modules` 时解析回落到根 → 根上的老版本与当前 jest 不兼容。

```powershell
New-Item -ItemType Junction -Path '<wt>\<app>\node_modules' -Target '<repo>\<app>\node_modules' | Out-Null
```

```bash
cd <wt> && node <app>/node_modules/jest/bin/jest.js -c test/integration/<topic>/jest.config.js --no-cache --forceExit
```

- 判据：`require.resolve('ts-jest',{paths:['<wt>/<app>']})` 落在同版本；suite 打印字面 `Tests: N passed`。
- **不要把这个现象上报成「jest 环境坏了」**：它修得动，且实现方常据此跳门禁。

### 8. 提交完整性自证

**铁规：`git add <paths>` 之后，`git commit` 必须同样带 pathspec。**

```bash
git diff --cached --name-only            # 提交前看暂存清单（不是 git status）
git commit -m "..." -- <path1> <path2>   # 提交时显式限定
git show --stat --oneline HEAD           # 提交后：message ↔ 文件清单必须对得上
```

污染形态与处置：
- 并发会话跑 `git add -A` 把它自己的文件放进同一索引 → 你裸 `git commit` 就一起提走。
- 更阴的变体：你的 `git add` 撞上 `.git/index.lock` **静默失败**，索引里别人的文件还在 → 裸 commit 后 `git show --stat` 显示「message 是你的、文件是别人的」。
- 判定：message 与文件清单不匹配 = 已污染。恢复：等锁消失（先确认无 git 进程才可删锁）→ 重新点名 `git add` → 带 pathspec commit → 再 `git show --stat` 核对。
- 已污染的 commit **不要 amend / reset**（改写历史不可逆，可能抹别人内容）→ 如实报告 + 给选项。

删锁前提：

```bash
ls -la .git/index.lock; sleep 10; ls -la .git/index.lock   # 还在 → 大概率活跃进程，等
ps -W | grep -i '[g]it'                                     # 无进程 → 才可删
```

删锁后 staging 已丢，**必须重新 `git add` 并重新核对 `--cached`**。

### 9. worktree 里跑 tsc 会被「编译两份」骗

错误列表会同时出现两套路径：相对路径（wt 自己的文件）与 `<wt>/../<主仓>/<pkg>/src/...`（主仓副本，经 workspace 链接进了编译图）。

🔴 **只看「改动文件 0 命中」证明不了 wt 的新代码被编译过** —— 主仓那份是旧代码。正确核法（两个条件都要）：

```bash
cd <wt>/<pkg>
npx tsc --noEmit -p tsconfig.json --listFiles > <wt>/<scratch>/listfiles.txt   # 条件 1
grep -c "<wt 绝对路径>/<本次改动文件>" <wt>/<scratch>/listfiles.txt            # 必须 ≥1
npx tsc --noEmit -p tsconfig.json > <wt>/<scratch>/tsc-after.txt 2>&1          # 条件 2
grep -c "<本次改动文件>" <wt>/<scratch>/tsc-after.txt                          # 必须 0
```

- 重定向一律用**绝对路径**：在子包目录写 `../scratch/x.txt` 指向不存在的目录 → 整条命令失败、输出丢失。
- **不要拿总错误行数当基线**：两套副本让总数浮动；只看**改动文件命中数**。
- **不要去重指 junction 消噪音**（把解析拉回主仓 = wt 改动失效）。
- 归因「本次新增了几个错」在 wt 内做**选择性回退对比**：备份改动文件 → 只 `git checkout -- <该文件>`（禁 `checkout -- .`）→ 跑一次记条数 → 还原再跑 → 条数不增 + 改动文件 0 命中 = 零新增。错误文本里同时出现两个仓路径 = 双路径噪声，先按环境噪声排除，别当回归上报。

### 10. git-bash 里 `ln -s` 建目录软链会退化成复制

```bash
powershell -NoProfile -Command "(Get-Item '<wt>\node_modules').LinkType"   # 期望 Junction；空 = 复制
```

正确做法：`cmd //c mklink /J "<wt>\node_modules" "<repo>\node_modules"` 或 `New-Item -ItemType Junction`。已误拷成复制目录：能跑，但改主仓依赖不会同步过来。

## 判据

- 假错 vs 真错：**看报错里的文件路径**是否在当前工作区。
- 解析归属：`require.resolve('<pkg>/package.json', { paths: ['<wt>'] })` 落在 wt 自己。
- 类型检查：`tsc --noEmit` 重定向后读 EXIT；双份副本场景下要求「改动文件 0 命中」且改动文件进了 `--listFiles`。
- 提交：`git show --name-only --format= HEAD` == 你点名的文件集。
- 链接：`readlink` / `(Get-Item).Target` 指向本仓，`LinkType=Junction`。

## 常见坑

- **因工作区内报假错就回退跨包改动** → 落地后主干缺键/缺导出。
- **为了让工作区解析正确去改主仓那半边源码** → 污染 + 撞车。
- **为了让解析指向自己而删掉链接** → 依赖丢失，运行时读到两份不同代码。
- **用管道后 `$?` 判 tsc 结果** → 恒 0 → 重定向到文件再读退出码。
- **裸 `git commit`** → 「我只 add 了自己的文件」不成立（索引里有别人的）。
- **在主仓 `node_modules` 里重指全局链接** → 别人正在用的解析被改 → 只做局部就近链接，或改完立刻重启服务并复核。
- **修完链接不重启 dev-server** → 模块图缓存仍给旧 bundle。
- **`curl -o /tmp/x.js` 后 grep** → Windows 下没落盘 → 管道直连。
- **`git checkout -- .` 做回退对比** → 连带回退并行会话的在途改动 → 只点名单个文件。
- **`ln -s` 建目录链接** → 整棵复制、白占空间且不同步。

## 相关

- worktree 依赖共享：[git-worktree-junction](../git-worktree-junction/SKILL.md)
- 提交范围门禁：[parallel-session-git-safety](../parallel-session-git-safety/SKILL.md)
- 解析异常分诊：[monorepo-dependency-resolution](../monorepo-dependency-resolution/SKILL.md)
