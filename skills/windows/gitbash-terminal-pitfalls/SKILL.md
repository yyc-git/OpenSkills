---
name: gitbash-terminal-pitfalls
description: Use when 在 git-bash/MSYS 终端跑 CLI：stdin is not a tty、--help 空转、$ 被 shell 吃掉、路径被当盘符相对路径、退出码被管道吞。
license: MIT
tags: [windows, git-bash, msys, cli, pitfalls]
---

# git-bash/MSYS 终端坑清单（Windows）

> 适用：Windows 11 + git-bash(MSYS) 里跑 node / python / 各类 CLI、从 bash 调 `powershell.exe`、以及把命令交给 agent 的 terminal 工具执行。
> 同一条命令在 git-bash 与 PowerShell 下的坑完全不同：PowerShell 侧坑见 `windows-powershell-pitfalls`。
> 收录标准：同坑第二次出现才入库。

## 何时用

- 命令只回一行 `stdin is not a tty` 并 exit 1，后面什么都没打印
- 喂 `--help` 之后命令开始"跑起来"、空转到超时
- SQL / 正则 / 模板字符串里的 `$`、反引号、`!` 被吞掉，报错内容对不上
- 路径看起来存在，原生程序却报 `ENOENT` / `Cannot find module 'D:\d\...'`
- 写完文件 exit 0，但关键词 grep 0 命中；或 `echo $?` 永远是 0

## 怎么用

### 边界 1：node CLI 不补 stdin 重定向 = 只回 `stdin is not a tty`

**症状**：`node scripts/<cli>.cjs get` 只输出 `stdin is not a tty`、exit 1，脚本 stdout 全被吞。
**根因**：CLI 在非 TTY stdin 下读 stdin 报错，错误文本盖掉正常输出。
**修法**：尾部补 `< /dev/null`。

```bash
node scripts/<cli>.cjs get-session-id < /dev/null
```

**口诀**：走管道传数据就不重定向；不走管道才补 `/dev/null`（`cat brief | cli run < /dev/null` 会覆盖管道 stdin → 空消息报错）。有副作用的命令先用只读子命令带 `/dev/null` 验证。

### 边界 2：双引号里 SQL/参数的 `$.field` 被 bash 展开成空串

**症状**：`cli db "SELECT length(json_extract(data,'$.text')) FROM part" --format json` 报 `Failed query: SELECT length(json_extract(data,'')) ...`。
**判据**：报错里 json 路径变空串、`params:` 为空 = 被 shell 吃了，不是 SQL 写错。
**修法**：双引号内转义成 `'\$.text'`；或整条 SQL 走单引号；含 `$` / 反引号 / `!` 的多行内容走单引号 heredoc：

```bash
cat <<'EOF' > .tmp/q.sql
SELECT length(json_extract(data,'$.text')) FROM part;
EOF
```

**转义连败 2 次就别再修引号**：命令要过 Python 源码 → bash → node 三层，每层规则不同。直接 `write_file` 落 `.tmp/<task>.cjs` 再 `node` 跑（文件内容不经 shell）。

### 边界 3：自写 CLI 没有 `--help`，喂了会直接开跑

**症状**：`node scripts/wait-session.mjs --help` 不打印 usage，把 `--help` 当普通参数**直接开始轮询**，白烧 180s 到超时。
**判据**：不认 flag 的脚本会忽略未知参数继续执行 —— 「看起来在跑但输出不是你想要的」= 参数没被识别。
**修法**：查用法读源码头注释 `head -40 scripts/<script>.mjs`，别喂 `--help`。

### 边界 4：`cmd //c '...'` 用引号包整条 → 只打 banner、exit 2

**症状**：`cmd //c 'mklink /J "D:\a\nm" "D:\b\nm"'` exit 2，输出只有版权 banner，链接没建。
**根因**：外层引号让 bash 把整串当一个 argv 交给 `cmd.exe` → cmd 只认"无参数启动"。
**修法**：不加引号直接写（flags 用 `//` 防路径转换），或改走 PowerShell：

```bash
powershell -NoProfile -Command "New-Item -ItemType Junction -Path 'D:\a\nm' -Target 'D:\b\nm'; Test-Path 'D:\a\nm\three'"
```

**判据**：`Test-Path <链接>\three` 必须 True —— 只探目录本身不够（空目录也 True）。

