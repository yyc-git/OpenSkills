---
name: c-disk-cleanup-playbook
description: Use when 清理 C 盘/磁盘空间：按收益排的清理清单、Temp\jest 与浏览器 profile 头号大件、扫描用 robocopy、worktree 清理纪律。
license: MIT
tags: [windows, disk, cleanup, jest, worktree]
---

# C 盘清理实战手册

> 目标：**解除空间危机**，不是清到极致。每一步都要有实测数字（前后可用空间对比），不做不可逆动作的自主决定。

## 何时用

- 用户说「清理 C 盘」「磁盘清理」「空间不够了」
- 清理脚本每轮只回收几 GB、用户仍报空间不足
- 需要判断「哪个目录是真正的空间杀手」
- 要在不误删的前提下清 worktree / 缓存 / 测试产物

## 怎么用

### 一、先看盘再决策

```powershell
$c = Get-PSDrive C
"{0:N1} GB / {1:N1} GB 可用" -f ($c.Free/1GB, (($c.Used+$c.Free)/1GB))
```

- **可用 < 10 GB** → 直接列大件（不必先问要不要继续）
- **可用 ≥ 10 GB** → 先问是否继续
- 达到目标就停（例如清到 90 GB 足够）：**不要自作主张扩大范围**

### 二、可清大件（按风险从低到高）

#### A. ✅ 包管理器 / 工具缓存（最安全）

```text
%LOCALAPPDATA%\Yarn\Cache\*          ⚠️ 可达数 GB（6000+ 目录）—— 只报数字，默认不自动清
%LOCALAPPDATA%\npm-cache\*
%LOCALAPPDATA%\uv\cache\*
%LOCALAPPDATA%\pip\cache\*
<home>\.cache\<cli>\packages\*
```

**Yarn Cache 是空间杀手但代价最大**：清掉后下次 install 全量重下。默认列入 PROTECTED 硬拒，只有用户点名才动。

#### A2. 🔴 `Temp\jest` 缓存 —— 头号真凶，且**按 mtime 删永远删不到**

测试框架的 `cacheDirectory` 在 `%LOCALAPPDATA%\Temp\jest`，实测 **19~26 GB / 2500+ 条目**，从不自动清（跑一次测试就新建一批）。

🔴 **核心机制**：条目 mtime = 最后一次运行时间，**天天跑测试就一直"很新"**。所以「删 >N 天没改动的条目」这条规则在活跃项目里**永远命中 0 项**，账面释放 0.00 GB —— 这不是"缓存很干净"，是规则打空了。判据别用"有没有动过"，用**目录总大小 + 条目数**：

```bash
ls -1d "$LOCALAPPDATA/Temp/jest"/* 2>/dev/null | wc -l   # 2500~2900 算爆表
rm -rf "$LOCALAPPDATA/Temp/jest"                        # 全量清，不按时间筛
```

- 实测全量清一次 **+19.3 GB**；`rm -rf` 中途报 `Directory not empty`（并发写入）→ 再跑一遍即净；删完第一次测试会重建索引（慢一点），无正确性影响
- **触发口径**：可用空间 < 地板值（如 50 GB）**或**条目数 > 300 → 全清
- **活进程护栏按条目保留，不要整目录跳过**：旧规则「目录内最新 mtime < 30 分钟 → 整个跳过」在忙碌日**每一轮都触发**（白天每几分钟就有写入），结果 jest 静默涨到 32 GB、24 小时掉 17 GB。改成「条件命中就清，只保留最近 10 分钟改动的条目」
- 干跑验证：`DRY_RUN=1 <脚本> | tail -6` 应看到带「保留最近 10 分钟」的全清行
- 全清 1.4M 文件要 ~8 分钟 → **必须后台跑 + 完成后通知**，前台 600s 会截断

#### B. ✅ 软件残留升级器

应用更新器留下的旧安装包目录（`%LOCALAPPDATA%\<app>-updater`）常见 100~500 MB 级；`<home>\.local\share`（uv/pip 工具数据）可达 GB 级。判据：目录名带 `-updater` / `-cache` 且应用已升级完成。

#### C. ⚠️ 浏览器 / 聊天软件缓存（活进程 —— 只清缓存子目录）

可清子目录（不动登录态）：`Cache`、`Code Cache`、`GPUCache`、`Service Worker\CacheStorage`、`File System`、`Storage\ext`、`component_crx_cache`、`extensions_crx_cache`、`GrShaderCache`、`ProvenanceData`。

🔴 禁动（会掉登录态 / 丢聊天记录）：`Bookmarks`、`History`、`Login Data`、`Cookies`、`Extensions\Extensions`；聊天软件的 `Msg`、`Config`、`Backup`、`FileStorage`。

