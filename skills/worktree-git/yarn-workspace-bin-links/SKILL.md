---
name: yarn-workspace-bin-links
description: Use when yarn v1 workspace 的 .bin 链接指向错包，运行脚本报 Cannot find module。先扫全 .bin、再建链接或改 shim，两种 shell 都实测。
license: MIT
tags: [yarn, workspace, bin-links, monorepo]
---

# Yarn workspace `.bin` 链接修复

触发：执行 `yarn <script>` 或 `./node_modules/.bin/<tool>` 时报 `Cannot find module '<repo>/pkgs/<pkg>/node_modules/<dep>/bin/...'`，路径指向某个 workspace 包而不是根 `node_modules`。

## 何时用

- `yarn <dev-server / watch / test>` 报找不到 `webpack-dev-server` / `typescript/bin/tsc` / `jest-cli`。
- `.bin` 下的命令指向 `pkgs/*/node_modules`，或指向一个不存在的路径。
- worktree 用目录链接共享主仓依赖后，测试工具链报 `Invalid transformer module`、`Test suite failed to run`。
- 有人为装一个包在仓库根跑过 `npm install`，之后 `.bin` 全坏。

## 怎么用

### 1. 诊断：全仓扫 `.bin`

```powershell
# 根 .bin：有没有指向 pkgs/*/node_modules 的 shim
Get-ChildItem "node_modules\.bin\*.cmd" | ForEach-Object {
  $c = Get-Content $_.FullName -Raw
  if ($c -match 'pkgs\\[^\\]+\\node_modules') { Write-Host "BROKEN: $($_.Name)" }
}
```

```bash
# 包内 .bin：解析 $basedir/../<pkg>/... 的目标是否真实存在
#   ../../../../node_modules/<pkg> 是正确形态，别误判
for f in pkgs/*/node_modules/.bin/*; do
  t=$(grep -o '\$basedir/\.\./[A-Za-z0-9@._/-]*' "$f" 2>/dev/null | head -1 | sed 's#\$basedir/\.\./##')
  [ -n "$t" ] && [ ! -e "pkgs/$(basename $(dirname $(dirname "$f")))/node_modules/$t" ] && echo "DANGLING $f -> $t"
done
```

### 2. 根因

yarn v1 workspace hoisting 在多个包共享同一依赖时，`.bin/*.cmd` 与无扩展名 shell shim 里的路径可能指向**第一个声明该依赖的包**的 `node_modules`，而不是根 `node_modules`；或者 shim 写死 `$basedir/../<依赖>/...`，而该依赖已被 hoist 到根，包内没有这个目录 → shim 悬空。

### 3. 修法：优先建链接，别手改 shim

手改 shim 下次 install 又被覆盖；建一个到根副本的链接，原 shim 就地复活。

```bash
# ① 先扫全（只修报错那一处 = 下一个包立刻复现）
# ② 在包内 node_modules 里建到根副本的 junction
powershell -NoProfile -Command "if (-not (Test-Path '<repo>/pkgs/<pkg>/node_modules/<dep>')) { New-Item -ItemType Junction -Path '<repo>/pkgs/<pkg>/node_modules/<dep>' -Target '<repo>/node_modules/<dep>' | Out-Null }"
# ③ 判据：ls <子包>/node_modules/<dep>/<shim 里写死的那个入口文件> 存在
```

- **一次把命中的包全建齐**（例如 `cross-env` + `semver` 同时命中），不要修一个跑一次。
- **两种 shim 都要实测**（Windows 下 yarn 走 `.cmd`，git-bash 手跑走无扩展名 sh，只测一种会假绿）：

```bash
./node_modules/.bin/<tool> --version
powershell -NoProfile -Command "& '.\node_modules\.bin\<tool>.cmd' --version"
```

### 4. 一劳永逸：postinstall 自动修

根 `package.json`：

```json
"scripts": { "postinstall": "node scripts/fix-bin-links.mjs" }
```

