# OpenSkills

简体中文 | [English](README.en.md)

一组从真实项目里沉淀出来的 **AI 编码智能体 skill**（给人和 agent 都能读的操作手册）。
每个 skill 都是 `SKILL.md` 一份：**何时用 → 怎么用 → 判据 → 常见坑**，能被 Claude Code、Codex、OpenCode、Hermes 等支持「skills 目录」的 agent 直接加载，也能当普通文档读。

- 全部内容做过**去敏改写**：不含私人信息、内部项目名、内部路径与凭据；
- 许可：[MIT](LICENSE)（可自由使用、修改、商用，保留版权声明即可）；
- 文章导读与使用案例见下方「系列文章」。

## 怎么用

1. 把想要的 skill 目录拷进你的 agent skills 目录（不同工具路径不同，例如 `<your-agent>/skills/<name>/SKILL.md`），或直接阅读。
2. 也可以整仓克隆：

```bash
git clone https://github.com/yyc-git/OpenSkills.git
```

3. 改之前先看「何时用」与「判据」两节：判据写的是**怎么证明做成了**，不是建议。

## 目录结构

```
skills/<分类>/<name>/SKILL.md     每个 skill 一份主文档（必需）
skills/<分类>/<name>/references/  可选：背景资料、清单、模板
tools/                            去敏扫描、结构校验、README 索引生成（中文 / 英文）
tools/descriptions.en.json        英文一句话说明（README.en.md 索引用）
docs/sanitize-rules.md            公开化改写规则
```

## 系列文章

文章按主题介绍每一类的做法；每篇只展开讲解代表性 skill，其余给索引。

<!-- ARTICLES:START -->
### 系列文章（2026-12-19）

