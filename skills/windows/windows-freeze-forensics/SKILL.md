---
name: windows-freeze-forensics
description: Use when Windows 卡死/异常重启/内存耗尽要查根因：事件日志取证（Kernel-Power 41、2004 点名）、换页抖动实时采样、判定表。
license: MIT
tags: [windows, forensics, crash, memory, event-log]
---

# Windows 卡死 / 异常重启根因侦查

> 目标：用事件日志 + 性能计数器把「卡死/断电/重启」定位到具体进程与机制，给出因果链而不是猜测。
> 命令均按「bash 里调 `powershell.exe`，PS 命令整条用单引号包」的写法给出（双引号里的 `$_` 会被 bash 先展开）。

## 何时用

- 机器卡死、黑屏假死、被迫长按电源键重启
- 未蓝屏但「突然不动了」、重启后现场全无
- 报内存不足 / 页面文件太小 / 磁盘狂转
- 还在卡（进程活着没断电）想在现场抓一次数据
- 需要判断「是不是某个大构建/全量测试把机器打爆了」

## 怎么用

### 第 0 步：先记住证据能拿到哪一层

- **已经断电/重启** → 事件日志是唯一事后证据；重启会清掉进程表与临时文件，别在空进程表上反复查
- **进程还活着** → 走「实时采样」（本文第 2 节），事件日志里此时什么都没有
- 两者都没有 → 只能给出推断，报告里必须标注证据边界，不许冒充直接采样

### 第 1 步：事后取证（按序跑，拼因果链）

```bash
# ① 断电/重启时间线：41=非正常断电, 6005/6006=正常起机/关机, 6008=上次非正常, 1001=WER
powershell.exe -NoProfile -Command 'Get-WinEvent -FilterHashtable @{LogName="System"; Id=41,6005,6006,1001} -MaxEvents 30 | Select-Object TimeCreated, Id, ProviderName | Format-Table -AutoSize | Out-String -Width 200'

# ② 内存耗尽点名（最强证据：直接列进程名 + PID + 字节数）
powershell.exe -NoProfile -Command '[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-WinEvent -FilterHashtable @{LogName="System"; Id=2004; StartTime=(Get-Date).Date} | ForEach-Object { "=== " + $_.TimeCreated; $_.Message }'

# ③ 服务级连锁：找 "paging file is too small"
powershell.exe -NoProfile -Command 'Get-WinEvent -FilterHashtable @{LogName="System"; Id=7023,7000,7009; StartTime=(Get-Date).Date} | ForEach-Object { "=== " + $_.TimeCreated + " id=" + $_.Id; $_.Message }'

# ④ 应用崩溃 1000：dwm.exe 崩 = 整屏假死的直接凶手
powershell.exe -NoProfile -Command 'Get-WinEvent -FilterHashtable @{LogName="Application"; Id=1000} -MaxEvents 200 | Where-Object {$_.Message -match "dwm"} | Select-Object TimeCreated, Id | Format-Table -AutoSize'

# ⑤ 现场上下文：Top 内存进程 / 内存总量与空闲 / 页面文件 / 逻辑核
powershell.exe -NoProfile -Command 'Get-Process | Sort-Object WS -Descending | Select-Object -First 20 Name, Id, @{n="WS_MB";e={[math]::Round($_.WS/1MB)}}, Responding | Format-Table -AutoSize | Out-String -Width 200'
powershell.exe -NoProfile -Command '$os=Get-CimInstance Win32_OperatingSystem; "TotalGB={0:N1} FreeGB={1:N1} UpMin={2:N0}" -f ($os.TotalVisibleMemorySize/1MB), ($os.FreePhysicalMemory/1MB), ((Get-Date)-$os.LastBootUpTime).TotalMinutes; Get-CimInstance Win32_PageFileUsage | Select-Object AllocatedBaseSize, CurrentUsage, PeakUsage | Format-Table -AutoSize'
powershell.exe -NoProfile -Command '(Get-CimInstance Win32_Processor).NumberOfLogicalProcessors'
```

