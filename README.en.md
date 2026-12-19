# OpenSkills

[简体中文](README.md) | English

A collection of **AI coding agent skills** distilled from real projects — operating manuals that both people and agents can read.
Each skill is a single `SKILL.md`: **when to use → how to use → how to verify → common pitfalls**. Agents that support a skills directory (Claude Code, Codex, OpenCode, Hermes and similar) can load them directly, and they also read fine as plain documentation.

- Everything has been **sanitized and rewritten**: no personal data, internal project names, internal paths or credentials;
- License: [MIT](LICENSE) (use, modify and ship commercially, just keep the copyright notice);
- For guided reading and worked examples, see "Series articles" below.

## How to use

1. Copy the skill directory you need into your agent's skills directory (the path varies per tool, e.g. `<your-agent>/skills/<name>/SKILL.md`), or simply read it.
2. Or clone the whole repository:

```bash
git clone https://github.com/yyc-git/OpenSkills.git
```

3. Before adapting a skill, read its "when to use" and criteria sections: the criteria state **how to prove it is done**, not suggestions.

## Directory structure

```
skills/<category>/<name>/SKILL.md     one main document per skill (required)
skills/<category>/<name>/references/  optional: background notes, checklists, templates
tools/                                sanitization scan, structure validation, README index generation
tools/descriptions.en.json            English one-line description per skill (used by README.en.md)
docs/sanitize-rules.md                rules for the public rewrite
```

## Series articles

Articles introduce each category by theme; each one walks through a few representative skills and indexes the rest.

<!-- ARTICLES:START -->
### Articles (2026-12-19)

