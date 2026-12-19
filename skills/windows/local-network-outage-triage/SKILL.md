---
name: local-network-outage-triage
description: Use when 本机突然上不了网 / 时断时续：先证伪「网络坏了」，再按端口→国内→境外三问定层，抓代理客户端 fatal 日志与坏订阅取证。
license: MIT
tags: [windows, network, proxy, troubleshooting, launcher]
---

# 本机断网 / 间歇断网的分层诊断与兜底

> 触发：「怎么上不了网了」「一会儿能上一会儿不能」「怀疑是代理搞的」。
> 不适用：某个网站部分人打不开、换浏览器就好 → 远端可达性（DNS/CDN/证书）。

## 何时用

- 全机断网但 ping / nslookup 都正常
- 代理客户端「点图标没反应」、开机后有一段断网
- 走代理全超时、直连某些站却正常
- 要判断「代理内核崩了」「节点挂了」「底层网络断了」三者之一

## 怎么用

### 0. 一条铁律：`ping` 通 ≠ 能上网

装了本地代理客户端（Clash / mihomo / v2ray / sing-box 类）的机器，系统代理指向 `127.0.0.1:<port>`。
**内核一死，端口没人听，但注册表里的系统代理还指着它 → 所有 HTTP(S) 全断，而 ICMP 和 DNS 完全正常。**

第一组命令必须**分开测四路**：

```bash
ping -n 2 223.5.5.5                      # 底层 IP 通不通
nslookup www.baidu.com                   # DNS 通不通
netstat -ano | grep ":<port>"            # 代理端口还在听吗 ← 决定性一条
curl -s -o /dev/null -w "dir=%{http_code}\n" --noproxy '*' -m 8 https://www.baidu.com
curl -s -o /dev/null -w "pxy=%{http_code}\n" --max-time 8 -x http://127.0.0.1:<port> https://www.baidu.com
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" | grep -iE "ProxyEnable|ProxyServer|AutoConfigURL"
env | grep -iE "no_proxy|http_proxy|https_proxy"
```

| 直连 | 走代理 | 端口 | 结论 |
|---|---|---|---|
| 200 | 200 | 听 | 网络与代理都好，问题在浏览器/应用层（DNS 缓存、扩展、TLS） |
| 200 | 000 | 不听 | **代理内核已死**，系统代理把流量送进黑洞 → 本 skill 主线 |
| 000 | 000 | 听 | 客户端活着但节点全挂（订阅过期 / 供应商故障） |
| 000 | 000 | 不听 | 底层网络或运营商问题，与代理无关 |

### 1. 间歇性故障：先采样，别靠感觉

「一会儿能一会儿不能」拿单次 `curl` 判断等于抛硬币。起一个持续采样（每 2s 四路并行，默认 240 秒；模板见 `windows-network-outage-diagnostics/scripts/netprobe.sh`）：

```bash
bash netprobe.sh ./netprobe.log 240 7890 127.0.0.1
```

采样窗口里 0 失败 = **故障不在采样期内**，不是「没有故障」。下一步转去翻客户端日志找时间点，别继续加大采样时长。

### 2. 日志取证（这一步才找得到真凶）

#### 2-1 🔴 客户端日志是 UTC，内核日志是本地时间

同一次故障在两份日志里差 8 小时（`...T00:01:30.034Z` = 本地 08:01:30）。**先对齐时区再画时间线**，否则整条因果链错位。

#### 2-2 抓 fatal，不抓 error

健康检查超时（`failed to get the second response from ... generate_204`）天天有，全是噪声。**只有 `level=fatal` 会让进程退出**：

```bash
L="$APPDATA/<client>/logs"
grep -h "level=fatal" "$L"/core-*.log | grep -oE 'msg="[^"]{0,120}' | sort | uniq -c | sort -rn
grep -h "is empty\|Parse config error\|no such file" "$L"/core-*.log | grep -oE '^time="[^"]+'   # 全部发生时刻
grep -c "is empty" "$L"/core-*.log                                                                 # 跨天判复发
```

#### 2-3 查「崩了之后有没有自动拉起」

```bash
grep -E "Try Restart Core|Terminated process|skipping auto-restart|Core ready after" "$L"/<client>-*.log
```

最致命的一行是 `Core closed during restart, skipping auto-restart` —— **客户端自己放弃了重启**，端口从此刻消失，直到用户手动操作。日志里两行之间的时间差就是用户的断网时长。

#### 2-4 节点失效 ≠ 内核崩溃：先分层再定案