#### D. 🔒 应用自身状态（禁清）

| 路径 | 为什么禁 |
|---|---|
| `<home>\.cache\<search>\models\` | 本地语义搜索的 GGUF 模型（embedding + reranker）。删了当轮就断语义搜索，重启应用会自动重下 |
| agent 客户端的 home 目录（配置 / skills / memories / 状态库） | **就是应用状态本体**。要清只能清其中 `cache/ lsp/ logs/`；换盘/删库前先备份 |
| 项目里的会话元数据目录 | 本地 agent 调度依赖 |

#### E. 🔴 用户个人数据（**永不自动清，必须用户明确点头**）

`Desktop`、聊天数据目录、模型/素材资源目录 —— 哪怕用户说"全清"，也**只列清单 + 推荐**，用户点名后单独走流程 + 二次确认。

### 三、扫描方法（比 `du` 快 1000 倍）

🔴 **`du` 在快满的盘上不可用**：`du -sm` 单目录 150s 跑不完（实时扫描 + 数十万小文件）；foreground 超时后 **du 子进程残留继续吃 IO**（实测同时 6 个）。而且 Git 自带 `du.exe` 走 NTFS junction 会**重复计同一文件**（`Temp` 实际 ~350 MB，du 报 1.77 GB）。

**正解 = `robocopy /L` 统计（只列举不复制）**：

```bash
sz() {  # $1 = MSYS 路径
  local w; w=$(cygpath -w "$1")
  local b; b=$(robocopy "$w" 'C:\dummy_size_probe' /L /S /BYTES /NJH /NFL /NDL /R:0 /W:0 /XJ /NS /NC 2>&1 \
    | tr -d '\r' | grep -oE '[0-9]{5,}' | sort -rn | head -1)
  printf "%8.0f MB  %s\n" "$(awk -v b="${b:-0}" 'BEGIN{print b/1048576}')" "$w"
}
```

- `/XJ` 跳过子层级的 junction，避免重复计
- 中文系统 summary 标签是「字节:」，**别 grep 英文 "Bytes"** → 直接抓最大数字最稳
- 目标目录随便给（`/L` 只列举）
- 🔴 `robocopy /c/Users/...`（MSYS 路径）→ **返回 0 MB 且 exit 0**（静默失败，无报错）→ 必须 `cygpath -w` 转换；native 程序同理
- 🔴 `/XJ` **不跳过扫描根自身就是 junction** 的情况：被扫目录本身是 junction 时照样穿透计入 → 先判定它是不是链接

```python
import os, stat
st = os.lstat(path)
is_reparse = bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
print(is_reparse, os.readlink(path) if is_reparse else "(real dir)")
```

**junction = 共享空间，不算两次，绝不能删。**

其他扫描坑：

- `Get-ChildItem -Recurse -Depth 2` 在超大目录会超时（600s+）；`&` 调用符可能被终端包装层拒 → 用 `cmd /c "\"C:\...\du.exe\" ..."` 或直接用 robocopy
- `Measure-Object` 不接受 hashtable 当 `-Property`（要表达式字符串或预计算）
- 逐项报增量用 `df -m` 前后夹一下（硬链接/被句柄持住的文件会让"文件大小"严重偏离实际释放）：

```bash
s1=$(df -m /c | awk 'NR==2{print $4}'); rm -rf "$target"; s2=$(df -m /c | awk 'NR==2{print $4}')
printf "%-30s +%d MB\n" "$label" "$((s2-s1))"
```

### 四、另外两个头号杀手

**`Temp\pw-*`（浏览器自动化 profile）**：每跑一次 E2E 就在 `%LOCALAPPDATA%\Temp` 留一个 `pw-<name>-<ts>-<rand>`，单个体积从早期 ~90 MB 涨到实测 **~600 MB**，从不自动清。跑 500 次 = 50+ GB。

```bash
ls -d "$LOCALAPPDATA"/Temp/pw-* 2>/dev/null | wc -l        # >40 就该清
cd "$LOCALAPPDATA/Temp"
find . -maxdepth 1 -mindepth 1 -type d \
  \( -name 'pw-*' -o -name 'playwright-*' -o -name 'agent-browser-*' \) -mmin +60 \
  | while IFS= read -r d; do rm -rf "$d"; done
