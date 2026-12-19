---
name: notification-provenance-triage
description: Use when 收到桌面通知/告警不知谁发的、或怀疑误报：正文指纹定位 producer、按 worktree 副本隔离日志、回真值源判真伪。
license: MIT
tags: [notification, alert, monitoring, triage, provenance]
---

# 通知 / 告警溯源（Provenance Triage）

收到一条通知（桌面弹窗、告警文字、CI / 看护脚本推送）而不知谁发的、或怀疑它误报时，用这套四步。目标是**给出时间线 + 命中行 `file:line` + 底层真值**，而不是「可能是 X 在叫」。

## 何时用

- 桌面上冒出不认识的通知 / 弹窗，不知道哪个进程发的
- 用户问「这个告警是谁发的 / 是不是误报」
- 同一个告警反复弹、或已完成的任务又被"唤醒"
- 告警文字里的数字看起来不对

## 怎么用

### Step 1 先认正文指纹，不要认标题

标题常被通知层二次加工（加会话名前缀、加 emoji），**正文模板才是 producer 的唯一指纹**。

- 取正文里最不像人写的那截：变量拼接痕迹（`idle=3377s parts=96`）、固定前后缀、截断过的 id（`slice(0,18)`）
- 拿它去 grep producer：

```bash
grep -rn 'idle=' --include=*.mjs --include=*.cjs --include=*.js --include=*.sh . | grep -v node_modules
```

- 匹配优先看**格式串**（模板字面量），再反推是哪个变量拼出来的

### Step 2 标题里的会话名 = 「谁派出去的」，不是错误

通知脚本常把当前会话标题拼进标题。那是**派发方线索**，说明这条告警属于哪个父会话的任务线，不是拼错、也不是版本问题。别在这上面浪费轮次。

### Step 3 日志按「副本」隔离 —— 主仓 grep 0 命中 ≠ 没发生

🔴 最常见的误判来源。任何跑在 worktree / 另一份 checkout 里的脚本，它的日志写在**那份副本自己**的 `scripts/.notify.log`、`.tmp/`，主仓里当然看不到。

正确顺序：

1. `git worktree list` 拿到全部副本路径
2. 逐个扫 `$d/scripts/.notify.log` 和 `$d/.tmp/` 里命中 id 的文件
3. 用 `ls -la` 的 mtime 对时间线（比日志内部时间戳更快定性）

现成脚本：

```bash
bash scripts/find-alert-source.sh <repo-root> <needle>
```

### Step 4 拿底层真值判「真告警」还是「误报」

告警体里的数字必须回到**真实状态源**核一次，别信告警自己的措辞：

| 告警说 | 去哪核 | 判据 |
|---|---|---|
| `idle=Ns` | 会话/进程 DB 的 `time_updated`、目标文件 mtime | 数值一致 = 真静默 |
| `parts=M` | 真实条目计数 | 计数不增长 = 真的没在推进 |
| 「已完成 / 已上传」 | 目标侧的读回（URL / 文件 / 记录） | 读得到才算完成 |

- **静默 + 无新条目 + 落在一个「非终态」的中间状态** = 真挂（请求流挂住、进程假死）
- **静默但状态已是终态** = 完成判定写错了 → 这类告警会**必然**在 N 分钟后触发

### 通用规律：完成判据缺失 → 必然误报

看护类脚本的结构几乎都是「等到某个完成标志 → 退出；否则继续轮询」，N 分钟后顺手报「疑似卡死」。于是：

> **只要完成标志在某个正常路径上取不到值，这条告警就会变成每 N 分钟必响的噪声。**

所以判误报时不要只看那一次现象，去读**完成判定那一行**：它认哪些标志？正常结束时会写哪个？会不会有正常结束但标志缺失的路径（卡在 reasoning、异常退出、被 abort）？

- 判据缺 → 修脚本（补正常路径的终态识别），而不是让用户「忽略这条通知」
- 判据对、状态真的非终态 → 告警是对的，转去救活会话/进程，别顺手 retire 掉现场

### 重复弹 / 误弹：先查「触发这一轮的那条 user 消息是谁写的」

通知内容看着重复、或内容不需要立刻回应却弹了时，别先怀疑判据脚本，先看状态库里该会话在这个时间点之前的最后一条 `role=user` 消息：

- 若以 `[IMPORTANT:`（后台进程完成 / N background process results / cron job / skill 注入）、`[CONTEXT COMPACTION`、`[ASYNC DELEGATION BATCH COMPLETE`、`Cronjob Response:` 开头 —— **那是注入，不是人真的开口**。节流键若用 `hash(userText)`（「他开口了 → 冷却清零」语义），这类注入会把 30min 冷却重置，表现为同会话几分钟内连弹
- ⚠️ `[OUT-OF-BAND USER MESSAGE — a direct message from the user …` 是**真人 mid-turn 插话**，不是注入；把它当注入过滤掉会把「他刚说话」误计为没开口
- 误弹还要看分类判定：关键词命中「需要用户决定」→ `needsAction=true` → 绕过「在场」抑制；判定 prompt 缺「非阻塞 / 后续再定 → skip」边界
- 做法：先 grep 通知日志拿事件时间戳，再回状态库对同桌比

### 顺手体检：重复监控

一个目标（一个 session id、一个任务）只该挂**一组**监控。溯源时常会看到同一 id 被 ticker + supervisor 双挂、或多份遗留进程 —— 这本身就是噪声来源：重活把它列出来一并报，别只回答「为什么弹这一条」。

```bash
# 按 id 分组计数：任何 id 出现 ≥2 组 = 该退役旧的
powershell -NoProfile -Command 'Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "ticker|supervise" } | Select-Object ProcessId, CommandLine | Format-List'
```

## 判据

- **定位到 producer**：给出脚本路径 + 命中的模板行 `file:line`
- **时间线可对账**：副本日志 mtime / 事件时刻 / 状态库 `time_updated` 三者一致
- **真伪有依据**：终态标志是否写入、条目计数是否增长、目标侧能否读回
- **范围没扩大**：默认**不动**别人的现场（只读排查）
- **报告含因果链**：谁在什么时刻启动、盯什么、什么时刻做了什么判断

## 常见坑

- **只认标题不认正文** → 标题被二次加工过，正文模板才是指纹
- **把标题里的会话名当 bug** → 那是派发方线索
- **主仓 grep 0 命中就说「没发生」** → 脚本跑在别的副本，日志在那边
- **信告警里的数字** → 回真值源核一次
- **告警说「已完成」但没读回** → 静默 + 终态 = 误报（完成判据写错）
- **把注入消息当「用户开口」** → 冷却被重置 → 连弹
- **只回答「为什么弹这一条」** → 顺手报重复监控

## 报告口径

1. 一句话结论（真告警 / 误报）
2. 编号时间线：谁在什么时刻启动、盯什么、什么时刻做了什么判断 → 每步带 `file:line`
3. 客观真值：DB / mtime / 计数的实际数字
4. 顺带发现（重复监控等），以及「我有没有动现场」—— 默认**不动**

## 支持文件

- `scripts/find-alert-source.sh` — 跨 worktree 副本扫通知/监控日志
- 反过来排查「该退不退的看护进程」→ `windows-process-forensics`
