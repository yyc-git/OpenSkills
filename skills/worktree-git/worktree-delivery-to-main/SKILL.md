---
name: worktree-delivery-to-main
description: Use when 在 worktree 里做完改动、要合回主分支并证明「真进去了」。按固定顺序落地，用祖先关系、树内内容与产物证据收尾。
license: MIT
tags: [worktree, git, cherry-pick, delivery]
---

# 把 worktree 改动交付回主分支

核心命题：**改动在 worktree 里「测试绿」不等于主分支有它；合并动作本身会吞掉别人的文件、也会删掉自己的文件。** 交付的判据只有两条：主干树里真的有这份内容，以及门禁数字是在主干上跑出来的。

## 何时用

- 实现在 worktree（下称 wt）里完成，要合回主分支、进入手工验收或交付。
- 要从 wt 把改动搬回主分支，但主分支上有别人未提交的在途改动。
- `cherry-pick` / `merge` 被挡、被报「有差异文件」，或你不确定改动是否已经在主干里。
- 交付前要向用户证明「你测到的就是本次新代码」。

## 怎么用

### 0. 顺序（缺一步就会丢东西）

```text
wt 内 git add <点名路径> → wt 内 git commit → 主分支 git cherry-pick <sha>
  → 核验 →（必要时）主分支补一次 docs commit
```

- **禁 `git merge wt-xxx`**（有实测把分支整体合入后删掉数千个文件的案例）、**禁 `git stash pop` 当合并手段**、**禁 `git reset --hard`**。
- `git add` 必须点名路径，禁 `-A`：主分支常带别人未提交的改动。
- 建议先建 wt 再开工；`git worktree add` 的路径写**绝对路径**（相对路径会按 `-C` 目录解析，建到主仓内部）。

### 1. 进验收前必须先合回主分支

**合并不是可选项，也不该写成「待确认」。** 用户在跑的是主分支（或主分支上的 dev-server）；不合回去，他测的全是改动前行为。

```bash
# 判据：wt 分支上的改动路径与主分支零差异
git diff <main> <wt-branch> -- <本次改动的路径清单> | wc -l      # 期望 0
git merge-base --is-ancestor <我的commit> <main> && echo IN_MAIN || echo NOT_IN_MAIN
```

- 判据 = 两条都过。只看脚本字样不够，见 §5 的「方向性假红」。
- 手工验收是多批次的：**每一批反馈修完、wt 内验过，就当轮合回**，别攒到最后。

### 2. 合并手段三选一，按条件选

| 条件 | 手段 |
|---|---|
| 主分支没在本次这些文件上被推进 | wt 内 commit → 主分支 `git cherry-pick <sha>`；或 wt 内 `git rebase <main>` 后主分支 `git merge --ff-only <wt-branch>` |
| 主分支已在同一批文件上被推进 | wt 内 `git merge <main> --no-edit` → **重跑本任务的 key suite** → 主分支 `git merge --ff-only <wt-branch>`（不要 cherry-pick，会撞同批 hunk） |
| 主分支历史被重写 / 不能做 merge 或 rebase | 只按路径搬内容（`git checkout <main> -- <paths>` 或 `git show`）→ 在主分支跑该包全门禁 |

```bash
# 首选路径：rebase + 快进（不产生 merge commit）
cd <wt> && git rebase <main>
cd <repo> && git merge --ff-only <wt-branch>      # 失败即停，绝不半途改文件
```

- `git merge <main>` 进 wt 前先量重叠：`git log --oneline <wt-base>..<main> --name-only | grep -E "<本次改的文件>"`。有重叠时 merge 会按 merge 语义重算两侧文件，删文件的历史事故都从这一步开始；**「这次零冲突」不是许可**。
- `--ff-only` 之后主分支的 commit 视图里可能看不到你的 commit（并行会话又推进了）——判断只看 §5 的三条自证，不看 `git log -N`。

### 3. 合之前四查（各一条命令）

```bash
git rev-list --count <wt-base>..<main>                          # ① 主分支领先多少（base 太旧 → 先 rebase/merge）
git status --short | grep -E "^ D"                              # ② 必须是 0
git diff --cached --name-only                                   # ③ 主分支索引里有没有别人已暂存的文件
git status --short | grep -cE "^(UU|AA|DD|AU|UA|DU|UD)"         # ④ 主分支是否处于别人的 merge 中途（>0 = 停手）
```

