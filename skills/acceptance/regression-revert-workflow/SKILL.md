---
name: regression-revert-workflow
description: Use when 修复越修越坏或用户说「先撤销修复」。按序列撤销并验证边界，再带上下文重派排查；含自动化副作用止损与回退到最近可测提交的手法。
license: MIT
tags: [git, revert, regression, rollback]
---

# 回归撤销流程（regression-revert-workflow）

**修复一个 bug 引出一串新 bug 时，先回到已知正常的基线，让人能继续用；再查根因。** 撤销不是失败，是一条有出口的支线。

## 何时用

- 同一个 bug 修了 3 次以上，每次带出新副作用。
- 用户说「先撤销修复」「回到基线」。
- 用户验收后发现修复「造成了新的问题」，要求先撤。
- 同一机制连补 2 刀仍偶现 → **禁止出第 3 个同类补丁**：要么切机制级方案 + 完备性论证，要么直接进撤销流程。在同一条判定链上继续打补丁只会重演螺旋。
- 刚上线的定时/事件型自动化开始产生重复副作用（重复发邮件、反复拉起任务、重复扣费）。

## 怎么用

### 1. 撤销序列（适用于已合入的改动）

1. **找基线版本**：用户常直接给出（「上个 tag 都没有这个问题」）。
2. `git diff <baseline>..HEAD --stat` 看清差异面。
3. **分类 KEEP / REVERT**：哪些改动保留、哪些撤回（例：撤掉问题修复，保留同批的正确改动）。
4. **revert 已合入 merge 的精确序列**（实测零冲突）：
   1. `git log --oneline` 找出 merge commit 与其**之后**动过 merge 引入文件的独立小 commit。
   2. **先** revert 后置小 commit（`git revert --no-edit <hash>`）—— 顺序反了，再 revert merge 必冲突（revert patch 基于文件最新内容）。
   3. **后** `git revert -m 1 --no-edit <merge-commit>`（`-m 1` = 撤主线方向引入的改动）。
   4. 方案 / 规格 / 记录文档**保留不撤** —— 方案作废 ≠ 删除文档，留作重新排查参考。
5. **撤销边界验证四件套**（缺一不许宣布撤销完成）：
   - 撤销目标特征 grep = 0（如 `tryContinue`）。
   - 应保留的其他改动特征 grep 仍在。
   - 该改动的测试目录已随 revert 删除（不留孤儿测试）。
   - `git status --short | grep -c "^ D"` = 0（无索引污染）。
6. 编译 + 相关测试套件跑一遍。
7. **重新排查的任务说明**（复用原会话带上下文，或新开一个）：
   - 必须写清「旧方案已 revert、不要沿用，文档仅作机制参考」。
   - 带上用户给的新排查方向原话 + 已验证的事实线索。
   - 要求根因结论含 `file:line` + 引入 commit + 为何基线无此问题 + 新方案为何不会重蹈覆辙。
   - 用户给了 good/bad 两个边界 commit 时：先 `git log good..bad` 把区间 commit 全清单枚举进任务说明 → 要求逐 commit `git show` 按机制归类 → 把用户的实测观测写成必要条件过滤器 → 主嫌疑一轮出结论。

### 2. 自动化副作用的止损顺序：先摘触发器，再改代码

- **第一步永远是关掉触发源**（删触发器 / 停看护 / 关开关），**然后**才改代码。理由：定时器一分钟一跑，而「改代码 + 补测试 + 部署」至少十几分钟，这期间每次触发都在产生伤害。
- 判「要不要先摘」：只要「触发间隔 << 修复耗时」且「副作用对外可见」，就必先摘；内部只读任务可以先修。
- 摘掉后验证顺序 = 手动跑一次 → 连续手动跑两次验幂等 → 才重新挂触发器。
  - 幂等真假判据：同一输入连跑两次，第二次必须全部 `skipped`；**第一次就 `sent>0` 而记录早已完成 = 幂等失效**，不能用「再跑一次就好了」自我安慰。
- 同源提醒：**新旁路宁可上线慢一步，也别先挂自动化**。

### 3. 回退到「最近一次可测 commit」：三种手段

第一动作永远是先回退到「用户上一次测过、不崩」的状态，让他能继续测，然后再查根因。