- Master index (highlighted): [Master index (highlighted)](https://yangyuanchao.cn/blog/2026-12-19-OpenSkills-总索引-97-个-AI-工程-skill-的分类-链接与阅读路线)
- Agent delivery: [Agent delivery](https://yangyuanchao.cn/blog/2026-12-19-让-AI-智能体交付可验证-复现-自证与审核的-10-个-skill)
- Dev workflow: feat / fix / refactor: [Dev workflow: feat / fix / refactor](https://yangyuanchao.cn/blog/2026-12-19-AI-写代码的-feat-fix-refactor-流程-从方案到审核)
- Acceptance, regression & E2E: [Acceptance, regression & E2E](https://yangyuanchao.cn/blog/2026-12-19-验收-回归与-E2E-AI-交付后怎么验才算数)
- Test effectiveness: [Test effectiveness](https://yangyuanchao.cn/blog/2026-12-19-测试全绿仍漏-bug-假绿-契约与回归定位)
- Parallel dev workbench: [Parallel dev workbench](https://yangyuanchao.cn/blog/2026-12-19-多会话并行开发-worktree-依赖链接与-git-安全)
- Webpack & browser troubleshooting: [Webpack & browser troubleshooting](https://yangyuanchao.cn/blog/2026-12-19-Webpack-与浏览器排障-循环依赖-陈旧产物与-COEP)
- Site deployment & cloud ops: [Site deployment & cloud ops](https://yangyuanchao.cn/blog/2026-12-19-站点上线与云运维-云函数-域名可达性与-SEO)
- Windows troubleshooting: [Windows troubleshooting](https://yangyuanchao.cn/blog/2026-12-19-Windows-本机排障-PowerShell-断网与进程取证)
- Content production & publishing: [Content production & publishing](https://yangyuanchao.cn/blog/2026-12-19-内容生产与跨平台发布-抓取-写作与自动发布)
- 3D asset pipeline: [3D asset pipeline](https://yangyuanchao.cn/blog/2026-12-19-3D-资产管线-glTF-Blender-与程序化建模验收)

Also published on Zhihu and Cnblogs (links in the master index article).
- Gates and criteria: [More worth copying than 97 skills: sanitize & validate gates](https://yangyuanchao.cn/blog/2026-12-19-比开源-97-个-skill-更值得抄的-把去敏与结构校验做成门禁)

<!-- ARTICLES:END -->

## Skill index

<!-- INDEX:START -->
**97** skills in 10 categories.

### Agent collaboration and verifiable delivery (10)

| skill | What it does | Repo |
|---|---|---|
| [`bug-repro-first`](skills/agent-workflow/bug-repro-first/SKILL.md) | Use when a symptom persists after several fix rounds. Get a red repro before naming a cause. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/agent-workflow/bug-repro-first) |
| [`code-review-loop-and-probe-hygiene`](skills/agent-workflow/code-review-loop-and-probe-hygiene/SKILL.md) | Use when reviewing changes or cleaning probes. Six-axis brief, re-review states, every probe needs an exit. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/agent-workflow/code-review-loop-and-probe-hygiene) |
| [`deliverable-self-check`](skills/agent-workflow/deliverable-self-check/SKILL.md) | Use when an agent hands off changes. Three-layer mechanical self-check before reporting done. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/agent-workflow/deliverable-self-check) |
| [`feature-scope-confirmation`](skills/agent-workflow/feature-scope-confirmation/SKILL.md) | Use when one line asks for a broad or ambiguous feature. Locate first, then confirm scope with a pick. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/agent-workflow/feature-scope-confirmation) |
| [`gate-script-self-validation`](skills/agent-workflow/gate-script-self-validation/SKILL.md) | Use when writing a gate script or judging if PASS/FAIL is real. Clean must pass, dirty must fail. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/agent-workflow/gate-script-self-validation) |
| [`pitfall-ledger-loop`](skills/agent-workflow/pitfall-ledger-loop/SKILL.md) | Use when a lesson must not recur. Turn it into a pitfall entry with an executable check, used at dispatch. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/agent-workflow/pitfall-ledger-loop) |
| [`plan-only-dispatch`](skills/agent-workflow/plan-only-dispatch/SKILL.md) | Use when a big change needs an overall plan first. Dispatch a plan-only round, self-review, then build. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/agent-workflow/plan-only-dispatch) |
| [`rca-attribution-and-plan-shape`](skills/agent-workflow/rca-attribution-and-plan-shape/SKILL.md) | Use when writing an RCA or fix plan. Cite real values; make errors visible and stop. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/agent-workflow/rca-attribution-and-plan-shape) |
| [`red-check-safe-restore`](skills/agent-workflow/red-check-safe-restore/SKILL.md) | Use when breaking code to prove a test goes red. Restore from a cp backup, never git checkout. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/agent-workflow/red-check-safe-restore) |
| [`verification-branch-hit-proof`](skills/agent-workflow/verification-branch-hit-proof/SKILL.md) | Use when verifying a change. First prove input hits the target branch: evidence, mutants, negative controls. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/agent-workflow/verification-branch-hit-proof) |

### Dev workflow: feat / fix / refactor and plan review (10)

| skill | What it does | Repo |
|---|---|---|
| [`code-review-checklist`](skills/dev-workflow/code-review-checklist/SKILL.md) | Use when reviewing code changes with tests or designing a checklist. Falsifiable checks, fake-green traps. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/dev-workflow/code-review-checklist) |
| [`dev-phase-gates`](skills/dev-workflow/dev-phase-gates/SKILL.md) | Use when defining or auditing phase exits for plan, build, review, acceptance. Consistent runnable checks. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/dev-workflow/dev-phase-gates) |
| [`dev-workflow-discipline`](skills/dev-workflow/dev-workflow-discipline/SKILL.md) | Use when enforcing process discipline: task setup, phase moves, skips, commit cadence. Checkable rules. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/dev-workflow/dev-workflow-discipline) |
| [`dispatch-preflight`](skills/dev-workflow/dispatch-preflight/SKILL.md) | Use when dispatching work. Treat commits and agent claims as unverified; five hard checks, common misreads. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/dev-workflow/dispatch-preflight) |
| [`feat-workflow`](skills/dev-workflow/feat-workflow/SKILL.md) | Use when building a feature via plan, build, review, acceptance. Mechanical exits, no half-done or fake green. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/dev-workflow/feat-workflow) |
| [`fix-propagation-checklist`](skills/dev-workflow/fix-propagation-checklist/SKILL.md) | Use when fixing one spot. Check callers, clones, format contracts and re-numbered ids all got the fix. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/dev-workflow/fix-propagation-checklist) |
| [`fix-workflow`](skills/dev-workflow/fix-workflow/SKILL.md) | Use when fixing a defect and proving no regression. Get RED first; mechanical review and regression exits. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/dev-workflow/fix-workflow) |
| [`generalization-check`](skills/dev-workflow/generalization-check/SKILL.md) | Use when a fix may miss siblings. Model lists candidates, scripts scan, facts re-checked, gaps loop back. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/dev-workflow/generalization-check) |
| [`plan-review`](skills/dev-workflow/plan-review/SKILL.md) | Use when a plan needs independent review before it is final. Three stacked rounds, a different model each. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/dev-workflow/plan-review) |
| [`refactor-workflow`](skills/dev-workflow/refactor-workflow/SKILL.md) | Use when refactoring with no behavior change. Prove it is worth it, list contracts, compare same tests. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/dev-workflow/refactor-workflow) |

