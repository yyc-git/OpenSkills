---
name: git-dirty-classification
description: Use when 批量 git 操作前要处置一堆 dirty 文件，或工作区突然冒出别人的改动。三级分类后逐类处置，删任何「像产物」的文件前先证明它没被跟踪。
license: MIT
tags: [git, dirty, triage, monorepo]
---

# Git dirty 三级分类与处置

**批量 git 操作之前先侦察、先分类**。盲目 `git pull` / `git add -A` / `git commit` 高概率制造冲突、吞在途代码、误删被跟踪文件。

## 何时用

- `git status --porcelain` 冒出几十上百条，要决定哪些删、哪些提交、哪些不碰。
- 多个仓库批量同步前要确认谁 dirty。
- 工作区出现大量**你没写过**的改动，要判断是别人在途还是 agent 越界。
- 上一次 `git commit` 把不属于本次的文件带走了；或 `git status` 里的改动突然消失。

## 怎么用

### 1. 侦察脚本（多仓一屏看完）

```powershell
# PowerShell 5.1 兼容：@{u} 必须用单引号包住，否则被当哈希解析报 ParserError
$root = '<repos-root>'
$results = @()
Get-ChildItem $root -Directory -Force | Where-Object { Test-Path (Join-Path $_.FullName '.git') } | ForEach-Object {
  $repo = $_
  Push-Location $repo.FullName
  $branch = git rev-parse --abbrev-ref HEAD 2>$null
  $status = git status --porcelain 2>$null
  $dirty  = if ($status) { "DIRTY($((($status | Measure-Object).Count)))" } else { 'clean' }
  $ahead  = (git rev-list --count 'HEAD..@{u}' 2>$null)
  $behind = (git rev-list --count '@{u}..HEAD' 2>$null)
  $results += [PSCustomObject]@{ Name = $repo.Name; Branch = $branch; Status = $dirty; Ahead = $ahead; Behind = $behind }
  Pop-Location
}
$results | Format-Table -AutoSize
```

### 2. 三级分类

| 标识 | 含义 | 处置 |
|---|---|---|
| `?? <file>` | 未跟踪 | a) 临时调试产物 → 可删（先按 §3 证明没被跟踪）b) 新功能文件 → 看内容决定 add |
| ` M <file>` | 已修改未提交 | **必 diff**：几乎一定是前面任务漏 commit → 确认后 commit / 丢弃 / 暂存 |
| `D  <file>` / ` D` | 已删除待暂存 / 工作区删除 | 看删除是否预期；大面积出现按 §5 恢复 |
| `UU` / `AA` / `??` 冲突残留 | 合并未完成 | 禁止 pull / commit / reset，先按 §8 判归属 |

### 3. 删「临时产物」前必须先证明没被跟踪

```bash
git ls-tree HEAD -- <path>                   # 有输出 = tracked（哪怕内容是空文件）
git ls-files --error-unmatch -- <path>
git status --short -- <path>                 # 删完立刻跑，必须无输出
```

- 事故形态：把「像本轮产物」的 `baseline.txt` 当临时文件 `rm`，结果它是仓库里的空占位文件 → `git status` 变 `D `，多出一条真实的删除改动。
- 恢复：`git checkout HEAD -- <path>`（**不是** `checkout -- .`）。
- 目录级 `rm -rf <dir>` 同样先 `git ls-tree -r HEAD --name-only <dir>`（整目录常混 tracked 与未跟踪）；规则只点名清某类文件时不许扩大到整目录。
- 口诀：**文件名像产物 ≠ 它是产物；`git ls-tree HEAD` 一次定案，代价 1 秒。**

### 4. 批量处置流程

```text
1 跑侦察脚本 → 看表
2 DIRTY 仓单独 git status --porcelain 看文件
3 按 §2 分类，逐类处置（删 / 提交 / 留）
4 重跑侦察脚本确认目标仓 clean
5 才做批量 pull（pull 前先看有没有需要 stash 的本地改动）
```

