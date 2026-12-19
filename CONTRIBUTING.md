# 贡献指南

## 新增或修改一个 skill

1. 目录：`skills/<分类>/<name>/SKILL.md`，`name` 用小写 kebab-case，并与 frontmatter 的 `name` 一致。
2. frontmatter 四字段必需：

```yaml
---
name: your-skill-name
description: Use when <触发条件>。<一句话说清能做什么>
license: MIT
tags: [debugging, testing]
---
```

3. 正文至少含四节：

```markdown
# 标题

## 何时用
## 怎么用
## 判据
## 常见坑
```

4. 代码块必须带语言标注；路径用占位符（`<repo>`、`<dir>`、`%LOCALAPPDATA%`），不要写个人机器上的绝对路径。
5. 不写私人信息、内部项目名、凭据、真实 token/cookie、内部端口、内部流程编号。

## 提交前自检

```bash
python tools/scan_sensitive.py      # HIGH 必须 0
python tools/validate_repo.py       # 结构/链接校验
python tools/gen_readme.py --write  # 更新 README 索引
```

## 分类

- `agent-workflow`：AI 编码智能体协作与可验证交付
- `dev-workflow`：feat / fix / refactor 与方案审核
- `acceptance`：验收、回归与 E2E
- `testing`：测试有效性、假绿、契约与根因定位
- `worktree-git`：worktree / monorepo / 多会话 git
- `webpack-frontend`：Webpack 与浏览器工程排障
- `cloud-ops`：站点上线与云运维
- `windows`：Windows 本机排障与自动化
- `content-publishing`：内容生产与跨平台发布
- `3d-assets`：3D 资产与程序化建模