### Acceptance, regression and E2E (9)

| skill | What it does | Repo |
|---|---|---|
| [`acceptance-rigor`](skills/acceptance/acceptance-rigor/SKILL.md) | Use when about to say fixed or passing. Single metrics and loose thresholds are fake green; use a baseline. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/acceptance/acceptance-rigor) |
| [`acceptance-workflow`](skills/acceptance/acceptance-workflow/SKILL.md) | Use when accepting a fix or feature. Staged pipeline, decidable exits, fake-green defense at each phase. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/acceptance/acceptance-workflow) |
| [`e2e-run-evidence-bundle`](skills/acceptance/e2e-run-evidence-bundle/SKILL.md) | Use when E2E failure evidence mixes across runs. One dir per run, hash manifest, validator, negative case. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/acceptance/e2e-run-evidence-bundle) |
| [`e2e-suite-hygiene`](skills/acceptance/e2e-suite-hygiene/SKILL.md) | Use when governing an E2E suite: pass rate, failure attribution, which scenarios to keep, what to optimize. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/acceptance/e2e-suite-hygiene) |
| [`e2e-testing-workflow`](skills/acceptance/e2e-testing-workflow/SKILL.md) | Use when running or writing browser E2E tests. Check the index, falsifiable asserts, three-layer triage. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/acceptance/e2e-testing-workflow) |
| [`health-check`](skills/acceptance/health-check/SKILL.md) | Use when running a health check: compile, integration, unit, BDD, scenarios, contracts, graded report. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/acceptance/health-check) |
| [`regression-revert-workflow`](skills/acceptance/regression-revert-workflow/SKILL.md) | Use when fixes make it worse or the user says revert. Revert in order, verify edges, re-dispatch with context. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/acceptance/regression-revert-workflow) |
| [`task-completion`](skills/acceptance/task-completion/SKILL.md) | Use when a task ends: summarize, notify, commit, plus four closing checks and a report format. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/acceptance/task-completion) |
| [`two-tier-regression`](skills/acceptance/two-tier-regression/SKILL.md) | Use when regression must be cheap: integration first, then E2E. Pick env and scenarios once; failures loop. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/acceptance/two-tier-regression) |

### Test validity: fake green, contracts and root cause (9)

