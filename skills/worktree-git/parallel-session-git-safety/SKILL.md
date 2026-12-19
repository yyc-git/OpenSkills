---
name: parallel-session-git-safety
description: Use when 别的会话/工作流在同一个仓库里同时提交，你要 commit、amend、reset 或合并。按归属校验 + 白名单门禁动 git，不吞别人的文件。
license: MIT
tags: [git, concurrent, commit, safety]
---

# 并行会话下安全地动 git

适用：多个编码智能体（或多条工作流）同时往同一个分支提交。核心风险是**你以为的历史不是当前历史**，以及**你以为安全的提交命令会把别人暂存的文件一起带走**。

## 何时用

- 一个仓库里有别的会话在提交，而你要 commit / amend / squash / cherry-pick / merge。
- 提交后 `git show --stat` 里出现不属于你的文件，或 `git status` 里你的改动突然消失。
- 别人的分支在你的 wt 旁边跑，合并/提交被挡、被锁、被报「有未解决冲突」。
- 你要一次合入多个分支回主分支。

## 怎么用

### 0. 三条铁律

1. **动历史（amend / reset / rebase）前重新读一次 HEAD 归属**，不许用开工时的快照；`git status` / `git log` 是瞬时状态。
2. **`git add <named paths>` 与 `git commit -- <named paths>` 成对出现**，并用白名单脚本机械判定（下面 §1）。
3. 别人的在途改动 = 只报告，不 checkout、不 restore、不 stash、不「顺手修好」。

### 1. 提交范围：机械白名单，不是打印清单

```bash
# 顺序固定：先 add，再 check，再 commit，串成一条 && 链（中间不留空档，见 §2）
git add <点名路径…> \
  && node scripts/commit-scope-check.mjs --expect <声明范围…> \
  && git commit -F - <<'EOF'
<message>
EOF
```

- 脚本名 `commit-scope-check.mjs` 是示例（仓里没有就自己写二十行：读 `git diff --cached --name-only`，逐条按声明前缀比，越界即 exit 1）。
- `--expect` 是**前缀/子串**匹配：传目录或完整路径；传通配意图会误报同族文件名（把 `Attack.ts` 写成 `Attack` 会把 `RigidAttack.ts` 也当自己的）。
- 判据：check 的 exit 0 才算通过。`exit 2`（空索引/用法错）既不是通过也不是越界，**不能当通过**；check 必须在 `git add` 之后跑。
- 它是白名单：越界文件既包括别人的 staged，也包括你自己顺手加错的。
- **`git diff --cached --name-only && git commit` 是假检查**：清单打印出来了，`&&` 链没停，commit 照样吞索引里别人的文件。必须是「有退出码的判定」，不是「给人看的输出」。
- 已 commit 后才发现没跑：`git show --name-only --format= <sha>` 落到文件，按声明范围逐个核，把 `total/out_of_scope` 字面贴回报告。

**吞了别人之后的恢复（立刻做）**：

```bash
git reset --soft HEAD~1 \
  && git restore --staged <别人的路径…> \
  && git add <自己的路径…> \
  && git commit -m "…" -- <自己的路径…>
git show --name-only --format= HEAD          # 恰好自己的文件
git status --porcelain                       # 别人的仍是第一列 M /A （staged）
```

- 退 commit 与重提写成**同一条 `&&` 链**：拆成两条命令，中间那轮空档又会被并行流水线的 `git add -A` 提走。
- 若别人的文件原本是 `git add -f` 进索引的（被 ignore 规则覆盖），恢复时要 `git add -f` 把它们放回 staged，漏这步等于把人家的在途文件降级成未跟踪。
- `git commit -- <pathspec>` 只挑「要提交的」，**不排除**索引里别人已 staged 的。所以点名 pathspec 之后仍要跑白名单检查。

### 2. staged 与 commit 之间不留间隙

白名单脚本只证明「这一刻索引干净」，不阻止并行会话在你 add 之后、commit 之前把整份索引连它的 message 一起提走。

```bash
# 看到 nothing to commit，而自己刚 add 过 → 不重做、不 amend，先查归属
git log --oneline -1 -- <自己 add 过的每个文件>
git show --stat <那个 commit> | grep <我的文件>
git show HEAD:<我的文件> | grep -c <本次新增的关键句>     # 树内是新版还是旧版
```

- 内容在树里 = **不动历史**（永不改写并行会话的 commit），汇报一句「N 个文件被 `<sha>` 收走，message 不属于本任务，内容已在主线」。
- `git log --oneline -N` 里看不到自己的 commit **不等于丢了**：判断只看 `git merge-base --is-ancestor <commit> HEAD` 与 `git cat-file -e HEAD:<文件>`。

### 3. amend 三查 + 一条命令链

```bash
test "$(git log -1 --format=%s)" = "<本任务 commit subject>" \
  && git add <点名路径> \
  && git commit --amend --no-edit -- <点名路径> \
  || echo "HEAD 归属不对 → 改为单独 commit"
```