脚本逻辑：扫 `node_modules/.bin/*.cmd` 与无扩展名 shim → 匹配 `pkgs\<pkg>\node_modules\<dep>\bin\` 或 `$basedir/../<dep>/...` → 若根 `node_modules/<dep>` 存在则改写相对路径为指向根（或直接建链接）→ 支持嵌套依赖（`pkgs/<pkg>/node_modules/<nested>/node_modules/<dep>`）。

### 5. worktree 变体：两层叠加故障

用根 junction 共享主仓 `node_modules` 时，`.bin` 问题常以两层叠加出现：

1. **shim 指向坏路径**：wt 里 `yarn test` 报 `Cannot find module '<wt>/pkgs/<别的包>/node_modules/jest-cli/bin/jest.js'` —— shim 从主仓过来，写死的相对路径按当初 hoisting 的那个包解析，wt 里该嵌套结构不同 → 同上诊断与修法。
2. **同族工具版本混装**：根 `jest-cli@25`（hoisted）+ 嵌套 `jest-environment-jsdom@29` → 整套崩在 `TypeError: Cannot read properties of undefined (reading 'testEnvironmentOptions')`；`@types/jest` 双版本 → 报不存在的类型方法。**这类「类型错」其实是环境版本错**：补嵌套副本对齐主仓布局，不改测试迁就。
3. 绕行：不用 `.bin` shim，用 `createRequire` 直指一个版本确定的 `jest-cli`，config 里 runner / transform / environment 全写绝对路径；临时 runner 留在 `<scratch>/` 里（复跑验收要同一把尺）。
4. 根治是把 wt 的 `node_modules` 结构修对（实体目录 + 逐项 junction，见 `git-worktree-junction`）。

### 6. 反模式：`npm install` 污染

在 yarn workspace 仓的根跑 `npm install <pkg>` 会按 npm 的嵌套布局重写 `.bin` shim，产生畸形路径 `node_modules/<包名>/node_modules/<dep>/...`（不是 `pkgs/*/node_modules` 形态，但同根因），并可能报 `ERESOLVE` peer 冲突。

**铁律**：yarn workspace 仓里不要跑 `npm install`（哪怕只为加一个包）。加依赖用 yarn，或只往 `package.json` 写版本号。

### 7. registry 不可达时只补单包（不碰依赖图）

`yarn install` 全仓必挂、`npm install` 又会污染，只差一个包时直接取 tarball 解包落盘：

```bash
curl -sL "https://registry.npmmirror.com/<pkg>/<ver>" | node -e "let d='';process.stdin.on('data',c=>d+=c).on('end',()=>{const j=JSON.parse(d);console.log(j.dist.tarball)})"
curl -fSL "https://registry.npmmirror.com/<pkg>/-/<pkg>-<ver>.tgz" -o "$LOCALAPPDATA/Temp/<pkg>.tgz"
tar --force-local -xzf "$LOCALAPPDATA/Temp/<pkg>.tgz" -C "$LOCALAPPDATA/Temp"
rm -rf <repo>/node_modules/<pkg> && cp -r "$LOCALAPPDATA/Temp/package" <repo>/node_modules/<pkg>
node -e "console.log(require('<pkg>/package.json').version)"
```

- `tar -xzf C:\...` 在 git-bash 下会把 `C:` 当远程主机 → 必须 `--force-local` 或用正斜杠 / `$LOCALAPPDATA`。
- 装完核该包自带的 dependencies 是否在仓里已有；打包时要验证（不兼容在 build 期才炸）。

## 判据

- 诊断扫描：`BROKEN` / `DANGLING` 列表为空（或全部已修）。
- 实测：裸跑报错的那条 `yarn <script>` 无 `Cannot find module`，并打印构建成功字样。
- 两种 shell 都过：`.bin/<tool>`（sh）与 `.bin/<tool>.cmd`（cmd）各跑一次都成功。
- postinstall：删掉 `node_modules/.bin` 后重装一次，扫描仍为 0。
- worktree 变体：`node -e "require.resolve('ts-jest',{paths:['<wt>/pkgs/<app>']})"` 落在期望版本，suite 打印字面 `Tests: N passed`。

## 常见坑

- **只修报错点名的那一个包** → 下一个包立刻复现 → 先全仓扫。
- **手改 `.cmd` shim** → 下次 install 覆盖回去 → 建链接更符合 yarn 语义。
- **只测一种 shim** → 另一种仍然坏 → sh + cmd 都跑。
- **git-bash 里 `cmd //c "mklink /J ..."`** → 静默掉进 cmd 交互态，什么都没建 → 用 `powershell -NoProfile -Command "New-Item -ItemType Junction ..."`。
- **在 yarn workspace 根跑 `npm install`** → 重写 `.bin`，把原来好的 shim 一起弄坏 → 只用 yarn 加依赖。
- **把「类型错」当代码问题** → 实际是 `@types/*` 双版本 → 先对齐版本再跑。
- **`npx <tool>` 当默认入口** → 可能命中别的包嵌套的坏 `jest-cli`、或默认端口/配置不同 → 用包自己的 bin 或修复后的 shim。
- **绕过坏环境改 jest config**（关 diagnostics / 放宽 transform）→ 后来的读者以为配置本来如此 → 修环境。

## 相关

- 依赖解析总览：[monorepo-dependency-resolution](../monorepo-dependency-resolution/SKILL.md)
- worktree 依赖共享：[git-worktree-junction](../git-worktree-junction/SKILL.md)