| skill | What it does | Repo |
|---|---|---|
| [`async-cleanup-ordering`](skills/testing/async-cleanup-ordering/SKILL.md) | Use when an object should be gone but is not. Find the cleanup point and prove it is really released. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/testing/async-cleanup-ordering) |
| [`flaky-test-root-cause`](skills/testing/flaky-test-root-cause/SKILL.md) | Use when tests flip red at random. Find shared residual state; accept only N green runs in a row. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/testing/flaky-test-root-cause) |
| [`regression-window-bisect`](skills/testing/regression-window-bisect/SKILL.md) | Use when a regression returns. Map the data flow, then narrow by time window and pickaxe, by symptom type. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/testing/regression-window-bisect) |
| [`runtime-write-survival`](skills/testing/runtime-write-survival/SKILL.md) | Use when a write ran but the runtime value did not stick. Three proofs: code runs, right site, last writer. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/testing/runtime-write-survival) |
| [`stacked-gate-tolerance-mismatch`](skills/testing/stacked-gate-tolerance-mismatch/SKILL.md) | Use when conditions are met but nothing fires, or you add a gate. Convert tolerances, find the clashing pair. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/testing/stacked-gate-tolerance-mismatch) |
| [`sticky-state-flag-audit`](skills/testing/sticky-state-flag-audit/SKILL.md) | Use when a symptom never recovers: stuck, permanent fail. Audit flag set/clear pairing, not races. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/testing/sticky-state-flag-audit) |
| [`symptom-magnitude-falsification`](skills/testing/symptom-magnitude-falsification/SKILL.md) | Use when an intermittent bug has many causes. Cut candidates by magnitude bounds and set difference first. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/testing/symptom-magnitude-falsification) |
| [`test-contract-mock-fidelity`](skills/testing/test-contract-mock-fidelity/SKILL.md) | Use when tests are green yet bugs slip through. Six checks on contract and mock fidelity for tests or RED. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/testing/test-contract-mock-fidelity) |
| [`windowed-alert-dedup`](skills/testing/windowed-alert-dedup/SKILL.md) | Use when alerting on N events in M hours. Dedup key, bucket length, threshold wording, release baseline. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/testing/windowed-alert-dedup) |

### Parallel dev workbench: worktree / monorepo / multi-session git (10)

| skill | What it does | Repo |
|---|---|---|
| [`git-dirty-classification`](skills/worktree-git/git-dirty-classification/SKILL.md) | Use when many dirty files block batch git work. Classify in three tiers; prove untracked before deleting. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/worktree-git/git-dirty-classification) |
| [`git-uncommitted-triage`](skills/worktree-git/git-uncommitted-triage/SKILL.md) | Use when uncommitted files piled up for days. Classify, commit by topic, never swallow another session's work. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/worktree-git/git-uncommitted-triage) |
| [`git-worktree-junction`](skills/worktree-git/git-worktree-junction/SKILL.md) | Use when working in parallel with git worktree. Create the tree, link shared deps, verify what it reads. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/worktree-git/git-worktree-junction) |
| [`monorepo-dependency-resolution`](skills/worktree-git/monorepo-dependency-resolution/SKILL.md) | Use when yarn v1 says Cannot find module or resolves elsewhere. Triage by error shape, env or code layer. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/worktree-git/monorepo-dependency-resolution) |
| [`node-modules-optimization`](skills/worktree-git/node-modules-optimization/SKILL.md) | Use when node_modules is huge or install is slow. Measure composition first, then cut in three safe steps. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/worktree-git/node-modules-optimization) |
| [`parallel-session-git-safety`](skills/worktree-git/parallel-session-git-safety/SKILL.md) | Use when other sessions commit to your repo. Ownership checks and a whitelist gate before commit or reset. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/worktree-git/parallel-session-git-safety) |
| [`symlinked-monorepo-change-verification`](skills/worktree-git/symlinked-monorepo-change-verification/SKILL.md) | Use when cross-package errors point elsewhere or commits grab extra files. Judge by pathspec. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/worktree-git/symlinked-monorepo-change-verification) |
| [`worktree-build-target-verification`](skills/worktree-git/worktree-build-target-verification/SKILL.md) | Use when a worktree build changes nothing or symbols are missing. Check resolve target, output, runtime. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/worktree-git/worktree-build-target-verification) |
| [`worktree-delivery-to-main`](skills/worktree-git/worktree-delivery-to-main/SKILL.md) | Use when merging worktree changes to main and proving they landed. Fixed order, ancestry, tree and artifact. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/worktree-git/worktree-delivery-to-main) |
| [`yarn-workspace-bin-links`](skills/worktree-git/yarn-workspace-bin-links/SKILL.md) | Use when yarn v1 .bin links point to the wrong package. Scan .bin, relink or shim, test both shells. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/worktree-git/yarn-workspace-bin-links) |

