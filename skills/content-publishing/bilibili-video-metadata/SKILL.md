---
name: bilibili-video-metadata
description: Use when 抓 B 站视频简介/字幕/弹幕/评论。一条命令取全量元数据，附接口清单与三个硬坑。
license: MIT
tags: [bilibili, scraping, metadata, subtitles]
---

# B 站视频内容抓取（简介 / 字幕 / 弹幕 / 评论）

> 入口 skill：`video-content-learning`（含「说学习就要交笔记」的交付形态与其它站点路由）。本 skill 只管 B 站接口与坑。

## 何时用

- 「抓个 B 站视频的简介 / 字幕 / 弹幕 / 评论」
- 「这个 BV 号的内容整理出来」
- 要给 B 站视频做资料归档，但不想下载视频本体
- 字幕接口返回空，需要判断是没字幕还是没登录

## 怎么用

### 第 1 步：一条命令抓全量（不下载视频本体）

```bash
python3 scripts/bili-fetch.py "<BV号 或 任意视频URL>" --out <out>
```

产出 `<out>/【B站抓取】<标题>_<BV>.md` 与 `<out>/【B站抓取】<BV>.json`。

### 第 2 步：按需加参数

| 参数 | 作用 |
|---|---|
| `--sub-json F` | 复用已有 ASR 结果（`[{start,end,text}]`），跳过转写 |
| `--asr` | 官方字幕拿不到时，下音频 + faster-whisper 本地转写（需 python3.11 + `pip install faster-whisper brotli`，small 模型 ~460MB） |
| `--cookie "<cookie 字符串>"` | 带登录态才拿得到官方 AI 字幕（值从你自己的浏览器取，不要写进脚本或仓库） |
| `--no-md` | 只出 json |

### 第 3 步：接口清单（自己写脚本时照这个）

| 内容 | 接口 | 备注 |
|---|---|---|
| 标题 / 简介 / 分P / 统计 | `/x/web-interface/view?bvid=` | `desc` 常是占位符 `-`，别当成抓失败 |
| 标签 | `/x/tag/archive/tags?bvid=` | 返回标签数组 |
| 弹幕 | `https://comment.bilibili.com/<cid>.xml` | cid 从 view 拿；解析 `<d p="...">文本</d>` |
| 官方字幕 | `/x/player/wbi/v2?aid&cid&bvid`（WBI 签名） | 未登录 `subtitle.subtitles` 恒为空；`asr_language: cmn` 只说明「有 AI 字幕存在」，不代表能取 |
| 评论主楼 | `/x/v2/reply/wbi/main`（WBI；`mode=3` 热门 / `mode=2` 时间序，`pagination_str` 游标） | 游标翻页 |
| 楼中楼 | `/x/v2/reply/reply?oid=&root=<rpid>&pn=&ps=20` | 每个主楼单独拉，`ps=20` 翻到不足 20 停 |

WBI 签名做法：`nav` 接口取 `wbi_img.img_url` / `sub_url` 的文件名拼成 64 字符，按固定 64 项混淆表重排取前 32 作 mixin key；参数按 key 排序 + `wts` + mixin 算 md5 即 `w_rid`。

### 第 4 步：三个硬坑（都实测过）

1. **弹幕响应解不出来是常态**：弹幕 CDN 会把 brotli 内容标成 `Content-Encoding: deflate`，标准库读到几百字节二进制、brotli/gzip/zlib 全解不开。**必须走 `curl -s --compressed`** 再解析。别在 urllib 上浪费轮次。
2. **官方 AI 字幕一定要登录态**，且浏览器 cookie 库可能被运行中的 Chrome 独占锁死（复制会报 `PermissionError(13)`）。可选路：让用户关掉浏览器 / 传 `--cookie` / 走 `--asr` 本地转写。Firefox 的 `cookies.sqlite` 不锁文件，能直接复制读出（前提是该 profile 登过 B 站）。
3. **`stat.reply` 是含楼中楼的总数，常差 1~几条**：已删除 / 审核中 / 计数滞后的条目接口根本不给。核对时逐主楼比 `rcount` 与实抓楼中楼数，差额写进文档（脚本的 md 输出会自动标注），别硬凑。

### 第 5 步：ASR 兜底（官方字幕拿不到时的标准动作）

```bash
python3 -m yt_dlp -f bestaudio/best -x --audio-format wav -o a.%(ext)s "<url>"
# whisper 依赖只在特定 Python 版本有预编译轮子，用那版解释器装
python3.11 -m pip install faster-whisper brotli
python3 scripts/bili-fetch.py "<BV号>" --asr --out <out>
```

faster-whisper 中文输出**不带标点**，按 segment 边界分段（每 4 段一节 + 首句时间戳）才可读；同音字错误多，在文档里单列「疑似同音字校对建议」表，**不擅自改写正文**。

## 判据

- 产出的 md 与 json 都在，md 里简介 / 标签 / 分P / 弹幕数 / 评论数 / 字幕来源逐项写明
- 弹幕能解析出条目（走 `curl -s --compressed` 后条数 > 0）
- 字幕：要么带登录态拿到官方字幕，要么标明「本地 ASR」并附同音字校对表；不允许写「没抓到」就结束
- 评论：主楼数 + 楼中楼数逐楼核对，差额有明示
- 简介为 `-` 时明确写「UP 未填简介」，不算失败

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 弹幕解出来是乱码 / 解析 0 条 | CDN 把 br 标成 deflate | 用 `curl -s --compressed` 取，再按 XML 解析 |
| 字幕接口 `subtitles` 为空 | 未登录 | 带登录态，或走本地 ASR |
| 读浏览器 cookie 报 `PermissionError(13)` | 运行中的 Chrome 独占锁住 cookie 库 | 关浏览器 / 传 cookie / 用 Firefox 的 `cookies.sqlite` |
| 评论总数和抓到的对不上 | `stat.reply` 含楼中楼且含已删条目 | 差额写进产物，不凑数 |
| 简介只拿到 `-` | UP 没填 | 直说没填简介，不重试 |
| ASR 文本连成一片没标点 | whisper 特性 | 按 segment 分段；同音字列表单列，不改正文 |
| 用错 Python 版本装不上 whisper | 轮子版本限制 | 用有轮子的解释器（脚本注释写明） |
| 把登录 cookie 写进脚本 / 提交进仓库 | 图省事 | cookie 只走命令行参数或环境变量，仓库里只留占位符 |

## 相关

- `video-content-learning` —— 路由、三项核对、笔记交付形态
- `external-content-to-notes` —— 笔记归档与门禁
