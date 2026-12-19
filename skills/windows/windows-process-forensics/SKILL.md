---
name: windows-process-forensics
description: Use when 查谁在跑某进程、谁在启动它、杀残留并验证不重生：Win32_Process 命令行取证、杀序、自匹配假阳性防护。
license: MIT
tags: [windows, process, forensics, cleanup, monitoring]
---

# 进程排查 / 清理实战（Windows）

> 适用：所有「找出 / 杀掉 / 确认清干净某组 Windows 进程」的任务，以及「某进程该退不退 / 反复复活」的排查。

## 何时用

- 用户说「是不是开了很多 X 进程 / 能关哪些 / CPU 一直慢」
- 用户说「屏幕闪了个黑窗 / 弹出通知时有个 PowerShell 一闪而过」
- 要停一个后台 agent 会话、撤销它的监控进程、杀掉孤儿残留
- 端口被占（`EADDRINUSE`）、守护脚本该退不退、任务被反复唤醒

## 怎么用

### 1. 按命令行模式找进程（唯一可靠入口）

任务命令行里才有 session id / 脚本名等标识，**必须查 `Win32_Process.CommandLine`**：

```bash
# 整条 -Command 用单引号包：bash 双引号内 $_ 会被展开成环境变量 → PS 一屏 ParserError
powershell.exe -NoProfile -Command 'Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*<sid>*" } | Select-Object ProcessId, ParentProcessId, Name, CommandLine | Format-List'
```

- 判据：PS 报错里出现环境变量名拼进表达式 = bash 展开，不是 PS 语法错 → 改单引号
- 输出带 `ParentProcessId` → 直接拿到整条进程树（叶子 + 包装 bash 链 + 顶层宿主）

### 2. 「进程太多 / CPU 一直慢」：先辨显示名，再分「短命爆发 vs 常驻」

单次快照会给出完全错误的结论（同一时刻 177 个 node 进程、约 3.9GB；两分钟后再采样只剩 1 个常驻）。

**① 任务管理器里的名字可能不是进程名**：它的「名称」列对打包型二进制显示的是**文件描述**。看到陌生名字先核实：

```powershell
(Get-Item '<exe 绝对路径>').VersionInfo | Format-List FileDescription,ProductName,FileVersion,CompanyName
```

判据：按名字 `-match` 一个都匹配不到 ≠ 用户看错 —— 按任务管理器「详细信息」的 PID 反查 `Win32_Process.CommandLine` 才是权威入口。

**② 三点采样 + 按命令行分类 + 父进程聚合（缺一就会误判）**

- **采样**：≥10 轮 × 2s 记录每轮 live 数；`max` 远大于 `avg` = **短命爆发**，不是常驻泄漏 → 别去「关进程」，去找**谁在循环 spawn**
- **分类**：按 `CommandLine` 分（查询 / agent 运行 / 服务 / 监控脚本 / 无命令行）；只报总数和内存没有意义
- **父进程聚合**：短命进程的 PPID 分布直接指认罪魁；PPID 已退出就按启动时间对齐计划任务时刻表
- **CPU 用 delta 不用累计**：`Get-Process.CPU` 是**累计秒**，跑得久的闲进程累计也很大 → 两次快照相减，`delta ÷ 采样秒数` 才是当前占用

**③ 结论口径（写给用户的三段）**

1. **名字是什么**：真实二进制 + 为什么这么显示
2. **现在有几个常驻**（带 PID/端口）、峰值多少、什么时候爆
3. **能关什么分三级**：停常驻（可逆，重启即恢复）／ 降触发频率（巡检 5m→15m，或合并同类任务）／ 根治（让脚本别 spawn 重运行时）

有定时任务先查时刻表：多个「每 5 分钟」的巡检撞在同一分钟，就是「CPU 一直慢」但静态看又干净的典型形态。停常驻进程前要说清「下一步任务要重启它」。

### 3. 「刚闪了一个窗口就不见了」——只能实时抓，事后查不到

短命进程（200ms~2s）事后必然查不到：`Get-Process` 已退、`Win32_Process` 快照没有、默认也不开 4688 进程创建审计。唯一可行做法是**轮询抓新增进程**（250~300ms，Cim 单次 ~50-100ms），记 `CommandLine` + `ParentProcessId` + 父进程名 + 存活时长：

```powershell
# 先 seed 当前已存在的，之后只报新出现的；同时跟踪"已消失"算存活时长
foreach ($p in Get-CimInstance Win32_Process -Filter "Name='powershell.exe' OR Name='conhost.exe' OR Name='cmd.exe' OR Name='wscript.exe'") { $seen[$p.ProcessId] = $p.CreationDate }
# 循环里：新 pid → 记录 Name/pid/ppid/父进程名/CommandLine；已消失 → 记 lived~Nms
```