```

判据不要沿用旧估数（90 MB）：直接数个数再按当前单个体积估总量。

**产出速度 ≫ 清理频率**：一天只清一次，白天会从 59 GB 一路掉到 20 GB 以下（用户看到的永远是峰值）。判据：`ls -d .../pw-* | wc -l` 上百 → 提高清理频率到每天 4 次（04/10/16/22）比加大单次力度有效。

**应用数据库不是缓存**：`<home>/.local/share/<app>/<app>.db` 可能几十 GB。先查空洞再谈动作：

```python
# sqlite: pragma page_size / page_count / freelist_count
```

`freelist_count = 0` → VACUUM 一点都收不回，唯一省空间办法是删历史行 —— 这属于**用户数据**，必须单独报数字让用户确认。

### 五、清理顺序（实测最省时）

1. `echo $HOME` 确认用户目录 → 2. robocopy 快扫顶层 + AppData 子项（10 秒级）→ 3. 先删 `Temp\pw-*`（收益 90%）→ 4. 再删测试缓存与包管理器缓存 → 5. 汇报，剩余大件交用户确认。

### 六、写清理脚本的坑

1. **`os.path.lstat` 不存在** → 是 `os.lstat`
2. **黑名单用子串匹配会误伤**（短前缀把无关条目也拒了）→ 写具体根路径语义（`\github`、`\wt-tmp-deps`、`\agent\`），别用太短的前缀
3. **浏览器缓存只清真 profile 目录**（`Default` / `Profile *` / `Guest Profile` / `System Profile`）；无脑遍历 `User Data\*` 会去删组件目录
4. **占用文件（`WinError 32`）算 skip 不算失败**：逐项 try 并累计 locked 数，报告里写「跳过 N 项」
5. **robocopy 输出是系统 ANSI（中文 = GBK）**：Python `subprocess(text=True)` 默认 utf-8 解会 `UnicodeDecodeError` → `capture_output=True` 拿 bytes 后按 `utf-8 → mbcs → cp936` 依次解
6. **env 旋钮**：`DRY_RUN=1`（不真删）、目标/地板值、重缓存开关、忽略活进程护栏 —— 改脚本后**先干跑再上线**
7. **收益一直只有 1~5 GB 时的诊断顺序**：① 看各 stage 命中条目数（全是 0 = 规则条件永远不成立，**不是缓存干净**）→ ② 单次 run 前后 `df -m` 对比 → ③ robocopy 扫 `AppData\Local` 量出真占比排名，找**没进白名单的那一坨**
8. **真凶定位后分两条线**：规则漏了 → 改脚本条件（并写出能打中的判据）；体量大但不在白名单（应用自身、系统文件、包缓存）→ 只列表格 + 收益 + 代价，等用户点名
9. **MSYS 下 `cmd //c rd /s /q` 静默不删**（exit 0、无报错、目录全在）→ 用 `rm -rf`（0.09s / 100 MB 目录）
10. **PowerShell 脚本写中文注释会解析失败**（无 BOM UTF-8 被当 GBK）→ 清理脚本一律英文注释

### 七、工作区（worktree）清理专项

默认铁规：worktree **禁止清理**。只有用户明确开口「N 天前的 wt 可以清」才允许，且按本节流程。

- **候选**：`git -C <wt> log -1 --format=%cs` ≤ 截止日 **且** `git status --porcelain` 为 0 条
- **有未提交改动的老 wt**：先 wip 存档再删：`git -C <wt> diff HEAD > <archive>/<wt>.patch` + `git -C <wt> add -A && git -C <wt> commit -m "wip: <wt> 未提交改动存档"`（commit 进各自分支 = 工作不丢；被 gitignore 的产物不会进库，所以 commit 很小）
- **近几天在用的 wt 一律保留**
- ✅ 只允许 `git worktree remove --force <path>`（在主仓执行）
- ❌ 禁 `rm -rf` / `Remove-Item -Recurse` / `find . -delete` / `rmdir /s` 作用于 wt 目录（两次实测事故都造成主仓 11000+ 文件 deleted）
- wt 里 `node_modules` 等多为 junction，git 删不掉会留空壳目录

**拆空壳（只拆链接 + 删空目录）**：

1. 🔴 **`os.walk(topdown=False)` 无法剪枝 → 必然穿过 junction**（46 个壳 × 每个上千链接 → 把主仓 140 万文件数一遍，两次 600s 超时）。**正解 = 显式栈 + `os.scandir` + 先判 `FILE_ATTRIBUTE_REPARSE_POINT`，是链接就记下、绝不入栈**（13797 目录 + 18277 链接只 3.1 秒）
2. 🔴🔴 **穿 junction 不只慢，还会"隔着链接删主仓的链接"** —— 实测把主仓 `node_modules/<scope>/` 下 2 个真实链接当"wt 自己的链接"拆了 → `require.resolve(...)` 直接 FAIL。**铁律**：拆壳只对「本次 `git worktree remove` 成功的显式 TARGETS」做，且**先收集链接列表、再逐个删**，绝不在遍历过程中顺手动刀
3. 拆链接用 **`os.rmdir(link)`**（非递归，只删重解析点本身；逐个子进程 `cmd /c rmdir` 4 万次 ≈ 20 分钟）
4. **禁止泛化扫仓库父目录推导空壳**：`.tmp`、人工目录、其他项目的真实目录都不在 `git worktree list` 里，会被误判成"空壳候选" → **必须用本次 remove 成功的白名单**，逐个先扫「真实文件数」，>0 就停手报告
5. 收尾归档被 gitignore 的 `.tmp`（成本低、可回溯），再删