```bash
# 国内基线（区分「底层网络坏」vs「只有境外不通」）
curl -s -o /dev/null -w "cn=%{http_code}\n" --max-time 10 -x http://127.0.0.1:<port> https://www.baidu.com
# 境外目标（通=非 000，挂=000）
for u in https://www.google.com https://github.com; do
  curl -s -o /dev/null -w "$u=%{http_code} " --max-time 10 -x http://127.0.0.1:<port> "$u"; done; echo
```

判读：`cn=200/401`（通）+ 境外全 `000` + 端口在听 = **节点失效（内核活着）**。
✅ 处置：换节点 / 重启客户端（GUI 操作，告知用户）；❌ 别在应用层换 provider 重试 —— 本机所有出站流量走同一代理，换谁都挂。

#### 2-5 控制接口可能是 named pipe，不是 HTTP 端口

有的客户端把控制面挂在 `-ext-ctl-pipe \\.\pipe\...` 而不是 `127.0.0.1:9090`，此时**无法用 `curl http://127.0.0.1:9090/proxies` 切节点**：

```bash
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter 'ProcessId=<pid>' | Select-Object -ExpandProperty CommandLine"
```

含 `-ext-ctl-pipe` → 控制面走 pipe（需 GUI 或 IPC 客户端），别再试 9090/9097/9091 端口探测。正确处置 = 报用户换节点/重启客户端。

#### 2-6 🔴 诊断耗时预算：**60 秒内分层定位**

正确顺序：`端口在听？` → `国内通？` → `境外通？` → **三问定层**（内核死 / 节点挂 / 底层网络）。错误顺序（先查应用日志判「模型挂」→ 试控制 API 换节点 → 试多个端口）会白烧 3 轮。

#### 2-7 内核根本没启动（当天没有 `core-*.log`）→ 读原生错误框拿真因

| 证据 | 含义 |
|---|---|
| 端口空 + `tasklist` 无内核进程 | 内核没跑 |
| `logs/` 下**当天无** `core-<date>.log` | 内核**从未 spawn**（该文件在 spawn 前创建；文件都不存在 = 没走到 spawn） |
| 客户端日志只有 `fltmc failed` + `admin privileges: false`，**没有** `Using IPC path` | `startCore()` 在 spawn 前就 throw 了 |

⚠️ `no admin privileges` 本身是**噪声** —— 正常启动日志里也有。真因藏在 `showSafeErrorBox` 弹出的**原生对话框**里（日志不写），用 UIAutomation 枚举该窗口的 `ControlType=Text` 子节点取 `Name`，常能看到：

```text
[Text] 内核启动出错
[Text] YAMLParseError: Implicit keys need to be on a single line at line 1, column 2: <!DOCTYPE html>
```

#### 2-8 🔴 订阅把 HTML / 空内容写进 `profiles/<id>.yaml` → 内核永远起不来

因果链：拉订阅时 HTTP 层成功（200）但 body 是供应商官网 HTML 或空串 → 原样落盘 → 下次启动 `parse(profile)` → `YAMLParseError` → `startCore()` throw → 内核不启动 → 端口消失。

放大因素：自动更新器在**每次启动后**对所有 remote profile 重拉（只要 `interval` 非空），所以坏订阅会**每次开机把修好的 profile 再冲掉一遍**（实测手工回填后重启，60 秒内被清成 0 字节）。

```bash
D="$APPDATA/<client>"
cp "$D/profiles/<current>.yaml" "$D/profiles-backup/bad.yaml.bak"
cp "$D/work/config.yaml"        "$D/profiles-backup/good-config.yaml"   # 上次成功生成的合并产物，可直接回填
# app 必须已退出，否则回填后会再被覆盖
cp "$D/profiles-backup/good-config.yaml" "$D/profiles/<current>.yaml"
sed -i '/^    interval: /d' "$D/profile.yaml"      # 掐掉自动重拉（治因由用户去订阅后台换链接）
```

验证前必读 `work/config.yaml` 是否含 `rules:` —— 搜索被冲空时只剩 ~2KB 的 controlled 配置，所有域名 "doesn't match any rule using DIRECT"（看着能起，其实等于没代理）。

#### 2-8b 订阅文件变 **0 字节** ≠ 服务器返回空 —— 多半是 Node/Electron 的 CA 库不认新根证书

```bash
openssl s_client -connect <域名>:443 -servername <域名> -showcerts </dev/null | grep -E 'depth=|verify return'
```

| 客户端 | 结果 |
|---|---|
| `curl`（Windows schannel，走系统证书库） | 200 + 完整配置 ✅ |
| Node / Electron axios | `UNABLE_TO_GET_ISSUER_CERT_LOCALLY` ❌ → profile 0 字节 |

