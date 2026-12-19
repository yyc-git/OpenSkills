---
name: windows-powershell-pitfalls
description: Use when 在 Windows 写/调 PowerShell：BOM 假语法错、& 被误判后台、curl 别名、ExitCode 为空、子进程弹黑窗。
license: MIT
tags: [windows, powershell, pitfalls, scripting]
---

# Windows PowerShell 可靠用法与踩坑清单

> 适用：Windows 10/11，`powershell.exe`(5.1) 与 `pwsh`(7) 都可能被调到。以下每条都是实测后写下的判据，跨任务通用。

## 何时用

- 要在 Windows 上写/改 `.ps1`，或从 bash(git-bash/MSYS) 往 PowerShell 传命令
- 脚本报 `Unexpected token` / `MissingEndCurlyBrace` / `IncompleteHashLiteral`，但报错行号明显对不上
- 内联命令一跑就是一屏 PS parser error，或 stdout 被吞、exit 126
- `Start-Process` 拉起的进程退出码读不到、子进程弹黑窗、`Test-Path` 说文件不存在
- 要在 PowerShell 里发 HTTP 请求 / 传中文 / 解压 tar.gz / 读 JSON 退出码

## 怎么用

### 1. 先定「执行通道」：默认写 .ps1 文件

内联 `powershell -Command "..."` 只在极简单句里可靠。以下任一条件成立 → **写 `_tmp-*.ps1` 再 `-File` 执行**：

- 含中文路径 / 中文参数 / 中文消息
- 含 PS 类型字面量（`[System.Diagnostics.Process]`、`[DateTime]`、`[Convert]`）
- 含 `$env:VAR`、`$LASTEXITCODE`、`$?`、`$Matches`、`$_`
- 含 `$(...)`（bash 侧会先做命令替换，报错形如 `xxx.ProcessId: command not found`）
- 含多层引号嵌套（JSON body + `-H` + `Bearer` 叠在一起）
- 单条命令 > 200 字符（出错时行号已不可信）

```bash
# 通用姿势：落文件 → -File → 先查语法
powershell -NoProfile -ExecutionPolicy Bypass -File "C:/path/to/_tmp-task.ps1"
```

同理，**含中文的消息/参数交给 `.mjs`**（`spawn` / `execFileSync` 原样传 UTF-8 参数）比在 ps1 里拼字符串稳：

```js
// send-msg.mjs — 给编码智能体 CLI 发一条含中文的消息
import { spawn } from 'node:child_process'
const cli = 'C:/path/to/agent-cli.exe'
const msg = '【续跑】上一轮请求断流，请继续完成剩余步骤'
const child = spawn(cli, ['run', '-s', '<session-id>', '--no-replay', msg], { stdio: 'inherit', windowsHide: true })
child.on('error', (e) => { console.error('spawn error: ' + e.message); process.exitCode = 1 })
child.on('exit', (code) => { console.log('exit=' + code); process.exitCode = code ?? 0 })
```

后台跑 `node send-msg.mjs`，过 15 秒回查状态文件的时间戳确认恢复增长。

### 2. 编码：无 BOM 的 UTF-8 会被 5.1 按 ANSI/GBK 读

`powershell -ExecutionPolicy Bypass -File x.ps1` 执行时，PS 5.1 默认按 ANSI/GBK 读**无 BOM 的 UTF-8** → 中文乱码 → 引号配对错乱 → 假语法错（`IncompleteHashLiteral`、`Unexpected token`、`MissingEndCurlyBrace`，报错行号对不上）。

- 🔴 关键判据：**pwsh 7 的 `ParseFile` 通过 ≠ `powershell.exe`(5.1) 能跑**。两套解析器对无 BOM 文件的编码假设不同 —— 先查 BOM，再谈语法
- 写文件用 `[System.IO.File]::WriteAllText($path, $content, [System.Text.UTF8Encoding]::new($true))`（带 BOM）
- 或干脆用 `pwsh` 执行（默认 UTF-8，无此问题）
- 🔴 用 patch 类工具改 `.ps1` 后 BOM 可能被保留也可能丢，改完重新查一次
- 🔴 文件头声明 `ASCII only` 的 `.ps1`，**连注释也不许写中文**：这类文件刻意保持无 BOM + 纯 ASCII，加一行中文注释 → 整段被 GBK 误解 → 报 `UnexpectedToken }`，且**报错行号在注释之后很远**（很容易去修错地方）

```bash
grep -n "[一-龥]" x.ps1          # 有命中 = 违规，注释也改英文
head -c 3 x.ps1 | xxd            # 看是否 EF BB BF
# 语法门禁：不跑就改，改了也白改
powershell -NoProfile -Command "\$e=\$null; \$null=[System.Management.Automation.Language.Parser]::ParseFile('<绝对路径>',[ref]\$null,[ref]\$e); if(\$e.Count -eq 0){'SYNTAX_OK'}else{\$e|%{'L'+\$_.Extent.StartLineNumber+' '+\$_.ErrorId}}"
```