- 三查：① `git log -1 --format='%h %s'` 是本任务的 subject ② `git diff --cached --name-only` 只有你的文件 ③ `git status --short` 第一列 `M `/`A ` 的他人文件 = 高危，先摘出。
- **查完去干别的活再回来 amend = 没查**：HEAD 可能已被推进，你的文件会被并进别人的 message。所以 amend 与归属校验必须是**同一条命令链**。
- 已 amend 错的恢复：

```bash
cp <我的文件> <scratch>/backup                    # 先存自己的新版（checkout 会覆盖它）
git checkout <我的commit> -- <我的文件>            # 取回我自己 commit 里的旧版
git add <我的文件> && git commit --amend --no-edit # 别人的 commit 变回它原本的变更集
cp <scratch>/backup <我的文件> && git add <我的文件> && git commit -m "..." -- <我的文件>   # 自己的改动另起一条
```

  成功判据：`git show HEAD --name-only` 只剩别人的文件；别人的 subject 与文件集不变（hash 变不可避免）。

### 4. squash 前查**区间**归属

`git reset --soft <base>` 也是重写历史，查的对象不是 HEAD 而是区间：

```bash
git log --oneline <base>..HEAD        # 每条 subject 都得是本任务的，出现别人的 → 禁 squash
```

- 区间里插进了别人的 commit 时**保留分散提交**，在收尾文档 commit 里写明「分支上有并行提交，未 squash」。不许为了满足「同任务 1 个 commit」去重写别人的提交。

### 5. 别人的工作挡住了你

| 现象 | 正确动作 | 禁止 |
|---|---|---|
| `merge` / `cherry-pick` 报 `local changes would be overwritten`，挡路文件不在你的清单里 | 在自己的干净 wt 里**反向合并**：`git merge <main> --no-edit` → 解冲突 → 重跑 suite → 主分支 `git merge --ff-only <wt-branch>` | stash / restore / 提交别人的 staged 文件 |
| 只要搬一个 commit，主分支索引被别的会话暂存了一堆 | `git diff <c>^ <c> > <patch>` → `git apply --index <patch>` → 点名 `git commit -- <paths>` | `git cherry-pick` 前清索引 |
| 别人有未解决的 merge（`UU/AA`、`.git/MERGE_HEAD` 存在） | 停手，报告；等对方收口（`MERGE_HEAD` 消失 + 冲突计数 0）再试 | `git merge --abort`、`git add` 那堆文件帮他了结 |
| 冲突里对面“新增了用例/场景/导出”，你取一边 | 以对面那版为基，叠上自己那几处 diff | `git checkout --theirs` 整文件取边（会把对面新增的用例静默丢掉） |

- 取边后的机械自核：`grep -c "^  Scenario" <x>.feature` 与 `grep -c "    test(" <x>.steps.ts` **必须相等**（用例/步骤一对一）；套件数字变小或 `Test Suites: N failed` 同时 `Tests: 0 total` = 套件没加载，不是「绿」。
- 取边前先看对面在这个文件上改了什么：`git log --oneline <base>..HEAD -- <冲突文件>`、`git show <那个 commit> --stat`、`git diff --theirs HEAD -- <文件> | head -40`。
- `git stash pop` 报「The stash entry is kept」= 期间有人 push 了新 stash，你的条目被顶到 `stash@{1}` → 按索引点名 `git stash pop stash@{1}`；条目仍被保留不代表失败。

### 6. 解完冲突 ≠ 解对

**手工解冲突后的 commit 必须跑相关 suite**：tsc 绿 / merge 干净 / 冲突标记计数 0 都不构成「解对了」的证据。冲突块只覆盖重叠文本，而**跨块不变量**（函数签名、类型、导出列表、常量）常落在块外。

```bash
grep -c "<<<<<<<\|>>>>>>>" <冲突文件>      # ① 0
grep -n "<新代码引用到的参数名或符号>" <文件>  # ② 反向核签名/定义已同步
npx jest -c jest.integration-<topic>.json --no-cache --forceExit | grep -E "^Tests:"   # ③ 必跑
```

### 7. 一次合入多个分支：只动 ref，再按路径同步工作区

```bash
git log --oneline -1                                    # 现主分支顶（别人推过就以此为准）
for b in wt-a wt-b wt-c; do
  tree=$(git merge-tree --write-tree <main> "$b") || { echo "CONFLICT $b"; break; }
  tree=$(echo "$tree" | head -1)
  newc=$(git commit-tree "$tree" -p <main> -p "$b" -m "Merge branch '$b' into main")
  git update-ref refs/heads/<main> "$newc"              # 只动 ref，工作区零接触
done
git diff --name-only <旧main> <新main> > <scratch>/merged-paths.txt
while IFS= read -r p; do git checkout HEAD -- "$p"; done < <scratch>/merged-paths.txt
git status --short                                      # 应只剩他人在途 dirty + untracked
```