### Webpack and browser engineering troubleshooting (10)

| skill | What it does | Repo |
|---|---|---|
| [`coep-cross-origin-isolation`](skills/webpack-frontend/coep-cross-origin-isolation/SKILL.md) | Use when enabling COOP/COEP for SharedArrayBuffer, or COEP blocks assets or worker importScripts. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/webpack-frontend/coep-cross-origin-isolation) |
| [`dist-artifact-staleness`](skills/webpack-frontend/dist-artifact-staleness/SKILL.md) | Use when src changes do nothing at runtime. Three-step proof of a stale dist, then force a rebuild. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/webpack-frontend/dist-artifact-staleness) |
| [`playwright-web-scraping`](skills/webpack-frontend/playwright-web-scraping/SKILL.md) | Use when scraping with Playwright. page.evaluate traps, batch strategies, in-browser fetch and XHR capture. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/webpack-frontend/playwright-web-scraping) |
| [`publish-artifact-rewrite-gate`](skills/webpack-frontend/publish-artifact-rewrite-gate/SKILL.md) | Use when a publish script rewrites chunk references. Minified code may drop quotes; never reuse the rewriter. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/webpack-frontend/publish-artifact-rewrite-gate) |
| [`sourcemap-stack-traceability`](skills/webpack-frontend/sourcemap-stack-traceability/SKILL.md) | Use when mapping minified stacks to src lines. Release build, archived maps, lookup script, local smoke. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/webpack-frontend/sourcemap-stack-traceability) |
| [`webpack-circular-dependency`](skills/webpack-frontend/webpack-circular-dependency/SKILL.md) | Use when webpack throws Cannot access before init at startup. Find the eager re-export layer and fix it. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/webpack-frontend/webpack-circular-dependency) |
| [`webpack-dev-server-warning-triage`](skills/webpack-frontend/webpack-dev-server-warning-triage/SKILL.md) | Use when webpack dev-server floods WARNING lines. Triage unset mode, size limit, future flags, drive to zero. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/webpack-frontend/webpack-dev-server-warning-triage) |
| [`webpack-release-bundle-tuning`](skills/webpack-frontend/webpack-release-bundle-tuning/SKILL.md) | Use when the bundle is too big or stacks lack sources. Tiered builds, hidden sourcemaps, lookup, size gate. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/webpack-frontend/webpack-release-bundle-tuning) |
| [`webpack-subpath-deploy`](skills/webpack-frontend/webpack-subpath-deploy/SKILL.md) | Use when deploying a webpack SPA under a subpath, or workers throw SecurityError and pages 404. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/webpack-frontend/webpack-subpath-deploy) |
| [`webpack-worker-chunk-loading`](skills/webpack-frontend/webpack-worker-chunk-loading/SKILL.md) | Use when a bundled worker's importScripts fails or falls back to main. Chunk paths, hashes, CORS, COEP. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/webpack-frontend/webpack-worker-chunk-loading) |

### Site launch and cloud operations (10)