判读要点：

- **`conhost.exe` 新生成 = 确实开了控制台窗口**；只有 `powershell.exe` 没有 `conhost`，说明它被隐藏了
- **`-NonInteractive` 不隐藏窗口**，只影响 stdin 与交互提示；隐藏靠 `-WindowStyle Hidden` 或宿主侧 `windowsHide`
- **父进程名直接指认罪魁**：`ppid=` 再查一次父进程名即可
- 同一 pid 反复出现、间隔几秒 = 某宿主在**循环执行命令**，不是一次误发

**归因口径**：要能一句话回答「是谁的」，带 pid + 命令行。不是自己造成的就直接说并摆证据；也不能因为不相关就不管 —— 给两个选项（等它自己干完 / 把那个宿主的活停掉，停别人的任务必须先问）。

### 4. 杀序：先叶子，再从叶往父清链

- **先杀真正干活的叶子**（`node.exe` / `powershell -File`），**再杀外层 bash 包装链**（2-3 层，从叶往父）
- 杀前从进程树确认顶层宿主（app 本体）—— **宿主不杀**
- 🔴 **范围铁律**：只杀指令点名的对象（监控脚本），**不动被监控的本体**（会话 / 服务进程）。撤销监控 ≠ 停会话

### 5. 杀完必测重生

一次杀完 ≠ 干净。**杀后 `Start-Sleep 6` 再探一次，连续 2 次 0 才算清干净**：

- 区分「漏杀」vs「新拉起」：看启动痕迹是否变化（后台任务 cwd 快照文件名字不同 = 新实例被重新拉起）
- 有重生 → 再杀一轮 + 排查拉起源：另一活会话的派工尾巴 / 守护脚本 / 孤儿后台任务

### 6. 验证查询会自匹配（假阳性）

验证命令自身的命令行里含 session id / 脚本名等模式字面量 → 匹配到自己的 bash 包装链（整链 3 层全中招，报 N 个「残留」其实是查询自己）。

防法 = **模式拆分拼接**，让连续字面量不存在于查询自身命令行：

```powershell
$p1 = "wait-" + "session.mjs <sid>"; $p3 = "Session" + "Id <sid>"
@(Get-CimInstance Win32_Process | Where-Object {
  ($_.CommandLine -like "*$p1*" -or $_.CommandLine -like "*$p3*")
  -and $_.ProcessId -ne $PID -and $_.CommandLine -notlike "*Get-CimInstance*"
})
```

- 双保险：排除自身 `$PID` + 排除含 `Get-CimInstance` 的行
- 报「残留 N 个」时先怀疑自匹配，再怀疑真残留

### 7. 后台任务登记为空 → 只能 OS 层杀

后台任务列表集体清空时 `process(kill)` 用不了（不在登记里）→ 直接 `powershell -NoProfile -Command "Stop-Process -Id <pid> -Force"`（按第 4 节杀序）。杀完不会自动复活登记，验证仍走第 5 节 sleep 复探。

### 8. 要真正「停」一个 agent 会话：先撤监控 → 再 server abort

停会话**不是**杀几个进程就完事：

1. **先撤监控（顺序不能反）**：杀掉该 session 的 wait + monitor 后台进程。只停 session 不停监控 = 监控仍在轮询，会把「继续」推给已停的 session / 反复唤醒它。用户说「停止操作」= **杀全部 wait/monitor，不自动重启，直到他明确说恢复**
2. **再用 server abort API 中止** —— CLI 常常没有 abort 子命令（只有 `list` / `delete`，而 `delete` 不该用：要保留记录供以后查）：

```bash
curl -s -o /dev/null -w "abort=%{http_code}\n" -X POST --max-time 10 \
  http://127.0.0.1:<port>/session/<session-id>/abort      # → 200 = 已中止
```

3. **判据两件都要**：① `abort=200`；② 状态库里该 session 的 `time_updated` **停止更新**（隔几秒查两次数字不变）
4. ⚠️ **别指望「杀掉子进程 agent 就会自然停」**：那只对靠子进程干活的任务成立（E2E runner / 浏览器 / 编译脚本）；基于 `edit`/`patch`/`write` 工具改文件的 agent 不需要子进程 → 不 abort 它会**继续改文件**
5. **停完顺手查两处状态**：
   - 所在 worktree `git status --short` —— 有脏改动 = 半成品，**如实报告，别自行 commit / 丢弃**
   - 主仓 `git log --oneline -3` + **`git reflog -6`** —— 若「我刚 merge 的提交不在 HEAD 上」，**先看 reflog**（常见是用户自己 reset 了分支，不是 merge 失败）；被 reset 的提交通常仍在 worktree 分支上（`git log --oneline -3 <wt-branch>` 可查）。**先确认再报告，禁断言「改动丢了」、禁擅自重 merge**