修法（按优先级）：① 订阅 URL 的 `https://` 改 `http://`（供应商一般同时监听 80，TLS 问题直接消失）；② 手工 `curl` 拉好写进 `profiles/<id>.yaml` 并删掉 `interval`；③ 长期给 Node 补 ca（`NODE_EXTRA_CA_CERTS`）。

**判据不要搞错：先看 profile 文件大小**。`0 字节` = 拉取/校验炸了；几百 KB 的 HTML = 服务器按 UA 返回官网页；几百 KB 的 YAML = 正常。

#### 2-8c 坏 profile 的后果是**永久性**的

内核**每次启动**都会重新生成配置 → 一次坏内容 = 之后永远起不来。判据：日志里 `Checking high privilege core` 出现了 N 次却一次都没有 `Using IPC path` / `Core ready after` = 每次点启动都在 spawn 前挂掉（用户表现为「点了没反应 / 图标转了又没了」）。

#### 2-8d 证书问题会自己好，要复测再决定是否还降级

`http://` 只是临时绕行 —— 每轮排查都要重新实测 https（用 Node 直连同 URL，与应用同栈）：

```bash
node -e "require('https').get('https://<sub-domain>/api/...',{headers:{'User-Agent':'<app UA>'}},r=>{let n=0;r.on('data',c=>n+=c.length);r.on('end',()=>console.log(r.statusCode,n))})"
```

另注：供应商会对 UA 区别对待（认识的 UA → 完整 YAML；不认识的 → base64 订阅或推广页）。

#### 2-8e 根治要落成**门禁**，不是手工回填一次

开机自愈脚本的三段结构：

```text
Step 0  profile 体检：遍历 profiles/*.yaml
        首行含 "<" 或 0 字节 → 用 profile-backup\<id>.yaml 回填（记 [FIX]）
        合法 YAML            → 刷新备份（[OK]），备份永远跟上最新一份好内容
Step 1  端口门控：端口在听 → 打印 [OK] 直接退出，一个进程都不碰
Step 2-4 端口死 → 关 app → 清孤儿内核 → 启 app
Step 5  轮询端口 ≤60s → [OK]/[FAIL]；再等 8s 重跑一遍 Step 0（app 启动后可能又拉坏）
```

- 脚本接受 `1=profiles 目录 2=端口 3=app 路径` 三个可选参数 → 测试不必动真环境
- 自启入口用 vbs 隐藏跑，日志落脚本同目录
- 🔴 **自启入口会莫名消失** → 每次交付都重新核对 Startup 目录，别假设上次装的还在

#### 2-8f 手写 .bat 的致命一行：`echo !VAR! | findstr /C:"<"` 静默失效

被检测的内容带 `<` `>` `|` `&` 时，`echo` 会把它当重定向/管道 → 该行报「命令语法不正确」、`set` 不执行 → **坏文件被判成好的**。正解：不 echo，用子串替换比较：

```bat
set "CHK=!FIRST:<=#!"
if not "!CHK!"=="!FIRST!" set "BAD=1"
```

#### 2-8g 直连拿到「302 空 body」→ profile 写 0 字节 → 内核照常监听但全是 DIRECT

症状与 2-8 完全一致（端口在听、国内能通、境外全 000），但 `work/config.yaml` 变成**正好等于 `mihomo.yaml` 的大小**（只有 controlled 配置，无 proxies/rules），core 日志每行 `doesn't match any rule using DIRECT`。

```bash
diff <(cat work/config.yaml) <(cat mihomo.yaml)   # 完全一致 = profile 解析成空对象
ls -la work/config.yaml                            # 2~3KB = 空配置；正常 400~500KB
ls -la profiles/<id>.yaml                          # 0 字节 = 拉到空 body
```

根因：订阅域名的 A 记录同时有 CDN 与源站 IP，Windows DNS 缓存里存的是**源站 IP**（`ipconfig /displaydns` 能看到，TTL 十几小时）；源站返回 302 + 空 body → 写进 profile → 生成空配置。注意 `curl`（schannel）两个 IP 都能拿到内容，只有 Node 的 TLS 握手被区分 —— **「curl 一试是好的」不能否定这个根因**，要拿 Node 复现：

```bash
node -e "require('dns').promises.lookup('<sub-domain>',{all:true}).then(a=>console.log(JSON.stringify(a)))"
node -e "require('https').get('https://<sub-domain>/...',{headers:{'User-Agent':'<app UA>'}},r=>{let n=0;r.on('data',c=>n+=c.length);r.on('end',()=>console.log(r.statusCode,n))})"
```