### 边界 5：仓库根 `grep -rn .` = 把历史会话转储灌进上下文

**症状**：`grep -rn "关键词" .` 一次吐 5 万+ 字符，命中全是 `.agent/logs/` 里的历史会话输出。
**根因**：仓库根下有会话转储、`node_modules`、多个 `dist`，`-r .` 全吃。
**修法**：查代码先用文件搜索工具；必须 shell grep 时显式排除：

```bash
grep -rn --include='*.ts' --include='*.tsx' \
  --exclude-dir=node_modules --exclude-dir=dist --exclude-dir=.git \
  --exclude-dir=.agent --exclude-dir=notes "关键词" app/
```

### 边界 6：`curl -o /dev/null` 吞掉字节统计 → `%{size_download}` 恒 0

**症状**：`curl -s -o /dev/null -w 'bytes=%{size_download}\n' <url>` 输出 `bytes=0`，而文件其实 2.2MB。
**根因**：MSYS 下重定向到 `/dev/null` 时 curl 的 size 记账失效，不是服务端问题。
**判据**：同一 URL 用 `-I` 能看到正常 `Content-Length`，但 `-o /dev/null -w` 报 0 → 测量方式坏了。
**修法**：写**实际文件**再量：

```bash
curl -s -o .tmp/probe.bin -w 'http=%{http_code} bytes=%{size_download} t=%{time_total}\n' "$URL"
stat -c %s .tmp/probe.bin
```

两次都 0 才算服务端真的返回空 body。

### 边界 7：`grep -o "A|B"` 少个 `-E` → `|` 被当字面量

**症状**：`grep -o "shouldRedirect|location\.href" index.html` 无输出 → 据此判定"跳转代码已清除"，实际还在。
**根因**：BRE 不认 `|` 交替，整串当一个字面量匹配。
**修法**：交替一律 `-E`（或 `rg`）：

```bash
grep -oE "shouldRedirect|location\.href" index.html
grep -c -E "someword" index.html      # 计数也要 -E
```

**通用判据**：任何"grep 查不到 → 我断言它不存在"的结论，落地前先自检三样：① 交替有没有 `-E` ② 路径对不对 ③ 是不是该用 `-F` 查含特殊字符的字面串。

### 边界 8：`taskkill //PID <n> //F` 在 git-bash 里报「无效参数 - '//PID'」

**症状**：`taskkill //PID 9412 //F` → `错误: 无效参数/选项 - '//PID'`，进程没死。
**根因**：`//flag` 这招只对把 `/x` 当路径的 native 程序有效，taskkill 的参数解析对 `/PID` 敏感。
**修法（三条，按可靠度）**：

```bash
# ① node 杀单进程
node -e "process.kill(9412, 'SIGKILL')"

# ② 要树杀：MSYS_NO_PATHCONV=1 把 /PID 原样交给 Windows
MSYS_NO_PATHCONV=1 taskkill /PID <pid> /T /F

# ③ PowerShell（幂等）
powershell -NoProfile -Command "Stop-Process -Id 6580 -Force -ErrorAction SilentlyContinue"
```

```bash
netstat -ano | grep ":<port>" | grep -i listening     # 杀前拿 PID
# ...杀...
netstat -ano | grep ":<port>" | grep -i listening     # 必须重查，空才算真死
```

**判据**：只认 `netstat`（或 `curl -w %{http_code}` 拿 `000`），不认 taskkill 的回显（banner 容易被误读成"执行了"）。紧接着重启若报 `EADDRINUSE`，说明打到了旧进程。
⚠️ 循环变量**别叫 `pid`** —— `$pid` 是 bash/MSYS 只读保留变量，赋值静默失效，你拿到的永远是当前 shell 的 pid。改叫 `pp` / `procId`。

### 边界 9：内联 `node -e "..."` / `git commit -m "..."` 里的反引号被 bash 当命令替换

**症状**：`node -e "... \`reasoning_content\` ..."` 写完文件、exit 0、无告警，但 `grep -c reasoning_content` 0 命中。
**根因**：双引号内反引号是命令替换 → bash 先执行它（command not found，stderr 被吞）→ 替换成空串 → node 收到被剪过的字符串并成功写完。
**判据**：内联脚本产出的文件**必须 grep 回读写入时的关键词**。"行数增加了 ✓ 所以写成功了" = 假绿；这一族**全部 exit 0**，不会自己报警。
**修法**：不写内联 —— `write_file` 落 `.tmp/xxx.cjs` 再 `node .tmp/xxx.cjs`。
**同族最贵的一次（commit message）**：

