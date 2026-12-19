---
name: cloudbase-function-deploy-pitfalls
description: Use when 部署 CloudBase 云函数。给按序执行的部署清单、五类实测坑（CLS 创建 / --dir / 环境变量覆盖 / 代理 / 无日志）与上线后的真实验收判据。
license: MIT
tags: [cloudbase, deploy, tcb-cli, pitfalls, checklist]
---

# CloudBase 云函数部署踩坑与清单

面向用 `cloudbase` / `tcb` CLI（2.x）部署云函数的场景。这里的坑都是 CLI 与服务端行为，不是某项目特有。

## 何时用

- 第一次把云函数部署上线，或换环境后重新部署。
- 部署报 CLS 配置错误、`Entryfile did not find`、`socket hang up`。
- 部署显示成功但功能不生效、凭据丢了、日志看不到。
- 要判断「代码到底有没有上线」。

## 怎么用

### 部署前先做两件事

```bash
unset HTTPS_PROXY HTTP_PROXY https_proxy http_proxy   # 代理会让云 API 报 socket hang up
cloudbase login                                      # 看实际输出，别只看 auth.json 的过期时间
```

### 坑 1：新建函数必踩 CLS 配置（最费时的一条）

现象（按出现顺序演进）：

```text
AuthFailure.UnauthorizedOperation ... cls:DescribeTopics ... has no permission   # 账号缺日志服务权限
[InvalidParameter.Cls] ClsLogSetId & ClsTopicId not matched                      # 补权限后
[BadCmqMsgError] Get UserErrors in Request, failed to write meta.
```

关键辨别：**更新/部署已有函数完全正常**，只有**创建新函数**才踩。所以「以前能建、现在不能建」不是环境坏了，而是环境里存的日志配置中途失效了。

根因：CLI 创建路径取 `currentEnv.customLogServices[0]` 的日志集与主题 ID 传给 SCF 绑定；这对 ID 已失效，且 `customLogServices` 非空就不会回退到正常的 `logServices[0]`。CLI 没有参数可覆盖（`deploy --help` 里没有任何日志相关选项）。

正解 = 复制一个已存在的健康函数（继承它正常的日志配置）再覆盖代码：

```bash
tcb fn delete <new-fn> -e <envId>    # 失败创建会残留同名函数（状态=创建失败），copy 前必须先删
tcb fn copy <healthy-fn> <new-fn> -e <envId>
tcb fn deploy <new-fn> --dir functions/<new-fn> -e <envId> --force
```

备选（成本更高）：控制台清掉环境的「自定义日志服务」配置（清空后 CLI 自动走 fallback），或控制台上传 zip。

copy 的附带代价：runtime 会一并继承。之后想用 `deploy` 改成更高版本会被服务端直接拒：

```text
[UpdateFunctionConfiguration] 函数Runtime不支持修改（Nodejs10.15），请修正后再试。
```

于是只能 `tcb fn code update` 只换代码（不碰 config），runtime 停在旧版。部署前先确认代码没用旧版不支持的语法：

```bash
grep -nE "\?\.|\?\?|Object\.fromEntries|\.flatMap|Promise\.allSettled|\.at\(" <fn>/index.js
```

本地 `node --check` 不算判据（本机 Node 比云函数新）。要真升级只能删函数重建（又回到 CLS 坑）或在控制台改。

### 坑 2：`--dir` 要指到函数目录本身

- `--dir cloudfunctions`（父目录）→ `ResourceNotFound.Entryfile Error: entryFile did not find in code or layers`（把整包打了，根目录没有 index.js）。
- CLI 默认找 `<cwd>/functions/<name>`；仓库用别的目录名存放时**必须显式传 `--dir <dir>/<name>`**。
- 同一个函数可能在仓内有**多份副本**（包内 `functions/<name>`、根级 `functions/<name>`、历史目录）。改完逐份算哈希，判据 = **所有副本哈希相同** + 全仓 `grep <旧特征串>` 为 0。只查一份会假绿。

```bash
sha256sum $(find <repo> -path '*<name>/index.js' -not -path '*/node_modules/*')
```

### 坑 3：`tcb fn deploy` 会整体覆盖云端环境变量

deploy 用 `cloudbaserc.json` 的 `envVariables` 整体覆盖云端配置。手工配在控制台的敏感变量（SMTP 授权码、API Key）会消失：实测一次部署后 env 从 10 个变 8 个，两个邮件凭据丢失 → 功能变 `missing_credentials` 静默不发。

做法 A（首选）：**只想换代码就别用 deploy**。`tcb fn deploy --help` 里没有 `--envVariables`，env 只能来自 cloudbaserc，所以「只带这几个变量」是做不到的：

