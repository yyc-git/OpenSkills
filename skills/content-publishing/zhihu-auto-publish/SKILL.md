---
name: zhihu-auto-publish
description: Use when 把 Markdown 自动发布到知乎专栏。CDP 控已登录 Chrome，剪贴板粘贴 HTML，含登录闸门与图片就绪三道防线。
license: MIT
tags: [zhihu, publishing, cdp, automation]
---

# 知乎专栏自动发布

> 路径：CDP WebSocket 控制已登录 Chrome → Markdown 转 HTML → 剪贴板粘贴到 Draft.js 编辑器 → 点发布。
> 依赖：`npm install ws marked`。

## 何时用

- 要把本地 Markdown 文章发到知乎专栏（新建或更新）
- 定时把站点文章镜像到知乎
- 发布脚本报「标题设置失败 / 找不到发布按钮」，需要判断是登录失效还是 DOM 改版
- 文章发成功但正文 0 图，需要定位丢图环节

## 怎么用

### 第 0 步：登录态闸门（先看这节再看选择器）

**症状**：报 `标题设置失败` / `找不到发布按钮（已重试 4 次）`，看着像知乎改了 DOM。

**真相**：profile 里的登录 cookie（HttpOnly）整个消失了，只剩匿名 cookie → `/write` 被 302 到 `/signin` → 标题输入框、发布按钮全都查不到 → 旧代码照着「元素找不到」写字，把「没登录」误写成「选择器失效」。

**诊断顺序（硬规矩）**：元素找不到 → ① 先读 `location.href` 是否含 `/signin`；② 再用 CDP `Network.getCookies` 看登录 cookie 在不在；③ 两者都正常才怀疑 DOM 改版。**禁止**在没有 ①② 证据时断言「上游 DOM 变了」。

**闸门机制（建议照这个结构实现）**：

- `checkLogin(send)`：顶层闸门，逐篇循环**之前**判一次；未登录直接报错退出（0 次白建 tab、0 次白等）。
- pure 函数分层：`classifyAuth(cookieNames, href)` / `pickPublishButton(candidates, prefer)` / `loginDaysLeft(cookies)` —— 纯函数便于单测。
- `setTitleWithRetry`：标题轮询 + **回读校验**（`el.value === title` 才算成功），命中 `/signin` 立刻报登录错误。
- `clickPublishButton`：按钮轮询 45s，三态报错 —— 「可点 / 存在但 disabled / 找不到」；`disabled` **不许**写成「找不到发布按钮」。
  - **候选只取可见按钮**：编辑器里常有一个 `display:none` 的 disabled 占位「发布」，按文案命中的写法会永远吃到它 → 表现为「发布按钮一直不可点 45s」。
  - 判据：`offsetWidth || offsetHeight || getClientRects().length` 为 0 的候选直接跳过；**下标必须保留原始 index**（点击表达式按全量 `querySelectorAll` 取节点，过滤后错位就会点错元素）。
- 登录 cookie 剩余天数 ≤7 天时打 WARN，提前预警。

**恢复动作**：在已登录态的调试实例里重新扫码登录，然后重跑未发的篇目（未发的篇目没写发布 id，天然幂等补发）。

### 第 1 步：环境

- Chrome 已启动并开启 CDP 端口：`--remote-debugging-port=<debug-port>`（用独立 profile 起；端口别与日常调试冲突）
- CDP WebSocket 可用：`ws://127.0.0.1:<debug-port>/devtools/browser`
- Chrome 中该 profile 已登录知乎（**登录 cookie 会静默消失**，见第 0 步）

### 第 2 步：读取并转换 Markdown

```javascript
const { marked } = require('marked');
const md = fs.readFileSync(filePath, 'utf-8');

// 提取标题
const titleMatch = md.match(/^#\s+(.+)/m);
const title = titleMatch ? titleMatch[1].trim() : '';

// 去掉 YAML front matter 与系列索引段
let body = md.replace(/^---[\s\S]*?---\n/m, '').trim();
body = body.replace(/### 系列索引[\s\S]*?(?=\n---|\n##|$)/, '').trim();

const html = marked.parse(body);
```

### 第 3 步：CDP 连接与页面创建

