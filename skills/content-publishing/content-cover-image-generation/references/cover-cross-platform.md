# 封面跨平台分发（博客园 / 知乎）

## 博客园

在 HTML 构建里于正文首插题图，并把站内相对链接改绝对（否则博客园侧全断）。改类型文章重发必须走 `--update`（更新原篇）；`--force` 是强制新建，会报「相同标题的博文已存在」。

## 知乎

| 事实 | 证据 |
|---|---|
| 编辑器会**丢弃外链图**（把站内 `https://<你的域名>/resource/covers/*.png` 粘进去会消失） | 粘贴后图片数仍 0，多轮复现 |
| CDP `DOM.setFileInputFiles` 对该上传器**无效**（返回 ok，但编辑器图片计数不变） | 多轮尝试均返回成功但无实际效果 |
| 登录态 cookie 是 **HttpOnly**，`document.cookie` 永远读不到 | 「读 document.cookie 判登录」永远 false，会被用户当场纠正 |

**判登录的正确做法**：走 CDP `Network.getCookies` 读登录 cookie，兜底再看头像节点是否存在。

**封面进知乎**：目前唯一可靠路径是人工在编辑器里上传。别再把「模拟拖拽 / 粘贴外链 / setFileInputFiles」当可复用方案重复试 —— 三轮都没成，属于已知限制。

## 平台状态文件

跨平台发布记录落在状态文件（例如 `.publish-state/cross-platform.json`，每篇的博客园 id / 知乎 URL），重发前先读它判「是新建还是更新」。

## 单篇文章的产物清单（一台机器上应当对得上）

1. `posts/<D>/<n>-<name>.md`（frontmatter 含 `cover` + `cards`）
2. `public/resource/covers/<slug>.png`（1200×630）
3. `dist/blog/<slug>/index.html`（og:image 指向 cover）
4. 列表页缩略图
5. 跨平台状态记录

任一层缺项都算没发完；发布脚本的自动检查能覆盖 3、4 两层，但**封面的视觉正确性它查不出**，仍要人眼 / 视觉复核。