**五项验收（全过）**：

1. 主仓 `git status --porcelain | wc -l` 前后对比：**不得出现 deleted 条目、总数跳变 ≤30**（并发会话正常波动；跳 >30 立即 abort）
2. `git worktree list | wc -l` = 删前 − 删除数
3. `git branch | wc -l` 不减（未合并提交留在分支上）
4. 逐个确认 wt 目录真的消失（空壳目录算没清干净）
5. 磁盘可用空间确实增加

**已注销 wt 的"尸体目录"**（目录还在但不在 `git worktree list`）：先 `os.walk` 逐个拆 junction，再 `tar -czf <archive>/<name>-<date>.tar.gz` 存档（没有 `.git` 目录就无法 `git status`，所以必须打包留痕），最后 `rm -rf`。检查分支：`git -C <repo> branch --list '*<name>*'` —— 分支还在 = 提交在库里；没有分支 = 目录里是唯一副本，务必先存档。

### 八、清理撞上别的故障时：先证伪归因

跑大批删除的同时用户报「模型/网络全挂了」→ **先证伪**（见 `local-network-outage-triage` 的时间戳交叉四步），别继续删也别急着认账；汇报时同时给「已完成的量（前后可用空间对比）」和「未执行项清单」，然后**冻结剩余批次**等用户重新发话。一条 `dial tcp <ip>:443: i/o timeout` 就能洗清「删本地文件搞坏网络」—— 删文件和远端 TCP 握手超时在因果上不相干。

## 判据

- **决策阈值**：可用 < 10 GB 直接列大件；≥ 目标值就该停
- **收益要实测**：每项用 `df -m` 前后夹，报告格式 `操作前 X GB → 清 xxx +Y GB → 操作后 Z GB`
- **规则有效性**：各 stage 命中条目数 > 0 才算在干活（全 0 = 规则打空）
- **不动不可逆对象**：用户个人数据、应用状态、包缓存、worktree —— 只列数字，等点名
- **wt 清理验收五项**全过（尤其主仓 `git status` 不得出现 deleted）
- **脚本先干跑**：`DRY_RUN=1` 结果符合预期再上线

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 按 mtime 删测试缓存释放 0 GB | 条目 mtime 天天刷新 | 按「总大小 + 条目数」判，全量清 |
| `du` 跑 150s 不返回、还留残留进程 | 小文件太多 + 实时扫描 | 改 `robocopy /L /S /BYTES /XJ`；先 kill 残留 du |
| `du` 报 1.77 GB 实际 350 MB | junction 重复计数 | robocopy `/XJ`，或先判 reparse point |
| `robocopy /c/Users/...` 返回 0 MB 且 exit 0 | native 程序要 Windows 路径 | 先 `cygpath -w` |
| 被扫目录本身是 junction 被穿透 | `/XJ` 只管子层级 | `os.lstat` 判 `FILE_ATTRIBUTE_REPARSE_POINT` |
| `cmd //c rd /s /q` 静默不删 | MSYS 下无效 | 用 `rm -rf` |
| 清完还是不够 | 产出速度 ≫ 清理频率 | 提频（每天 4 轮）+ 定位白名单外的大件 |
| 清理脚本中文注释报语法错 | 无 BOM UTF-8 被当 GBK | 英文注释 + 显式编码 |
| 拆 wt 空壳后主仓模块解析 FAIL | 穿过 junction 删了主仓链接 | 显式栈扫描 + 先收集后删除 + 只对白名单 |
| `git worktree remove --force` 后目录还在 | 只删 checkout，不拆 junction | 二次拆壳（`os.rmdir(link)`） |
| 杀清理脚本后 du 还在跑 | 超时不杀子进程 | 显式 `Stop-Process` 清理残留 |

## 相关

- 网络类误归因 → `local-network-outage-triage`
- 进程清理 → `windows-process-forensics`
- 磁盘 IO 饱和导致的假死 → `windows-freeze-forensics`