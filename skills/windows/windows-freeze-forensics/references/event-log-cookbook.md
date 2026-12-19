# 事件日志侦查命令 cookbook（terminal = bash）

> 全部用单引号包 PS 命令（bash 不展开 `$`）；需要中文输出时命令头加 `[Console]::OutputEncoding=[Text.Encoding]::UTF8;`。

## 1. 断电/重启时间线（41=强断电，6005/6006=正常开关机，6008=上次非正常）

```bash
powershell.exe -NoProfile -Command 'Get-WinEvent -FilterHashtable @{LogName="System"; Id=41,6005,6006,1001} -MaxEvents 30 | Select-Object TimeCreated, Id, ProviderName | Format-Table -AutoSize | Out-String -Width 200'
```

## 2. 当天错误/警告按来源分组（先看哪类多）

```bash
powershell.exe -NoProfile -Command 'Get-WinEvent -FilterHashtable @{LogName="System"; Level=1,2,3; StartTime=(Get-Date).Date} | Group-Object ProviderName, Id | Sort-Object Count -Descending | Select-Object Count, Name | Format-Table -AutoSize | Out-String -Width 200'
```

## 3. 2004 内存耗尽点名详情（最强证据，直接列进程 + PID + 字节）

```bash
powershell.exe -NoProfile -Command '[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-WinEvent -FilterHashtable @{LogName="System"; Id=2004; StartTime=(Get-Date).Date} | ForEach-Object { "=== " + $_.TimeCreated; $_.Message }'
```

输出样例：

```text
=== <date> 13:31:18
Windows 成功诊断出虚拟内存不足的情况。以下程序使用了大部分虚拟内存: node.exe (18152) 使用了 2094510080 字节; ...
```

## 4. 服务级连锁（7023/7000/7009 —— 找 "paging file is too small"）

```bash
powershell.exe -NoProfile -Command '[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-WinEvent -FilterHashtable @{LogName="System"; Id=7023,7000,7009; StartTime=(Get-Date).Date} | ForEach-Object { "=== " + $_.TimeCreated + " id=" + $_.Id; $_.Message }'
```

## 5. 应用崩溃 1000（dwm/dwmcore = 整屏假死凶手）

```bash
powershell.exe -NoProfile -Command '[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-WinEvent -FilterHashtable @{LogName="Application"; Id=1000} -MaxEvents 200 | Where-Object {$_.Message -match "dwm"} | Select-Object TimeCreated, @{n="M";e={($_.Message -replace "\s+"," ").Substring(0,160)}} | Format-Table -AutoSize | Out-String -Width 220'
```

## 6. 现场：Top 内存进程 + 内存 / 页面文件 / 逻辑核（一次拿齐）

```bash
# Top20 进程（WS_MB + 累计 CPU + 是否响应）
powershell.exe -NoProfile -Command 'Get-Process | Sort-Object WS -Descending | Select-Object -First 20 Name, Id, @{n="WS_MB";e={[math]::Round($_.WS/1MB)}}, @{n="CPU_s";e={[math]::Round($_.CPU,1)}}, Responding | Format-Table -AutoSize | Out-String -Width 200'

# 按进程名聚合（看 chrome/svchost 几个实例共占多少）
powershell.exe -NoProfile -Command 'Get-Process | Group-Object Name | Where-Object {$_.Count -gt 2} | Sort-Object Count -Descending | Select-Object Count, Name, @{n="TotalWS_MB";e={[math]::Round(($_.Group | Measure-Object WS -Sum).Sum/1MB)}} | Format-Table -AutoSize | Out-String -Width 200'

# 内存总量/空闲/上次启动 + 页面文件分配
powershell.exe -NoProfile -Command '$os=Get-CimInstance Win32_OperatingSystem; [PSCustomObject]@{TotalGB=[math]::Round($os.TotalVisibleMemorySize/1MB,1); FreeGB=[math]::Round($os.FreePhysicalMemory/1MB,1); LastBoot=$os.LastBootUpTime; UpTimeMin=[math]::Round(((Get-Date)-$os.LastBootUpTime).TotalMinutes,1)} | Format-List; Get-CimInstance Win32_PageFileUsage | Select-Object AllocatedBaseSize, CurrentUsage, PeakUsage | Format-Table -AutoSize'

# 逻辑核（多数测试框架默认 workers = 逻辑核 − 1）
powershell.exe -NoProfile -Command '(Get-CimInstance Win32_Processor).NumberOfCores; (Get-CimInstance Win32_Processor).NumberOfLogicalProcessors'

# 当前 shell 是否管理员（改系统设置前必查）
powershell.exe -NoProfile -Command '"Admin: " + ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)'
```