中文文案一律走 `-TitleFile` / `-MessageFile` 这类 UTF-8 旁路文件。⚠️ `ParseFile` 的输出在中文控制台会乱码，只取行号 + `ErrorId` + `Extent.Text` 定位。

### 3. 中文路径变量在无 BOM 脚本里同样乱码 → `Test-Path` 误报「不存在」

PS 5.1 无 BOM 脚本里 `$dir = "<含中文的路径>"` 被 GBK 解析成乱码，于是：

- `Test-Path $dir` 返回 **False**（目录实际存在）
- `Get-ChildItem $dir` 空输出
- 误判「对方没写产物」→ 白跑一轮诊断（实测写入了 15 个文件，PS 报 False，node 秒确认）

**验证中文路径存在性/列目录 → 用 node**（`existsSync`/`readdirSync`/`statSync`），别信无 BOM ps1 的 `Test-Path`。

### 4. `&` 调用符会被终端包装层误判为后台执行

`& "C:\path with space\app.exe" args` 会被命令检测器当成 backgrounding 直接拒绝整条命令（报 `Foreground command uses '&' backgrounding`）。多语句拼接时同样中招：`Start-Sleep 5; & "...\app.exe" db "..."` 整条被拒。

可靠替代（按稳定度排序）：

1. **写 `.ps1` 走 `-File`**（脚本内可自由用 `&`）—— 最通用
2. `cmd /c "\"C:\path with space\app.exe\" args"`（路径带空格必须整体引号）
3. `Start-Process -FilePath ... -ArgumentList ... -Wait -NoNewWindow -RedirectStandardOutput out.txt -RedirectStandardError err.txt`（重定向到文件再读）
4. 变量赋值后裸调 `$exe args` —— 只在普通 PS 会话有效，被 `Invoke-Expression` 包装时易报 `Unexpected token 'db'`
5. 能走 HTTP API 就别调 exe（`Invoke-RestMethod -Uri "http://127.0.0.1:<port>/api/session"`），完全绕开 exe 调用

### 5. `curl` 在 PowerShell 里被别名劫持成 `Invoke-WebRequest`

PowerShell（含 pwsh 7）内置 `curl` 别名指向 `Invoke-WebRequest`。从 node 里 `shell: 'powershell.exe'` 跑 `curl -s -X POST ... -H "Content-Type: ..."` 会报 `Cannot bind parameter 'Headers'. Cannot convert ... String ... to ... IDictionary` —— `-H` 是 curl 的参数，`Invoke-WebRequest` 不认。

- ✅ node 脚本直接用内置 `fetch`（`.mjs` 顶层 await 可用），零依赖
- 或明确用 `curl.exe`（真 curl 全名，不经别名）
- 或 `Remove-Item Alias:curl` 后再用
- 判据：报错是 `-H` 绑定失败 → 别名问题，不是网络问题

### 6. `Start-Process -PassThru` 轮询 `ExitCode` 可能为 `$null`

`Start-Process -PassThru` 后轮询 `$p.HasExited`，进程退出再读 `$p.ExitCode` 在 5.1 上可能是 **`$null`** → `if ($p.ExitCode -ne 0)` 永远进不了失败分支，`Write-Host "exit $($p.ExitCode)"` 打出空值，任务实际成功却被判失败。

- ✅ 直接 `Start-Process -Wait -PassThru` 同步等待，`ExitCode` 可靠
- 或 `$p.Refresh()` 后再读（不如 `-Wait` 稳）
- 判据：stdout/stderr 重定向文件里显示成功、脚本却报 exit 空 → 就是这个坑，不是目标程序失败

### 7. 发中文 body / 收中文输出

- `Invoke-WebRequest -Body $json`（字符串）按非 UTF-8 发送 → 对方收到 `?`。用 `[System.Text.Encoding]::UTF8.GetBytes($json)` 传字节数组
- 某些 HTTP API（如 MCP StreamableHTTP）必须带 `Accept: application/json, text/event-stream`，否则 **406**
- `Get-Content` 读 UTF-8 文件在 5.1 必须 `-Encoding UTF8`（默认 ANSI 读成乱码）

### 8. 解压 / 传参 / 退出码

```powershell
# tar.gz 必须用 System32 的 tar（PATH 里的 msys/Git tar 会报 "Cannot connect to C:" 且 gzip 报假错）
cmd /c "C:\Windows\System32\tar.exe -xzf file.tar.gz -C outdir --strip-components 1"
```