```bash
git commit -m "$(cat .tmp/msg.txt)"      # 或 -m "...含反引号的 40 行..."
# → message 被剪成残句，exit 0；git log 里能直接看到缺字
git commit -F .tmp/msg.txt               # ✅ 落文件
git log -1 --format=%B | head -20        # 提交后回读确认完整
```

同源推论：`git rm <path>` 已把删除写进索引 → 紧接着 `git add <同一 path>` 会 exit 128（`pathspec did not match`）。只 `git add` 其余仍存在于工作区的文件。

### 边界 10：`process.exit()` 打断活着的 HTTP 连接 → libuv 断言崩溃

**症状**：调完 API 后 `process.exit(1)` 收尾，进程以崩溃结束：
`Assertion failed: !(handle->flags & UV_HANDLE_CLOSING), file src\win\async.c, line 94`
**根因**：undici keep-alive socket 未关闭时 `process.exit()` 立刻销毁事件循环，Windows 上 libuv 对已关闭句柄再关一次 → 断言。
**判据**：只有"发过 HTTP 之后再 exit"的路径崩，纯参数错误的早期 exit 不崩。
**修法**：脚本里禁 `process.exit()`，改 `process.exitCode = n` + 抛哨兵让主流程自然结束：

```js
throw Object.assign(new Error('__fatal__'), { __fatal__: n });
// catch (e) { if (e.__fatal__) { process.exitCode = e.__fatal__; return } throw e }
```

**验收**：崩没了 ≠ 修好 —— 必须 `echo $?` 复核退出码仍是约定的 1/2/3。

### 边界 11：校验"线上产物就是本地刚构建的那份"—— 比 `Content-Length`，别下整包

**症状**：`curl -s <url>/main.<hash>.js -o /tmp/onl.js` 17MB 下不完被 kill，换 `-m` 则 exit 124。
**修法**：先 HEAD 比长度，再交叉验证：

```bash
curl -sI -m 20 "<url>/static/js/main.<hash>.js" | grep -iE 'content-length|last-modified|etag|content-encoding'
stat -c %s dist/static/js/main.<hash>.js
```

**判据三步（缺一不算"线上带修复"）**：① `Content-Length` == 本地字节数；② `Last-Modified` 落在本次构建时刻；③ 本地产物 `grep -c '<新符号>'` > 0。
🔴 两个假绿陷阱：**等长 ≠ 等同**；**`Content-Length` 是传输后字节** —— 响应带 `Content-Encoding: gzip/br` 时它比本地未压缩文件小得多，先看有没有 `content-encoding` 头，有则改用 `ETag` 或 `curl --compressed -sI` 再比。

### 边界 12：`/tmp` 有两个：native 程序写 `C:\tmp`，MSYS 读 `%TEMP%`

**症状**：`curl -s "$URL" -o /tmp/online.js` 后 `ls -la /tmp/online.js` 显示 1.7MB、mtime 是上周；grep 新符号 0 命中 → 误判"部署没生效"。
**根因**：`curl.exe` 是 native 程序，把 `/tmp/x` 当**盘符相对路径**落到 `C:\tmp\`；`ls`/`grep` 由 MSYS 解析，`/tmp` 映射到 `%TEMP%`。两边不是同一个目录。
**判据**：写盘类操作，落地后必须看 `ls -la <路径>` 的**字节数 / mtime** 是否符合预期，只 grep 不看 size/mtime = 在对别的文件下结论。
**修法**：给 native 程序的路径一律**绝对原生路径**（`D:/...` 或 `$LOCALAPPDATA/Temp/x.js`）。

**同族第二形态（更隐蔽）**：`ROOT=/d/repo; node "$ROOT/scripts/x.mjs"` → node 收到 `D:\d\repo\scripts\x.mjs` → `Cannot find module`，exit 1。放在"轮询直到 exit 0"的循环里，表现成"门禁一直在拒"而不是"脚本没跑起来"。

- 判据：报错路径出现 `D:\d\` / `C:\c\` 这种"盘符+斜杠目录" = MSYS 路径被 native 程序当盘符相对路径解析
- 修法：脚本路径也用 `cygpath -w`，或变量直接写 `D:/...` 正斜杠原生路径
- 自证：把同一条命令单独跑一次，必须看到脚本自己的输出才算通

**第三形态**：输出路径参数同样中招且静默 —— 脚本 exit 0 还打印"已写入"，但 `ls` 找不到。修法：输出路径也写原生路径；脚本落盘后自己 `statSync` 回读并打印**绝对路径**。
**第四形态**：手打 CJK 路径在 `cp` / 写操作里报 `No such file or directory`（目录其实存在）→ 先用 `find`/glob 定位到变量再拼路径，`git add` / `git commit --` 同理走 glob。

### 边界 13：验证"部署后常量改了"不能 grep 压缩产物里的数字

**症状**：把 `ONLINE_REFRESH_INTERVAL_MS` 从 `30_000` 改成 `5_000`，发布后 `grep -o "5e3"` 命中 9 处、`grep -o "3e4"` 命中 1 处 —— 两个方向都成立，结论无效。
**根因**：webpack 压缩把 `5000 → 5e3`、`30000 → 3e4`，这类数字型魔数必然与三方库默认值（SDK timeout）或色板字面量（`#3e4f13`）撞车。