### 5. 大面积 ` D` / staged-D 恢复

场景：`git status --short` 显示几千上万条 ` D <file>`（工作区文件消失），常见于别的会话 merge 没干净落地、ignore 规则改动、或 `pull --rebase --autostash` 在满工作区 untracked 时清空文件。

先评估（必做）：
- `git ls-files --cached --error-unmatch <file>` → 文件**还在 index** = 可用 HEAD blob 取回；抽样 10~20 个全成立整批安全。
- 有 unmerged/conflict → 不能批量，改手工。

```powershell
# 0 备份：导出完整 git status（灾难恢复用）
New-Item -ItemType Directory -Force -Path .\scratch | Out-Null
git status --short | Out-File -Encoding utf8 .\scratch\git-status-before-restore.txt
# 1 一次性还原 + 取回工作区文件（从 HEAD blob，不是 index）
git restore --staged --worktree .
# 2 验证：git status 应回到只剩已知临时文件
git status --short | Measure-Object
# 3 抽样核：hash 比对 HEAD
git ls-files --cached <sampled-path> | ForEach-Object { git cat-file -p HEAD:$_ | Select-String -Pattern "<small substring>" }
```

- 为什么安全：staged `D` = 文件只在 index 里；`--staged` 取消删除标记、`--worktree` 从 index 取回；不改 history、不动 branch。
- 反例：`git stash` 上万条删除（stash 可能撑爆/冲突）；`git reset --hard HEAD`（index 也丢了 = 不可逆）；不备份就 restore；restore 完不验证。

### 6. 陌生 dirty：先查「谁改的」，再判越界

🔴 第一反应「agent 越界乱改」很可能是错的：实测多数是用户/另一个会话的并行产物。冤枉 agent 会触发错误回滚（把在途改动 checkout 掉 = 事故）。

```bash
ls -la --time-style=+%m-%d_%H:%M <可疑目录>          # ① mtime 早于自己开工 = 与本次无关
git diff --stat -- <自己声明的路径>                   # ② 只看自己范围内的 diff 定性
# ③ 若用编码智能体平台：查活跃会话列表（不只自己派的），出现没派过的 title = 别人的并行任务
```

- **开工时的「无活跃会话」预检会过期**：判断归属必须当场重查，不许引用开工时的结论。
- 三步过完 = 别人的在途：**不碰、不还原、不 checkout**，汇报里如实说明。
- 反向信号：调试类改动（切 debug 开关、跳测试场景、改数值倍率）与本任务语义无关 → 更像用户手测，而非 agent 越界。
- 用户的本地调试 dirty：只 `git diff <file> > scratch/<file>.patch` 备份，不还原、不暂存、不提交；汇报单列一句「X/Y 是你的本地调试，我没动」。

### 7. 未跟踪文件「凭空消失」：从旧 commit 取回

`??` 不受分支保护：切分支、`git clean`、发布脚本都可能让它们消失；但若曾被 `git add -A` 吞进过某个 commit，还能捞回来。

```bash
git log --all --oneline --name-only -- "*<文件名或目录片段>*" | head -20   # --all 必带（可能在被 reset 掉的提交上）
mkdir -p <目录> && git show <sha>:<仓库内完整路径> > <目录>/<文件名>
wc -l <目录>/<文件名>                                                     # 核对行数
```

- 发现信号：`git status` 突然只剩几个 untracked、先前改过的文件变干净、自己刚建的文件不存在 → **先停手**。
- 只读取证三件套：`git rev-parse --abbrev-ref HEAD`、`git reflog -5`、`git stash list` / `git stash show --stat stash@{0}`。未确认前禁 `stash pop` / `checkout` / `commit` / `reset`。
- 恢复非源码产物 → `git show` 直接写回；恢复源码 → 先 diff（可能与新 HEAD 不一致）。

### 8. merge 进行中 / 我的 commit 不见了