修法（按优先级）：① `ipconfig /flushdns`（缓存重查后通常回到 CDN IP）；② 长期确定性：把订阅域名钉到 CDN IP（hosts，需 UAC）；③ 🔴 **`useProxy: true` 不是解** —— axios 对 https URL 走 HTTP 代理会退化成「明文绝对 URI 发给内核」，内核返回 200 chunked 后卡住 → 30s 超时（不会写坏 profile，但永远更不到新订阅），别在这条上耗；④ 门禁补两条：profile 必须含 `proxies:` 行；「端口在听但 `work\config.yaml` 无 proxies/rules」也算坏 → 重启 app 重生成，重启前先 `ipconfig /flushdns`。

#### 2-9 🔴 `env` 里有 `no_proxy='*'` → `curl -x` 被静默忽略直奔直连

实测带 `no_proxy='*'` 跑 `curl -x http://127.0.0.1:<port> <url>` → 输出 `Uses proxy env variable no_proxy == '*'`，根本没走代理，于是 google=000 / github=200 被误读成「节点挂了」。正确姿势：

```bash
curl --noproxy "" -x http://127.0.0.1:<port> <url>      # 或 env -u no_proxy -u NO_PROXY curl ...
# 自证真的走了代理：拿一个肯定没人监听的端口做对照
for p in 7890 10809 1; do
  curl -s -o /dev/null -w "  $p -> %{http_code}\n" --max-time 5 -x http://127.0.0.1:$p https://www.baidu.com
done
```

多端口返回完全一致（尤其含不存在的端口）≈ 代理没被测到，别当成「代理链路都通」。

#### 2-10 🔴 故障被归因到「你刚做的某件事」时：用时间戳交叉证伪

1. **拿动作时刻**：脚本文件 mtime（`ls -l --time-style=full-iso`）≈ 实际运行窗口
2. **拿首次故障时刻**：`grep -a "Connection error" logs/errors.log.1 | head -1`（日志会滚动，前一段在 `.log.1`；文件二进制混杂要先 `tr -d '\000'`）
3. **拿内核日志同一窗口**：`$APPDATA/<client>/logs/core-<date>.log` 里的 `dial tcp <ip>:443: i/o timeout`
4. **决定性判据**：① `dial tcp <ip>:443: i/o timeout` = 本机到远端节点的 TCP 握手超时，删本地文件在因果上不可能产生它；② 日志里同时挂着多个互不相关的进程一起失败 = 全局出站链路问题
5. **补充铁证**：两个互相独立的 provider 在同一秒同时失败 → 只可能是公共链路

汇报姿态：表格化时间线 + 日志原文，明确说「不是我」，但**同时给出已完成的量（前后可用空间对比）和未执行项**，不要用「我什么都没干」这类无法验证的表述。

#### 2-11 🔴 「代理坏了但主通道直连可用」时**不修代理**

场景：走代理全 000，但主用服务是**境内直连可达**的 API（配 `NO_PROXY=*` 时应用直接绕过代理）。

- ✅ 就这样用，不动代理：换节点/切线路/重启客户端都有把**当前唯一可用通道搞坏**的风险
- ❌ 禁主动「顺手修一下代理」
- 触发维修的条件只有两个：**真的断了**，或**延迟明显**（用户报告）
- 排查时仍要看 `core-*.log` 里残余超时，但只要用户报「能用」就别扩大动作，把残余风险写进汇报

### 3. 已知机制：孤儿内核 → 重启风暴 → 空配置竞态

客户端没正常退出（直接关机/强杀/蓝屏）→ 内核变**孤儿进程**继续占着 IPC 管道 → 下次启动检测到「pipe-blocking process」→ `taskkill` + `Try Restart Core` → **重启风暴**（一次启动连杀 2 个孤儿、连起 3 次内核）→ 风暴期间客户端正在重写运行配置，内核读到 **truncate 后尚未写入的空文件** → `Parse config error: ... is empty` → fatal → 命中 `skipping auto-restart` → 全局断网。

**识别判据**：某天的 `Terminated process` + `Try Restart Core` 次数突然从 0 跳到 8~11 次 —— 对照 `grep -c` 各天即可确认（平常天 = 0）。

### 4. 修复：端口门控的启动器（治因）+ 接管所有自启入口

**不要写「见进程就杀」的脚本。** 判据只认端口在不在听：

