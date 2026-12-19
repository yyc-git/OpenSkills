# 视觉交付与窄屏验收

## 1. 三视口截图验收

- 每页 375 / 768 / 1440 各一张，逐张看对齐 / 溢出 / 空白 / 层级。
- 不看编码代理自报「已完成」，看截图。
- 截图前先确认 dev-server 跑的是**当前代码**（端口被旧进程占着时 200 是旧进程的回答）。

## 2. 「元素在 DOM 里」≠「元素在视口内」

`--dump-dom` / `display: flex` / `width > 0` 只证明元素在 DOM 里且被渲染，**不证明它在视口内**。

实测形态：移动端搜索按钮被父容器挤出视口，`display: flex` 全对，但 `btn.getBoundingClientRect()` 是 `l=462 r=502`（375 视口外）。

需要回答「在不在视口 / 有没有被挤掉」时：

```js
[...document.querySelectorAll('<选择器>')].map((el) => {
  const r = el.getBoundingClientRect();
  return { l: Math.round(r.left), r: Math.round(r.right), t: Math.round(r.top), w: Math.round(r.width),
           vis: r.left >= 0 && r.right <= window.innerWidth };
});
```

硬口径：**只测 `display` / `width` 不测 `right` = 没测**。

三类真凶：

- **父容器 `flex-shrink: 0` 把相邻元素挤出视口。**
2. 输入框 `width: 100%` 占满，按钮没地方。
3. 容器固定 `height` 裁掉换行内容。

## 3. 窄屏交互不能只是隐藏

- 桌面（≥1024px）左侧 sticky 目录是默认形态。
- 窄屏（<1024px）**不要 `display: none`**（等于手机上没这个功能）→ 右下角浮动按钮 → 弹抽屉（bottom drawer，约 60vh，内部滚动）→ 点目录项：滚动 + 自动关闭。
- 桌面与抽屉**共用同一份目录数据**（同一个 hook / props），不要在抽屉里复制一份标题解析逻辑。
- 标题数为 0 时浮动按钮也不出现。

判据：`grep -c 'display: none' <toc 样式>` 命中窄屏分支 = 还没做抽屉；移动视口下 `querySelector('[aria-label="打开目录"]').getBoundingClientRect().width > 0` 才算真的可见。

## 4. headless 截图会骗你

```bash
# ❌ 拍不到：页面数据来自网络请求，--virtual-time-budget 等不到，两张图字节数完全一样
chrome --headless --screenshot=m.png --window-size=375,812 <url>
# ✅ 有内容：--dump-dom 更「耐心」
chrome --headless --dump-dom --window-size=375,812 <url> > dom.html
```

正确验证顺序：① `--dump-dom` 证明元素在 DOM 里 → ② 读样式文件的 media query 确认 `display` 在窄屏分支被改成可见 → ③ 桌面视口下 `getComputedStyle(btn).display === 'none'`。三步都过就够了，别为一张移动端截图反复加长 budget。

## 5. 图片「自适应」先分清变形还是裁剪

| 现象 | 根因 | object-fit |
|---|---|---|
| 图被拉伸/压扁 | 默认 `fill`，或 img 同时被塞了 width/height 百分比 | `contain` |
| 比例对但图被裁掉一块 | `cover` 从中心裁 | `contain` + 容器 `height: auto` |
| 有黑边/留白且明确要铺满卡片 | `contain` | `cover` + `object-position: top center` |

真正的病根往往是**容器锁死高度**（卡片 168px / 详情 360px）。有图时让容器高度交给图片：加 `has-image` 类 → `height: auto` + `object-fit: contain` + `height: auto`。

验收算比例，不靠眼看：

```js
[...document.querySelectorAll('.project-card-cover-img, .detail-cover-img')].map((i) => {
  const r = i.getBoundingClientRect();
  return { natural: +(i.naturalWidth / i.naturalHeight).toFixed(3),
           rendered: +(r.width / r.height).toFixed(3), fit: getComputedStyle(i).objectFit };
});
```

两个 ratio 相等 = 等比缩放。要主动告知取舍：等比缩放下竖图卡片会明显比横图高，网格不等高；「卡片等高」和「图片完整」不可兼得。

## 6. 占位符组件冒充真实内容

新站上线前把 `grep -rn "Placeholder" src/` 全过一遍，逐个判定「这是装饰还是没接真数据」。判据：`naturalWidth === 0` 或命中占位组件 = 没接真图。占位组件建站时合理，交付时是 bug（它不报错、不空，能活很久没人发现）。

## 7. 文案/元素类改动的机械验收

- 去掉 eyebrow / 副标题这类：先全部 grep 出来再动手；删副标题要同步清 i18n 字典里已无引用的 key（中英两份），删前 `grep <Key> src/ | grep -v i18n/` 确认零消费。
- 间距：量 `next.getBoundingClientRect().top - cur.getBoundingClientRect().bottom`，期望 0。
- 摘要「最多 N 字」：先分清是数据截了还是样式截了（`scrollHeight > clientHeight` = CSS 在裁剪）；行数钳制在响应式下会变，按 `length` 截断才可控。

## 8. 三视口验收的常见误判

| 误判 | 实际 |
|---|---|
| 「dom 里有这个元素所以好了」 | 可能被挤出视口或盖住（pointer-events/z-index） |
| 「截图里没有所以没渲染」 | headless 截图等不到网络数据 |
| 「桌面看着没问题」 | 移动端可能 `display:none` 或溢出 |
| 「ratio 一样就是没变形」 | 还要看是否被裁（`object-fit`） |