**拼链**：`2004 ×N → 1000(dwm) → 41` 是一条完整因果链（并发大构建 → 虚拟内存打穿 → 桌面窗口管理器崩溃 → 整屏假死 → 强制断电）。

**起机关机时刻也要入表**：当天内 `6005`/`6006` 成对出现 = 中途重启过一次；没有 `41`/`6008` 说明是干净关机（多半是卡到手动重启）。⚠️ `1074`（谁发起的关机）可能缺位 —— 直接关电源/快速启动路径不记 1074，别拿「没有 1074」否定手动重启。

**按时间对账**：重启前的派工日志 / 测试产物 / `.tmp` 文件的 mtime 能还原「重启那一刻在跑什么」。

### 第 2 步：实时采样（进程还活着、只是卡）

```bash
# 换页抖动判据：取两次差值
powershell.exe -NoProfile -Command '0..1 | ForEach-Object { $m=(Get-Counter "\Memory\Available MBytes","\Memory\Page Reads/sec","\Processor(_Total)\% Processor Time","\PhysicalDisk(_Total)\Current Disk Queue Length" -SampleInterval 1 -MaxSamples 3).CounterSamples | ForEach-Object { "{0}={1:N1}" -f $_.Path, $_.CookedValue }; $m -join "  "; Start-Sleep -Seconds 5 }'

# 谁在烧 CPU：两次快照做差（.CPU 是累计秒，单次读数无意义）
powershell.exe -NoProfile -Command '$a=Get-Process | Group-Object Name | ForEach-Object { [pscustomobject]@{N=$_.Name; C=($_.Group|Measure-Object CPU -Sum).Sum} }; Start-Sleep -Seconds 6; $b=Get-Process | Group-Object Name | ForEach-Object { [pscustomobject]@{N=$_.Name; C=($_.Group|Measure-Object CPU -Sum).Sum} }; $b | ForEach-Object { $p=$_.C-($a|Where-Object N -eq $_.N).C; [pscustomobject]@{Name=$_.N; DeltaSec=[math]::Round($p,1); Pct=[math]::Round($p/6*100,1)} } | Sort-Object DeltaSec -Descending | Select-Object -First 10 | Format-Table -AutoSize'
```

- **卡的直接判据是换页抖动**，不是 CPU：`Page Reads ≈ 2000/s` + `Available < 3GB` + `CPU > 90%` 必卡；**CPU 不高也照样卡** —— 实测 `Available=1MB`、`Page Reads=7500/s`、磁盘队列 11、CPU 仅 40% 时同样假死。别拿 CPU<90% 放过内存线。
- **阈值**：`Current Disk Queue Length ≥ 10` 且 `Available MBytes ≤ 15% 总内存` = 换页抖动假死
- **谁生的**：拿高 CPU 进程的 `ParentProcessId` 顺着 `Win32_Process` 往上挂（CommandLine 截断 140 字符），常能一眼看出是某个 `-w` 编译监视器 / 空转轮询脚本

```bash
powershell.exe -NoProfile -Command 'Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "node.exe" } | ForEach-Object { $c=$_.CommandLine; if($c.Length -gt 140){$c=$c.Substring(0,140)}; "PID {0} <- PPID {1}: {2}" -f $_.ProcessId, $_.ParentProcessId, $c }'
```

- **配置里的死端点**：`enabled: true` 但连不上的本地服务会让 UI 每轮白重试。`netstat -ano | grep ":<port>"` + `curl -m 2 -w "%{http_code}"` 得 `000` = 死的
- **大文件先实测再定罪**：状态库 1.6GB / 15 万条消息，但只读查询取列表只要 2ms → **不是当前瓶颈**，别拿体积当根因写进结论

### 第 3 步：治理（诊断之后的动作）