- 出 `CONFLICT` 的那条到它自己的 wt 里 `git merge <main> --no-edit` 解：重叠文件取已走过审核/更完整的一侧，互补落点保留，双方 suite 都重跑绿了再重新 `merge-tree`。
- 合并清单里若含「已在途 dirty」的路径 → 不整文件 checkout，改 `git diff <旧main> HEAD -- <file> | git apply`。
- 合完不要在带别人 dirty 的主分支上构建发布，部署从干净 wt 起。

### 8. 锁与 ref 竞争

- `.git/index.lock` 存在：先判是「活跃进程持有」还是「陈旧残留」——`ls -la .git/index.lock`（大小非零/秒级 mtime = 正在写）+ `ps -W | grep -i git`。**写者还在就绝不删锁**；写者消失（`Get-CimInstance Win32_Process -Filter "Name='git.exe'"` 查不到）+ `git status` 无 `UU/AA` 才可删。做法：`sleep 60` 后重试同一命令，或在脚本里包一层「有锁就跳过本次并记入汇报」。
- 同一把锁也会挡 `git merge --ff-only` / `git update-ref`：等锁消失再重试；期间主分支又前进就在 wt 里重新 `git merge <main> --no-edit` 再 ff，把两步串成一条命令缩短窗口。
- `cannot lock ref 'HEAD': is at <A> but expected <B>` = 你 commit 期间并行会话推进了 HEAD，**你的 commit 没落**（hooks 白跑）→ 重试同一 `git add && git commit` 即可；重试循环里不要夹 amend/reset。
- pre-commit 跑得慢 + 锁循环：用后台重试脚本（日志落文件读 `exit=` 行），别用前台超时把正在跑 hooks 的 commit 杀掉。重试脚本里中文 message 不要经 `shell:true` 拼路径数组（会被拆成多个 pathspec）。

### 9. 并行会话的领地不止 git

- 别的会话拥有的文件/服务/报错：**只观察不处置**——不重启它的 dev-server、不杀它的进程、不修它报的错。例外只有用户当次点名「你来修」。
- 自己起的服务自己负责关；cron / 定时任务正在执行的脚本在 Windows 上会被文件锁挡住写入（`WinError 5`）——改前查任务状态，等它退出或改别的入口，别 kill 正在跑的任务。
- pre-commit 门禁扫的是**整个工作区**（未跟踪文件也算），命中别人的在用探针/脚本时：不删、不写基线（`--write-baseline` 会把现役违规洗成旧债，且会全量重写别人的登记）→ `git commit --no-verify -m "…原因…" -- <只点自己的路径>`，在 message 里写清命中文件与归属。

## 判据

- amend 前 `git log -1` 的 subject 不是本任务 → **违规**（哪怕这次侥幸没错）。
- 提交前没跑白名单判定，或判定 exit≠0 → **违规**；打印过 `--cached` 清单不算判定。
- commit 后 `git show --name-only --format= HEAD` 多出非点名文件 → 若 HEAD 就是刚提的那条，允许 `git reset --soft HEAD~1 && git commit -- <自己的路径>` 重做；若 HEAD 已不是你的，停手报告。
- 自己刚 add 却看到 `nothing to commit` → 先查 `git log -1 -- <每个文件>`；**禁 amend、禁重做改动**，只核「树内是本次新版」并记录。
- 冲突解完必跑相关 suite，`grep -c "<<<<<<<"` = 0 且 Scenario 数 = step 数。
- 汇报里凡有「被别人收走 / 被别人覆盖」都要点名 sha 与文件，不藏。

## 常见坑

- **`git diff --cached --name-only && git commit`** → 清单是信息，commit 是动作，中间没有退出码 → 换白名单脚本。
- **amend 前查过、干完别的再 amend** → HEAD 被推进，你的文件进别人 message → 归属校验与 amend 同一条链。
- **命名 pathspec 就以为安全** → 只挑「要提的」，不排除别人已 staged 的 → 仍是白名单判定。
- **`git reset --soft` 压自己的多 commit** → 区间里夹着别人的 commit，作者与 message 全变你的 → 区间先 grep subject。
- **看到 `nothing to commit` 就重做 / amend** → 改动已被并行 commit 收走 → 查 `-1 -- <file>` 与树内容。
- **`git log -4` 看不到自己 commit 就 reset** → 以为丢了 → 用 ancestry + `HEAD:<file>` 判定。
- **冲突取一边** → 对面新增的用例/导出被静默搬走，套件数字变小还看着「绿」→ 以对面为基叠自己的 diff，核 Scenario=step。
- **解完冲突只跑 tsc** → 跨块签名不同步 → 必跑 suite + 反向 grep 新引用的符号。
- **删 `index.lock` 硬上** → 把正在写的索引变真损坏 → 写者还在就等一轮重试。
- **别人 `merge --abort`** → 毁掉对方半天工作 → 停手报告，等对方收口。
- **为了「干净」去 amend / reset 并行会话的 commit** → 不可逆且抹掉别人内容 → 只记录、只报告。

## 相关

- 提交范围与 dirty 分类：[git-dirty-classification](../git-dirty-classification/SKILL.md)
- 合回主分支的完整流程：[worktree-delivery-to-main](../worktree-delivery-to-main/SKILL.md)