### 9. 轮询「进程是否已退出」：别用 MSYS 的 `ps` / `kill -0`

git-bash(MSYS) 里的 `ps` 用的是 **MSYS 自己的 pid 空间**，与 Windows PID 不是同一套：

```bash
while ps -p 3624 > /dev/null 2>&1; do sleep 15; done; echo EXITED   # ❌ 立即"退出"（假阴性）
```

→ 拿它给 Windows 进程做存活轮询 = 秒退，会误报「任务已完成」（runner 明明还在等操作，监控却立刻回报退出）。正确姿势：

```bash
while powershell -NoProfile -Command "if (Get-Process -Id 3624 -ErrorAction SilentlyContinue) { Write-Output ALIVE }" 2>/dev/null | grep -q ALIVE; do sleep 20; done; echo EXITED_REAL
```

- 判据：用 `Get-Process -Id <windows-pid>` 或 `tasklist //FI "PID eq <pid>"`（都认 Windows PID）
- 🔴 监控报「退出」时**先与产物/日志对账再采信**（日志未落盘、输出仍在增长 = 监控假阴性）

### 10. 浏览器进程归属：只有非默认 profile 才是工具起的

清浏览器残留前**必须先按 `--user-data-dir` 区分归属**，否则会误杀用户正在用的浏览器：

```bash
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | ForEach-Object { \$_.CommandLine }" 2>&1 | grep -oE "\-\-user-data-dir=[^ ]*" | sort -u
```

- 默认 `C:\Users\<user>\AppData\Local\Google\Chrome\User Data` = **用户自己的浏览器** → 一律不动
- 非默认（E2E 目录 / temp / playwright 路径）= 工具起的 → 随 runner 退出自动关闭；**结果为 0 就是已清干净**
- 回报时说清「工具起的浏览器已随之关闭（非默认 profile 进程 = 0），你自己的未动」——这类声明才是可验收的清理结论

### 11. kill 后台 dev server 只杀父进程 → 子进程残留占端口

`process(kill)` 杀的是登记的那条命令（如 `yarn dev-server` 的 **yarn 父进程**），真正监听端口的是它 spawn 的 **dev-server / node 子进程** → 父进程死后子进程仍 LISTENING，重启报 `EADDRINUSE`：

```bash
netstat -ano | grep ":<port>"                              # → 拿 PID（LISTENING 行最后一列）
powershell -NoProfile -Command "Stop-Process -Id <pid> -Force"
sleep 2; netstat -ano | grep ":<port>"                     # 空 = 已释放，此时再重启
```

- 🔴 git-bash 下不能用 `taskkill //PID`（MSYS 转义）→ 一律走 `Stop-Process` 或 `MSYS_NO_PATHCONV=1 taskkill /PID <pid> /T /F`
- 🔴 **一个会话里踩两次是常态**（父子都杀过仍可能留一个 LISTENING）→ **收尾固定跑一遍 `netstat`**，确认为空再交接
- 同类：任何「父进程是包装器（yarn/npm/cross-env），真正干活的在孙进程」的后台服务都适用

**工作区被切分支 → dev server 报文件找不到**：并发会话把主仓切到别的分支时，watch 会把「文件不在磁盘」报成 `Module not found: Can't resolve './src/...'` —— 看着像代码被删。诊断顺序：① `git rev-parse --abbrev-ref HEAD` ② `git reflog -6` 找 `checkout: moving from X to Y` ③ `git ls-tree -r --name-only <branch> -- <path> | wc -l` 证明文件没丢。❌ 别急着 `git checkout` 回去（可能别的会话正在那分支干活）。

### 12. 「该退却不退」的看护 / 守护进程：自动推送把已完成任务复活

症状不是「进程不在」，而是「多出来的进程在反复唤醒不该醒的东西」。

**实测形态：轮询循环只写了「何时推」，没写「何时退」**

```js
// 修复前
if (st.idle < IDLE_SEC) return                    // 180s 后落到下面
if (nudges >= MAX_NUDGE) return finish('...')
nudges++
nudge()                                           // ← 会话早已 step-finish，照推
```