- 线上产物 == 我这次构建的那份 → md5 / 字节数逐字节比对（见边界 11/12）
- 某个常量值真的改了 → 看源码 + 上述 md5 一致即可
- 非 grep 不可 → 只用**唯一符号名**（新函数名 / 新字段名 / 新字符串字面量）

### 边界 14：从 bash 调 `powershell -Command "…$_…"` → `$_` 被 bash 吃掉；常驻子进程让命令 exit 124

```bash
# ① 双引号 + $_ → bash 展开成空/环境变量，powershell 收到残串
powershell -NoProfile -Command "Get-CimInstance Win32_Process | ? {$_.CommandLine -like '*ticker*'}"
# → 报 'MSYSTEM=.Name' 之类属性错误
```

**修法（照抄三条）**：

```bash
# ① body 用单引号包（bash 不替换）；或写 .ps1 走 -File + 原生路径
powershell -NoProfile -ExecutionPolicy Bypass -File "C:/path/_tmp/x.ps1"
# ⚠️ -File 路径必须是 C:/ 形式的原生路径：/tmp、/c/... 是 MSYS 视图，PowerShell 看不到

# ② 输出重定向到文件再读，不接 shell 管道
powershell ... > "$LOCALAPPDATA/Temp/out.txt" 2>&1; echo "exit=$?"; grep -c ticker "$LOCALAPPDATA/Temp/out.txt"

# ③ 起常驻进程必须把 stdout/stderr 重定向到文件
Start-Process node -ArgumentList $args -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err
```

**判据**：`exit 124` + 日志里其实已有正确输出 = 管子没关（③ 常驻子进程继承了父的 stdout 句柄），**不是脚本没跑**；先看目标文件 mtime/内容，别急着重跑（重跑 = 多起一套进程）。
**同族**：单引号里的 `''node.exe''` 会被 bash 拼接重组 → 内层双引号丢失 → PS 报「无效查询 / 0x80041017」。进程清单一律 `wmic process where "name='node.exe'" get processid,commandline`（双引号内单引号原样保留）；wmic 被移除的系统写 `.ps1` 走 `-File`。
**同族**：`terminal(background=true)` 里带 `/c/...`、`/d/...` 的脚本路径同样会 `MODULE_NOT_FOUND`；整条命令用 `D:/...` 写，`cd /d/...`（bash 内建）可以留着。

### 边界 15：`grep -rn` 把多个 worktree 目录当参数 → 每个整棵树都被递归

**症状**：`grep -rn "x" $(git worktree list --porcelain | grep '^worktree ' | cut -d' ' -f2) app` 180s 超时，一条结果都没拿到。
**根因**：`-r` 对**每一个**目录参数各扫一整棵树（各含 `node_modules` / `dist`）。
**修法**：只点名**文件**，跨 worktree 用循环 + `[ -f ]` 守卫：

```bash
for d in $(git worktree list --porcelain | awk '/^worktree /{print $2}') .; do
  f="$d/scripts/<script>.mjs"; [ -f "$f" ] && grep -nE "notify\(" "$f"
done; echo done
```

### 边界 17：`subprocess.run(cmd, shell=True)` 走的是 cmd.exe，不是 git-bash