| skill | What it does | Repo |
|---|---|---|
| [`cloudbase-cdn-compression-limits`](skills/cloud-ops/cloudbase-cdn-compression-limits/SKILL.md) | Use when static assets are not gzip or brotli compressed. The 2MB default cap, four-step proof, fix ladder. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/cloud-ops/cloudbase-cdn-compression-limits) |
| [`cloudbase-cloud-function-ops`](skills/cloud-ops/cloudbase-cloud-function-ops/SKILL.md) | Use when deploying or debugging CloudBase functions. CLS failures, runtime inheritance, env overrides, logs. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/cloud-ops/cloudbase-cloud-function-ops) |
| [`cloudbase-collection-data-forensics`](skills/cloud-ops/cloudbase-collection-data-forensics/SKILL.md) | Use when live CloudBase collection data looks wrong. Read-only evidence, paged scans, calibrated criteria. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/cloud-ops/cloudbase-collection-data-forensics) |
| [`cloudbase-function-deploy-pitfalls`](skills/cloud-ops/cloudbase-function-deploy-pitfalls/SKILL.md) | Use when deploying CloudBase functions. Ordered checklist, five real pitfalls, acceptance checks after deploy. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/cloud-ops/cloudbase-function-deploy-pitfalls) |
| [`cloudbase-hosting-artifact-diagnostics`](skills/cloud-ops/cloudbase-hosting-artifact-diagnostics/SKILL.md) | Use when post-deploy chunks error, pages go blank or 404. Locate by artifact, upload, cache, routing layer. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/cloud-ops/cloudbase-hosting-artifact-diagnostics) |
| [`domain-reachability-diagnostics`](skills/cloud-ops/domain-reachability-diagnostics/SKILL.md) | Use when a site fails for some users or assets skip gzip. Check DNS, CDN, TLS, CORS, compression, proxies. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/cloud-ops/domain-reachability-diagnostics) |
| [`git-remote-push-secret-safety`](skills/cloud-ops/git-remote-push-secret-safety/SKILL.md) | Use when pushing a repo or suspecting a leaked key. Check visibility, tracked ignores, scan secrets first. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/cloud-ops/git-remote-push-secret-safety) |
| [`seo-indexability-audit`](skills/cloud-ops/seo-indexability-audit/SKILL.md) | Use when asking if a site can be found in search. Checklist, SERP evidence, fixes, crawl is not index. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/cloud-ops/seo-indexability-audit) |
| [`spa-static-site-buildout`](skills/cloud-ops/spa-static-site-buildout/SKILL.md) | Use when building a static site from scratch. Mirror sibling packages, i18n, visual rules, SEO, release gates. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/cloud-ops/spa-static-site-buildout) |
| [`tencent-cloud-config-automation`](skills/cloud-ops/tencent-cloud-config-automation/SKILL.md) | Use when changing CloudBase or EdgeOne via API: ACL, domains, certs, cache purge, rules. Probe and verify. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/cloud-ops/tencent-cloud-config-automation) |

### Windows local troubleshooting and automation (10)

| skill | What it does | Repo |
|---|---|---|
| [`c-disk-cleanup-playbook`](skills/windows/c-disk-cleanup-playbook/SKILL.md) | Use when freeing disk space: benefit-ordered list, jest temp and browser profiles, robocopy scans, worktrees. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/windows/c-disk-cleanup-playbook) |
| [`gitbash-terminal-pitfalls`](skills/windows/gitbash-terminal-pitfalls/SKILL.md) | Use when running CLIs in git-bash: stdin not a tty, silent --help, eaten $, drive-relative paths, lost exits. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/windows/gitbash-terminal-pitfalls) |
| [`local-network-outage-triage`](skills/windows/local-network-outage-triage/SKILL.md) | Use when the machine loses network or drops out. Disprove the network first, then port, domestic, overseas. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/windows/local-network-outage-triage) |
| [`notification-provenance-triage`](skills/windows/notification-provenance-triage/SKILL.md) | Use when a desktop notification is a mystery or false alarm. Fingerprint the text, isolate logs, verify. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/windows/notification-provenance-triage) |
| [`windows-defender-tuning`](skills/windows/windows-defender-tuning/SKILL.md) | Use when reducing Defender overhead or trying to disable it. Measure, tamper protection limits, verify reads. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/windows/windows-defender-tuning) |
| [`windows-freeze-forensics`](skills/windows/windows-freeze-forensics/SKILL.md) | Use when Windows freezes, reboots or runs out of memory. Event logs, Kernel-Power 41, paging samples, table. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/windows/windows-freeze-forensics) |
| [`windows-network-outage-diagnostics`](skills/windows/windows-network-outage-diagnostics/SKILL.md) | Use when network drops intermittently. Layer by DNS, system proxy, proxy engine; fatal logs and sampling. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/windows/windows-network-outage-diagnostics) |
| [`windows-powershell-pitfalls`](skills/windows/windows-powershell-pitfalls/SKILL.md) | Use when writing PowerShell: BOM syntax errors, & read as background, curl alias, empty exit code, popups. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/windows/windows-powershell-pitfalls) |
| [`windows-process-forensics`](skills/windows/windows-process-forensics/SKILL.md) | Use when finding who runs a process and killing leftovers for good. Win32_Process evidence, kill order. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/windows/windows-process-forensics) |
| [`windows-scheduled-tasks`](skills/windows/windows-scheduled-tasks/SKILL.md) | Use when scheduling Windows tasks or shutdown is blocked. schtasks quoting traps, WinForms toast pitfalls. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/windows/windows-scheduled-tasks) |

