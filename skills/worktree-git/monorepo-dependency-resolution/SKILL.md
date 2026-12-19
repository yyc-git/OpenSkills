---
name: monorepo-dependency-resolution
description: Use when yarn v1 monorepo 里报 Cannot find module、版本冲突或 junction 解析到别处。按报错形态分诊到具体一类，先定性环境层还是代码层。
license: MIT
tags: [monorepo, yarn, node-resolution, junction]
---

# Yarn v1 Monorepo 依赖解析排障

适用范围：yarn v1 workspaces（hoisting + 嵌套 `node_modules`）的 monorepo，以及用目录链接（junction / symlink）共享依赖的 worktree。核心是先分清「环境层」还是「代码层」：**报错路径指到别处 = 环境层，指到当前工作区 = 代码层**。

## 何时用

- `Cannot find module` 指向 `pkgs/<pkg>/node_modules/...` 或 `.bin` 链接坏掉。
- 代码改了、测试/类型检查全绿，但浏览器或运行结果还是旧行为。
- 同一个包在根 `node_modules` 里有，某个 workspace 却解析不到。
- 新增 workspace 包（把模块抽成独立包）后消费者报找不到；或 tsc 报「两个同名类型互不兼容」。
- 某个包缺一个依赖，而全仓 install 过不去（registry 不可达 / peer 冲突）。

## 怎么用

先按报错形态定位到下面一类，再动手。

### 1. `.bin` 链接指向错包

现象：`yarn <script>` 报 `Cannot find module '<repo>/pkgs/<别的包>/node_modules/<dep>/bin/<file>.js'`。

根因：yarn v1 hoisting 生成 `.bin/*.cmd` 时，把 wrapper 指向了第一个声明该依赖的包，而不是根 `node_modules`。

```powershell
Get-Content "node_modules\.bin\tsc.cmd" -Raw
# 正确：指向 %~dp0\..\..\node_modules\typescript\bin\tsc
# 错误：指向 %~dp0\..\..\pkgs\<pkg>\node_modules\typescript\bin\tsc
```

修法：根 `package.json` 加 `postinstall: node scripts/fix-bin-links.mjs`（见 `yarn-workspace-bin-links`）。

### 2. `.bin` shim 悬空（包内 `.bin` 指向不存在的本地目录）

现象：`yarn <script>` 报 `Cannot find module '<包内路径>/.bin/../<包名>/src/bin/<file>.js'`，而根 `node_modules/<包名>` 完好。shim 里写的是 `$basedir/../<包名>/...`，但该包已被 hoist 到根。

- **全仓扫一遍再修**（只修点名处，下一个包立刻复现）：遍历 `pkgs/*/node_modules/.bin/*`，解析 `$basedir/../<pkg>/...` 目标，目标不存在且根 `node_modules/<pkg>` 存在 → 在包内建到根副本的 junction。
- 验证：裸跑报错的那条 `yarn <script>`（不带任何覆盖参数），无 `Cannot find module`。
- 不要改用 `npx <tool>` 绕过：npx 起的默认配置常与包内脚本不同（见 §9）。

### 3. 版本混合导致缺文件

现象：`Module not found: Package path ./lib/js/curry.js is exported from package ... but no valid target file`。

根因：多个工作区依赖同一包的不同 major 版本，hoist 把高版本放根，低版本包的产物引用旧路径。

步骤：扫全各 `package.json` 的版本 → 统一到兼容版本 → 删旧版本本地副本（`pkgs/<pkg>/node_modules/<dep>`）→ `yarn install --force` → 重编译受影响项目。

### 4. 工具链大版本迁移（以 rescript 10→12 为例）

已知 breaking changes：`-bs-super-errors` 选项移除；`%bs.raw` → `%raw`；`j` 模板字面量 → 标准模板字符串；`Js.log` → `Console.log`；`bs-dependencies` → `dependencies`；`bsc-flags` → `compiler-flags`。

```javascript
// 批量删除已移除的编译选项（先备份，再跑）
const fs = require('fs');
for (const f of ['pkgs/*/bsconfig.json', 'pkgs/*/rescript.json']) {
  // 实际遍历用 glob/fs.readdirSync 展开，这里示意单文件处理
  const p = JSON.parse(fs.readFileSync(f, 'utf8'));
  if (p['bsc-flags']) p['bsc-flags'] = p['bsc-flags'].filter((x) => x !== '-bs-super-errors');
  fs.writeFileSync(f, JSON.stringify(p, null, '\t') + '\n');
}
```

### 5. webpack 解析到错误版本

