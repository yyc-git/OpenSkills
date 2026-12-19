---
name: windows-network-outage-diagnostics
description: Use when 本机突然上不了网或间歇断网：按 DNS→系统代理→代理客户端内核分层定位，用 fatal 日志与四路采样取证。
license: MIT
tags: [windows, network, proxy, dns, diagnostics]
---

# 本机「上不了网」的分层诊断（Windows）

> 入口判据一句话：**能不能 ping 通公网 IP**。
> 能通 = 本机链路活着，故障在「解析」或「代理层」，绝大多数是代理客户端；ping 不通 = 网卡/路由/运营商。
> 不适用：**只有某个网站打不开、其它站正常** → 那是远端可达性（DNS/CDN/TLS/IPv6），不是本 skill。

## 何时用

- 用户说「怎么上不了网了」「一会儿能上一会儿不能」「网页全打不开了」
- 浏览器能开部分站点、命令行 `curl` 全超时
- 装了本地代理客户端（Clash / mihomo / v2ray / sing-box 类）的机器突然全断
- 代理客户端启动失败、点了图标没反应、端口忽然消失

## 怎么用

### 0. 先定层，别猜

| 层 | 判据 | 通 → | 不通 → |
|---|---|---|---|
| L1 物理链路 | `ping -n 2 223.5.5.5` | 下一层 | 网卡 / 路由器 / 运营商，与代理无关 |
| L2 DNS | `nslookup www.baidu.com` | 下一层 | 解析污染 / 代理 fake-ip |
| L3 系统代理配置 | 注册表 `ProxyEnable`/`ProxyServer` + `env` 里的 `HTTP_PROXY`/`HTTPS_PROXY` | 下一层 | 代理没开 / 值被改错 |
| L4 代理端口 | `netstat -ano \| grep ":<port>"` 有无 `LISTENING` | 下一层 | **代理客户端内核死了** ← 最高频 |
| L5 出口 | `curl --noproxy '*'` 与 `curl -x http://127.0.0.1:<port>` 各打一次国内 + 国外 | 分清「代理挂」vs「外网挂」 | — |

🔴 **L4 是胜负手**：系统代理模式（`ProxyEnable=1` + `ProxyServer=127.0.0.1:<port>`）下，代理内核一死，浏览器和所有 app **全部断网**，而底层网络完全健康。现象极具误导性 —— 用户以为是「网络断了 / 运营商抽风」。

🔴 **先分清是谁的故障**：直连（`--noproxy '*'`）能通而走代理不通 ⇒ 本机代理层挂了，**不是网络问题**，别往运营商方向查。

```bash
ping -n 2 223.5.5.5
nslookup www.baidu.com
netstat -ano | grep ":<port>"          # ← 决定性一条
curl -s -o /dev/null -w "dir=%{http_code}\n" --noproxy '*' -m 8 https://www.baidu.com
curl -s -o /dev/null -w "pxy=%{http_code}\n" --max-time 8 -x http://127.0.0.1:<port> https://www.baidu.com
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" | grep -iE "ProxyEnable|ProxyServer|AutoConfigURL"
env | grep -iE "no_proxy|http_proxy|https_proxy"
```

判读矩阵：

| 直连 | 走代理 | 端口 | 结论 |
|---|---|---|---|
| 200 | 200 | 听 | 网络与代理都好 → 问题在浏览器/应用层（DNS 缓存、扩展、TLS） |
| 200 | 000 | 不听 | **代理内核已死**，系统代理把流量送进黑洞 → 本 skill 主线 |
| 000 | 000 | 听 | 代理客户端活着但节点全挂（订阅过期 / 供应商故障） |
| 000 | 000 | 不听 | 底层网络或运营商问题，与代理无关 |

### 1. 间歇性断网：必须采样，不能拍一次快照

单次 `curl` 通 = 不能证明「没问题」。用四路并行采样每 2s 跑 4 分钟（脚本见 `scripts/netprobe.sh`）：

| 列 | 含义 | 失败含义 |
|---|---|---|
| `CN_proxy` | 走代理打国内（浏览器实际路径） | 代理层异常 |
| `FO_proxy` | 走代理打国外（`generate_204` 类探针） | 仅此列失败 = 节点/规则问题，不是内核死 |
| `CN_direct` | `--noproxy '*'` 直连基线 | 此列也失败 = 底层网络真的断了 |
| `port` | TCP 探活代理端口 | `DOWN` = **内核进程已退出** |

```bash
bash scripts/netprobe.sh ./netprobe.log 240 7890 127.0.0.1
```

- 后台跑 + 完成后通知，别前台阻塞用户
- 结论要给「采样 N 轮 / 失败 M 行」的数字，不能只说「现在好了」

### 2. 代理客户端日志取证

三个必查点：