### Content production and cross-platform publishing (10)

| skill | What it does | Repo |
|---|---|---|
| [`bilibili-video-metadata`](skills/content-publishing/bilibili-video-metadata/SKILL.md) | Use when fetching Bilibili description, subtitles, danmaku or comments. One command, with API list and traps. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/content-publishing/bilibili-video-metadata) |
| [`content-cover-image-generation`](skills/content-publishing/content-cover-image-generation/SKILL.md) | Use when batch-generating covers or og:image. SVG template pipeline: safe zones, copy limits, cache traps. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/content-publishing/content-cover-image-generation) |
| [`external-content-to-notes`](skills/content-publishing/external-content-to-notes/SKILL.md) | Use when told to learn or record a URL. Fetch fallback, archive the original, link the index, note shapes. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/content-publishing/external-content-to-notes) |
| [`reader-first-technical-writing`](skills/content-publishing/reader-first-technical-writing/SKILL.md) | Use when writing public technical articles or revising drafts. Reader-first criteria, revision loop, traps. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/content-publishing/reader-first-technical-writing) |
| [`technical-writing-legibility`](skills/content-publishing/technical-writing-legibility/SKILL.md) | Use when writing for beginners. Quantified legibility rules, delivery gate commands, smell list. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/content-publishing/technical-writing-legibility) |
| [`video-content-learning`](skills/content-publishing/video-content-learning/SKILL.md) | Use when told to fetch or learn a video. Site routes, three verification checks, deliver notes not a summary. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/content-publishing/video-content-learning) |
| [`wechat-pc-export-playbook`](skills/content-publishing/wechat-pc-export-playbook/SKILL.md) | Use when exporting WeChat PC chats. 3.9.x via pywxdump, 4.x via a decryption tool, decoding traps. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/content-publishing/wechat-pc-export-playbook) |
| [`yuque-jianshu-fetch`](skills/content-publishing/yuque-jianshu-fetch/SKILL.md) | Use when fetching Yuque or Jianshu articles. Yuque via CDP lake format, Jianshu via generic page extraction. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/content-publishing/yuque-jianshu-fetch) |
| [`zhihu-auto-publish`](skills/content-publishing/zhihu-auto-publish/SKILL.md) | Use when auto-publishing Markdown to Zhihu. CDP drives logged-in Chrome, clipboard HTML, login gates. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/content-publishing/zhihu-auto-publish) |
| [`zhihu-fetch`](skills/content-publishing/zhihu-fetch/SKILL.md) | Use when fetching Zhihu answers or articles. Local Chrome with a saved profile, paged API not DOM scraping. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/content-publishing/zhihu-fetch) |

### 3D assets and procedural modeling (9)