```bash
git branch --show-current              # ① 现在在哪个分支
git reflog -6                          # ② 谁动了 HEAD（reset / checkout）
git rev-parse --short MERGE_HEAD 2>&1  # ③ merge 进行中？
git diff --name-only --diff-filter=U   # ④ 未解决冲突清单
```

- **merge 进行中 = 停手，不碰 git**。`git commit -- <paths>` 报 `fatal: cannot do a partial commit during a merge` 就是信号，不是写法问题。禁 commit / reset / checkout / stash / restore / add -A。
- 判断自己的 commit 会不会丢：`git log --oneline -1 <sha>`（存在即未丢）、`git branch --contains <sha>`、`git merge-base --is-ancestor <sha> <MERGE_HEAD> && echo YES`。
- 报告口径：当前分支 / MERGE_HEAD / 冲突文件清单 / 我原本要提交什么，然后等对方收口。

### 9. 同一文件混入两个并行任务 → hunk 级分离

判据：`git diff --numstat <file>` 的规模与自己实际改动量级对不上；`git diff <file> | grep -E "^@@|\+.*<他人任务特征串>"` 能定位哪些 hunk 属于别人（特征串来自配套的未跟踪场景/说明文件名、会话标题）。

```bash
git diff -- <file> > scratch/<file>.patch
python scripts/split-hunks.py --in scratch/<file>.patch --out scratch/<file>.mine.patch --drop '<他人特征正则>'
git apply --cached --recount scratch/<file>.mine.patch     # 只写索引，工作区不动
# 双向验证（缺一不可）
git show :<file> | grep -c '<他人特征串>'    # 期望 0
grep -c '<他人特征串>' <file>                 # 期望 >0（别人的工作区改动完好）
```

- `--recount`：剔掉 hunk 后行号会偏移。
- 之后逐个点名 `git add`，`git diff --cached --name-status` 核对；commit 后 `git show HEAD -- <file> | grep -E "^[+-].*<他人特征串>"` 应为空。
- 为什么不能换做法：stash 动别人工作区；`checkout HEAD -- <file>` 抹掉别人未提交改动；「等对方先提交」在对方是只读审查会话时不成立。

### 10. 门禁命中的是非本任务的存量/他人文件

部分门禁扫的是**全仓文件系统 / 未跟踪文件**，不是本次 `--cached` 清单 → 一个只含文档的 commit 也会被别人的未跟踪脚本卡住。

处置顺序（固定）：
1. `git diff --cached --name-only` 确认本次只暂存了自己的文件；
2. `git status --short <命中的文件>` / `git ls-files --error-unmatch -- <路径>` 判定是 tracked-变脏还是他人未跟踪；
3. 不是本任务产物 → **不删**（别人可能在用）、**不写基线**（等于把违规洗白成存量）；
4. 走单路径提交 + 显式豁免，message 里写清归属：`git commit --no-verify -m "docs(x): …\n\n[--no-verify: 命中的 <路径> 非本任务产物（他人/遗留未跟踪），不替他人删文件；本 commit 仅 N 个文件]" -- <点名路径>`；
5. 汇报单列一句「这处不是我的」，让用户决定要不要清理。

口诀：**门禁报红先问「命中文件是谁的」，不是先问「怎么让它绿」。**

### 11. push 前查远端可见性与密钥

本地分类干净 ≠ 可以安全 push。**ignore 规则对已跟踪文件无效**：规则写得再全，`git add -A` 照样带上。

```bash
# ① 远端是 public 还是 private（不需要凭据）
curl -s https://api.github.com/repos/<owner>/<repo> | grep '"private"'
curl -s -o /dev/null -w "%{http_code}\n" https://raw.githubusercontent.com/<owner>/<repo>/<branch>/.env   # 200 = 明文暴露
# ② 已跟踪但按 ignore 规则应忽略的文件
git ls-files -ci --exclude-standard
git ls-files -ci --exclude-standard -z | xargs -0 git rm --cached -q -r      # 只移出索引，工作区不动
# ③ 密钥扫描（命中只列文件名，打印行要掩码）
git ls-files -z | xargs -0 grep -lEi '(sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)'
```