- ③ 非空时不要用 `git merge` 进主分支（会把整个索引一起提交）；走 cherry-pick，或先把别人的条目留在索引里只点自己的路径。
- ④ 非空或 `.git/MERGE_HEAD` 存在 = 别人半个 merge 没解完：**`git commit -- <paths>` 会报 `cannot do a partial commit during a merge`**，这是信号不是写法问题。停手、报告，禁 `merge --abort`。
- base 太旧时，agent 的「自测全绿」可能是**旧管线对旧产物**的假绿：先比主分支上那几个文件的现状（`git show <main>:<file>` / `grep -c <新符号>`），再决定是否整条合回来。

### 4. cherry-pick 卡住时的处理

**a) 被未跟踪副本挡住**（`untracked working tree files would be overwritten`）：

```bash
cp -r <主分支那份> <scratch>/backup-<task>/          # ① 备份（可能有比提交版更新的内容）
git ls-tree -r HEAD --name-only <目录>               # ② 必须空输出才证明整块 untracked
rm -rf <主分支那份>                                   # ③ 只删自己生成的副本
git cherry-pick <sha>
git status --short | grep -c "^ D"                   # ④ 必须 0
```

- 目录里混有 tracked 文件 → 禁 `rm -rf`，逐个 `git rm` 或只删 `??` 项。
- 逐个文件比 `diff -q` 决定哪侧更新，不要整目录一刀切；主分支侧更新的先备份、pick 后再覆盖回并 `git commit --amend --no-edit`。
- 别用 `git cherry-pick -f` 强盖（会丢主分支侧后来写的内容）。

**b) 报 `cherry-pick is already in progress`**：上一次没收尾。`git cherry-pick --quit`（只清 sequencer 状态、不动工作区）后重试；`--abort` 会连同已清理的现场一起还原。

**c) 报 `Aborting` 却已部分应用**：逐文件对账（`git diff <sha>^ <sha> --name-only` 对齐 `git status`），补齐后点名 add + commit，再跑一轮文件清单对账。

**d) 文档类冲突（`UU`）**：先各抽小节头做差集，确认是否各有独有内容；以小节更全的一侧为底，把另一侧独有小节整段追加（用脚本，不手抄）；合并结果双侧独有标记 `grep -c` 都要 ≥1，再 `git add` + `git cherry-pick --continue`。

### 5. 合完之后的核验（两条硬判据 + 三条自证）

```bash
git show --name-only --format= HEAD          # 恰好是本任务文件集（多出 = 吞了别人，见 git-commit-scope 类坑）
git diff <wt-branch> HEAD -- <本次改动路径> | wc -l    # 必须 0 行
git status --short | grep -c "^ D"            # 必须 0
grep -n "<本次新增的生产符号>" <主分支路径>     # 主分支真的有新代码
cd <主分支>/<pkg> && npx tsc --noEmit -p tsconfig.json; echo EXIT=$?
```

**门禁报 BLOCKED / 「有差异文件」时的正确判读**：这类检查通常比的是「wt 分支 vs 主分支的**双侧**差异」，wt 基于旧 base 时必然不平衡。三条正向自证（全只读）：

```bash
git merge-base --is-ancestor <我的commit> HEAD && echo "ANCESTOR: yes" || echo "ANCESTOR: no"
git cat-file -e HEAD:<本次新增的文件> && echo 存在
git diff <main> <wt-branch> -- <本次改动路径> | wc -l     # 期望 0
```

- 三条成立 = **方向性假红**（主分支更新，不是你没合）：贴「脚本输出 + 三条证据」如实归因，继续流程。
- ① 不成立才是真没合；这时先 `git reflog -8` 看是 reset 还是 checkout 造成。
- **不许为了让判据脚本变绿去 `git merge <main>` 进 wt 或 `git reset` 主分支**（会动别人的提交）。
- 取退出码别接管道：`cmd | tail; echo $?` 拿到的是 `tail` 的退出码。认脚本字面输出或先重定向再读 `$?`。

### 6. 收尾清单（缺一不许说「已交付」）

```bash
git log --oneline -2                              # 自己的 commit 在顶部
git status --short | grep -c "^ D"                # 0
grep -n "<本次新增的符号>" <主分支路径>             # ≥1
cd <主分支>/<pkg> && npx tsc --noEmit -p tsconfig.json   # EXIT=0
```