| skill | What it does | Repo |
|---|---|---|
| [`asset-visual-consistency-audit`](skills/3d-assets/asset-visual-consistency-audit/SKILL.md) | Use when judging if render sets look like one family. Batch pixel stats and cross-set spread, not vibes. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/3d-assets/asset-visual-consistency-audit) |
| [`glb-asset-normalization`](skills/3d-assets/glb-asset-normalization/SKILL.md) | Use when normalizing exported glb units into engine structure. Target contract, geometry math, anchor rules. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/3d-assets/glb-asset-normalization) |
| [`glb-to-fbx-blender-headless`](skills/3d-assets/glb-to-fbx-blender-headless/SKILL.md) | Use when converting glb to fbx with headless Blender. Hierarchy, embedded textures, loader differences. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/3d-assets/glb-to-fbx-blender-headless) |
| [`gltf-glb-asset-pipeline`](skills/3d-assets/gltf-glb-asset-pipeline/SKILL.md) | Use when editing glb/gltf assets or writing a normalizer. Independent references, LOD tiers, anchor contracts. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/3d-assets/gltf-glb-asset-pipeline) |
| [`hierarchical-transform-restore`](skills/3d-assets/hierarchical-transform-restore/SKILL.md) | Use when resetting multi-part objects leaves turrets or mounts tilted. Parent-local invariant, cache re-sync. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/3d-assets/hierarchical-transform-restore) |
| [`parametric-building-catalog`](skills/3d-assets/parametric-building-catalog/SKILL.md) | Use when building a parametric building system: style, type, variant, recipe. Four layers, materials, LOD. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/3d-assets/parametric-building-catalog) |
| [`procedural-asset-visual-acceptance`](skills/3d-assets/procedural-asset-visual-acceptance/SKILL.md) | Use when visually accepting procedural assets. Machine criteria, artifact freshness, fake-green list. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/3d-assets/procedural-asset-visual-acceptance) |
| [`reference-driven-procedural-modeling`](skills/3d-assets/reference-driven-procedural-modeling/SKILL.md) | Use when tuning procedural models to reference images. Separation, silhouette measurement, IoU, anti-cheat. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/3d-assets/reference-driven-procedural-modeling) |
| [`tripo-unit-model-pipeline`](skills/3d-assets/tripo-unit-model-pipeline/SKILL.md) | Use when handling Tripo character models. Stretch metrics, measured params, axis, scale and rest-pose diff. | [repo](https://github.com/yyc-git/OpenSkills/tree/main/skills/3d-assets/tripo-unit-model-pipeline) |
<!-- INDEX:END -->

## Use the gates on your own repo

Both scripts are self-contained (Python standard library only) and work on any repo:

```bash
python tools/scan_sensitive.py --root <your-repo> --rules tools/your-patterns.txt --list   # HIGH must be 0
python tools/validate_repo.py --root <your-repo> --skip-readme --any-license --only skills/<category>
```

- The scanner matches a **word list** (`LEVEL|regex|note`); the bundled list is an example — replace it with your own. It is not a secret scanner; pair it with `gitleaks` / `trufflehog` for real credential leaks.
- The validator checks frontmatter, required sections, code fence languages, relative links, and that the **「判据」 (verification) section contains executable/measurable evidence** — a command, exit code, threshold or observable; prose alone fails.
- Full guide: [docs/use-on-your-own-repo.md](docs/use-on-your-own-repo.md); CI config: `.github/workflows/validate.yml`.

## Disclaimer

- These skills come from real project experience and have been sanitized and generalized; they are **not guaranteed** to hold on your stack, versions or platform, so verify them yourself against the criteria.
- Operations on third-party platforms (Zhihu, Cnblogs, CloudBase, EdgeOne, Blender, etc.) follow the platform's latest documentation.
- Issues and pull requests sharing your own practices and pitfalls are welcome.

## Development

```bash
python tools/scan_sensitive.py                    # sensitive scan, HIGH must be 0
python tools/validate_repo.py                      # frontmatter / required sections / link checks
python tools/gen_readme.py --write                 # rebuild the skill index in README.md (Chinese)
python tools/gen_readme.py --write --lang en       # rebuild the index in README.en.md from descriptions.en.json
```