- `cmd /c` 传参：含空格路径整体加引号，否则按空格拆成第一个 token（`'E:\Foo' is not recognized` 类报错）
- `set VAR=value&& cmd`：`&&` 前必须有空格，否则 `value&&` 全被当值
- **robocopy 退出码 1 = 成功复制了文件**（不是失败），>1 才有问题；判成功看复制文件数，别用 `$LASTEXITCODE -eq 0`

### 9. 启动子进程不要弹可见窗口

启动控制台子系统程序（cmd / powershell / npx / yarn / node / python / bash）时，调用方不声明隐藏，Windows 会给子进程新建**可见**控制台窗口：

| 调用方 | 必须写 |
|---|---|
| node `spawn/spawnSync/exec*/fork` | `windowsHide: true` |
| python `subprocess.run/Popen` | `creationflags=0x08000000`（CREATE_NO_WINDOW） |
| PowerShell `Start-Process` | `-WindowStyle Hidden`（同步等待可 `-NoNewWindow`） |

- 🔴 **`windowsHide: true` 不足以保证不闪黑窗**：当 `stdio` 含 `inherit` 而父进程是**无控制台的 GUI 进程**（Electron / 无终端启动的 node）时，Windows 仍会给子进程分配控制台并闪一下。修法二选一：① 子进程命令行自带 `-WindowStyle Hidden`；② 把 `stdio` 改成 pipe/ignore（但若子进程还要显示 WinForms 窗体就不能改 stdio，只能走 ①）
- 🔴 **别急着认领黑窗**：一闪而过的窗口事后查不到。先装 300ms 轮询记录新出现的 `powershell`/`conhost`/`cmd` 的完整 CommandLine + 父进程 + 存活时长，再判是谁起的
- GUI 程序（浏览器 / 游戏 / 编辑器）本来就要窗口，不要隐藏

### 10. 常驻守护脚本（while 循环）的五个坑

- 🔴 **变量名大小写不敏感 → 局部变量覆盖参数**：函数内写 `$port = Get-NetTCPConnection -LocalPort $Port`（小写）会创建局部变量，PS 不区分大小写 → 后续 `$Port` 解析到刚赋值的局部 `$port`=null → `ParameterBindingValidationException: argument is null`。**局部变量名别与参数名只差大小写**（改 `$listener`）
- 🔴 **双引号里 `${r.count}` 是字面变量名**，不是属性访问 → 必须 `$($r.count)`
- 🔴 **`Get-Process` 没有 `.Parent` 属性**：`$child.Parent.Id` 抛异常（被 `-ErrorAction SilentlyContinue` 吞掉 → 父进程链没杀）。取父进程用 `Get-CimInstance Win32_Process -Filter "ProcessId=$($child.Id)"` 读 `.ParentProcessId`
- 🔴 **`Start-Process` 不能裸命令名**：走 CreateProcess 语义，不解析 `.ps1`/`.cmd` shim → 静默失败。`-FilePath` 必须给 exe 绝对路径，且先用 `Test-Path` 校验
- 🔴 **时间戳正则必须带 `Z`**：`-match '(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})'` 会把 `...123Z` 截成无时区串，`[DateTime]::Parse` 按本地时区解析 → `ToUniversalTime()` 后 age 差 8 小时（显示 `last 480m ago` 实际刚发生）。正则要 `(?:\\.\d+)?Z` 结尾
- 🔴 **杀守护 → `Start-Process` 拉起的服务跟着死**（进程树连带）：测完守护不能只 kill 守护就收工（服务也没了，要单独重新拉起）；真实运行中守护必须常驻，宿主重启 → 守护死 → 服务死，这是已知约束不是脚本 bug

单元验证法（不跑主循环）：读源码、`IndexOf('while ($true)')` 截掉循环、`Invoke-Expression` 剩余函数定义后直接调函数单测。⚠️ `param` 块在 `Invoke-Expression` 下不生效，先手动初始化参数变量再 IEX。

### 11. 语法类坑

- 🔴 **`Join-Path` 只接受 2 个位置参数（5.1）**：`Join-Path $a $b $c` 报 `PositionalParameterNotFound`（中文系统报「找不到接受实际参数的位置形式参数」）。三段必须嵌套 `Join-Path (Join-Path $a $b) $c`。**连锁效应**：赋值失败 → 变量 null → 循环里每个元素都报一遍，最后 `created=0` 却看似跑完了
- 复合条件必须括号包：`if ((Test-Path x) -and -not (Test-Path y))`（不加括号会把 `-and` 当 cmdlet 参数）
- 复杂 hash 先赋变量再 `ConvertTo-Json`，别管道内联

### 12. 从 bash 调 PowerShell：引号与 `$` 展开

