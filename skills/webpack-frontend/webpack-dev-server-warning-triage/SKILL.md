---
name: webpack-dev-server-warning-triage
description: Use when webpack dev-server 编译刷 WARNING（mode 未设 / asset size limit / future flag）。分诊、落地修复并清到 0。
license: MIT
tags: [webpack, dev-server, warning, triage]
---

# webpack-dev-server 警告分诊与清零

`[webpack-dev-server] Warnings while compiling` 这类输出会被当成「无害噪音」放过，但其中一半是**配置缺口**：缺字段导致工具回退到默认值，语义全错。本 skill 的做法是分类 → 落地修 → 用新进程验证 → 清到 0。

## 何时用

- 编译输出出现 `[webpack-dev-server] Warnings while compiling`、`The 'mode' option has not been set`、`asset size limit`、`React Router Future Flag Warning`。
- 用户问「怎么还是有警告 / 警告还在」。
- 改了 `webpack.config.js` 但警告不消失（旧进程没重启）。
- 特定报错可直达：`ERROR in *.scss` + `You forgot to add 'mini-css-extract-plugin' plugin` + 页面白屏 = **`NODE_ENV` 未兜底**（裸起 dev-server）；修 `NODE_ENV` 兜底，不要去查 SCSS 或插件配置本身。
- 非触发：编译**报错**（Error 不是 Warning）先按报错本身查；循环依赖 TDZ 崩溃见 `webpack-circular-dependency`。

## 怎么用

### 1. 定性：警告分两类，两类都要有动作

| 类型 | 判据 | 动作 |
|---|---|---|
| **配置缺口** | 缺字段导致工具回退默认值（`mode` 未设 → 回退 `production`）、产物命名 / 拆分配置缺失 | **当轮改配置**，不许只写进汇报 |
| **信息性提示** | 体积阈值、`runtimeChunk` 建议、框架预告（v7 future flags） | 要么**显式关掉**（`performance.hints: false`），要么在汇报里写清「为什么无害 + 谁会看到 + 生产是否受影响」 |

「我把它们定性为 dev 噪音了」但配置没改 = **没处理**。能自己往下修的直接修。

### 2. 先确认「他看到的是哪个进程」

webpack 配置**启动时读一次，HMR 不重新加载配置**。你改了 `webpack.config.js` 而 dev server 还在跑 ⇒ 警告不会消失。

```bash
netstat -ano | grep -E ":<port>.*LISTENING"      # 拿 PID
powershell -NoProfile -Command "Get-Process -Id <pid> | Select-Object Id,StartTime"
# 启动时间早于你的改动 ⇒ 旧进程，必须重启才能验证
```

### 3. 在**临时端口**验证，别碰对方的 dev server

```bash
cd <pkg> && NODE_ENV=development npx webpack serve --config webpack.config.devserver.js --port 8099 > "$TMPDIR/dev-8099.log" 2>&1 &
for i in $(seq 1 40); do
  code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8099/); [ "$code" = 200 ] && break; sleep 2
done
grep -c "WARNING\|warning" "$TMPDIR/dev-8099.log"     # 期望 0
```

验证通过后再重启对方的实例，并在回复里说明「我重启了你的 dev server（新 PID）」—— 否则对方会以为环境自己掉了。

### 4. 典型修法

```js
// webpack.config.js —— 顶层
mode: isDev ? 'development' : 'production',          // 不写 → 警告 + 回退 production（dev 语义全错）
performance: { hints: isDev ? false : 'warning' },   // dev 下 assets 必超 244KiB（未压缩 + eval-source-map），提示无信息量
```

### 5. 改了 `mode` 会冒出**新**警告（级联，必须一起清）

`mode: 'development'` 才启用的 React 生态 dev 警告会立刻出现，典型：

```text
⚠️ React Router Future Flag Warning: ... v7_startTransition ...
⚠️ React Router Future Flag Warning: ... v7_relativeSplatPath ...
```

正解 = 提前 opt-in，而不是降级或装作没看见：

```jsx
<BrowserRouter basename={...} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
```

判断法则：**每修一类，重新抓一次 console，直到新增为 0**。修掉一条冒出两条 = 没修完。

### 6. 验收（三样都要，缺一不算）

```text
① 编译日志：grep -c "warning" <dev.log>  →  0
② 浏览器 console：errors 0，warnings 0（只剩 [webpack-dev-server] Server started / [HMR] Waiting / React DevTools 这类 info）
③ npx tsc --noEmit -p tsconfig.json → exit 0
```

多页站要**每类页面各开一次**（`/`、`/about`、`/blog`…），只在首页干净不算。

## 判据

- 编译日志 warning 计数 = 0；浏览器 console warnings = 0、errors = 0。
- `tsc --noEmit` exit 0。
- 验证用的 dev server 是**改动之后新起**的进程（PID / StartTime 晚于配置改动时间）。
- 每一类警告要么被配置消除，要么在交付说明里写明「无害依据 + 影响面 + 生产是否受影响」。

## 常见坑

- **只把警告贴进汇报分个类** → 用户下次还是看到它。定性不算处理，必须落地。
- **直接重启对方的 dev server 去验证** → 对方的会话 / 热更新状态被打断，也无法证明「是新配置生效」而非「重启碰巧好」。先临时端口验证。
- **宣称「接下来会做 / 我会写进某文档」却不本回合落地** → 汇报里出现「我接下来…」就先把动作跑完并贴出产物（文件行数 / `ls` / `wc -c`）再写正文；用户已明确要求过的类别直接做，不要反问。
- **顺手改 `optimization.runtimeChunk`「消除建议」** → 会改产物文件名，牵扯 build 脚本 + 线上缓存，收益不抵风险。
- **不报副作用**：`mode: development` 后 dev bundle 会明显变大（实测 14.8 → 19.9 MiB，编译 ~10.9s）。生产包不受影响，但要主动说。
- **把 info 级日志当警告报**（`[HMR] Waiting for update signal` 是正常的）。
- **改完只看旧进程输出** → 配置不热加载，结论无效。

## 相关

- `webpack-circular-dependency`：循环依赖 TDZ 启动崩溃
- `webpack-worker-chunk-loading`：worker chunk / `importScripts` 降级
- `publish-artifact-rewrite-gate`：发布产物改名门禁
