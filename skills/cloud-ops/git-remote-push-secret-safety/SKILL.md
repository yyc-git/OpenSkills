---
name: git-remote-push-secret-safety
description: Use when 推送仓库或状态目录到远端，或怀疑密钥已泄露。push 前查远端可见性、已跟踪的忽略项、密钥扫描与大文件历史，泄露后按顺序止损。
license: MIT
tags: [git, github, secrets, push-safety, incident-response]
---

# Git 远端推送 · 密钥安全

核心教训：**「全部提交」≠「全部推到公开面」**。执行前必须先看远端可见性，发现 public + 含密钥/隐私数据要**先报告再动手**。

## 何时用

- 用户说「全部提交，然后 push」「把 X 同步到 git」——尤其是对象是状态目录/配置目录/含凭据的仓。
- push 被拒：`remote rejected ... rule violations`。
- 怀疑密钥/隐私已经泄露（或已经推到过公开仓）。
- 要把目录备份到远端、要清 git 历史。

## 怎么用

### 三条铁律

1. **push 前先查远端可见性**（不需要凭据，一行 curl）—— 别因为是自己的仓就假定私有。
2. **`.gitignore` 对已跟踪文件完全无效** —— 规则写得再全，`git add -A` 照样把它们带上。
3. **已经泄露过 = 只能轮换密钥** —— commit 历史删不干净，`git filter-repo` 也追不回已被抓走的。

### 一、push 前三条必查

```bash
# ① 远端可见性（先跑这条！）
curl -s -m 20 https://api.github.com/repos/<owner>/<repo> | grep -E '"private"|"visibility"'
curl -s -m 20 -o /dev/null -w "%{http_code}\n" https://raw.githubusercontent.com/<owner>/<repo>/<branch>/.env   # 200 = 明文暴露

# ② 已跟踪但按 .gitignore 应忽略的文件（核心陷阱）
git ls-files -ci --exclude-standard                       # 拿清单
git ls-files -ci --exclude-standard -z | xargs -0 git rm --cached -q -r   # 只移出索引，工作区文件不动

# ③ 密钥扫描（命中只列文件名；要打印行必须掩码，只留前 6-8 字符）
git ls-files -z | xargs -0 grep -lEi '(sk-[A-Za-z0-9]{20,}|tp-[a-z0-9]{20,}|oc_sk_|AKIA[0-9A-Z]{16}|ark-|AIza[0-9A-Za-z_-]{30,}|[0-9]{8,10}:[A-Za-z0-9_-]{30,})'
```

- **API 限流兜底**：`api.github.com` 未认证有 IP 限额，超限返回 403 `rate limit exceeded`，上面第一行 grep **静默空输出** —— 极易误判成「仓库不存在」。诊断：给 curl 加 `-w "\nhttp=%{http_code}\n"` 看原始返回。限流时改用**网页探针**（不占 API 额度）：`curl -s -m 15 -o /dev/null -w "%{http_code}" https://github.com/<owner>/<repo>` → **200 = public，404 = private**（或不存在；本地有 remote 记录即存在）。raw 探针走 raw.githubusercontent.com **不受 API 限流影响**。gh CLI 本机可能未装，别指望它兜底。
- **顺带查两个常被忽略的凭据位**：`.env` 之外，**`config.yaml`（provider 配置）也可能写明文 api key**，以及 `auth.json*`。
- **区分真 key 与文档占位符**：`grep -oE 'sk-[A-Za-z0-9_-]+' <file> | awk '{print length($0)}'` —— 长度 23 且是 `sk-xxx` 这类 = 占位符，无需处理。

### 一·五、push 前第四条必查：大文件 / 历史体积

推送到远端会带上 `origin/<branch>..HEAD` 沿途的**全部 blob（含后续 commit 已删除的）**。只看 `git ls-tree HEAD` / `git status` 会漏掉「已剔除但仍埋在历史里」的巨物。

```bash
# ① 要推送对象集合里最大的 blob（含已删文件）
git rev-list --objects origin/main..HEAD > <scratch>/push-obj.txt
git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' < <scratch>/push-obj.txt \
  | awk '$1=="blob"{print $2"\t"$3}' | sort -rn | head -20
git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' < <scratch>/push-obj.txt \
  | awk '$1=="blob"{c++;s+=$2} END{printf "blobs=%d total=%.1f MB\n", c, s/1048576}'
# ② 当前树的大文件（这一项干净不代表能推）
git ls-tree -r -l HEAD | awk '{ if ($4+0>5242880) printf "%.1f MB %s\n", $4/1048576, $5 }' | sort -rn | head
# ③ 推送包真实体积（delta 压缩后；GitHub 单次推送上限约 2GB）
printf 'HEAD\n^origin/main\n' | git pack-objects -q --revs --delta-base-offset --stdout | wc -c
```