- 规则/脚本/配置类改动的交付物就是文件本身：门禁绿就点名 commit，不要停在「等你说的提交再走」；只有不可逆操作（改 ignore 规则、reset、强推、删文件）才先问。
- 要喊用户来测 dev-server 之前，证明**浏览器拿到的 bundle 含本次新代码**：

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:<port>/     # 200
curl -s http://localhost:<port>/ | grep -oE 'main\.js\?[a-z0-9]+'      # bundle 名 + hash
curl -s "http://localhost:<port>/<bundle-url>" -o <scratch>/b.js && wc -c <scratch>/b.js
grep -c "<本次新增符号>" <scratch>/b.js        # ≥1
for s in <本次删除或重命名的旧符号>; do echo -n "$s="; grep -c "$s" <scratch>/b.js; done   # 全 0
```

  - **「旧符号归零」比「新符号存在」更硬**：新符号可能同名复用或本来就在 bundle 里；删除/重命名场景必须验旧符号 0 且 bundle hash 变了。
  - 改了构建配置（webpack config、DefinePlugin 之类）必须重启 dev-server：配置在进程启动时加载，watch 只热更源码。改配置前先枚举全部配置入口（dev-server 常走独立 config）。
  - 换了静态资源（模型/图片）后 `curl` 字节与磁盘不符 = 进程读取态坏，第一动作是重启服务，不是改代码或查缓存。

### 7. 合并前最后一道人工门禁：新增 import 有没有成环

测试绿 + 类型检查干净 + 审核通过 **都不覆盖 import 环**（单文件编译与类型检查不建模块图，审核只看 diff）。

```bash
# F = 新增 import 的文件，M = 被 import 的模块
grep -n 'from "\./M"' <F>      # F → M（新增那条）
grep -c 'from "\./F"' <M>      # 必须 0；命中先排除注释行
```

- 修法 = 抽第三个叶子模块（两侧都指向它），搬运逐字，用例数不变。
- 不要用 lazy / `require()` 包一层「化解」——那是把环藏起来。

## 判据

- **已合**：`git merge-base --is-ancestor <commit> <main>` = yes，且 `git diff <main> <wt-branch> -- <本次改动路径>` 为空。
- **没吞没丢**：合并后 `git show --name-only --format= HEAD` 恰好是本任务文件集；`git status --short | grep -c "^ D"` = 0。
- **真生效**：主分支 grep 到本次新符号；相关包 `tsc --noEmit` EXIT=0（或与基线同条数且不含本次改动文件）。
- **喊测前**：dev-server 端口 LISTENING + HTTP 200 + bundle 含新符号（删除/重命名场景旧符号为 0）。
- **无环**：每个新增 import 的反向 `grep -c 'from "\./F"'` 为 0。

## 常见坑

- **进验收前没合回主分支** → 用户在旧代码上测，报「还是一样」→ 合并属于流程第一步，不许列为待确认项。
- **`git merge wt-xxx` 进主分支** → 主分支工作区带别人未提交文件时会按 merge 语义重算两侧文件，历史上有整批文件被删 → 只用 cherry-pick 或 rebase + `--ff-only`。
- **主分支索引里有别人已暂存的文件** → merge / amend 会把它们一起提交 → 先 `git diff --cached --name-only` 看清单，只点名自己的路径。
- **`git log -N` 看不到自己的 commit** → 以为被 reset 了 → 并行会话推进了 HEAD；用 ancestry + `HEAD:<文件>` 存在性判定，禁 reset 或重做。
- **只看「差异文件列表」就以为没合** → 那是双侧比较 → 按 §5 三条自证归因。
- **取退出码接了管道** → 拿到 `tail` 的 0 → 重定向到文件再读 `$?`，或认字面输出。
- **「新符号 ≥1」就宣布生效** → 同名复用/本来就在 → 删除或重命名时验旧符号 0 + bundle hash 变化。
- **改了构建配置没重启 dev-server** → 源码新、配置旧 → 重启后再验 bundle。
- **cherry-pick 半途失败后再 pick** → 报 `already in progress` → `--quit` 再试，别 `--abort`。
- **删「临时产物」前不看 `git ls-tree HEAD`** → 把仓库里的空占位文件删成真实删除改动 → `git ls-tree HEAD -- <path>` 有输出就不是临时产物。
- **仅凭测试/类型检查就以为没有 import 环** → 抽叶子模块解除，别用 lazy 包一层。

## 相关

- 在 wt 里开工与依赖共享：[git-worktree-junction](../git-worktree-junction/SKILL.md)
- 并行会话下的提交纪律：[parallel-session-git-safety](../parallel-session-git-safety/SKILL.md)