- bash 双引号里的 `$_`、`$?`、`$env:X` 会被 **bash** 先展开：实测 `powershell -Command "ForEach-Object { Stop-Process -Id $_.OwningProcess }"` 变成 `-Id /d/.../wt-xxx.OwningProcess` → 报「无法把值转换为 System.Int32」。**整条 PS 命令用单引号包**
- 单引号里要写内层引号时用 `''`，但连续 `''x''` 会被 bash 拼接重组（内层双引号丢失）→ WQL 报「无效查询 / 0x80041017」。**进程清单一律用 `wmic process where "name='node.exe'" get processid,commandline`**，或写 `.ps1` 走 `-File`
- 杀监听端口标准两步：`netstat -ano | grep ":<port> " | grep LISTEN` 取 pid → `powershell -NoProfile -Command "Stop-Process -Id <pid> -Force"` → `netstat` 复验 0 行

### 13. 退出码与输出编码的三个坑

- 🔴 **`cmd | tail -1; echo $?` 拿到的是 tail 的退出码**（永远 0）。改成落文件再看：`node x.mjs > .tmp/x.out 2>&1; echo "exit=$?"; tail -3 .tmp/x.out`
- 🔴 **PowerShell 重定向输出是 UTF-16LE**（每个字符夹 `\0`）→ 回到 bash `grep 'Tests:'` 零命中，误判「没跑出结果」。判据：`head -c 40 f | xxd` 看到交替 `00` 字节。读法：`tr -d '\0' < f | grep -a 'Tests:'`，或让执行方 `Out-File -Encoding utf8`
- 🔴 **node `execSync` 在 Windows 用 cmd.exe 当 shell，参数里的 `^` 被吃掉**：传 `--base HEAD^` 变成 `HEAD` → `HEAD..HEAD` = 空 diff（判据：脚本产出体量行 `diff lines 1`，看着成功其实一行都没有）。**一律传完整 sha**（`BASE=$(git rev-parse HEAD^)`）；给 node 的路径一律写 `D:/...` 正斜杠带盘符，别传 bash 风格 `/d/...`

### 14. `Invoke-WebRequest` 的健康检查与 `curl.exe` 的 `%{http_code}`

包装层可能把 `curl.exe -s -o NUL -w "%{http_code}"` 的 stdout 拦掉（输出里只有 `Command failed`）。改 node `fetch` + `res.status` 最稳：

```js
const r = await fetch(url); console.log('HTTP ' + r.status)
```

## 判据

- **语法门禁**：`ParseFile` 输出 `SYNTAX_OK` 且无 `L<行号> <ErrorId>`；改完 `.ps1` 必跑
- **编码门禁**：`head -c 3 x.ps1 | xxd` = `efbb bf`，且 `grep -n "[一-龥]"` 对 ASCII-only 文件 0 命中
- **退出码**：判「命令失败」必须看紧跟该命令的 `$?`（不被管道吞）；`robocopy` 退出码 1 算成功
- **状态回读**：写完/杀完/改完必须回读（`Test-Path` 类结论用 node 复核，端口用 `netstat` 复核）
- **无黑窗**：起控制台子进程必须显式声明隐藏（`windowsHide` / `CREATE_NO_WINDOW` / `-WindowStyle Hidden`），事后查不到就当未验证

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 中文脚本报 `Unexpected token`，行号对不上 | 无 BOM UTF-8 被 5.1 当 GBK 读 | 加 BOM 或改用 pwsh；中文走旁路文件 |
| `Test-Path` 报 False 但目录存在 | 中文路径变量被 GBK 解析乱码 | 用 node `existsSync` 复核 |
| 整条命令被拒：`uses '&' backgrounding` | `&` 调用符被当后台 | 落 `.ps1` 走 `-File`，或 `cmd /c` |
| 一屏 PS parser error | 内联命令被 IEX 包装，`$_`/`[Type]` 被吃 | 写 `.ps1` 文件执行 |
| `Cannot bind parameter 'Headers'` | `curl` 是 `Invoke-WebRequest` 别名 | 用 `curl.exe` 或 node `fetch` |
| `ExitCode` 打成空、成功被误判失败 | `-PassThru` 未 `-Wait` | `-Wait -PassThru` 同步等待 |
| `Join-Path` 报位置参数错 → 循环全空 | 5.1 只吃 2 个位置参数 | 嵌套 `Join-Path` 或字符串拼接 |
| `Get-ChildItem -Recurse` 空输出、exit 126 | 复合命令 stdout 被包装层吞掉 | 换 ripgrep/文件搜索工具，或 `cd` 后拆两步 |
| 进程退出但端口仍 LISTENING | 只杀了包装器父进程 | `netstat -ano` 取 PID 再杀，杀完复验 |
| 守护被杀后服务也断 | 进程树连带 | 单独重新拉起服务；守护保持常驻并写日志 |

## 相关

- 应用进程排查 → `windows-process-forensics`
- 定时任务与 `shutdown` 被拦 → `windows-scheduled-tasks`
- Defender/AMSI 拦脚本 → `windows-defender-tuning`