- push 被服务端 Push Protection 拒：`--no-verify` 无效 → `git reset --soft HEAD~1` + `git restore --staged <file>` 后重 commit。
- 已泄露过 = **只能轮换密钥**（历史删不干净）；止损顺序：远端改 private → 轮换 → 移出跟踪。

### 12. 用户手改代码 + 「你直接提交」→ 先跑编译基线

手改可能编译不过；盲提交 = 主分支多一个编译不过的 commit。

1. `git status --short` + `git diff --numstat` 看规模；大改动过目 diff 头部（`--stat` 看不出「旧实现整段被注释掉」）。
2. 确认新实现存在且签名一致（`grep -n "<methodName>"` 里带 `// ` 前缀的是注释）。
3. 跑编译基线对比（与已知错误数比）；新增错误 → 补最小机械修复 → 回到基线 → 才提交。**绝不提交编译不过的代码**。
4. 只 add 点名文件（他工作区常有别的 dirty）；`git diff --cached --name-only` 核对。
5. commit message 标明是手改 + 你补齐了什么；汇报三件套：改了哪几行、验证数字、未 push。

### 13. 插入提交 / cherry-pick 前看 reflog

`git reflog -6` 里有 `reset: moving to <sha>` 条目 + `git status --short` 有别人正在改的调试文件 = 对方在并行操作 → 动手前说明，事后立刻报告并给退回命令（`git reset --hard <sha>`）。reflog 也是**回滚归属的取证工具**（判定 HEAD 变了是谁做的）。

## 判据

- 分类：每一条 dirty 都能归到一个桶，没有「一批不确定」。
- 删除前：`git ls-tree HEAD -- <path>` 空；删后 `git status --short -- <path>` 无输出。
- 批量恢复：`git status --short | wc -l` 回到只含已知临时文件（个位数）；抽样 `git cat-file -p HEAD:<path>` 有内容。
- 提交范围：`git diff --cached --name-only` 全在自己的点名清单里；`git show --name-only --format= HEAD` 对得上。
- 陌生 dirty：mtime + diff 语义 + 活跃会话三证齐；汇报里点名哪些没碰。
- push 前：`git ls-files -ci --exclude-standard` 为空；密钥扫描无命中。

## 常见坑

- **文件名像产物就 `rm`** → 删掉仓库里的占位文件，多一条真实 `D` → 先 `git ls-tree HEAD`；用 `git checkout HEAD -- <path>` 恢复。
- **`git add` 报 `paths are ignored` 就以为没加上** → ignore 规则不拦已跟踪路径，git 只警告但还是会暂存 → 看 `git diff --cached --stat` 而不是换 `-f` 重试。
- **ignore 规则对已跟踪文件无效** → 规则写好却仍被提交 → `git rm --cached <path>` 后规则才生效。
- **`git add -A`** → 把别人半成品一起提走 → 点名路径；提交范围靠退出码判定，不靠打印清单。
- **对已污染 commit 做 amend / reset** → 改写历史不可逆，可能抹别人内容 → 如实报告 + 给选项。
- **把「陌生 dirty」当 agent 越界 checkout 掉** → 丢用户在途改动 → 先查 mtime 与会话列表。
- **在 merge 进行中动 git** → 毁掉别人半个 merge → 停手报告，唯一例外是用户明确授权 abort。
- **门禁红就删别人的未跟踪文件 / 重写基线** → 别人正在跑的脚本没了、后续真违规静默通过 → `--no-verify` + 写明归属。
- **`git commit -- <paths>` 就以为不会带别人的** → 它只挑要提交的，不排除已 staged 的他人文件 → 仍需白名单判定。
- **`git diff --numstat` 异常大却整文件 `git add`** → 吞别人 hunk → 按 §9 分离。

## 相关

- 提交范围与锁：[parallel-session-git-safety](../parallel-session-git-safety/SKILL.md)
- 未提交积压分类：[git-uncommitted-triage](../git-uncommitted-triage/SKILL.md)