- 总索引（精华）: [OpenSkills 总索引：97 个 AI 工程 skill 的分类、链接与阅读路线](https://yangyuanchao.cn/blog/2026-12-19-OpenSkills-总索引-97-个-AI-工程-skill-的分类-链接与阅读路线)
- AI 智能体协作与可验证交付: [让 AI 智能体交付可验证：复现、自证与审核的 10 个 skill](https://yangyuanchao.cn/blog/2026-12-19-让-AI-智能体交付可验证-复现-自证与审核的-10-个-skill)
- 开发流程 feat/fix/refactor: [AI 写代码的 feat / fix / refactor 流程：从方案到审核](https://yangyuanchao.cn/blog/2026-12-19-AI-写代码的-feat-fix-refactor-流程-从方案到审核)
- 验收、回归与 E2E: [验收、回归与 E2E：AI 交付后怎么验才算数](https://yangyuanchao.cn/blog/2026-12-19-验收-回归与-E2E-AI-交付后怎么验才算数)
- 测试有效性: [测试全绿仍漏 bug：假绿、契约与回归定位](https://yangyuanchao.cn/blog/2026-12-19-测试全绿仍漏-bug-假绿-契约与回归定位)
- 并行开发工作台: [多会话并行开发：worktree、依赖链接与 git 安全](https://yangyuanchao.cn/blog/2026-12-19-多会话并行开发-worktree-依赖链接与-git-安全)
- Webpack 与浏览器排障: [Webpack 与浏览器排障：循环依赖、陈旧产物与 COEP](https://yangyuanchao.cn/blog/2026-12-19-Webpack-与浏览器排障-循环依赖-陈旧产物与-COEP)
- 站点上线与云运维: [站点上线与云运维：云函数、域名可达性与 SEO](https://yangyuanchao.cn/blog/2026-12-19-站点上线与云运维-云函数-域名可达性与-SEO)
- Windows 本机排障: [Windows 本机排障：PowerShell、断网与进程取证](https://yangyuanchao.cn/blog/2026-12-19-Windows-本机排障-PowerShell-断网与进程取证)
- 内容生产与跨平台发布: [内容生产与跨平台发布：抓取、写作与自动发布](https://yangyuanchao.cn/blog/2026-12-19-内容生产与跨平台发布-抓取-写作与自动发布)
- 3D 资产管线: [3D 资产管线：glTF、Blender 与程序化建模验收](https://yangyuanchao.cn/blog/2026-12-19-3D-资产管线-glTF-Blender-与程序化建模验收)

文章同步发布在知乎与博客园（链接见总索引）。
- 门禁与判据: [比开源 97 个 skill 更值得抄的：把去敏与结构校验做成门禁](https://yangyuanchao.cn/blog/2026-12-19-比开源-97-个-skill-更值得抄的-把去敏与结构校验做成门禁)

<!-- ARTICLES:END -->

## Skill 索引

<!-- INDEX:START -->
共 **97** 个 skill，分 10 类。

### AI 智能体协作与可验证交付（10）

| skill | 说明 |
|---|---|
| [`bug-repro-first`](skills/agent-workflow/bug-repro-first/SKILL.md) | Use when 同一现象修了几轮仍“依旧”。先拿可执行的红复现再定根因，禁凭假设改代码。 |
| [`code-review-loop-and-probe-hygiene`](skills/agent-workflow/code-review-loop-and-probe-hygiene/SKILL.md) | Use when 交付前要代码审核、复审或清理探针。六维审核 brief、复审三态、探针必须带退出条件。 |
| [`deliverable-self-check`](skills/agent-workflow/deliverable-self-check/SKILL.md) | Use when 编码智能体或子代理交付了改动，要在汇报前做机械自核。三层核对+体例一致性+自己复跑。 |
| [`feature-scope-confirmation`](skills/agent-workflow/feature-scope-confirmation/SKILL.md) | Use when 用户一句话报多入口或多义功能需求，要在开工前确认范围。先定位再问，每条决策带推荐。 |
| [`gate-script-self-validation`](skills/agent-workflow/gate-script-self-validation/SKILL.md) | Use when 写或改门禁脚本，或要判断它的 PASS/FAIL 到底可信。双向自验：洁净必过、脏样本必红。 |
| [`pitfall-ledger-loop`](skills/agent-workflow/pitfall-ledger-loop/SKILL.md) | Use when 反思要防再犯。把教训落成带可执行 check 的坑库条目，并在派工前注入、收尾校验。 |
| [`plan-only-dispatch`](skills/agent-workflow/plan-only-dispatch/SKILL.md) | Use when 大型改动或新模块需要先出整体方案再实施。先派一轮纯方案任务，自查后再进实现。 |
| [`rca-attribution-and-plan-shape`](skills/agent-workflow/rca-attribution-and-plan-shape/SKILL.md) | Use when 写 RCA 或修复方案，判「吞点 / 占位 / 卡住 / 内存泄漏」。归因要贴实参，方案只允许报错可见并终止。 |
| [`red-check-safe-restore`](skills/agent-workflow/red-check-safe-restore/SKILL.md) | Use when 要临时改生产代码证明测试会红（RED 自证）并还原。用备份 cp 还原，禁用 git checkout。 |
| [`verification-branch-hit-proof`](skills/agent-workflow/verification-branch-hit-proof/SKILL.md) | Use when 验证改动前要先证明输入打中了目标分支。给分支证据、变异消费者、负例对照，防假绿。 |

### 开发流程：feat / fix / refactor 与方案审核（10）

| skill | 说明 |
|---|---|
| [`code-review-checklist`](skills/dev-workflow/code-review-checklist/SKILL.md) | Use when 要审一批代码改动（含测试）或要设计代码审核清单。给能证伪的必查项、结构化审核 brief、审核后复审与假绿识别。 |
| [`dev-phase-gates`](skills/dev-workflow/dev-phase-gates/SKILL.md) | Use when 需要定义或复核开发流程的阶段出口门禁（方案→实现→审核→验收）。给出一致的阶段边界、可跑的门禁清单和写 brief 的最低要求。 |
| [`dev-workflow-discipline`](skills/dev-workflow/dev-workflow-discipline/SKILL.md) | Use when 要守开发流程的执行纪律（建任务、阶段推进、子任务、跳过项、提交节奏）。给出可检查的铁律与「跳过/确认/自动推进」的边界。 |
| [`dispatch-preflight`](skills/dev-workflow/dispatch-preflight/SKILL.md) | Use when 派工前要确认「根因和断言是实测过的」。把 commit message、代理自报、历史记录都当待验证假设，附五条硬检查与常见误判模式。 |
| [`feat-workflow`](skills/dev-workflow/feat-workflow/SKILL.md) | Use when 要开发一个新功能并需要可验收的分阶段流程（方案→实现→审核→验收）。按阶段派工给编码代理，用机械判据卡住每个出口，避免假绿与半成品。 |
| [`fix-propagation-checklist`](skills/dev-workflow/fix-propagation-checklist/SKILL.md) | Use when 修完一处要查消费点是否全部传播（调用方、同构副本、格式契约、id 重编号）。五类传播面清点表与判定判据。 |
| [`fix-workflow`](skills/dev-workflow/fix-workflow/SKILL.md) | Use when 修一个缺陷并要证明「真修好而且不回归」。先复现出 RED 再谈方案，审核与回归都有机械出口。 |
| [`generalization-check`](skills/dev-workflow/generalization-check/SKILL.md) | Use when 改完一处要查「同类族是不是还有漏改」。大模型为主源列同类清单、机制扫描兜底、逐条代码事实复核，需改项回流原流程。 |
| [`plan-review`](skills/dev-workflow/plan-review/SKILL.md) | Use when 一份方案/设计文档需要多轮独立审核后再定稿。三轮叠加式评审：独立审核 → 对前一轮的复审 → 最终裁决，每轮换模型、互相独立。 |
| [`refactor-workflow`](skills/dev-workflow/refactor-workflow/SKILL.md) | Use when 要做行为不变的结构性改造（refactor）。先证明值得改，再列契约面与删除影响，改完用同一组测试对比等价性。 |

### 验收、回归与 E2E（9）

| skill | 说明 |
|---|---|
| [`acceptance-rigor`](skills/acceptance/acceptance-rigor/SKILL.md) | Use when 报「已修 / 通过」之前。单维度数字、任意阈值、草率 N/A 都是假绿；验收判定必须对比 known-OK baseline 并先自证能抓 bug。 |
| [`acceptance-workflow`](skills/acceptance/acceptance-workflow/SKILL.md) | Use when 要验收一次交付（修复/新功能）是否真的完成。按阶段推进的验收流水线，每阶段有可判定的出口与防假绿判据。 |
| [`e2e-run-evidence-bundle`](skills/acceptance/e2e-run-evidence-bundle/SKILL.md) | Use when E2E 失败证据跨 run 混放、或要设计失败证据包。一次运行一个目录 + 内容哈希清单 + 校验器，且负例必须能跑红。 |
| [`e2e-suite-hygiene`](skills/acceptance/e2e-suite-hygiene/SKILL.md) | Use when 治理 E2E 套件：通过率怎么算、失败怎么归因、没跑过的场景删还是留、优化先挑谁、断言是否真在闸门里。 |
| [`e2e-testing-workflow`](skills/acceptance/e2e-testing-workflow/SKILL.md) | Use when 要跑或写浏览器 E2E 测试。先查索引与积木、跑前查历史失败与环境、断言必须能证伪、失败先做三层归因、跑完必沉淀。 |
| [`health-check`](skills/acceptance/health-check/SKILL.md) | Use when 要做一次项目健康检查：编译 + 集成回归 + 全量单元/BDD + 场景清单 + 契约一致性 + 预存错误扫描，输出分级报告。 |
| [`regression-revert-workflow`](skills/acceptance/regression-revert-workflow/SKILL.md) | Use when 修复越修越坏或用户说「先撤销修复」。按序列撤销并验证边界，再带上下文重派排查；含自动化副作用止损与回退到最近可测提交的手法。 |
| [`task-completion`](skills/acceptance/task-completion/SKILL.md) | Use when 一个任务做完了要收尾：总结 + 通知 + 提交三件事，加上收尾四查、交付汇报格式、任务记录收口与提交纪律。 |
| [`two-tier-regression`](skills/acceptance/two-tier-regression/SKILL.md) | Use when 要跑回归又不想白烧时间。先集成（秒级）再 E2E（分钟级），环境与场景一次选定，失败就回修复循环、不许单向流水线。 |

### 测试有效性：假绿、契约与根因定位（9）

| skill | 说明 |
|---|---|
| [`async-cleanup-ordering`](skills/testing/async-cleanup-ordering/SKILL.md) | Use when 对象 / 资源该消失却没消失，或该释放没释放、handler 该注销没注销，而链前半段明明执行了。按形态定位清理点，逐层取证到「真的看不见 / 真的释放」。 |
| [`flaky-test-root-cause`](skills/testing/flaky-test-root-cause/SKILL.md) | Use when 测试随机红 / 偶现失败 / 时绿时红，或在「证伪与我无关」后想收工。系统性定位共享残留态，并用连跑 N 次全绿做验收。 |
| [`regression-window-bisect`](skills/testing/regression-window-bisect/SKILL.md) | Use when 报回归或「修过又复现」。先画数据流，再筛时间窗与 pickaxe；按症状选分支（形态比对 / 被回滚 / 自己引入 / 多症状同源 / 上线时间线）。 |
| [`runtime-write-survival`](skills/testing/runtime-write-survival/SKILL.md) | Use when 写入 / 复位 / 赋值跑了，但运行时值被覆盖没留下，或写进去没人清。三步取证（代码在跑 → 写入点对 → 谁最后写的）+ 五种形态判别。 |
| [`stacked-gate-tolerance-mismatch`](skills/testing/stacked-gate-tolerance-mismatch/SKILL.md) | Use when 条件都满足了却不行动（门栈容差打架），或要给判定链再加一道门、加滞回带。先换算等效容差，再定位是哪两道门在同一件事上打架。 |
| [`sticky-state-flag-audit`](skills/testing/sticky-state-flag-audit/SKILL.md) | Use when 症状是「永久」不恢复（卡死 / 一直不转 / 永久失效 / 再也出不来）。审计状态标志的写 / 清配对，别当竞态查。 |
| [`symptom-magnitude-falsification`](skills/testing/symptom-magnitude-falsification/SKILL.md) | Use when 报偶现现象或「X 正常只有 Y 坏」而候选机制一堆。用量级上限 / 差集先砍候选，再决定查哪条；附布尔现象的生命周期覆盖矩阵与 A/B 开关定因果。 |
| [`test-contract-mock-fidelity`](skills/testing/test-contract-mock-fidelity/SKILL.md) | Use when 测试全绿却仍漏 bug，或要审一份测试/RED 证据是否有效。六查契约与 mock 保真度：返回类型、参数元数、返回值语义、RED 有效性、断言可证伪、还原核验。 |
| [`windowed-alert-dedup`](skills/testing/windowed-alert-dedup/SKILL.md) | Use when 做「N 小时内 M 条即告警」的窗口触发 / 去重 / 冷却。真正难的是「什么时候不该再发」：去重键、桶长、阈值口径、上线基线。 |

### 并行开发工作台：worktree / monorepo / 多会话 git（10）

| skill | 说明 |
|---|---|
| [`git-dirty-classification`](skills/worktree-git/git-dirty-classification/SKILL.md) | Use when 批量 git 操作前要处置一堆 dirty 文件，或工作区突然冒出别人的改动。三级分类后逐类处置，删任何「像产物」的文件前先证明它没被跟踪。 |
| [`git-uncommitted-triage`](skills/worktree-git/git-uncommitted-triage/SKILL.md) | Use when 仓库里积压了几天的未提交文件，要分类、决定处置并按主题分批提交。每一步都有可判定的出口，绝不吞别的会话的在途工作。 |
| [`git-worktree-junction`](skills/worktree-git/git-worktree-junction/SKILL.md) | Use when 用 worktree 并行开发 monorepo：建立 wt、用目录链接共享依赖、判「wt 到底在读谁的代码」、合回主分支与清理。包括真实踩过的坑与判据。 |
| [`monorepo-dependency-resolution`](skills/worktree-git/monorepo-dependency-resolution/SKILL.md) | Use when yarn v1 monorepo 里报 Cannot find module、版本冲突或 junction 解析到别处。按报错形态分诊到具体一类，先定性环境层还是代码层。 |
| [`node-modules-optimization`](skills/worktree-git/node-modules-optimization/SKILL.md) | Use when node_modules 太大、install 太慢或 worktree 建不起来。先实测体积构成，再按风险从低到高切三刀。 |
| [`parallel-session-git-safety`](skills/worktree-git/parallel-session-git-safety/SKILL.md) | Use when 别的会话/工作流在同一个仓库里同时提交，你要 commit、amend、reset 或合并。按归属校验 + 白名单门禁动 git，不吞别人的文件。 |
| [`symlinked-monorepo-change-verification`](skills/worktree-git/symlinked-monorepo-change-verification/SKILL.md) | Use when 跨包改动报错路径指向别处，或 commit 里出现不是你要提交的文件。看错误路径判假错，用解析归属与 pathspec 自证。 |
| [`worktree-build-target-verification`](skills/worktree-git/worktree-build-target-verification/SKILL.md) | Use when 在 worktree 里构建/发布后线上行为没变，或「已实现」但产物里 grep 不到新符号。三步判「解析目标 / 产物符号 / 运行目标」，缺一不可。 |
| [`worktree-delivery-to-main`](skills/worktree-git/worktree-delivery-to-main/SKILL.md) | Use when 在 worktree 里做完改动、要合回主分支并证明「真进去了」。按固定顺序落地，用祖先关系、树内内容与产物证据收尾。 |
| [`yarn-workspace-bin-links`](skills/worktree-git/yarn-workspace-bin-links/SKILL.md) | Use when yarn v1 workspace 的 .bin 链接指向错包，运行脚本报 Cannot find module。先扫全 .bin、再建链接或改 shim，两种 shell 都实测。 |

### Webpack 与浏览器工程排障（10）

| skill | 说明 |
|---|---|
| [`coep-cross-origin-isolation`](skills/webpack-frontend/coep-cross-origin-isolation/SKILL.md) | Use when 要给站点开 COOP/COEP（SharedArrayBuffer 前提）或排查 COEP 拦资源、worker importScripts 跨源失败。 |
| [`dist-artifact-staleness`](skills/webpack-frontend/dist-artifact-staleness/SKILL.md) | Use when 改了 src 运行时却没变（加载的是编译产物）。三步判定陈旧 dist 并强制重编译。 |
| [`playwright-web-scraping`](skills/webpack-frontend/playwright-web-scraping/SKILL.md) | Use when 用 Playwright 抓网页或调站内 API。page.evaluate 序列化陷阱、批量多站策略、浏览器内 fetch 与 XHR 拦截。 |
| [`publish-artifact-rewrite-gate`](skills/webpack-frontend/publish-artifact-rewrite-gate/SKILL.md) | Use when 发布脚本改名产物 chunk 引用或加校验门禁。压缩产物改写要假设引号可省略，门禁不得复用改写解析器。 |
| [`sourcemap-stack-traceability`](skills/webpack-frontend/sourcemap-stack-traceability/SKILL.md) | Use when 压缩发布产物后还要把线上堆栈反查到 src 行列。发布档、map 归档、反查脚本三条判据与本地冒烟。 |
| [`webpack-circular-dependency`](skills/webpack-frontend/webpack-circular-dependency/SKILL.md) | Use when webpack 启动即抛 Cannot access 'x' before initialization（循环依赖 TDZ）。定位顶层立即求值的 re-export 转发层并给出改法。 |
| [`webpack-dev-server-warning-triage`](skills/webpack-frontend/webpack-dev-server-warning-triage/SKILL.md) | Use when webpack dev-server 编译刷 WARNING（mode 未设 / asset size limit / future flag）。分诊、落地修复并清到 0。 |
| [`webpack-release-bundle-tuning`](skills/webpack-frontend/webpack-release-bundle-tuning/SKILL.md) | Use when 线上 bundle 太大或堆栈定位不到源码。分档构建 + hidden sourcemap + 反查脚本 + 体积门禁。 |
| [`webpack-subpath-deploy`](skills/webpack-frontend/webpack-subpath-deploy/SKILL.md) | Use when 把 webpack SPA 部署到 /<子路径>/，或 Worker 抛 SecurityError、页面上线后加载到别人的 JS / 资源 404。按层定位并给出配置。 |
| [`webpack-worker-chunk-loading`](skills/webpack-frontend/webpack-worker-chunk-loading/SKILL.md) | Use when worker 打包后 importScripts 失败或降级主线程、new Worker 抛 SecurityError。按变体定位 worker chunk 加载与 hash/跨域/COEP 问题。 |

### 站点上线与云运维（10）

| skill | 说明 |
|---|---|
| [`cloudbase-cdn-compression-limits`](skills/cloud-ops/cloudbase-cdn-compression-limits/SKILL.md) | Use when 线上静态资源没被 gzip/br 压缩或大文件裸传时排查。给默认 2MB 上限、四步取证、修法阶梯与防回归门禁。 |
| [`cloudbase-cloud-function-ops`](skills/cloud-ops/cloudbase-cloud-function-ops/SKILL.md) | Use when 部署或排查 CloudBase 云函数。含创建失败（CLS）、runtime 继承、环境变量被覆盖、日志缺失、node-sdk 读写契约与端到端验收。 |
| [`cloudbase-collection-data-forensics`](skills/cloud-ops/cloudbase-collection-data-forensics/SKILL.md) | Use when 线上 CloudBase 集合数据可疑（崩溃、类型错、没落库、读空）或要做全库体检与统计口径核查。给只读取证、分页扫全与判据校准方法。 |
| [`cloudbase-function-deploy-pitfalls`](skills/cloud-ops/cloudbase-function-deploy-pitfalls/SKILL.md) | Use when 部署 CloudBase 云函数。给按序执行的部署清单、五类实测坑（CLS 创建 / --dir / 环境变量覆盖 / 代理 / 无日志）与上线后的真实验收判据。 |
| [`cloudbase-hosting-artifact-diagnostics`](skills/cloud-ops/cloudbase-hosting-artifact-diagnostics/SKILL.md) | Use when 发布后线上 chunk 报错、白屏、资源 404 或看不到新功能。按「产物层 / 上传层 / 缓存层 / 路由层」定位，含 200 假绿与同名文件被跳过两个高频坑。 |
| [`domain-reachability-diagnostics`](skills/cloud-ops/domain-reachability-diagnostics/SKILL.md) | Use when 网站打不开、部分人打不开、被 CORS 拦或线上资源没 gzip。分层查 DNS→CDN→TLS→CORS→压缩，并识别本机代理/假 DNS/证书吊销检查等误判。 |
| [`git-remote-push-secret-safety`](skills/cloud-ops/git-remote-push-secret-safety/SKILL.md) | Use when 推送仓库或状态目录到远端，或怀疑密钥已泄露。push 前查远端可见性、已跟踪的忽略项、密钥扫描与大文件历史，泄露后按顺序止损。 |
| [`seo-indexability-audit`](skills/cloud-ops/seo-indexability-audit/SKILL.md) | Use when 问线上站能否被搜索引擎搜到、SEO 做得怎样。给可执行的体检清单、SERP 取证、常见病灶、修法与「抓到 ≠ 收录」的判定。 |
| [`spa-static-site-buildout`](skills/cloud-ops/spa-static-site-buildout/SKILL.md) | Use when 从零建静态站 / 个人品牌站 / 官网（monorepo 新前端包）。含镜像同类包、i18n、视觉硬规范、SEO 预渲染、内容/互动双开关、后台表单与发布门禁。 |
| [`tencent-cloud-config-automation`](skills/cloud-ops/tencent-cloud-config-automation/SKILL.md) | Use when 用云 API 改 CloudBase / EdgeOne 配置（ACL、安全域名、加速域名、证书、缓存刷新、规则引擎）。含服务开通探测、调用形状、域名接入时序与验证纪律。 |

### Windows 本机排障与自动化（10）

| skill | 说明 |
|---|---|
| [`c-disk-cleanup-playbook`](skills/windows/c-disk-cleanup-playbook/SKILL.md) | Use when 清理 C 盘/磁盘空间：按收益排的清理清单、Temp\jest 与浏览器 profile 头号大件、扫描用 robocopy、worktree 清理纪律。 |
| [`gitbash-terminal-pitfalls`](skills/windows/gitbash-terminal-pitfalls/SKILL.md) | Use when 在 git-bash/MSYS 终端跑 CLI：stdin is not a tty、--help 空转、$ 被 shell 吃掉、路径被当盘符相对路径、退出码被管道吞。 |
| [`local-network-outage-triage`](skills/windows/local-network-outage-triage/SKILL.md) | Use when 本机突然上不了网 / 时断时续：先证伪「网络坏了」，再按端口→国内→境外三问定层，抓代理客户端 fatal 日志与坏订阅取证。 |
| [`notification-provenance-triage`](skills/windows/notification-provenance-triage/SKILL.md) | Use when 收到桌面通知/告警不知谁发的、或怀疑误报：正文指纹定位 producer、按 worktree 副本隔离日志、回真值源判真伪。 |
| [`windows-defender-tuning`](skills/windows/windows-defender-tuning/SKILL.md) | Use when 要降 Defender 占用或“关掉它”：先量数据、说清篡改保护/PPL 卡在哪、AMSI 拦脚本怎么绕、改完如何回读验证。 |
| [`windows-freeze-forensics`](skills/windows/windows-freeze-forensics/SKILL.md) | Use when Windows 卡死/异常重启/内存耗尽要查根因：事件日志取证（Kernel-Power 41、2004 点名）、换页抖动实时采样、判定表。 |
| [`windows-network-outage-diagnostics`](skills/windows/windows-network-outage-diagnostics/SKILL.md) | Use when 本机突然上不了网或间歇断网：按 DNS→系统代理→代理客户端内核分层定位，用 fatal 日志与四路采样取证。 |
| [`windows-powershell-pitfalls`](skills/windows/windows-powershell-pitfalls/SKILL.md) | Use when 在 Windows 写/调 PowerShell：BOM 假语法错、& 被误判后台、curl 别名、ExitCode 为空、子进程弹黑窗。 |
| [`windows-process-forensics`](skills/windows/windows-process-forensics/SKILL.md) | Use when 查谁在跑某进程、谁在启动它、杀残留并验证不重生：Win32_Process 命令行取证、杀序、自匹配假阳性防护。 |
| [`windows-scheduled-tasks`](skills/windows/windows-scheduled-tasks/SKILL.md) | Use when 用 Windows 计划任务（定时关机/提醒/清理）或 shutdown 被 agent 终端拦住需要合规通道。含 schtasks 引号坑与 WinForms 通知窗口五坑。 |

### 内容生产与跨平台发布（10）

| skill | 说明 |
|---|---|
| [`bilibili-video-metadata`](skills/content-publishing/bilibili-video-metadata/SKILL.md) | Use when 抓 B 站视频简介/字幕/弹幕/评论。一条命令取全量元数据，附接口清单与三个硬坑。 |
| [`content-cover-image-generation`](skills/content-publishing/content-cover-image-generation/SKILL.md) | Use when 批量生成文章封面图 / og:image。模板 SVG 数据驱动管线：尺寸安全区、文案容量、拼图验收与缓存坑。 |
| [`external-content-to-notes`](skills/content-publishing/external-content-to-notes/SKILL.md) | Use when 说「学习/记录 <url>」或抓外部内容存笔记。抓取回退链、原文存档、索引挂链、按文章类型的交付形状。 |
| [`reader-first-technical-writing`](skills/content-publishing/reader-first-technical-writing/SKILL.md) | Use when 写对外技术文章或多轮改稿。按读者优先判据定稿：三条总判据、改稿四步、四条常见坑。 |
| [`technical-writing-legibility`](skills/content-publishing/technical-writing-legibility/SKILL.md) | Use when 写或审面向零基础读者的技术文章。给出可量化的写作标准、交付门禁命令与坏味道清单。 |
| [`video-content-learning`](skills/content-publishing/video-content-learning/SKILL.md) | Use when 说「抓取/学习 xxx 视频」。按站点路由抓取、三项核对、交付形态为笔记文件而非聊天摘要。 |
| [`wechat-pc-export-playbook`](skills/content-publishing/wechat-pc-export-playbook/SKILL.md) | Use when 导出微信 PC 聊天记录。按版本分路线：3.9.x 用 pywxdump，4.x 用独立解密工具，附解码与归属坑。 |
| [`yuque-jianshu-fetch`](skills/content-publishing/yuque-jianshu-fetch/SKILL.md) | Use when 抓取语雀知识库或简书文章。语雀走 CDP + lake 格式解析，简书优先通用页面抽取，附参数与坑。 |
| [`zhihu-auto-publish`](skills/content-publishing/zhihu-auto-publish/SKILL.md) | Use when 把 Markdown 自动发布到知乎专栏。CDP 控已登录 Chrome，剪贴板粘贴 HTML，含登录闸门与图片就绪三道防线。 |
| [`zhihu-fetch`](skills/content-publishing/zhihu-fetch/SKILL.md) | Use when 抓取知乎问题回答/专栏文章。本机 Chrome + 持久化登录 profile，走分页 API 而非 DOM 提取。 |

### 3D 资产与程序化建模（9）

| skill | 说明 |
|---|---|
| [`asset-visual-consistency-audit`](skills/3d-assets/asset-visual-consistency-audit/SKILL.md) | Use when 判一批渲染图是否「像一套」或缩略图能否看清。批量像素统计 + 跨集跨度判据，把「看着不搭」变成数字。 |
| [`glb-asset-normalization`](skills/3d-assets/glb-asset-normalization/SKILL.md) | Use when 把外部导出的 glb 单位模型规范化成引擎结构。目标契约、纯几何算法、锚点/索引/贴图铁律与判定器对齐。 |
| [`glb-to-fbx-blender-headless`](skills/3d-assets/glb-to-fbx-blender-headless/SKILL.md) | Use when 用 Blender 无头把 glb 转成 fbx 并验证。层级/贴图内嵌/加载器差异的硬判据与踩坑。 |
| [`gltf-glb-asset-pipeline`](skills/3d-assets/gltf-glb-asset-pipeline/SKILL.md) | Use when 改 glb/gltf 资产或写模型规范化管线。判定器独立取参照、LOD 分档、锚点与引擎契约的硬口径。 |
| [`hierarchical-transform-restore`](skills/3d-assets/hierarchical-transform-restore/SKILL.md) | Use when 多部件对象复位后仍有残留旋转（炮塔/挂件歪）。父×局部不变量、派生缓存重同步、关节轴标定与物理量验收。 |
| [`parametric-building-catalog`](skills/3d-assets/parametric-building-catalog/SKILL.md) | Use when 建/扩参数化建筑系统（风格×类型×变体 + recipe）。四层结构、材质层配色、运行时 LOD 与面数口径。 |
| [`procedural-asset-visual-acceptance`](skills/3d-assets/procedural-asset-visual-acceptance/SKILL.md) | Use when 程序化生成的模型/建筑/资产要视觉验收。机器判据 + 产物新鲜度 + 假绿清单，指标绿不等于图对。 |
| [`reference-driven-procedural-modeling`](skills/3d-assets/reference-driven-procedural-modeling/SKILL.md) | Use when 按参考图调校程序化生成参数。三分离、剪影量测配方、IoU 迭代协议与反作弊红线。 |
| [`tripo-unit-model-pipeline`](skills/3d-assets/tripo-unit-model-pipeline/SKILL.md) | Use when 处理 Tripo 生成的角色模型上传/扭曲诊断。stretch 度量、参数实测值、轴/尺度/rest 差异与谱系判族。 |
<!-- INDEX:END -->

## 把门禁用在你自己的仓库

这两个脚本不依赖本仓库，拷走就能用（只用 Python 标准库）：

```bash
python tools/scan_sensitive.py --root <你的仓库> --rules tools/你的词表.txt --list   # HIGH 必须 0
python tools/validate_repo.py --root <你的仓库> --skip-readme --any-license --only skills/某分类
```

- 去敏扫描按**词表**匹配（`级别|正则|说明`），仓库自带的词表是示例，换仓库必须换成自己的词表；它不是密钥扫描器，真实密钥泄露请搭配 `gitleaks` / `trufflehog`。
- 结构校验会查 frontmatter、必需段、代码语言标注、相对链接，以及**「判据」段是否有可执行/可量化证据**（命令、退出码、阈值、观察点至少一种，纯叙述 = FAIL）。
- 完整接入说明（含 pre-commit 与 CI 片段）见 [docs/use-on-your-own-repo.md](docs/use-on-your-own-repo.md)；CI 配置见 `.github/workflows/validate.yml`。

## 声明

- 这些 skill 来自真实项目里的经验，已做去敏与泛化改写；**不保证**在你的技术栈、版本、平台上同样成立，请用「判据」自己验证。
- 涉及第三方平台（知乎、博客园、CloudBase、EdgeOne、Blender 等）的操作以对应平台最新文档为准。
- 欢迎提 Issue / PR 补充你的做法与坑。

## 开发

```bash
python tools/scan_sensitive.py                    # 敏感扫描，HIGH 必须 0
python tools/validate_repo.py                      # frontmatter / 必需段 / 链接校验
python tools/gen_readme.py --write                 # 由 skills/ 元数据重建索引
```