文件头注释写的意图是「只在 idle≥阈值 **且最近一条不是带最终报告的完成事件** 时推」—— 后半句只在注释里，代码没写。结果：已完成并产出交付物的会话 20 分钟后又被推一轮复活。

🔴 **放置位置比条件本身更容易错**：新加的退出判断若放在 `if (st.idle < IDLE_SEC) return` **之后**就永远到不了。必须放在**之前**，且用更短的静默阈值：

```js
// ✅ 先判「已完成」（更短的静默阈值），再判「还活着就别打扰」
if (st.lastType === 'step-finish' && st.idle >= 90) return finish('会话已完成 → 正常退出看护')
if (st.idle < IDLE_SEC) return
```

**90s 而不是「立刻退」**：多轮任务里单次完成事件之后还会接着干（负向实测：`idle=14s last=step-finish`，14 秒后又 `last=tool`）。90s 静默 + 无新条目 = 真结束，且比推送阈值 180s 小。

🔴 **完成态退出 ≠ 静默死掉**：前者应该 `exit 0` 且不弹窗，否则每次正常完成都多一个噪音弹窗。

**外部兜底（自身退出修好了也不够）**：① 各 worktree 的旧副本 ② retire 漏杀 ③ 孤儿（`--sid` 在库里已不存在）④ 超额寿命。所以配一个**幂等清扫器**，只杀三类（保守，宁漏杀不误杀）：

| 类 | 判据 |
|---|---|
| 孤儿 | `--sid` 在 session 表里不存在 |
| 已完成 | 最新条目 = 完成事件 且 `time_updated` 静止 ≥180s |
| 超额寿命 | 进程存活 > 4h |

**正在跑的一律保留**（最新是 tool/reasoning/text/step-start，或 180s 内有活动）。双形态：无参 = 扫+杀；`--check` = 只报、有残留 exit 1（当门禁）；`--keep sid1,sid2` 白名单。**接进派工入口**（开头无条件跑一次），不依赖记性。

**正负双向验证（缺负向 = 可能误杀正在跑的）**：

```text
正向（已完成）: [01:46:06] idle=179s last=step-finish ... nudges=0
               [01:46:06] 结束：会话已完成 → 正常退出看护        ← 第一 tick 就退，一次都没推
负向（运行中）: [01:46:30] idle=14s last=step-finish ...         ← 不退出 ✅
               [01:46:45] idle=11s last=tool         ...         ← 继续监控 ✅
```

**告警必须按事件去重，不能按 tick 触发**：看护脚本的告警弹窗第一版没有去重 flag →「连续 3 次无进展」在后续每个 tick 持续成立 → 每涨一级再弹一次。三条配套：① 每类告警一个一次性 flag，复位条件 = 观察到新活动（条目数增长）；② 完成态判定放 tick 最前；③ 告警走 detached spawn（同步弹窗会卡死整个轮询循环）。

**排查固定姿势**：用户说「已完成的任务又动了 / 怎么还在推」时，**先查进程，别当业务 bug 查**：① 谁在跑（命令行里才看得到 sid，模式要拼接防自匹配）② 每个 sid 的会话状态（是不是早已完成）③ 进程启动时间 vs 会话完成时间：进程比会话活得久 = 就是它。

### 13. 复用同一 session 续接前，监控组去重

**关键事实：wait 会随上一轮完成事件自退，monitor 不一定。** 所以「wait 报 DONE」不等于「监控已清干净」—— 残留 monitor 仍会按 idle 推「继续」，与新起的一组抢同一个 session。

```bash
# ① 按 sid 分组列出现存的 wait/monitor（CommandLine 里才有 sid）
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='node.exe' or Name='powershell.exe'\" | Where-Object { \$_.CommandLine -match 'wait-session|session-monitor' } | Select-Object ProcessId, @{n='sid';e={ if (\$_.CommandLine -match 'ses_[A-Za-z0-9]+') { \$matches[0] } else { '-' } }} | Format-Table -AutoSize"

# ② 只杀「本次 sid 的多余组」，杀完当场核验（输出 True = 确实没了）
powershell -NoProfile -Command "Stop-Process -Id 14720,21356 -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 500; (Get-Process -Id 14720 -ErrorAction SilentlyContinue) -eq \$null"

# ③ 续接后先验「新活动」再起新一组 wait + monitor
```