```bash
tcb fn code update <name> -e <envId>      # 只换代码、完全不碰 env
```

要改某个 env，用 manager SDK 直接改云端配置（不改仓库任何文件，没有「忘恢复」的风险）：

```js
const CloudBase = require('@cloudbase/manager-node');
const app = new CloudBase({ ...credsFromEnv(), envId: process.env.TCB_ENV });
await app.functions.updateFunctionConfig({
  name: '<fn>',
  envVariables: { ...allExisting, NEW_KEY: value },   // 整体替换：只留想要的，旧敏感项会没
});
```

- `envVariables` 是**整体替换**，正好用来「清掉旧变量并注入新的」，一次到位。
- 只想「加一个变量」也必须先读全量旧值再合并写回：`tcb fn detail <name> -e <envId> | grep 环境变量` 会明文列出现有变量，只传新变量 = 同一次调用把旧的冲掉（现象是「部署全绿、登录直接失效」）。合并逻辑写成一次性脚本跑，禁手工誊抄。
- 别用 `getFunctionDetail()` 的返回核对 env（字段名容易读错）→ 核对一律 `tcb fn detail <name> | grep 环境变量`。
- 免费信号：新代码要求的 env 还没注入时，invoke 会返回该函数自定义的配置类错误（如 `{"kind":"config","code":"MISSING_API_KEY"}`）——这就是「新代码已上线」的正确中间态，用它确认 `code update` 生效，再去注 env。

做法 B（回退，只在 A 不可用时）：临时写进 `cloudbaserc.json` → `tcb fn config update` → **finally 恢复原文件**。

```js
const original = fs.readFileSync(CFG, 'utf8');
const cfg = JSON.parse(original);
cfg.functions.find((f) => f.name === '<fn>').envVariables.<SECRET_ENV> = secret;
const cleanEnv = { ...process.env };
['HTTPS_PROXY', 'HTTP_PROXY', 'https_proxy', 'http_proxy'].forEach((k) => delete cleanEnv[k]);
try {
  fs.writeFileSync(CFG, JSON.stringify(cfg, null, 2) + '\n', 'utf8');
  execSync(`tcb fn config update <fn> -e ${ENV} 2>&1`, { cwd: PKG_DIR, encoding: 'utf8', env: cleanEnv });
} finally {
  fs.writeFileSync(CFG, original, 'utf8');   // 必须恢复
}
```

部署后三条全过才算好：

1. `tcb fn detail <name> -e <envId> | grep 环境变量` → 数个数且能 grep 到敏感变量名。
2. `git status --short` → 干净（cloudbaserc 已恢复）。
3. `grep -c <凭据值> <cloudbaserc 路径>` → 0。

### 坑 4：代理导致 `socket hang up`

```text
FetchError: request to https://scf.tencentcloudapi.com/ failed, reason: socket hang up
```

本机代理接管了云 API；腾讯云 API 国内直连更快 → 命令前 `unset HTTPS_PROXY HTTP_PROXY https_proxy http_proxy`。

### 坑 5：`tcb fn log` 不可用时的替代验证

```text
InvalidParameter: 当前版本不支持更多日志检索，请升级到最新版开发者工具
```

替代验证：

- `tcb fn invoke <name> --params '...'` 同时打印返回体与调用日志（START/END/Duration/MemUsage + 你的 console 输出），足够冒烟。
- 或直接查业务集合（看 `status` / 条数变化）。

推论：**定时器是否真按点触发，CLI 证明不了**。

- `tcb fn log 2>&1 | grep ...` 得到空输出时，**空输出 = CLI 报错被 grep 吞掉，不是触发失败**（先把 stderr 一起打出来看）。
- 只能分层取证：

| 想证明 | 判据 |
|---|---|
| 触发器已注册 + cron 对 | `tcb fn detail <name> -e <env> \| grep -A3 触发器` 读出 cron 表达式 |
| 分支逻辑对 | `tcb fn invoke <name> --params '{"mode":"<手动入口>"}'` 返回体含自己的业务字段 |
| 真的按点触发 | CLI 无解 → 控制台函数日志，或等真实副作用出现；如实说「这层只能这么验」 |

- 顺手一条：`code update` 前后 `tcb fn detail | grep 环境变量` 个数必须相等（如 14→14）。个数掉了就是坑 3 又发生了一次，比逐个 grep 敏感项更快。

### 坑 6：`code update` 成功 ≠ 函数能跑 —— 四个隐形前提

CLI 返回 `✔ 函数代码更新成功！` 只代表代码包上传成功，函数可能一调就挂：