```text
端口在听 → 立刻退出，一个进程都不碰（避免打断用户正在用的代理）
端口不听 → ① 关掉挂着死内核的客户端（它不会自愈）
           ② taskkill 残留内核（孤儿 = 重启风暴的源头）
           ③ 重启客户端
           ④ 轮询端口，最多 60 秒 → [OK] / [FAIL]
```

**轮询给 60 秒不是 30 秒** —— 开机场景磁盘忙，30 秒常不够，会误报失败。

**只装桌面入口是白做 —— 必须找齐所有自启入口**：

```powershell
"$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\*.lnk"
"C:\ProgramData\Microsoft\Windows\Start Menu\Programs\*.lnk"
"$env:APPDATA\Microsoft\Windows\Start Menu\Programs\*.lnk"
"$env:APPDATA\Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar\*.lnk"
```

- **开机自启动（Startup 目录）才是真正的病根入口**
- 用户目录下的 lnk 直接可写；`C:\ProgramData\...` 下的要 UAC 提权（异步弹窗 + 结果落盘回读）
- 改完必须**读回属性**核验：`TGT` 应为 `cmd.exe`、`ARGS` 含启动器路径

### 5. 验证：不碰真实环境跑通故障分支

启动器只在故障时生效，等真断网才发现它是坏的代价太高 → 生成一份「换端口 + 换程序名」的副本端到端跑：

```bash
sed -e 's/:7890/:7899/g' -e 's/Client.exe/notepad.exe/g' -e 's/core.exe/nonexist.exe/g' \
    launcher.bat > test-fail.bat
```

三条路径都要跑，认**退出码 + 字面输出**：

| 路径 | 期望 |
|---|---|
| 健康（端口在听） | `[OK] ... Nothing to do`，退出码 0，**进程数不变** |
| 故障 → 修复成功 | 用 `node -e "setTimeout(()=>require('net').createServer().listen(7899),4000)"` 延迟监听模拟内核起来 → `[OK] Core ready in Ns`，退出码 0 |
| 故障 → 超时 | `[FAIL] ... in 60s`，退出码 1，**耗时要真的接近 60 秒**（远小于设定 = 等待语句没生效） |

跑完清理测试进程。⚠️ 测试 harness 坑：第 3 个参数（app exe）必须是真实存在的文件（如 `C:\Windows\System32\notepad.exe`），传不存在的路径会弹阻塞错误框卡住；测试副本里的 `taskkill /F /IM <core>.exe` 必须替换成不存在的进程名，否则会杀掉真内核。

### 6. 交付纪律

- 🔴 **改系统代理注册表 `ProxyEnable`、改系统快捷方式 = 不可逆操作 → 先列方案 + 推荐，等用户确认再动**
- 报告必须带**日志原文 + `file:line`**（哪一行 fatal、哪一行 skipping auto-restart）
- 🔴 **别把「网络抖动」当结论**：要么找到 `level=fatal` 或端口消失的硬证据，要么如实说「采样期内没复现，需要下次断网时立刻抓日志」
- 交付完要交代：**唯一还能绕过的入口**（直接双击 exe 本体）以及备份在哪、怎么还原

## 判据

- **定层**：端口 / 国内 / 境外三问在 60 秒内给出唯一结论
- **硬证据**：`level=fatal`、`skipping auto-restart`、`port=DOWN`、profile 0 字节或 `<` 开头 —— 有其一才叫定案
- **采样**：间歇故障给「N 轮 / 失败 M 行」的数字
- **修好了**：端口在听 + 当天 `core-*.log` 生成 + 走代理 200 + `work/config.yaml` 含 `proxies:`/`rules:`
- **门禁可测**：三条路径（健康 / 修复成功 / 超时）退出码与字面输出都对

## 常见坑

- **只 ping 一下就说「网络没问题」** → ICMP/DNS 正常而 HTTP(S) 全断是代理层典型形态
- **`no_proxy='*'` 让 `-x` 静默失效** → 用 `--noproxy ""` 并拿死端口做对照
- **两份日志时区不换算** → 因果链串反
- **把 `error` 当证据** → 只有 `fatal` 会让进程退出
- **`work/config.yaml` 只有 2~3KB 却「端口在听」** → 空配置，所有域名走 DIRECT
- **手工回填后被冲掉** → 自动更新器每次启动都重拉，必须删 `interval`
- **`echo ... | findstr` 判坏 profile** → 遇 `<` 静默失效，坏文件被判好
- **只改桌面快捷方式** → Startup 入口没改，开机照样断
- **30 秒轮询判定超时** → 开机磁盘忙，要 60 秒

## 相关

- 分层诊断入口与四路采样器 → `windows-network-outage-diagnostics`
- 通知/告警溯源 → `notification-provenance-triage`