现象：打包器从根 `node_modules` 拿到错版本。修法：在 `resolve.modules` 里显式加入该依赖所在目录；注意同一配置对象里重复的 `modules` key 会被后者覆盖。

### 6. junction 指向错误位置（「全绿但跑的是旧代码」）

现象：`node_modules/<workspace 包>` 是 junction 指向别的 wt / 旧检出，于是打包器编译的是旧副本。

```powershell
(Get-Item '<repo>\node_modules\<pkg>').Target      # 期望 <repo>\pkgs\<pkg>
```

修法：`cmd /c rmdir` 只删链接，再 `New-Item -ItemType Junction` 指回本仓。

### 7. 新增 workspace 包没有链接

现象：把模块抽成新包后，消费者报 `Cannot find module '<newpkg>'`，根 `node_modules/<newpkg>` 不存在。根因：yarn v1 的包链接是 **install 时生成**的；wt 的 `node_modules` 共享主仓已装好的链接，新包天然没有。

两条路：

| 路径 | 手段 |
|---|---|
| 软链为唯一真相（推荐） | 根 `node_modules/<newpkg>` 建 junction → `pkgs/<newpkg>`（会写 `node_modules` = 影响全仓，先确认） |
| 三线映射（轻量） | TS：消费者 `tsconfig.json` 的 `paths` + `include`；打包器：`resolve.alias`；jest：`moduleNameMapper` |

- 验证：`tsc --noEmit` EXIT 0 **且零输出**；`Test-Path node_modules/<newpkg>`。
- 抽包前先问清依赖边界是**黑名单还是白名单**（「可以依赖 A 和 B」多半是举例不是枚举）。
- **barrel 连带加载陷阱**：新包 `src/index.ts` 同时导出 UI 组件与纯逻辑时，宿主任何 `from "<newpkg>"` 都会把样式/TSX 拉进来。宿主 tsc 绿 + 包内测试绿都证明不了安全（咬的是宿主测试环境）。纯逻辑消费点走具体子路径，或给新包加纯逻辑子入口。
- 解析验证用轻量手段：`tsc --noEmit`、挑 1 个间接 import 到新包的既有 suite、一个最小打包器探针；别拿全量构建当门禁。
- 若确实要跑 install：两个 actor 不要抢 `node_modules`（install 重写依赖树时另一个还在跑 tsc = flaky）→ 先建骨架并完成代码，再由一方跑 install，跑完验 `Test-Path node_modules/<newpkg>`。

### 8. tsc 报「两个同名类型互不兼容」（wt 双份源码）

现象：错误串里同时出现两个不同根路径的同名类型：

```text
Argument of type 'import("<wt>/pkgs/<pkg>/src/StateType").state'
  is not assignable to parameter of type 'import("<repo>/pkgs/<pkg>/src/StateType").state'.
```

根因：同一份源文件被解析成两个模块实例（wt 一份 + 主仓一份），TS 视为不同名义类型。

- 判据（10 秒）：错误里同时出现两个根路径 + **本次改动的文件 0 命中** = 环境伪影。
- wt 内门禁判据是「本次改动文件 0 命中」，**不是**「总错误数 = 0」。
- 合回主分支后再跑一次，那时才要求零新增。
- ❌ 不要为消这几条改 import 路径或加 `as any`（给伪影打补丁）。

### 9. 只缺一个包：registry 不可达

先定性（别反复重试 install）：

```bash
curl -s -o /dev/null -w "npmjs=%{http_code} " --max-time 8 https://registry.npmjs.org/<pkg>
curl -s -o /dev/null -w "mirror=%{http_code}\n" --max-time 8 https://registry.npmmirror.com/<pkg>
# 000 = 该 registry 不可达 → 走镜像 tarball 单包补
```

```bash
# ① 元数据：版本 + 自带 dependencies（后面要逐条核）
curl -s --max-time 15 https://registry.npmmirror.com/<pkg>/<ver> \
  | node -e "let d='';process.stdin.on('data',c=>d+=c).on('end',()=>{const j=JSON.parse(d);console.log(j.dependencies||{});console.log(j.dist.tarball)})"
# ② tarball 解到 node_modules（Windows 路径必须 --force-local）
D="$LOCALAPPDATA/Temp/pkg"; mkdir -p "$D"
curl -fSL --max-time 90 "https://registry.npmmirror.com/<pkg>/-/<pkg>-<ver>.tgz" -o "$D/p.tgz"
tar --force-local -xzf "$D/p.tgz" -C "$D"
rm -rf node_modules/<pkg> && cp -r "$D/package" node_modules/<pkg>
# ③ 验：版本可 require + main 入口真的在
node -e "const p=require('./node_modules/<pkg>/package.json');console.log(p.version,p.main)"
```

