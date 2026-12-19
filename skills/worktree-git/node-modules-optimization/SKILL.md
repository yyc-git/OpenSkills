---
name: node-modules-optimization
description: Use when node_modules 太大、install 太慢或 worktree 建不起来。先实测体积构成，再按风险从低到高切三刀。
license: MIT
tags: [nodejs, monorepo, disk, worktree]
---

# node_modules 体积诊断与瘦身

触发：`node_modules` 几个 GB、`yarn install` 很慢、建 worktree 后必须重装依赖。核心纪律是**先实测再下结论**：用户（或你自己）对「谁占的空间最大」的直觉经常是错的。

## 何时用

- 磁盘吃紧，要弄清 `node_modules` 到底被什么占满。
- `yarn install` / `git worktree add` 之后装依赖很慢，想在 worktree 里免装。
- 有人报「主要是某个目录太大」，你要么证实要么证伪。
- 准备在 monorepo 里推广 worktree 共享依赖。

## 怎么用

### 1. 先量，别猜

用 Node 同步 `fs.statSync` 递归统计（秒级）；PowerShell 的 `Get-ChildItem -Recurse | Measure-Object Length -Sum` 在 7GB 的 `node_modules` 上会超时（实测 120s 被杀）。

```bash
# 附带脚本 scripts/measure-node_modules-size.cjs，三个子命令
node scripts/measure-node_modules-size.cjs top    <repo>/node_modules 15    # 根 node_modules 顶层目录体积排序
node scripts/measure-node_modules-size.cjs nested <repo> 15                # 各 workspace 的嵌套 node_modules 体积
node scripts/measure-node_modules-size.cjs tmp    <repo>/node_modules      # yarn 1 临时残留（.xxx-xxxxx 形态）总量
```

配合 `du -sh` 抽查几个可疑项；**先拿到表再讨论方案**。

### 2. 典型的构成（实测样例，量级供参照）

| 位置 | 量级 | 性质 |
|---|---|---|
| 某前端包 `node_modules/.cache` | 2.2 GB | 打包器编译缓存，**可删，下次编译自动重建** |
| 根 `node_modules` 的 `.xxx-xxxxx` 残留（数百个） | 600 MB | yarn 1 临时拷贝残留，可删 |
| `file:` 协议的外部依赖 | 700 MB | 整个外部目录被**拷贝**进 `node_modules` |
| 编译工具链双版本 / 残留（如 rescript 系） | 500 MB | 双版本共存 |
| 几百个 workspace 的嵌套 `node_modules` | 19 MB | 常被误当成大头，实测最小 |
| 各 workspace 的源码/资源 | 几百 MB | 不是依赖 |

- **install 慢的真正根因**：workspace 数量多、每个都要解析链接；`file:` 依赖整体拷贝；少数大包。
- **worktree 慢的根因**：`git worktree add` 不复制 `node_modules`，建完必须重新 install，同样开销再来一遍。

### 3. 三刀，按风险从低到高

**第一刀 — 删缓存与残留（零风险）**

```powershell
# 打包器/编译缓存，删了自动重建
Remove-Item "<repo>\<app>\node_modules\.cache" -Recurse -Force
# yarn 1 临时残留（.xxx-xxxxx 形态），删了不影响任何东西
Get-ChildItem "<repo>\node_modules" -Directory |
  Where-Object Name -match '^\..+-\w{6,}$' | Remove-Item -Recurse -Force
```

**第二刀 — worktree 免装：目录链接共享主仓依赖**

```powershell
New-Item -ItemType Junction -Path "<wt>\node_modules" -Target "<repo>\node_modules"
```

- 链接整棵共享；但只链根目录不够——workspace 包会解析回主仓源码（见 `git-worktree-junction` 的「实体目录 + 逐项 junction」）。
- worktree 分支若改了 `package.json` 需要新依赖：先解链再独立 install，或由主仓装完再共享。
- 别用 `ln -s` 建目录链接：git-bash 下对目录会退化成整棵复制（不报错，白占几 GB）。

**第三刀 — 治本**

- `file:../xxx` 外部依赖是整体拷贝：评估改成 workspace 引用，或拆小依赖面。
- 换包管理器（pnpm 的全局 store + hardlink；yarn 2+ 的 PnP）能显著降体积并让所有 worktree 共享。迁移有成本，先在一份克隆里验证构建/测试全绿再推广。

### 4. 汇报口径

先给「实测构成表」（位置/大小/性质），指出直觉偏差（如有），再按风险排序给三刀方案。删缓存类零风险可直接做；改链接方式、换包管理器这类影响面大的先确认。

## 判据

- 每一条「谁最大」的结论后面都有一行实测数字（脚本输出），不是印象。
- 删缓存后：再次构建成功，`node_modules` 体积按删除量下降；`git status` 无新增 dirty（缓存本应被 ignore）。
- worktree 免装后：wt 内 `node -e "require.resolve('three')"` 成功，且 `packages`-级解析指向 wt 自己（见 `git-worktree-junction`）。
- 第三刀：换工具链后全量构建 + 测试的失败集合与迁移前一致（只许变少）。

## 常见坑

- **信「主要组成是 X」** → 实际最小的那个被当大头 → 先跑测量脚本再讨论。
- **PowerShell 递归统计大目录** → 超时被杀 → 用 Node 脚本。
- **删 `.cache` 前犹豫** → 打包器/tsc 缓存删了自动重建，零风险。
- **建完 worktree 无脑重新 `yarn install`** → 几分钟到几十分钟重复劳动 → 用 junction 共享（配实体目录 + 逐项链接的形态）。
- **git-bash 里 `ln -s` 建目录软链** → 不报错但整棵复制 → 用 `New-Item -ItemType Junction` 或 `cmd //c mklink /J`。
- **长路径删不掉** → `node_modules` 深路径 PowerShell 报错 → 先 `cmd /c rmdir /s /q <path>` 再试。
- **并行 install** → yarn v1 缓存不支持并发写（ENOENT / 元数据损坏）→ 串行。

## 相关

- worktree 建立与依赖共享：[git-worktree-junction](../git-worktree-junction/SKILL.md)
- 依赖解析异常：[monorepo-dependency-resolution](../monorepo-dependency-resolution/SKILL.md)