1. **状态库膨胀**：先量 → 备份快照 → 重建索引 + VACUUM。验收只认**零丢失集合差**（快照副本 vs 现役库 `SELECT id FROM messages` 集合差 = 0）+ `PRAGMA integrity_check` + 真实入口跑一次查询。exit 0、总数差不多都不算过
2. **死端点**：在配置里禁用 → 列表复核已禁用 → **必须重启桌面 app**（配置不热加载）。生效三判据：① 原重试周期跨过一个完整窗后 0 命中 ② 相关启动期日志只在前 20 秒出现 ③ 启动后错误日志整段零 WARNING。**日志还在刷 ≠ 改错了**，别把配置改回去
3. **可清理项**（旧状态库备份 / 轮转日志 / 自建快照）→ 不可逆，**先列清单 + 推荐，等用户确认再删**；偏离清单（多留一份日志之类）当场说明
4. **配置工具改写的副作用**：多数 `config set` 类命令会丢掉全部注释块（键值完好）—— 已知副作用不是 bug；断言「备份里还有 X」之前先 grep 那个备份
5. **量目录大小别用 `du -sh`**：MSYS 上可能 120s 无输出 → 逐个 `ls -lh` / `stat -c %s`

## 判据

| 信号 | 含义 |
|---|---|
| `2004` 点名 node.exe ×N 各 2GB+ | 并发大构建 / 全量测试（多数测试框架默认 worker 数 = 逻辑核 − 1） |
| `dwm.exe` / `dwmcore.dll` 的 `1000` | 内存压力下桌面窗口管理器崩溃 → 整屏假死只能断电 |
| `7023` 带 `paging file is too small` | 页面文件（物理 + 虚拟 commit）到顶，连错误报告服务都被迫停 |
| `41` 紧跟 `6005` | 用户强制断电重启 |
| `6006` + `6005` 成对、无 `41`/`6008` | 干净重启（多为卡到手动重启），归因改走产物 mtime + 重启后的现场实测 |
| 磁盘队列 ≥10 且可用内存 ≤15% | 换页抖动假死（足够给出结论，不必等 CPU 高） |

## 常见坑

- **bash 双引号包 PS 命令会吃 `$_` / `$(...)`** → PS 连环报「缺少右括号」。铁律：PS 用**单引号**包；若 PS 内部还要用单引号或反斜杠计数器（`'\Memory\...'`）→ 单引号也救不了 → **写成 .ps1 再 `-ExecutionPolicy Bypass -File` 执行**
- **`Get-Counter` 要 `Sleep` 两次取差**：单样本瞬时值波动大；`% Processor Time` 本身是采样均值可直接读
- **重启前后进程对不上 ≠ 分析失败**：手动重启会杀光现场；此时归因改走「重启前产物 mtime + 重启后 4 分钟内的现场实测」，别按 PID 去找早已退出的进程
- **别把「关掉浏览器标签」当建议**：这类建议对换页抖动几乎无效，还偏离了用户已明确否掉的偏好。可提的优化：减并发会话数、收掉后台常驻任务（`-w` 编译监视器 / 空转轮询）、禁掉死端点
- **不可逆动作要留出决策权**：删备份/快照、重启 app、升级 app 都该列清单 + 推荐，让用户挑时机（重启会打断在跑的会话）
- **`shutdown` / `reboot` 不要由 agent 执行**：走计划任务的子进程链（见 `windows-scheduled-tasks`）
- **改页面文件等系统设置** = 提权 `.ps1` + 日志回读双通道验证（见 `windows-powershell-pitfalls`）

## 参考

- `references/event-log-cookbook.md` — 事后取证的完整命令集（时间线 / 2004 详情 / 进程命令行 / 页面文件 / 提权改页面文件模板）
- 现场实时采样脚本与治理细节 → `windows-process-forensics`、`c-disk-cleanup-playbook`
