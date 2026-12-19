---
name: wechat-pc-export-playbook
description: Use when 导出微信 PC 聊天记录。按版本分路线：3.9.x 用 pywxdump，4.x 用独立解密工具，附解码与归属坑。
license: MIT
tags: [wechat, export, sqlite, forensic]
---

# 微信 PC 聊天记录导出（本地解密 + 归档）

> 用途：在本机解密微信数据库，把单聊 / 群聊导出为 Markdown 并归档附件。
> 本文所有 `wxid`、路径、账号、姓名一律写成占位符；**导出的数据是隐私数据，别提交进公开仓库**。

## 何时用

- 「导出与 X 的微信聊天」「拿聊天记录」「最近跟 X 聊了什么」
- 要把聊天里的决策 / 规格 / 文件整理成可用的素材
- 图片（批注截图）或文档也要一起拿到
- 之前导出过，需要**补抓增量**（上次截止之后的新消息）

## 怎么用

### 第 0 步：先判微信版本（两条完全不同的路线）

| 版本 | 进程 | 数据目录 | 路线 |
|---|---|---|---|
| 3.9.x | `WeChat.exe` | `<docs>\WeChat Files\<wxid>\` | `pywxdump`（本文第一节） |
| 4.x | `Weixin.exe` | `<docs>\xwechat_files\<wxid>_xxxx\` | 第三方解密工具（本文第二节） |

先看进程名再选路线，别在 4.x 上试 pywxdump（只认 `WeChat.exe`，会报「WeChat No Run/没在运行」）。

### 第 1 步：环境（uv + 永久 venv，3.9.x）

```powershell
# 装 uv（如无）
irm https://astral.sh/uv/install.ps1 | iex
# 建永久 venv（放固定目录，别放会被升级清掉的位置）
uv venv "C:\Tools\wechat-venv" --python 3.11 --seed
# 装 pywxdump 并验证
C:\Tools\wechat-venv\Scripts\python.exe -m pip install pywxdump
C:\Tools\wechat-venv\Scripts\wxdump.exe --version
```

### 第 2 步：整体流程（5 步，3.9.x）

**Step 1 退出微信 + 等 30s**

```powershell
Get-Process | Where-Object { $_.ProcessName -match "WeChat" }   # 空 = 已退
```

为什么必须退：

- 微信运行时，当天最新消息在 `MSG*.db-wal`（未 checkpoint 的增量）
- `pywxdump` 纯文件解密**不处理 wal** → 当天消息会缺
- 退出后 SQLite 自动 checkpoint 合并，wal 消失
- 密钥不变（固定派生），重启后还能拿

**Step 2 开微信 + 等 30s 登录 + 取 key**

```powershell
C:\Tools\wechat-venv\Scripts\wxdump.exe info
```

输出关键字段：

```text
[+]      pid: <pid>
[+]  version: 3.9.x.x
[+]  account: <account>
[+]     wxid: wxid_<本人>
[+]      key: <key>            ← 记下来（不要写进仓库/笔记）
[+]   wx_dir: <wx_dir>
```

取 key **必须在微信运行时**，无旁路。耗时约 30s。

**Step 3 退出微信 + 等 30s + decrypt**

```powershell
C:\Tools\wechat-venv\Scripts\wxdump.exe decrypt `
    -k <key> `
    -i "<wx_dir>\Msg" `
    -o <out>
```

输出末尾统计「成功 N, 失败 M」。**只要 `MSG0-3.db` 成功即可**；`-shm` / `-wal` / `bak` 失败属正常。

产物：`de_MicroMsg.db`（联系人）、`de_MediaMSG.db`、`Multi/de_MSG0..3.db`（`de_MSG3` 最新，含当天）、`de_FTSMSG*.db`（全文索引，暂不用）。

**Step 4 查 wxid（按可靠度排序）**

- **A 按业务上下文锁定**（最稳）：凭历史记录 / 当前任务找候选 wxid，必要时在聊天里核对关键词。
- **B 跨 MSG 库搜关键词**（兜底）：

```python
import sqlite3
OUT = r"<out>"
talks = set()
for i in range(4):
    db = sqlite3.connect(f"{OUT}/Multi/de_MSG{i}.db")
    db.text_factory = lambda b: b.decode("utf-8", errors="replace")
    for kw in ["<关键词1>", "<关键词2>"]:
        for r in db.execute(
            "SELECT DISTINCT StrTalker FROM MSG WHERE DisplayContent LIKE ? LIMIT 20",
            (f"%{kw}%",),
        ).fetchall():
            talks.add(r[0])
for t in sorted(talks):
    print(t)
```

- **C Contact 表查**（最不可靠，对方删你就会缺）：

```python
import sqlite3
db = sqlite3.connect(r"<out>/de_MicroMsg.db")
db.text_factory = lambda b: b.decode("utf-8", errors="replace")
rows = db.execute(
    "SELECT UserName, NickName, Alias, Remark FROM Contact "
    "WHERE NickName LIKE ? OR Remark LIKE ? OR Alias LIKE ?",
    (f"%{kw}%", f"%{kw}%", f"%{kw}%"),
).fetchall()
```