- 判据：`total` 到几百 MB~GB 级 = 历史里带了不该带的；`git ls-tree` 干净但 `total` 巨大 = 典型「已从主线删掉但旧分支/合并把它带回来」。
- 处置：**别硬推**。先排查是谁把旧线 commit 合进来了（`git log --oneline origin/main..HEAD -- <大文件路径>` / `git merge-base --is-ancestor <commit> <branch>`），改走内容重放（重写本地未推尾段，只把最终树差异做成普通 commit）。`git branch -a --contains <commit>` 能查出「已被清理的 commit 还挂在哪条旧线上」。

### 二、GitHub Push Protection（服务端，`--no-verify` 无效）

- 报错形态：`! [remote rejected] main -> main (push declined due to repository rule violations)`，remote 回显 `path: .env:6` + `…/secret-scanning/unblock-secret/<id>` 链接。
- **出路 A（推荐）**：`git reset --soft HEAD~1` → `git restore --staged <该文件>` → 重新 commit → push（密钥不进仓）。
- **出路 B**：走 unblock 链接点允许（**只在私有仓且用户知情时**；公开仓 = 主动公开密钥）。
- 它只拦**本次推送新增**的密钥，**历史里已有的不管** → 「以前 push 成功过」不代表没泄露，必须用 ① 的匿名 raw 拉取来判。

### 三、泄露后的止损顺序（不可颠倒）

```text
① 远端改 private / 删仓重建   ← 用户在托管平台操作，1 分钟，止住持续暴露
② 轮换所有已暴露密钥          ← 唯一真止损
③ 移出跟踪 + 补 .gitignore    ← 防再次泄露
④ 才考虑清历史（filter-repo + force push）
```

先清历史再轮换 = 白干（人已经拿走了）。

### 四、边界与报告纪律

- **能直接做**：扫描、移出跟踪、补 `.gitignore`、脱敏模板、commit/push（不新增密钥的前提下）。
- **只能报告 + 给操作路径**：改 private / 删仓 / 轮换密钥 —— 不要替用户决定「这密钥要不要紧」。
- 报告「待轮换清单」时**只写位置 + 前 6-8 字符**（如 `config.yaml:24 tp-cf3…`），**禁止打印完整值**（会落进会话日志）。
- 报告里要认自己的疏漏（例：查了 remote URL 却没查可见性就全量 push），别只陈述客观事实。
- 收尾验证：`curl -s -o /dev/null -w "%{http_code}" https://raw.githubusercontent.com/<owner>/<repo>/<branch>/.env` → 必须 **404**。

### 五、状态目录同步范围

| 该进仓 | 绝不进仓 |
|---|---|
| `skills/`、`memories/`、`MEMORY*.md`、`SOUL.md`、`USER.md`、`.gitignore`、`config.yaml.example` | `.env`、`auth.json*`、`auth.lock`、**`config.yaml`（明文 key）**、`*.sqlite`、`*.db*`、`logs/`、`cache/`、心跳类状态、`.port-locks/`、`temp/`、`runtime/`、`state/`、`backups/`、`images/`、`*_cache.json`、`*.log`、`.processes_*.tmp`、`install_id` |

`memories/`、`SOUL.md`、`USER.md`、会话数据库（含全部对话）是**隐私** → 只在**私有**远端同步。

脱敏模板可以用一个小脚本生成：读 `config.yaml`，把 `api_key` / `token` / `secret` 类的值换成 `<REDACTED-*>`，结构保留，写完再自检有没有残留密钥值。

## 判据

| 要证明 | 判据 |
|---|---|
| 远端是私有的 | API `"private": true`，或网页探针 404；raw 拉 `.env` 回 404 |
| 没有已跟踪的忽略项 | `git ls-files -ci --exclude-standard` 输出为空 |
| 索引里没有密钥 | 密钥扫描只列文件名（值为掩码）；占位符已用长度区分 |
| 推送体积合理 | `total` 与当前树大小同量级，无历史巨物 |
| 泄露已止损 | 轮换完成 + raw 复验 404 + 历史清理（可选） |

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| `.gitignore` 写全了还是被推上去 | 文件在 `.gitignore` 之前就被 add 过 | `git rm --cached` 移出索引 + 扫 `ls-files -ci` |
| 查可见性得到空输出 | API 限流 403 | 加 `-w http=%{http_code}` 看状态；改用网页探针 |
| `git add -A` 把日志/缓存一起带上 | 忽略清单不完整 | 先 `git status --porcelain` 逐条归类再 add |
| push 被 push protection 拒 | 本次提交含密钥 | `reset --soft` 回退 → 撤下该文件 → 重 commit |
| 以为清历史就安全了 | 密钥已被抓走 | 先改可见性 + 轮换，再清历史 |
| 历史里有大文件但工作区很干净 | blob 埋在 `origin/main..HEAD` 沿途 | 用 `rev-list --objects` 看，别只看 `ls-tree HEAD` |
| 报告里贴出了完整 key | 直接打印值 | 只写位置 + 前 6-8 字符 |

## 相关

- 静态站发布与凭据读取：[cloudbase-hosting-artifact-diagnostics](../cloudbase-hosting-artifact-diagnostics/SKILL.md)
- 云 API 凭据用法（从环境变量读、不落盘）：[tencent-cloud-config-automation](../tencent-cloud-config-automation/SKILL.md)