**症状**：Python 里 `subprocess.run('ls -d */ && grep ...', shell=True)` → 「系统找不到指定的路径」，同一条命令在 terminal 工具里却能跑。
**根因**：Windows 上 `shell=True` 默认用 `COMSPEC`（cmd.exe），POSIX 语法它不认。
**修法**：过 shell 就走终端工具的封装（如 `hermes_tools.terminal`），纯读/搜用文件工具。

```python
from hermes_tools import terminal
r = terminal('cd /d/repo && grep -n foo app/x.ts')
print(r['output'])
```

### 边界 18：内联 `python -c "<多行中文>"` → `Argument list too long`（exit 126）

**症状**：一条 `&&` 链里 `python -c "` 换行多行中文脚本 → exit 126，前面 `git log` 打印正常、后面 python 压根没执行，**链尾的副作用命令（派工/提交）从未发生**。这比报错更阴险：看起来像一次正常执行。
**根因**：`-c` 的脚本串全在 argv 里，多行中文（3 字节/字）易撞 MSYS/Windows 单参数长度上限。
**修法**：改文件内容一律用 write_file/patch 工具；确需脚本落 `.tmp/x.py` 再 `python .tmp/x.py`。
**判据**：`exit 126` + 输出里有 `Argument list too long` = 该步骤没执行；凡 `&&` 链里带着副作用命令，先单独执行改文件步骤并确认 exit 0，再单独跑副作用命令。

### 边界 19：脚本里调 CLI 的三个静默坑

1. **`mktemp` 返回的 `/tmp/tmp.xxx` 传给 node → ENOENT**（报错路径 `D:\tmp\tmp.xxx`）。bash 自己读同一路径正常。修法：`W=$(cygpath -m "$T")` 再传，或临时文件直接建在仓内 `.tmp/`。
2. **不支持的 `--format` 打用法页却 exit 0**：`cli db "SELECT ..." --format csv` 打印用法页并 exit 0；脚本只看 exit code 会当成"结果为空"→ 静默假绿。修法：只用文档写的那一个格式 + `JSON.parse`，解析前先断言 `raw.trim().startsWith('[')`，解析失败必须报错。
3. **npm 全局 CLI 在 Windows 不是 exe**：`execFileSync('cli', [...])` 报 ENOENT 或只打出 `Commands:` → 改经 shell 的 `execSync` 并**先校验动态片段字符集**（如 `/^ses_[A-Za-z0-9]+$/`），别把外部输入直接拼进命令串。

### 边界 21：PATH 里 MSYS2 `/ucrt64/bin` 排在前面 → 原生 spawn 报 EPERM

**症状（三形态，易误判成网络/模型故障）**：

```bash
node -e "require('child_process').execFileSync('git',['--version'])"   # spawnSync git EPERM
cli models                                  # EPERM: operation not permitted, uv_spawn 'git'
powershell -File scripts/<x>.ps1            # 无法运行 git.exe … 拒绝访问
```

**根因**：git-bash 的 PATH 里 `/ucrt64/bin`（MSYS2 的 `git.exe` / `curl.exe`）排在 `C:/Program Files/Git/cmd`、`C:/Windows/System32` 前面；bash 自己执行没事，node/PowerShell 原生 spawn 就 EPERM。`which git` 只给 `/ucrt64/bin/git`，会让人误以为环境正常。

```bash
export PATH="/c/Program Files/Git/cmd:$PATH"
node -e "require('child_process').execFileSync('git',['--version'])"   # 必通
```

- **判据**：`EPERM … uv_spawn 'git'` / 「拒绝访问」但目标程序明明可执行 → 先 `which -a git curl.exe` 看顺序，别去查网络/权限
- 🔴 **`git commit` 本身也要带前缀**（pre-commit 钩子继承同一份 PATH）：钩子内 node 调 git 被 PATH 遮蔽 → 门禁报 `stderr: '拒绝访问'`，或吞掉错误后**回退扫全仓**、打出几百条与本次无关的历史命中。判据：pre-commit 输出「几百条历史文件命中 + 一行 `stderr: '拒绝访问'`」= PATH 病，不是你的文件违规

### 边界 22：`git commit -- <新文件路径>` 报 `did not match any file(s) known to git`