## 7. 定位进程命令行（WMI `-Filter` 在 bash 下会 0x80041017，用 Where-Object）

```bash
powershell.exe -NoProfile -Command 'Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "node.exe" } | ForEach-Object { $c=$_.CommandLine; if($c.Length -gt 160){$c=$c.Substring(0,160)}; "PID " + $_.ProcessId + ": " + $c }'
```

## 8. 页面文件现状（设置 + 实际用量 + 是否系统托管）

```bash
powershell.exe -NoProfile -Command '$cs=Get-CimInstance Win32_ComputerSystem; "AutoManaged: " + $cs.AutomaticManagedPagefile; Get-CimInstance Win32_PageFileSetting | ForEach-Object { "Setting: " + $_.Name + " Init=" + $_.InitialSize + "MB Max=" + $_.MaximumSize + "MB" }; Get-CimInstance Win32_PageFileUsage | ForEach-Object { "Usage: " + $_.Name + " Alloc=" + $_.AllocatedBaseSize + "MB" }'
```

## 9. UAC 提权改页面文件（双通道验证）

模板 `.ps1`（写到 `%TEMP%`，自带日志）：

```powershell
$ErrorActionPreference = 'Stop'
$log = "$PSScriptRoot\pagefile-set.log"
function W($m) { "$(Get-Date -Format 'HH:mm:ss') $m" | Add-Content -Path $log -Encoding UTF8 }
try {
    W "=== start ==="
    $cs = Get-CimInstance Win32_ComputerSystem
    if ($cs.AutomaticManagedPagefile) { $cs.AutomaticManagedPagefile = $false; Set-CimInstance -InputObject $cs; W "auto -> false" }
    $setting = Get-CimInstance Win32_PageFileSetting | Where-Object { $_.Name -like 'D:*' } | Select-Object -First 1
    if (-not $setting) {
        New-CimInstance -ClassName Win32_PageFileSetting -Property @{ Name = 'D:\pagefile.sys'; InitialSize = [UInt32]32768; MaximumSize = [UInt32]65536 } | Out-Null
        W "created D: 32768/65536"
    } else { $setting.InitialSize=[UInt32]32768; $setting.MaximumSize=[UInt32]65536; Set-CimInstance -InputObject $setting; W "updated" }
    W ("after auto=" + (Get-CimInstance Win32_ComputerSystem).AutomaticManagedPagefile)
    W "=== DONE OK ==="
} catch { W ("=== FAILED: " + $_.Exception.Message + " ==="); exit 1 }
```

bash 一行提权：

```bash
powershell.exe -NoProfile -Command 'try { $p = Start-Process powershell.exe -Verb RunAs -Wait -PassThru -ArgumentList "-NoProfile","-ExecutionPolicy","Bypass","-File","C:/Users/<user>/AppData/Local/Temp/set-pagefile.ps1"; "ExitCode=" + $p.ExitCode } catch { "FAILED: " + $_.Exception.Message }'
```

验证双通道：① 读日志 `cat <tmp>/pagefile-set.log` 看 `DONE OK` ② 回跑第 8 节命令看 `Alloc` 已变为新值。

## WMI -Filter 踩坑记录（0x80041017）

`powershell.exe -Command '... -Filter "Name=''node.exe''"'` 经 bash 单引号层后内层引号丢失 → `Get-CimInstance : 无效查询 (HRESULT 0x80041017)`。**一律用 Where-Object 管道代替 -Filter**。