| 情形 | 正确动作 | 禁止 |
|---|---|---|
| 改动只在一个 merge commit 里 | `git revert -m 1 --no-edit <merge-sha>` | 不看 merge 结构就 `revert <feature-sha>` |
| 改动是一条独立 commit，后续还有 commit 动过同一批文件 | `git show <sha> -- <file> \| git apply -R --3way` 逐文件反向应用 | `git revert <sha>`（上下文已变，必冲突） |
| 只想拿回单个文件的旧内容 | `git checkout <最近可测 sha> -- <file>`（仅当该 sha 与当前类型/枚举一致） | 用「很旧的 sha」而不是「最近可测 sha」 |

**坑 A：`git checkout <旧 sha> -- <file>` 会遇枚举漂移** → 旧文件 + 新类型 = 编译红（`Property 'X' does not exist on type 'typeof Y'`）。原因：那个 sha 之后有人给协议/枚举加了成员，旧文件写法与新枚举不匹配。判据：回退后必跑一次类型检查并按回退文件名过滤；出现 typed 成员不存在 = 类型漂移，不是你回退错了文件。正解：以「当前基线上、这批改动之前的那一版」为基线（`git checkout <merge-sha>^ -- <files>` 或对当前版本 `git apply -R`）。

**坑 B：`--amend` 前核对「这次到底 staged 了什么」** → 输出只有 `1 file changed` 而你以为改了 5 个文件 → `git diff <目标sha> HEAD --stat` 必须是「恰好这批改动」的集合，多一个文件都说明混进了别人的东西。

**回退后的三验（缺一不许说「已恢复」）**：

```bash
git log --oneline -1                                          # ① 回退 commit 在顶部
git diff <最近可测 sha> HEAD --stat                            # ② 差异 = 恰好这批回退
grep -c "<本次新增的符号>" <关键文件>                            # ③ 新符号已消失（0）
cd <pkg> && npx tsc --noEmit -p tsconfig.json                  # ④ 回退文件 0 错
npx jest -c <cfg> --runInBand 2>&1 | grep "^Tests:"            # ⑤ 相关套件结果
curl -s <local-base>/<bundle> > tmp/m.js && grep -c "<本次新增符号>" tmp/m.js        # ⑥ 必须 0
```

- ⑥ 是唯一能证明「用户刷新后真的看到旧版」的判据（构建监听可能还在编译，等 10~15s 再读一次）。
- 回退期间并行会话的干扰：`git commit` 报 `.git/index.lock: File exists` → 等 10 秒重试，**不要删 lock**（对方进程正在写索引）。回退只 add 自己那批文件，别人的 dirty 一律不碰。

### 4. 文件被写坏时的「回基线」恢复

症状：用整文件替换式编辑改了几千行源码 → 中文注释被重编码成乱码，乱码行吞掉换行与下一行代码（import 消失 / 函数重复声明）；类型检查可能容错通过，还有人拿损坏前的旧测试结果自报「通过」。

1. **30 秒判别**：

```bash
python -c "import re,sys; s=open(sys.argv[1],encoding='utf-8',errors='replace').read(); print(len(re.findall(r'[\ue000-\uf8ff\ufffd]',s)))" <file>
```

≥1 = 被重编码过；同目录同级文件应为 0。

2. **禁止从缓存 / source map / 备份恢复** → 实测会恢复出仍然损坏的文件，而自报「恢复完成、24 passed」（那些数字是损坏前跑的）。
3. **正解三段**：`git checkout HEAD -- <file>` 回可编译基线 → 用 patch / 逐段写（UTF-8 无 BOM）重放预期编辑 → 类型检查 + 相关套件 + 乱码扫描归 0。
4. **派工时写死约束**：禁 `Set-Content` / `Out-File` / `-replace` 整文件重写；禁从缓存 / source map / 备份恢复；只能逐段 patch；文件坏了就停手报告。

### 5. 「先撤某个 commit 看还坏不坏」的 A/B 试验

用户说「先把这个 commit 撤销，我测下还有没有 bug」时，他要的是**在隔离环境里跑一次基线对比**，不是改主工作区。