**根因**：`git commit -- <paths>` 只按**已知于 index/HEAD** 的路径取内容；未跟踪（`??`）路径不能被 pathspec 命中。
**修法（两步，既进库又不吞别人 staged 的改动）**：

```bash
git add -- "notes/changes/<date>-<name>" "notes/tasks/T-<id>.md"
git diff --cached --name-only | head     # 核对只有自己的文件
git commit -m "<msg>" -- "<相同路径>"    # 再次点名：只提交这些
```

### 边界 23：后台跑 `node <script>` 秒退、只输出 `stdin is not a tty`（前台同命令却正常）

**症状**：`terminal(background=true)` 跑 `node scripts/wait-session.mjs <sid>` → 秒退 exit 1，`ps` 查不到；foreground 跑完全正常。
**已排除的无效修法**：尾部 `< /dev/null`、`printf 'x' | node …`、改 `&&` 为 `;`。
**修法**：最外层包一层 bash：

```bash
bash -c 'node .tmp/waiter.mjs <sid> 7200000 > .tmp/waiter.out 2>&1'   # background=true
```

**判据**：① 输出首行应是脚本自己的日志（不是 `stdin is not a tty`）；② `ps -ef | grep [w]aiter.mjs` 能查到 pid。两条都过才算挂上。别把秒退的 exit 1 当"会话超时"。

## 判据

- **真跑起来了**：日志首行是脚本自己的输出，且 `ps`/进程清单能看到 pid
- **写成功**：关键词 grep 回读命中，而不只是行数增加
- **杀干净**：`netstat` 里 LISTENING 行为 0（或 `curl -w %{http_code}` 得 `000`）
- **删/改生效**：退出码紧跟该命令的 `$?`（不被管道吞）+ 落文件回读
- **路径正确**：native 程序收到的都是 `D:/...` 正斜杠原生路径；`ls -la` 的 size/mtime 符合预期

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 只回 `stdin is not a tty` | 非 TTY stdin 读失败 | 尾部补 `< /dev/null`（管道则不加） |
| `cmd //c '...'` 只回 banner、exit 2 | 整条被引号包住 | 不加引号，或改 PowerShell |
| `grep -o "A\|B"` 无输出 | 缺 `-E` | 加 `-E`；断言"不存在"前先自证 grep |
| `taskkill //PID` 无效参数 | MSYS 转义规则不一致 | `node -e process.kill` / `MSYS_NO_PATHCONV=1 taskkill /PID` |
| `git commit -m` 内容缺字、exit 0 | 反引号被当命令替换 | message 落文件 + `-F`，提交后回读 |
| 调完 API 后 `process.exit()` 断言崩 | undici keep-alive 未关 | `process.exitCode = n` + 抛哨兵 |
| 下载 17MB 超时 | 弱链路整包下载 | `curl -sI` 比 `Content-Length` + `ETag` |
| `/tmp/x` size/mtime 不对 | native 写 `C:\tmp`，MSYS 读 `%TEMP%` | 路径写原生绝对路径；先看 size/mtime |
| `Cannot find module 'D:\d\...'` | MSYS 路径当盘符相对路径 | 脚本/参数/输出路径都用 `D:/...` |
| grep 压缩产物里的数字同向命中 | `5000→5e3` 撞 SDK/色板 | 用 md5 比对，grep 只 grep 唯一符号 |
| `powershell -Command "…$_…"` 属性错误 | bash 先展开 `$_` | 单引号包体，或写 `.ps1` 走 `-File` |
| 跨 worktree `grep -r` 超时 | 每个目录参数各扫整棵树 | 循环 + 点名文件 |
| execute_code 里 `shell=True` 报找不到路径 | 走的是 cmd.exe | 用 `hermes_tools.terminal` |
| `node x.mjs --brief "$BRIEF"` ENOENT | `mktemp` 路径是 MSYS 视图 | `cygpath -m` 转换，或临时文件建在仓内 `.tmp/` |
| `spawnSync git` EPERM | PATH 里 `/ucrt64/bin` 在前 | 前置 `export PATH="/c/Program Files/Git/cmd:$PATH"` |
| 后台 `node` 秒退只回 `stdin is not a tty` | 后台 spawn 形态 | 最外层包 `bash -c 'node …'`，挂完自证存活 |

## 相关

- PowerShell 侧坑 → `windows-powershell-pitfalls`
- 进程排查与清理 → `windows-process-forensics`