- 不要为装一个包跑全仓 install（会重解析整棵树，还可能顺手改别人的版本）。
- `package.json` 仍要声明版本区间；手动解压不会写 lock，交付说明里注明「需在可联网环境跑一次 install 固化」。
- 包自带的 dependencies 要逐条核仓内现有版本，并用真构建验证（不兼容表现为 build 期找不到模块）。

### 10. jest 整包 `Test suite failed to run`（ESM 解析）

现象：wt 里某 config 下两个 suite 全失败，原因是某个传递依赖按 browser 条件解析到 ESM（`Unexpected token 'export'`）；主仓或别的 config 正常。

修法（纯测试配置）：在该 jest config 里加

```json
"testEnvironmentOptions": { "customExportConditions": ["node", "node-addons"] }
```

先 `git grep customExportConditions <现有 config>` 抄仓内一致写法，加完重跑整包。

### 11. 包默认端口与约定相反

现象：裸 `yarn <dev-server 脚本>` 起在错端口，另一个组件「跳错服务」。

```bash
grep -rn "localhost:80" pkgs/*/src | grep -i "url\|dev"   # ① 消费方常量 = 约定
grep -rn "port:" pkgs/*/webpack.config.devserver.js       # ② 各包默认值
# ③ 对不上 = 默认值写反 → 改默认值（不是教人记着加 --port）
```

文档里标「需 `--port` 绕过」的坑 = 待根治项：绕过方案落地时同步改默认值并回写文档。

### 12. ReScript 包的 `lib/js` 被 ignore

现象：wt 里 `import` 某个 ReScript 包报找不到（`main = lib/js/...` 被 ignore，新 wt 只有源码）；或跑完 build 后 `git status` 多出上百个 tracked 的 `lib/bs/**`。

```bash
cd <wt>/pkgs/<pkg> && ./node_modules/.bin/rescript build    # ① 在包内跑（根 .bin 常无 rescript）
ls lib/js/src | head                                        # ② 产物已生成
node -e "const m=require('<pkg>');console.log(Object.keys(m).slice(0,3))"   # ③ 真调一次入口
git checkout -- pkgs && git status --short | grep -v 'demos/'               # ④ 还原 tracked 构建产物
```

- 解析可能落到主仓副本（wt 的 `node_modules` 共享主仓）→「wt 里能 import」不代表 wt 包构建过，看 `require.resolve`。
- 别人/新 wt 同样会缺 → brief 里写清「require 报找不到时先在包内 build」。

## 判据

- 环境层还是代码层的判定：**报错里的路径**指向当前工作区 = 真错；指向另一份检出 = 假错。
- `.bin` / 解析修复：裸跑报错的那条命令，无 `Cannot find module`，输出成功字样。
- 类型检查：`tsc --noEmit` EXIT 0 且零输出（或被证实为双份副本伪影，且本次改动文件 0 命中）。
- 新包解析：`Test-Path node_modules/<newpkg>` 或三线映射下消费者类型检查零新增。
- 单包补装：`node -e "require('<pkg>/package.json').version"` 打印期望版本，main 入口文件存在。

## 常见坑

- **只修点名的那一个 shim / 那个包** → 同类下一处立刻复现 → 全仓扫一遍。
- **用 `npx <tool>` 绕过坏 shim** → 默认端口/配置不一致，埋第二个坑 → 修 shim 或修链。
- **`tar -xzf C:\...` 在 git-bash 下报 `Cannot connect to C:`** → 加 `--force-local` 或传正斜杠路径。
- **为消双份类型假错改 import / 加 `as any`** → 伪影不是代码问题，合回主分支才要求零新增。
- **为绕开 jest 报错改 jest config**（放宽 transform / 关 diagnostics）→ 拿测试迁就环境 → 先补该包级 `node_modules` junction。
- **打包器配置写了两处相同 `modules` key** → 后者覆盖前者 → 直接改那一个。
- **想绕开 `--port` 的文档一直留在库** → 下个人照旧绕 → 改默认值并更新文档。
- **抽包把「举例」当「白名单」** → 一半注入白做 → 反问「枚举还是举例」。

## 相关

- `.bin` 链接专项：[yarn-workspace-bin-links](../yarn-workspace-bin-links/SKILL.md)
- worktree 依赖共享：[git-worktree-junction](../git-worktree-junction/SKILL.md)
- 体积诊断：[node-modules-optimization](../node-modules-optimization/SKILL.md)