| # | 隐形前提 | 违反时的报错 | 修法 |
|---|---|---|---|
| 1 | 代码目录是 `<cwd>/functions/<name>`，`code update` 没有 `--dir` | `函数代码打包失败：路径不存在：…\functions\<name>` | 临时 `cp -r <dir>/<name> functions/<name>` → 部署 → 删副本（别入库） |
| 2 | `code update` 不装依赖（`deploy` 才装） | `Cannot find module '@cloudbase/node-sdk'` | 部署前 `npm install --production --no-audit --no-fund`，连 `node_modules` 一起传，传完删掉；`package-lock.json` 也别入库 |
| 3 | runtime 可能是旧版 → 不支持 `?.` / `??` / `.flatMap` / `.at()` | `SyntaxError: Unexpected token .`（整个函数起不来） | 部署前 `tcb fn detail \| grep 运行环境`；再 grep 新语法；本地 `node --check` 不算判据 |
| 4 | `tcb.init` 必须用 `tcb.SYMBOL_CURRENT_ENV`（运行时没有 env id 环境变量） | `Environment not found, there is no default environment exists` | `tcb.init({ env: tcb.SYMBOL_CURRENT_ENV })`，照抄同包其它函数的写法 |

无副作用的 invoke 探针（每修一个坑都要重跑）：

```bash
# 删类函数：传一个不可能存在的 id → 期望 {ok:true,deleted:0}
tcb fn invoke <name> --params '{"action":"deleteByPost","postId":"__probe_nonexistent__"}' -e <envId>
# 通用：传未知 action → 期望走默认分支而非崩
```

判据 = 返回体里**有你自己的字段**。`errorCode:-1` / `Cannot find module` / `Environment not found` / `SyntaxError` 全部 = 没上线成功。

### 坑 7：修改代码后要配套重建前端

只部署云函数不重建前端 → 线上仍跑旧 bundle，表现「站内功能正常、云函数零调用」。

判据：`grep <新符号> dist/js/main.<hash>.js`；旧 `dist/` 时间戳早于 `src/` 修改时间即陈旧产物。

## 判据

- 部署成功的判据不是 CLI 的 ✔，而是**无副作用 invoke 返回你的业务字段**。
- 环境变量判据 = `tcb fn detail | grep 环境变量` 的个数在部署前后相等，且能 grep 到敏感变量名。
- 上传判据 = 线上 bundle 哈希/字节数与本地构建一致（比 grep 标识符硬）。
- 仓库判据 = `git status` 干净 + 凭据值 grep 为 0 + 临时副本 / `node_modules` / 锁文件已清。

## 完整部署 checklist

1. `cloudbase login` 看实际输出（别只看 auth.json 的过期时间，刷新会在后台续期）。
2. `unset HTTPS_PROXY HTTP_PROXY https_proxy http_proxy`。
3. 新函数：`tcb fn delete`（清残留）→ `tcb fn copy <已有健康函数> <新函数>` → `tcb fn deploy --dir <dir>/<新函数> --force`。
4. 已有函数：`tcb fn code update <name> -e <envId>`；报「路径不存在」按坑 6-1 临时复制；有依赖按坑 6-2 连 `node_modules` 一起传。
5. 补敏感环境变量（坑 3 的合并脚本）→ `tcb fn detail` 核对个数。
6. 前端有改动 → 构建 + 上传，校验线上产物哈希。
7. 冒烟：`tcb fn invoke` 打无副作用参数；每修一个坑都重新 invoke，CLI ✔ 不算数。
8. `git status` 干净 + 凭据 grep = 0 + 临时副本已清。

## 常见坑

| 现象 | 原因 | 做法 |
|---|---|---|
| 创建函数报 CLS 不匹配 | 环境存的日志配置失效 | 复制健康函数再部署 |
| 部署后 env 少了两个 | deploy 整体覆盖 envVariables | 用 `code update` 换代码，env 单独写 |
| `socket hang up` | 代理 | 先 unset 代理 |
| `Cannot find module` | `code update` 不装依赖 | 连 `node_modules` 一起传 |
| `Environment not found` | 没用 `SYMBOL_CURRENT_ENV` | 改用运行时内置常量 |
| 部署成功但功能不变 | 前端没重建 | 重建并校验产物哈希 |
| 定时任务好像没跑 | `tcb fn log` 不支持，被 grep 吞了报错 | 分层取证，别把 invoke 成功当定时器已验证 |

## 相关

- 云函数运维全套（CLS、runtime、node-sdk 读写契约、可观测性）：[cloudbase-cloud-function-ops](../cloudbase-cloud-function-ops/SKILL.md)
- 发布后线上资源异常：[cloudbase-hosting-artifact-diagnostics](../cloudbase-hosting-artifact-diagnostics/SKILL.md)