- **D 同音字**：用户可能记错名字（同音字），**别死磕昵称**，直接信 wxid。

**Step 5 导出当天消息 → Markdown**

```python
import sqlite3, datetime

OUT = r"<out>"
TALKER = "wxid_<对方>"
ts_start = int(datetime.datetime(YYYY, M, D).timestamp())
ts_end = int(datetime.datetime(YYYY, M, D + 1).timestamp())

def humanize(t):
    return datetime.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S")

all_msgs = []
for i in range(4):
    db = sqlite3.connect(f"{OUT}/Multi/de_MSG{i}.db")
    db.text_factory = lambda b: b.decode("utf-8", errors="replace")
    rows = db.execute(
        "SELECT localId, StrTalker, CreateTime, IsSender, Type, SubType, StrContent, DisplayContent "
        "FROM MSG WHERE StrTalker=? AND CreateTime >= ? AND CreateTime < ? "
        "ORDER BY CreateTime ASC, localId ASC",
        (TALKER, ts_start, ts_end),
    ).fetchall()
    all_msgs.extend(rows)

all_msgs.sort(key=lambda r: (r[2], r[0]))
```

**当天消息主要在 `MSG3.db`**，但完整导出要 4 个库都查（避免漏跨片时段）。

### 第 3 步：附件（文件 / 图片）

**文件消息（type=49）**：

- `SubType` 区分：`6` = 文件消息（有本地文件）；`57` = 链接分享（无本地文件，跳过）
- `<title>` 节点常为空，甚至整条 `StrContent` 都为空 → 不能信 XML 提取文件名
- 做法：读本地 `FileStorage\File\<YYYY-MM>\` + `mtime` / `size` 校正；同一分钟内多个文件必须用 size 区分 + 语义确认
- 注意：**发送方文件的 mtime 可能早于消息时间**（微信发送时预复制 / 保留原始修改时间）→ 纯时间窗会漏，需要业务语义确认
- `shutil.copy2` 会保留源文件属性，拷出来的附件常是只读 → 删除前要 `os.chmod(p, 0o644)`

**图片消息（type=3）**：走 `pywxdump` 自带函数，**不要自己猜 AES/XOR**：

```python
from pywxdump.db.utils import dat2img
ok, fmt, md5, data = dat2img(dat_path)   # 自动识别 jpg/png/gif 并解密
with open(out_path, "wb") as f:
    f.write(data.tobytes())