1. **内核日志** `logs/core-<date>.log` 找 `level=fatal`（内核退出的唯一硬证据）
2. **客户端日志** `logs/<client>-<date>.log` 找 `skipping auto-restart` / `Try Restart Core` / `Terminated process` / `Found potential pipe-blocking processes`
3. 🔴 **两份日志时区不同，不对齐就会把因果链串反**：客户端日志行首常是 **UTC**（`...T00:01:30.034Z`），内核日志是**本地时间**（`time="...T08:01:30+08:00"`）。先把 UTC 换算成 +8 再排时间线

```bash
L="$APPDATA/<client>/logs"
grep -h "level=fatal" "$L"/core-*.log | grep -oE 'msg="[^"]{0,120}' | sort | uniq -c | sort -rn
grep -h "is empty\|Parse config error\|no such file" "$L"/core-*.log | grep -oE '^time="[^"]+'
grep -E "Try Restart Core|Terminated process|skipping auto-restart|Core ready after" "$L"/<client>-*.log
```

**判「客户端自己重启过」的两个间接证据**：

- 日志出现**分钟级空窗**（例如 5 分 15 秒零输出）
- IPC 管道名里的 PID 变了（管道名内嵌客户端主进程 PID）

**判「是不是多开抢文件」**：别数进程个数。Electron 客户端正常就有 3–4 个同名进程（主进程 + network service + renderer + 内核子进程）。用 `Get-CimInstance Win32_Process` 看 `CommandLine` / `ParentProcessId` 才能分辨。

### 3. 高频根因：内核崩了且**不自动重启**

典型链条：上次没正常退出 → 内核成孤儿占着 IPC 管道 → 下次启动检测到后「杀掉+重启」风暴 → 重启期间运行配置正被客户端重写，内核读到**空文件** → `level=fatal Parse config error ... is empty` → 恰好命中 `Core closed during restart, skipping auto-restart` → **永久不拉起** → 端口消失、系统代理指向死端口 → 全断，直到用户手动操作才恢复。

**识别判据**：某天的 `Terminated process` + `Try Restart Core` 次数突然从 0 跳到 8~11 次 ── 对照 `grep -c` 各天即可确认（平常天 = 0）。

### 4. 处置两级（治因 + 兜底）

| 级别 | 动作 | 效果 |
|---|---|---|
| 治因 | 启动器先 `taskkill /F /IM <core>.exe` 清孤儿内核，再启动客户端 | 消掉重启风暴这个触发源 |
| 兜底 | 看门狗每 5s 盯端口，连续 2 次 DOWN → 关系统代理切直连 + 通知 + 重启客户端 | 把「断 5 分钟」压到「断 10 秒且国内立刻可用」 |

🔴 **兜底要改注册表** `HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings` 的 `ProxyEnable` —— 属不可逆操作，**必须先列计划等用户确认，不许自己动手**。同理「升级客户端版本」是建议，不是替他装。

### 5. 交付纪律

- 结论必须带**日志原文 + 精确到行的路径**（如 `logs/core-<date>.log:364`），不能只说「代理挂了」
- 必须同时报「**现在实测是好的**」（附采样轮数/失败数），否则对方以为在敷衍
- 判「偶发还是惯犯」= 全历史 grep 同一条 fatal 串 + 统计每天的重启/杀进程次数。出现 ≥2 次就不叫偶发，要给治因方案，不能只让用户重启了事
- 本机环境/客户端配置类问题**直接做**，不要派给碰不到本机进程、注册表和客户端 UI 的远程 agent
- 上游版本/issue 查证受限于出口 IP（API 常 429）时，**不要把「没查到」说成「上游没修」**，如实标未验证

## 判据

- **定位到层**：四路结果能唯一落到判读矩阵的一行；`port=DOWN` 或 `level=fatal` 是硬证据
- **有因果链**：fatal 时刻 → 重启尝试 → `skipping auto-restart` → 端口消失 → 用户报障时刻，全用**对齐时区后**的时间线串起来
- **有当前状态**：至少 N 轮采样、失败 M 行的数字，证明「现在好的」
- **惯犯判定**：跨天 `grep -c` fatal 次数 ≥2 → 必须给治因方案

## 常见坑

- **只 ping 一下就下「网络没问题」的结论** → ICMP 与 DNS 正常、HTTP(S) 全断是代理层的典型形态，必须分四路测
- **拿 `curl` 走代理测出的 000 当「节点挂了」** → 先确认 `-x` 真的生效（`no_proxy='*'` 会把 `-x` 静默忽略，见 `local-network-outage-triage`）
- **两份日志不换算时区** → 因果链串反，得出「时间对不上」的错误结论
- **把 `error` 当证据** → 健康检查超时天天有，只有 `level=fatal` 会让进程退出
- **只看今天的日志** → 跨天统计前不能判「偶发」
- **数 Electron 进程个数判多开** → 正常就 3-4 个同名进程
- **`Get-Process` 能证明「内核没跑」但不够** → 还要看端口 + 当天 `core-*.log` 是否生成，才能分清「崩了」和「从未启动」

## 参考

- `scripts/netprobe.sh` — 四路间歇采样器（国内/国外/直连/端口），参数化端口与时长
- 同族更细的取证与修复（坏订阅 / 空配置 / 启动器门控）→ `local-network-outage-triage`