- 纪律：`git apply -R <patch>` / `git checkout <sha> -- <file>` 一律在**隔离 worktree** 里做；主工作区必须保持 HEAD 干净（用户可能正在主工作区开着服务做别的验证）。隔离环境要另起端口。
- 顺序：先在隔离环境 `git apply -R --check` → 应用 → 才汇报；若已误改主工作区，立刻用同一份 patch **正向** `git apply` 还原（不是 `git checkout --`，那会丢并行会话未提交的改动），再用 `git status --short -- <那批路径>` 空输出自证干净。
- 汇报写清「只改了工作区未提交」：A/B 探索期不 commit、不 revert commit，否则后续正解无法在同一分支继续。

### 6. 整 commit 反向应用会打掉「后续 commit 依赖的 import」

一个修复 commit 常顺手往同一条 import 行加了符号，后续 commit 在不改 import 的情况下用上了它。整 commit 反向应用 → import 行一起被撤 → 运行期 `ReferenceError: X is not defined`，报错栈指向**另一个 commit 的调用点**，极易误判成「这个 commit 本身有 bug」。

- 判据：反向应用后 grep 该 commit 新增的 import 符号在当前分支的全部引用；删掉 import 行后仍有引用 → 要么在 patch 里手工保留 import 行，要么确认基线分支不含那个后续 commit。
- 反向应用后必须编译 / 类型检查相关文件 0 错，再让用户测；报错才测 = 让用户替你做编译验证。
- 归因拿事实链：`git merge-base --is-ancestor`、`git log -S <符号> <被撤commit>..HEAD -- <file>`。

### 7. 整树回滚不够用：选择性回滚 + 安全 commit 分批重放

- **基线不能用版本号认**（同一版本号期间可能有几十个发布点）→ 基线 = 线上产物的来源 commit；用线上产物里 grep 某特性字面量 + 候选 commit 的 `git grep -c` 对比定。
- **回滚前先存 dirty 补丁 + 开备份分支**（`git diff > wip.patch`、`git branch backup/...`）；不要用整树 reset（会盖掉别人的在途修改、把构建产物当 tracked 删掉）。
- **只回滚选定路径**：删仅主干存在的文件 → `git rm -r --cached --ignore-unmatch -- <paths>` → `git checkout <base> -- <paths>` → 两空验证（`git diff --cached <base> -- <paths>` 为空 + 暂存改动全部落在这些路径内）。
- **重放用 `git cherry-pick -x`**：非回滚路径的冲突取 `--ours`（主干那侧本来就新）；回滚路径内 HEAD 侧为空的 hunk 取 theirs；其余停下人工。缺依赖以编译错暴露 → `git log --diff-filter=A -- <file>` 找引入提交补摘。
- **已被明确撤销过的功能不算「重放」**：看到「撤销该功能」的 commit 时，要加回来先摆事实让用户点头。
- 每批：部署 → 线上逐 chunk 校验 → 汇报 → 等确认再下一批。

## 判据

- 撤销边界四件套全过；`git status` 无 `^ D`；应保留的改动特征 grep 仍在。
- 回退后三验（或四验）都有字面输出；新符号 grep = 0；构建产物里也 = 0。
- 重新排查的任务说明写明「旧方案已 revert、不要沿用」。
- 自动化副作用：先摘触发器的动作有时间线，幂等验证连跑两次第二次全 `skipped`。
- 文件恢复后乱码字符计数 = 0、编译 0 错、测试结果来自恢复后的运行。

## 常见坑

- **用 `git reset --hard` 撤销已合入的多个 commit** → 破坏历史、带走别人的改动 → 一律用 `git revert` 反向提交。
- **revert merge 前没先撤后置小 commit** → 必冲突。
- **整 commit 反向应用不跑编译** → import 被撤 → 运行期报错，栈指向别的 commit。
- **拿旧 sha 回退单个文件** → 枚举漂移 → 编译红；用「最近可测 sha」并跑类型检查。
- **`--amend` 不看 staged 名单** → 混进别人的文件。
- **在主工作区做 A/B 试验** → 污染用户正在用的环境 → 隔离 worktree 另起端口。
- **删 `.git/index.lock`** → 对方进程正在写索引 → 等 10 秒重试。
- **从缓存 / source map 恢复损坏文件** → 恢复出仍然损坏的文件。
- **把文档一起 revert** → 方案作废但记录要留作排查参考。

## 相关

- 验收流水线：[acceptance-workflow](../acceptance-workflow/SKILL.md)
- 收尾与汇报：[task-completion](../task-completion/SKILL.md)
