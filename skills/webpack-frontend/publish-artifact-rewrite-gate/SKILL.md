---
name: publish-artifact-rewrite-gate
description: "Use when 发布脚本改名产物 chunk 引用或加校验门禁。压缩产物改写要假设引号可省略，门禁不得复用改写解析器。"
license: MIT
tags: [webpack, publish, rewrite, gate, terser]
---

# 产物改名改写 + 发布门禁

发布脚本里常有一段「把 `static/js/<name>.<hash>.js` 改名，并改写其它文件里对它的引用」的逻辑，后面再跟一道「引用必须指向真实存在文件」的门禁。这两段的**失败都是静默的**：改名漏几条 → worker `importScripts` 拿到 SPA fallback 的 HTML → worker 全部降级；门禁解析不到 → 报 0 缺失 → 假绿。

## 何时用

- 改发布脚本（gulpfile / publish 工具）里 chunk 改名、引用改写（`__webpack_require__.u` 字典、常量后缀、完整文件名）。
- 要给发布加「引用必须指向真实存在文件」的门禁。
- 线上出现 `importScripts` 404 / 全量 `Unexpected token '<'` / 产物引用了不存在的 chunk。
- 改名后只有部分 chunk 变了名（入口 `runtime.*` / `main.*` 纹丝不动）。

## 怎么用

### 铁律一：压缩产物上的字符串改写，必须假设「引号可被省略」

现象：改 `__webpack_require__.u` 字典项的正则写成要求键名被引号包住：

```js
/(["'])cleanBase\1(\s*:\s*)(["'])oldHash\3/     // ❌ 假定键名一定有引号
```

Terser 对**合法标识符**键会去掉引号（`{pathfinding_index_js:"d56b6211"}`），只有含 `-` 等非法标识符才保留引号（`{"vendor-common":"3274"}`）。→ 同一字典里一个改对、一个漏改，线上 worker 拿到 `text/html`，全部静默降级。

**做法**：改写规则按「键名引号形态无关」解析（引号组 or 标识符组都算键），**只替换 hash 字面量、保留键名原有引号**。形态枚举法（逐个补正则分支）必漏下一种形态。

**必测形态**：双引号键 / 单引号键 / 无引号标识符键 / 含连字符键 / 常量后缀形式 `"static/js/" + e + ".<hash>.js"` / 完整文件名形式。

### 铁律二：门禁不得复用改写所用的同一套解析器（自证循环）

校验门与改写函数**共用同一对正则**时：凡改写解析不到的「未知发射形态」（`__webpack_require__.p + …`、模板字符串、数值 chunk id），门同样解析不到 → 报 `MISSING_REFERENCES: 0` **假绿**，「安全网」实际不存在。

**做法**：

1. 门必须能报「**解析失败**」：文件含 `__webpack_require__.u` + `static/js/`，但「字典条目数 + 常量后缀数 == 0」→ 计入缺失并 throw（如 `UNPARSED_U_REFERENCE`）。宁可发布失败，不许静默放过。
2. 常量后缀形态的校验别用 `files.some(name => name.endsWith('.<hash>.js'))` —— 改名后所有文件共享同一新 hash，判定退化成「存在任一该后缀文件即通过」= 漏报。要求「hash 必须等于本次发布 hash」。
3. 门禁文档口径要如实：**不要**声称「未知形态靠门禁兜底」，除非门真的能报解析失败。

### 铁律三：全局替换要有形状锚定

```js
source.split('.' + oldHash + '.js').join('.' + newHash + '.js')   // ❌ 不认 chunk 名
```

- 与改名项共享 contenthash 的未改名文件、或正文里恰好出现 `.oldHash.js` 的业务字符串，会被静默改写。
- 与「后缀校验过宽」组合时，误改结果**逃过自己的门**。

**做法**：限定在 `u` 函数形状内替换（用形状正则定位）；完整文件名替换才用 `oldName → newName`（有 cleanBase 锚定）。

### 验证套路（独立实测，别信自报）

1. **干跑真实产物副本**（最强证据，不用真发布）：

```bash
T=$LOCALAPPDATA/Temp/dist-dryrun; rm -rf "$T"; mkdir -p "$T"; cp -r app/dist/. "$T"/
grep -ho '__webpack_require__.u=[^;]*' "$T/static/js/"*_worker*.js        # BEFORE
T="$T" node -e "const m=require('./scripts/fix-index-hashcode'); m.fixIndexHashcode(process.env.T, 3274)"
grep -ho '__webpack_require__.u=[^;]*' "$T/static/js/"*_worker*.js        # AFTER 必须全部为新 hash
```

2. 门禁在真实 dist 上跑 `MISSING_REFERENCES: 0`（且门禁有一份「喂它解析不了的形态必须 throw」的用例）。
3. 反作弊：实现源码 grep 具体 chunk 名 = 0 命中（不许硬编码某个 chunk 名绕过）。
4. 本地 `dist` 可能就是**事故污染产物** —— 想要「干净基线」需重新 webpack 构建，别拿污染 dist 当 baseline，也别放宽门禁让它变绿。

### 疫苗口径：RED 只有少数用例失败是正常的

新增 9 条 scenario 时，**可能只有 2 条**会因旧实现失败（无引号键 + 悬空抛错），其余 7 条是「旧实现本来就能过」的**防回归**（单引号 / 连字符 / 常量后缀 / 完整文件名 / 幂等 / 无硬编码）。

→ 报告必须标明哪几条覆盖本次 bug、哪几条只是防回归，**不得**拿总数声称「覆盖了本次 bug」。

### 同族实例（形态不同，根源同一层）

| 症状 | 根因层 |
|---|---|
| worker `u` map 引用不存在文件 | 改写整段缺失（首次加字典分支 → 引入引号假设） |
| 线上全量 `Unexpected token '<'` | 跨发布 CDN 缓存窗口 + 产物陈旧（见 `webpack-worker-chunk-loading` 变体 B） |
| worker `u` map 引用已改名文件（`pathfinding_index_js:"d56b6211"`） | 引号假设（无引号键漏改） |

## 判据

- 真实产物干跑：改名后每个 worker 的 `u` 字典项都指向本次新 hash，且目标文件真实存在。
- 门禁在干净构建上 `MISSING_REFERENCES: 0`；喂进解析不了的形态时门禁 **throw / 非 0 退出**。
- 必测六种键形态都有用例覆盖，且报告区分「本次修复需要 RED 的用例」与「防回归用例」。
- 改写实现源码里不出现具体 chunk 名（反作弊检查 0 命中）。

## 常见坑

- **正则假定键名带引号** → 合法标识符键被 terser 去掉引号，漏改一半；按形态无关解析。
- **枚举形态逐个补分支** → 一定漏下一种；用「键 = 引号组或标识符组」的统一规则。
- **门禁复用改写的正则** → 两边同时解析不到，报 0 缺失假绿。
- **后缀校验用 `endsWith('.<hash>.js')`** → 改名后全部共享新 hash，判定退化成「存在任一即通过」。
- **全局 `split/join` 替换 hash** → 误改共享 contenthash 的无关文件或业务字符串，且能逃过自家门。
- **把污染 dist 当基线** → 事故产物里本来就不自洽；重新构建再验。
- **拿扩大后的用例总数宣称覆盖了本次 bug** → 多数是防回归，只有真正在旧实现上 RED 的才覆盖。

## 相关

- `webpack-worker-chunk-loading`：worker chunk hash 失配与全量 fallback 变体
- `dist-artifact-staleness`：产物陈旧
- `webpack-release-bundle-tuning`：发布档与体积门禁