- 🔴 **范围铁律：只杀本次任务 sid 的组**。查询结果里会混着并行任务的 sid 组 —— 整段 blanket kill 会把别人的任务监控干掉
- 🔴 **排除「自己本轮刚起的那组」**：后台起的监控是 bash wrapper + node 子进程成对，按「最新 keep-one」去重可能选中子进程、杀掉自己刚登记的 wrapper → 收到自己进程的退出通知，看护真空。把本轮登记的 pid 加入排除清单再动手；收到「自己杀的进程」退出通知 ≠ 故障
- 确认要彻底弃用一个 session 时走完整 retire（abort + 杀全部引用该 sid 的监控 + 核验 `time_updated` 静止），**不要自己拼 `Stop-Process`** —— 漏掉 abort 会让会话被重新唤醒

### 14. 改了常驻监控脚本的行为 → 进程不重启等于没改

① 该脚本在各 worktree 有**独立的 tracked 副本**，改主仓只改了 1/N；② 正在跑的进程内存里是旧代码，**改文件对它零生效**。

**生效链四步（缺一步 = 假绿）**：

```bash
# ① 数清副本
git worktree list --porcelain | awk '/^worktree /{print $2}'
# ② 逐份同步（批量补丁写到 .tmp/，别手工 N 次）；同步后统一核 md5 一致
for d in $(git worktree list --porcelain | awk '/^worktree /{print $2}') .; do
  f="$d/scripts/<monitor>.mjs"; [ -f "$f" ] && md5sum "$f"
done
# ③ 杀旧进程（按命令行模式找）→ 用新代码重启（输出重定向到日志）
# ④ 语法先过一遍：node --check "$d/scripts/x.mjs"
```

**验收「行为真的变了」= 比对副作用文件的 hash，不看进程数量**：

```bash
md5sum scripts/.notify.log           # 改前
node scripts/<monitor>.mjs --sid <sid> --interval 2 --stuck 1   # 主动触发目标分支
md5sum scripts/.notify.log           # 改后必须与改前一致 = 没有新通知
```

- 只确认「进程在跑 / 日志有新行」= 假绿：它可能跑着旧代码，也可能是别的分支在写日志
- 想让分支真的触发：把阈值参数压到最小（`--stuck 1`）并拿**确实卡住的那条 session** 当靶子
- 🔴 **同族必须全改**：仓库里可能有更老的副本（还带着要删的行为），用最新版**覆盖**而不是逐份 patch；覆盖后仍要 md5 全一致
- 收尾固化：把这类约束落成门禁（例：该脚本内 `notify(` 必须 0 命中），否则下次谁从 worktree 复制一份旧脚本就复发

### 附：PS/node 三个小坑

1. **`-Command` 里嵌 `-Filter "Name='node.exe'"`** → 引号打架，报 `Command failed` 但不给原因（stderr 被吞）。正解：写临时 `.ps1` 用 `-File` 执行
2. **`pwd` 给 `/d/...` 传给原生 node → `D:\d\...`** → `Cannot find module`。给 node/git/python 的路径一律 `pwd -W` 或 `D:/...`
3. **`.mjs` 里 `require('node:sqlite')`** → 有 top-level await 时报 `Cannot determine intended module format` → 顶部 `import { DatabaseSync } from 'node:sqlite'`；`node --check` 拦不住这类运行时错误

## 判据

- **找到了**：按 `CommandLine` 命中（不是按进程名猜），带 `ProcessId` + `ParentProcessId`
- **清干净了**：杀后 `sleep 6` 复探，连续 2 次 0
- **端口释放了**：`netstat -ano | grep ":<port>"` 为空（只认 netstat，不认 taskkill 回显）
- **会话真停了**：`abort=200` + `time_updated` 隔几秒两次读数不变
- **行为改了**：副作用载体文件 hash 前后一致
- **范围没越界**：只动点名的对象，本体与别人任务的 sid 组一律未动

## 常见坑

- **`Get-Process` 没有 `.Parent`** → 用 `Win32_Process.ParentProcessId`
- **MSYS `ps` / `kill -0` 不认 Windows PID** → 秒退假阴性
- **验证查询自匹配** → 报「残留 N 个」先怀疑自己
- **`taskkill //PID` 无效参数** → `Stop-Process` 或 `MSYS_NO_PATHCONV=1 taskkill /PID … /T /F`
- **只杀父进程 → 子进程占端口** → `netstat` 取 PID 再杀并复验
- **`-NonInteractive` 不隐藏窗口** → 要 `-WindowStyle Hidden`
- **改脚本没重启进程 = 没改** → 同步全部副本 + 重启 + hash 验收

## 相关

- PowerShell / 引号 / 编码坑 → `windows-powershell-pitfalls`
- 通知是谁发的 → `notification-provenance-triage`
- 系统级卡死 / 重启取证 → `windows-freeze-forensics`