```javascript
const ws = new WebSocket(`ws://127.0.0.1:${DEBUG_PORT}/devtools/browser`);
// 打开专栏编辑器
cdp(ws, id, 'Target.createTarget', { url: 'https://zhuanlan.zhihu.com/write' });
// 等页面加载完成（约 7-8s）
await sleep(8000);
cdp(ws, id, 'Target.attachToTarget', { targetId, flatten: true });
```

### 第 4 步：设置标题

用原生 setter 设置 textarea 值并 dispatch input/change（React 才追踪到）：

```javascript
const ta = document.querySelector('textarea[placeholder*="标题"]');
const nativeSetter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
nativeSetter.call(ta, titleText);
ta.dispatchEvent(new Event('input', { bubbles: true }));
ta.dispatchEvent(new Event('change', { bubbles: true }));
```

### 第 5 步：注入 HTML —— 剪贴板粘贴

1. 用 CDP 鼠标事件点击编辑器（获得用户手势，否则 clipboard 写权限被拒）：

```javascript
const rect = editor.getBoundingClientRect();
cdp(ws, id, 'Input.dispatchMouseEvent', {
  type: 'mousePressed', x: rect.x, y: rect.y, button: 'left', clickCount: 1
}, sessionId);
```

2. 在页面里写入 HTML 到剪贴板：

```javascript
const blob = new Blob([html], { type: 'text/html' });
const item = new ClipboardItem({ 'text/html': blob });
await navigator.clipboard.write([item]);
```

3. CDP 模拟 Ctrl+A 全选 + Ctrl+V 粘贴（`modifiers: 2` 是 Ctrl）：

```javascript
cdp(ws, id, 'Input.dispatchKeyEvent', { type: 'rawKeyDown', windowsVirtualKeyCode: 0x41, modifiers: 2 }, sessionId);
cdp(ws, id, 'Input.dispatchKeyEvent', { type: 'rawKeyDown', windowsVirtualKeyCode: 0x56, modifiers: 2 }, sessionId);
```

> **为什么不用 `Input.insertText`？** Draft.js 管 React state，纯文本插入或 DOM 操作不触发 ContentBlock 创建。剪贴板粘贴 HTML 是 Draft.js 原生支持的输入路径，会自动解析 HTML 为 ContentBlock（保留标题、列表、加粗）。

### 第 6 步：等图片就绪再点发布（最容易假绿的一步）

HTML 里有外链 `<img>` 时，粘贴后不许立刻点发布：编辑器先显示「图片上传中」占位，服务端把外链图拉到自家图床（约 8s；不需要 CORS，防盗链也拦不住它）；在「上传中」阶段点发布 = 图被静默丢弃（文章发成功但 0 图）。

**三道防线缺一不可**：

1. **粘贴前先清空**（Ctrl+A + Delete 到编辑器长度≈0 再粘）：`/edit` 打开时残留上次发布的图，只数数量会被残留图满足 = **假就绪**。识别信号 = **粘贴后 t+0s 就「就绪」**（外链转存至少 2s，0 秒就绪必是数到残留图）——此时点发布新图全丢。
2. **md5 级就绪判据**（轮询 2s / 上限 60s，四项全过才放行）：① 无「图片上传中」；② img 数 ≥ HTML `<img` 数；③ src 为知乎图床域；④ **本次每张图的文件内容 md5 都能在 img 的转存 URL（`v2-<md5>`）中找到**。md5 必须真算 `md5(file)` —— 文件名不能当 md5 用（封面名可能只是内容 md5 前 8 位）。超时 → 报错停手，宁可发布失败也不发缺图文章；正文无图跳过本步。
3. **发布后回读核验 + 自动重试一次**：发布成功后新开 tab 读文章页正文容器，每个预期 md5 都在才记 ok；缺图重试一轮，仍缺 → 返回失败（不写成功状态）。

**分辨「更新到底生效没有」用文章页的「编辑于」时间戳**（对比发布时刻），别用正文内容比对 —— 内容比对分不清服务端真丢图还是读到旧版。

**已知未解（排查到这层别重走前三道防线）**：三道防线齐备后仍有文章「编辑器 md5 全部就绪 → 更新生效 → 线上 0 图」。已排除：CORS、CDN 延迟（5 分钟后重读仍 0 图）、更新未生效、连跑竞态。当前假设：图片转存成草稿态素材（带 expiration 签名）后，发布时需转正为公开图床，转正失败即被服务端丢弃；成功发布过的图直接给公开 URL 所以能成。未验证前不许把该假设当结论写进报告。

然后点发布：

```javascript
() => {
  const btns = document.querySelectorAll('button');
  for (const b of btns) {
    if (b.textContent.trim() === '发布') { b.click(); break; }
  }
}
```

等待约 8s 检查 URL。若跳到 `/edit`（草稿态），需要再点一次「发布 / 更新」。

### 第 7 步：更新已发布文章

- 编辑模式 `/p/{id}/edit` 下按钮文案是**「更新」**而不是「发布」
- 流程相同：Ctrl+A → Ctrl+V 覆盖 → 点「更新」

### 第 8 步：正文形态（摘要版 + 首行首发声明）

- **默认发摘要版**：节选 + 首行首发声明引流段 + 「以上为节选」收尾段 + 正文无图；要发全文得显式开关。别在调用方自己拼全文。
- 首行固定是引流段，文案唯一实现（单独一个模块，**改文案改那里**）：锚文本用标题而不是「点我」（对 SEO 更友好），链接用 `<文章页 URL>` 占位。
- 摘要实现唯一（单独模块）：按段落边界截断，剔除图片 / 图表；图片转存失败的自动降级保底也走它。
- 发前可验形态：`node scripts/check-mirror-form.cjs --dir posts/<D> --platform zhihu`（默认判 `mode=excerpt`；exit 1 = 形态不对）。

### 第 9 步：更新/删除的坑

- **`--update` 可能新建一篇同标题文章**：旧 id 仍 200 → 线上两条。修法：先调删除接口（CDP 里带 cookie + `x-xsrftoken`，返回 200 且带成功字段），删完双验「旧 id 404 / 保留篇 200」，并让状态文件指向保留的那篇。删之前先读两篇正文比对是否同内容，别凭 id 新旧判。
- 状态文件（记每篇的发布 id / URL）是幂等保证：没写 id 的篇目会被下次补发。

## 判据

- 未登录时脚本**在循环开始前**退出并报「未登录」，日志里不是「选择器失效」
- 标题回读成功（`el.value === title`）才算标题设置完成
- 发布按钮三态可区分，`disabled` 不报成「找不到」
- 粘贴后到点发布之间，四项 md5 就绪判据全部通过；无图文章跳过
- 发布后回读正文容器，预期图片 md5 全在；缺失时重试一次仍缺 = 返回失败
- 更新操作后线上只有 1 篇同标题文章（否则去重并修状态文件）

## 常见坑

| 问题 | 原因 | 解决 |
|---|---|---|
| 「标题设置失败」/「找不到发布按钮」 | 八成是没登录：`/write` 被 302 到 `/signin` | 先看 `location.href` + `Network.getCookies` 有无登录 cookie，再谈 DOM |
| 内容提交后 0 字 | Draft.js 没追踪到输入 | 用剪贴板粘贴 HTML，不要用 DOM 操作 |
| 跳到 `/edit` 而非文章页 | 被认定为草稿未提交 | 再点一次「发布 / 更新」 |
| `clipboard.write` 权限错误 | 缺用户手势 | 先 CDP 鼠标点击编辑器 |
| 标题没设置成功 | React 没追踪到 | 原生 setter + dispatch input/change |
| 文章发成功但正文 0 图 | 三类：上传中未结束就点发布；残留旧图满足数量判据（假就绪）；草稿态素材转正失败（已知未解） | 三道防线（清空 → md5 就绪 → 发布后回读）；线上核验用正文 img 的 md5 匹配（转存后 grep 原始外链恒 0 是正常的） |
| 更新后线上出现两篇 | `--update` 走了新建 | 删旧篇并双验，状态文件指向保留篇 |
| 登录 cookie 静默消失 | HttpOnly 登录态过期 / 浏览器清理 | 顶层闸门 + 剩余天数预警；恢复后幂等补发 |

## 相关

- `zhihu-fetch` —— 反向：抓取知乎内容到本地
- `content-cover-image-generation` —— 跨平台封面的已知限制