```

- `.dat` 在 `FileStorage\MsgAttach\<hash>\Image\<YYYY-MM>\`，按 mtime 对应消息时间
- `wxdump wxdecrypt` 这个子命令不存在（会报 invalid choice），别浪费时间
- 批注截图里的文字：装 `rapidocr-onnxruntime`（纯 pip、免系统依赖、中文好）批量 OCR，结果整理成 md 表格，比人工逐张读省时

```python
from rapidocr_onnxruntime import RapidOCR
engine = RapidOCR()
result, _ = engine(img_path)   # [[box, text, score], ...]
```

### 第 4 步：微信 4.x（`Weixin.exe`）的路线

**五个检查点全部堵死（先看这张表，别重复试）**：

| 检查项 | 实测结果 |
|---|---|
| `wxdump info`（3.x 版工具） | 只认 `WeChat.exe`，报「没在运行」 |
| 库文件是否明文 | `db_storage/**/*.db` 文件头全为随机字节 → SQLCipher 加密 |
| 唯一明确支持 4.0 的成熟开源工具 | 仓库可能已被作者下架（只剩移除通知 README） |
| PyPI 替代包 | 多数 404；`pywechat` / `wechatpy` 是**自动化**库，不是记录导出 |
| 4.x 数据结构 | `db_storage/{message,contact,session,media,bizchat,emoticon,favorite,...}/*.db`，每库带 `-wal` / `-shm` / `-first.material` / `-incremental.material` 等同名文件 |

**跑通的路径（4.x / Windows）**：用支持 4.x 的开源解密工具（MIT 许可，clone 到固定目录），流程如下：

```bash
# 1) 环境（setup 脚本在旧版 PowerShell 下可能因中文编码报语法错 → 手工做等价步骤）
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements-windows.txt

# 2) 取密钥（会结束微信进程！需要用户在桌面双击重启微信，脚本 race-attach）
./.venv/Scripts/python.exe scripts/windows/extract_raw_key.py 150

# 3) 解密 → decrypted/<account>/db_storage（多库全解 + 自动合并 -wal）
./.venv/Scripts/python.exe scripts/windows/decrypt_all.py

# 4) 查询 / 导出
./.venv/Scripts/python.exe scripts/common/query.py list --json
./.venv/Scripts/python.exe scripts/common/export_chat.py "<备注名>" -o "<输出路径>"
./.venv/Scripts/python.exe scripts/common/doctor.py --json   # 自检
```

**原理（为什么必须「重启 + race-attach」）**：4.x 的密钥**只在进程内存、不落盘**（3.9 是固定派生可复用）。工具 hook 主 DLL 的哈希入口，截 PBKDF2 的 HMAC ipad 明文，绕开密钥的 secure heap 保护 → 写出 `key_windows.txt`（device-specific，**微信大版本更新后可能需重取**）。密钥存盘后，以后流程跟 3.9 一样：关微信 → 直接解密 → 读。

**媒体导出**：

```bash
./.venv/Scripts/python.exe scripts/common/export_media.py "<原始 wxid 数据目录>" "<输出目录>"
```

- 文档（`msg/file/<YYYY-MM>/` 下 docx/doc/pdf/zip）**不加密**，直接 copy
- 聊天原图（`msg/attach/<md5(wxid)>/<YYYY-MM>/Img/*.dat`）是 4.x **V2 格式**，多数工具只计数不解码；缩略图 / 高清标记同格式
- `cache/` 里的 jpg/png 通常只剩近期 1–2 个月（更早的会被清理）
- 需要 4.x 原图时：抓图有专门的 V2 解码器（需从本地账号文件派生图片密钥）——动手前先与用户确认，或让他在微信里截图 / 另存（1 分钟解决）
- 会话目录定位：`msg/attach/<hash>/` 每个 hash = 一个会话，`hash = md5(wxid)`

### 第 5 步：增量补抓（第二次及以后）

**判定有无增量**：对比源库 vs 解密产物的 `LastWriteTime`，源更新 = 有增量。

```powershell
Get-Item "<wx_dir>\Msg\Multi\MSG3.db" | Select LastWriteTime
Get-Item "<out>\Multi\de_MSG3.db" | Select LastWriteTime
```

补抓流程：① 微信未运行也能解（3.9 密钥固定派生，用旧 key 直接解密）② **解密到新目录**（避免覆盖旧库与附件）③ 增量查询 `CreateTime > 上次截止时间戳`，4 个库都查 ④ 重生成覆盖素材 md（旧版是子集）。

注意：用户要的「下午记录」常指**上次截止之后的增量**，重点解析新消息里的决策 / 规范，别只重跑旧逻辑。

## 判据

- 解密产物里 `de_MicroMsg.db` + `Multi/de_MSG0..3.db` 全部生成；日志里有成功计数
- 导出文件的消息条数与「按时间窗查询的 SQL 计数」一致（差额要能解释）
- 附件归属：每个复制出来的文件能给出「消息时间 ↔ 文件 mtime/size」的对应依据（有歧义时逐条人工确认）
- 图片：type=3 的消息有对应落盘文件（`file` 校验为真图片），或明确写「未解码」
- 增量补抓有前后两条 `LastWriteTime` 对比作证据
- 密钥、wxid、聊天内容不外泄：不进公开仓库，笔记里一律占位符

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 当天消息缺 | 微信运行时最新消息在 wal，工具不解 wal | 先退微信等 30s 让 SQLite checkpoint |
| `wxdump info` 报没在运行 | 4.x 进程叫 `Weixin.exe` | 按版本切路线，别用 3.x 工具 |
| 4.x 库文件打不开 | SQLCipher 加密，文件头随机字节 | 走 4.x 专用工具取内存密钥 |
| venv 路径漂移 | 放进了会被升级清掉的目录 | 用固定目录（如 `C:\Tools\wechat-venv`） |
| PowerShell 调用符被拦 | 命令行里以 `&` 开头被误判后台 | 直接用绝对路径，或包一层 `powershell -NoProfile -File` |
| `python -c "..."` 引号/中文/通配符炸 | 老版 PowerShell 解析问题 | 统一写成 `.py` 脚本文件再跑 |
| 文件消息拿不到文件名 | `<title>` 为空甚至整条 XML 为空 | 读本地 `FileStorage` + mtime/size 校正 |
| 同 mtime 两个文件搞混 | 同一秒连发两个文件 | 用 size 区分 + 内容语义确认 |
| 发送文件 mtime 早于消息时间 | 发送时预复制 | 按业务语义确认，别只靠时间窗 |
| 复制出的附件删不掉 | `copy2` 保留只读属性 | `os.chmod(p, 0o644)` 再删 |
| 按昵称搜不到联系人 | 同音字 / 备注改过 | wxid 优先，Contact 表只当兜底 |
| 拉到别的聊天的文件 | `FileStorage\File\YYYY-MM` 是所有聊天混在一起 | 用时间窗 + mtime 校正，必要时写精确映射 |
| 图片只标 `[Image]` 没本体 | 没解码 `.dat` | 用工具的 `dat2img`，别手写 AES/XOR 穷举 |
| 群里同名文件归属到错的人 | 没核对发送方 | 按 `IsSender` + 时间 + 大小三元组核对 |

## 相关

- `external-content-to-notes` —— 把导出结果整理成笔记的归档规范
- 隐私提醒：导出的 db / 附件 / 密钥是敏感数据，只留在本机
