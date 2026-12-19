---
name: tripo-unit-model-pipeline
description: Use when 处理 Tripo 生成的角色模型上传/扭曲诊断。stretch 度量、参数实测值、轴/尺度/rest 差异与谱系判族。
license: MIT
tags: [tripo, character-model, skinning, distortion, blender]
---

# Tripo 单位模型链路（生成 → 上传 → 运行时播动画）

> 三条铁律：**只信 stretch / 末梢位置度量** · **rig 与动画必须同谱系** · **逐轴缩放是必要之恶**。

## 何时用

- 在场编辑器 / 上传链路里封装 Tripo，或落槽 LOD1/LOD2
- 真机播动画**扭曲 / 躺倒 / 变厚 / 无纹理 / 手被拽走 / 横着走**
- 骨骼转换器处理 Tripo 产物出现异常（骨名不匹配、权重异常）
- 要把「扭曲」做成可自动判定的门禁

## 怎么用

按下列顺序做：走唯一正确链路 → 用 stretch / 末梢坐标度量 → 核对参数实测值 → 分族（躺倒 / 上游差异 / 横着走 A/B）→ 选路线。

## 一、链路（唯一正确形态）

```text
Tripo 生成（prompt 建议 T-pose + face_limit 按 LOD）
  → rigModel({ model: "<rig-model-id>", rig_type: "biped" })      ← 该链路禁传 spec
  → convertModel({ format: "FBX", texture_packaging: "zip", fbx_preset: "mixamo",
                   texture_size: 1024(LOD1) / 512(LOD2), texture_format: "JPEG",
                   scale_factor: 0.998024 })
  → zip 原样落槽（编辑器不做 FBX→GLB、不做骨骼规范化）
  → 运行时 parseModelData(zip) → processTripoZip → parseFbx
```

**禁止**：在编辑器侧 `FBXLoader → GLTFExporter → GLB → normalizeUnitModel`（这条路径产生躺倒（缺 +90°X）、无纹理（base64 异步）、贴图错（images 覆盖）、扭曲（skin 双写）四个症状）。

## 二、扭曲的唯一可信判据 = stretch

骨骼名/数量/矩阵全对**不代表**蒙皮正确（实测连续 8 轮测试全绿但真机扭曲）。

```text
stretch = zip → processTripoZip（与运行时同路径）
        → FBXLoader.parse
        → 播一个同族动画到 t=0.5s
        → SkinnedMesh 逐顶点算蒙皮后世界坐标
        → 每三角形 max(动画后边长 / rest 边长) → 全体 p50/p95/p99/max + 按骨聚合
```

- 工具形态：`node scripts/model-distortion-check.mjs <zip>`（exit 0 = p95 ≤1.40）。
- **达标线 1.40**：已知正常样本 1.304、1.356；坏样本 1.771 / 1.718 / 1.889。
- fbx **不能直接渲染量**：FBX 是 Z-up，直加载得 `aspect≈0.29`（假躺倒）→ 必须走 `processTripoZip`。

## 三、参数（实测值，别猜）

| 参数 | 正确值 | 错法后果 |
|---|---|---|
| `face_limit` | SDK 真字段（查 `types/index.d.ts`） | 写成 `faceLimit` → 静默忽略，要 15000 面出来 150,000 顶点 |
| `spec` | **zip + 骨骼转换链路：不传**（传了会出 23 骨 mixamo 命名 → 大量 `unmatchedBones`、`renameCount=0`、stretch 2.10） | 但别把「禁 spec」推广到所有链路：**直连动画链路要 `spec:"vrm"`**。口径 = `spec` 只决定**骨名**，不决定 rest、也不决定空间朝向 |
| `scale_factor` | `0.998024` | 对齐原生骨架身高 99.8024（FBX 基准 100/厘米） |
| `fbx_preset` | `mixamo` | 只改导出朝向/绑定约定，不改骨骼名（产物仍是默认命名） |
| 生成 prompt | 追加 `T-pose` | T-pose 产物臂展 87.6~94.9 ≈ 官方 90.35 → 逐轴缩放的 x 从 2.465 降到 1.03 |
| `format:GLTF` + `texture_packaging` | 不可组合 | 服务端 `1004` 拒绝（仅 FBX 支持 texture_packaging） |

## 四、扭曲根因族（按证据排序）

1. **逐轴缩放放大比例偏离**：网格逐轴缩放到官方 LOD2 bbox。模型手臂贴身 → x 放大 2.465 倍；模型比官方薄 → 厚度放大 1.16~1.38 倍（=「变厚」）。scale=(1,1,1) 的老样本无变形。
2. **权重过硬**：`maxWAvg`（平均最大权重）老样本 0.765 / 坏样本 0.886 → 关节混合少 → 突变更明显。
3. **顶点数超需求**：41 骨管 15 万顶点 → 自动权重稀释（15,000 面级才接近老样本的 14,937）。

**骨架结构不是变量**：老样本 / 新样本全部 41 骨 / 18 Twist / 0 手指 / 同名同层级 → 「上游算法变了」在骨架层无证据。

## 五、禁止重试的修法（都是实测定论，别再试）

| 修法 | 实测结果 |
|---|---|
| 用别的模型 restPose 强对齐 | 1.718 → **2.368**（跨模型 rest pose 不可迁移） |
| 关 official restPose（对齐/缩放/boneInverse 全跳） | 1.594 / 1.599 / 1.995（都更差） |
| 只把逐轴缩放改统一缩放（网格不动、骨骼仍贴官方） | **2.573**（骨骼网格错位） |
| 朴素按距离重算权重（最近 3 骨 / 1/d^2.5） | 3.1~6.8（忽略层级/关节） |
| 邻接权重平滑（2 轮 α=0.5） | 1.78~1.95（破坏关节必要硬度） |
| 删模型手指骨 / 改动画手指轨 | 对 23 骨模型无效（扭曲来自权重） |

「模型骨架必须与官方参考骨架一致」是骨骼转换链路的前提，不是可选优化 —— 也解释了为什么「同一操作换个模型就坏」。

## 六、诊断脚本（临时目录即可，需要长期化再搬 `scripts/`）

| 脚本 | 用途 |
|---|---|
| `measure-distortion.mjs` | stretch 度量（支持 `--rest-pose` / `--no-rest-pose` 对比） |
| `probe-d7-scale.mjs` | 打印逐轴缩放值（一条命令看变形量） |
| `probe-report.mjs` | 打印转换 report 全字段（unmatchedBones / renameCount / mergedTwistCount） |
| `dump-bones.mjs` | 列出 zip 内 fbx 的骨骼名/数量/bbox |
| `dump-bone-rot.mjs` | 两样本逐骨 rest 世界旋转差 |
| `probe-bone-length.mjs` | 逐骨段长 vs 参考 |
| `probe-weight-quality.mjs` | 转换前后权重和 / maxWAvg |
| `reweight-experiment.mjs` | 权重实验（`--no-reweight` = 原始度量基线） |

## 七、工程坑（环境层）

1. **改完转换器必须同步依赖副本**：依赖可能以**拷贝**形式存在于多处 `node_modules`，`npm run build` 后要 `cp -r dist <各 node_modules>/<pkg>/`，否则实验跑的还是旧代码（实测：改了统一缩放但输出完全不变）。
2. **`processTripoZip` 返回对象**：`{ fbxData, report, warnings, textureCount, fbxByteLength }`，要取 `.fbxData`。
3. **`FBXLoader` 在 Node 需 shim**：`document.createElementNS/createElement` + `globalThis.window.URL`。
4. **余额**：`code=2010 Insufficient balance` 时生成与减面接口都失败 → 先查余额再排实验（余额接口 `GET /v3/account/balance`；无任务列表接口）。

## 八、轴向 / 尺度 / rest 三重差异

### 两种导出各缺一半

| 来源 | 身高轴 | 尺度 | 骨骼 |
|---|---|---|---|
| `rig` 的 GLB | **Y-up** | 1.0 m | 65 根 `mixamorig:*` |
| `convert` 的 FBX | **Z-up** | 99.8（游戏单位） | 52~65 根 |
| 内置参考资产 | **Y-up** | 99.8 | 52 根 |

→ **FBX 进游戏会绕 X 侧躺 90°**（「侧着走路」的真因）；要 Y-up 就导出 **GLTF** + `scale_factor` 烘到游戏单位。`pivot_to_center_bottom` / `texture_packaging` / `fbx_preset` **仅 FBX 有效**，对 GLTF 传会 400。

### `spec:"mixamo"` 只改骨名，不改 rest

逐骨 rest 局部四元数（参考 vs 新 rig）：腿 `upleg` **177.7~178.9°**、肩 131~174°、均值 **40.2°**。动作按参考 rest 录制 → 套到 rest 差 180° 的腿骨 → 腿侧向甩 + 手方向错。**`spec` 只保证命名可比；要直接吃现成 clip，必须 rest 对齐或重定向。**

### 判据纪律

- **判据不能循环**：把 `boneInverses` 改成「当前世界矩阵的逆」再量偏差必为 0 —— 那是定义不是修好。
- **`bindDev` 不是判别量**：老样本 80.8、坏模型 90.6 同量级（它量的是「几何姿态 ≠ bind 帧」这一普遍现象）。
- **视觉不作判据、且不能只看一张图**：必须多机位（前/后/左/右）+ 同帧 + 与正确参照并列。
- **参照必须同族**：拿 A 类型的动画测 B 类型会得出「朝向差 90°」的假结论。
- **基准必须走真实管线**：老样本也要过 `processTripoZip` 再比；手搓 `loadFbx→convertToMixamo→exportFbx` 的临时 harness 会产出坏资产。
- **先确认工具真被调用**：grep `dump(` 会漏掉 `dump?.(`。

### 已证伪的修法（别再试）

整根转 ±90°（相对差不变）｜只转网格 + 逆绑定共轭（bind 破）｜手写重定向三种乘法全灭（`pre` / `conj` / `post`：都「不破面但四肢被撑开」，末梢坐标超参考 4~10 倍）｜加载时抄参考骨架 rest（偏差 0→61% 身高）｜给单根骨加固定内收角（只对特定动画成立）｜`retargetClip`（躯干拉长破面）｜循环论证式 `stabilizeBind`｜换参考 LOD（仍扭）。

## 九、末梢位置判据（骨旋转差 = 0 是假绿）

同一帧测老样本 vs 新 rig 的 22 根同名骨**局部四元数全 0.0°（mean 0）**，但末梢世界坐标差 4~10 倍：

| 指标（归一化 / 身高） | 老样本 | 新 rig + 手写重定向 |
|---|---|---|
| 左手 x | 0.099 | 0.416 |
| 左脚 z | 0.061 | 0.587 |
| 右脚 z | −0.045 | −0.630 |

→ **唯一可信判据 = 末梢（手/脚）归一化世界坐标**。旋转/矩阵/骨名全对照样代表不了姿势对。落地工具：

- `window.__limbProbe()` —— 打印两模型手/脚/膝归一化坐标；
- `window.__limbGate()` —— 阈值门禁：手 |x|差 ≤0.15、脚 |x|差 ≤0.30、脚 z 差 ≤0.25（相对身高），返回 `{pass, items, failed}`；
- 负例自证：对已知坏样本调用必须 `pass=false`。

**根因边界**：新 rig 与动作库的 rest 不只差旋转，还差关节相对位置 / 骨长比例 → 只改旋转是「旋转对、位置错」；重蒙皮式 re-pose 是「权重没改 → 破面」。**「新 rig + 现成动作库 + 手写重定向」这个组合不可行**。

**分析型 URL 必须整套复现**（漏一项就制造假缺陷）：`?fbx=…&retarget=…&retargetMode=pre&yaw=-90&clipScale=…&anim=…`；漏 `clipScale` → 骨骼位移（厘米制）把模型推飞，看着像破面。

## 十、模型「横着走」= 先分两族

区分四种病象：**躺倒/侧躺**（轴向上：FBX Z-up 进 Y-up 管线）｜**横着走-A：空间前向差 90°**｜**横着走-B：动画源与 rig 不同谱系**｜**扭曲**（绑定/权重）。判据别混用。

| 族 | 判别方法（0 花费） | 修法 |
|---|---|---|
| **A 前向轴差** | 同机位量 `__torsoFacing().forward`：模型 vs 内置资产差 ≈90° | 引擎侧常量 yaw |
| **B 动画源谱系不符** | 换用**该 rig 自己的动画**后位置姿态正确 ⇒ 病在动画源 | 换动画源，**yaw 怎么调都不会好** |

- **量朝向必须同时量位移**：只量 `forward` 会漏掉「面朝 A 轴、位移 B 轴」。取两帧髋/重心世界坐标差算位移向量，再与 `forward` 求夹角（≈90° = 横着走）。
- **跨骨架不能只凭一个朝向钩子比较**：靠左右上臂**骨名**推肩线，不同骨架骨名匹配不等价。跨族结论只能来自：内置资产同口径（同族）/ 运行时实跑 / 人目视。
- 典型陷阱：拿给内置骨架编的动作去驱动 52/65 骨的新 rig → 无论 yaw 是 0 / −90 / +90 都「还是横着走」，因为是 B 族。

### 三个参数各管一件事

| 参数 | 管什么 | 不管什么 |
|---|---|---|
| `spec`（rig） | **骨名**（mixamo/vrm/tripo/actorcore/unity/unreal） | rest、空间朝向 |
| `export_orientation`（convert） | **前向轴**（默认 `+x`；可选 `+x/-x/-y/+y`） | 骨名 |
| `fbx_preset`（convert，仅 FBX） | FBX 兼容预设（`mixamo`） | 骨名、朝向本身 |

### `export_orientation` 实测对朝向零作用

同 rig 任务跑 `-y` vs `+y` 两次 convert：文件字节相同、几何顶点指纹相同、根节点四元数相同、包围盒相同。**FBX 在模型节点烘焙的是「绕 X +90°」（Z-up→Y-up 的上轴转换），前向恒为它自己的 +X**；`export_orientation` 只改元数据。

- `export_orientation:"mixamo"` **不是合法值**，API 直接 400：`allowed values: +x, -x, -y, +y`。
- 尺度随格式走：**FBX 基准 100/厘米** → `scale_factor = NATIVE_RIG_HEIGHT/100`；**GLTF** → `NATIVE_RIG_HEIGHT`（单位对不上 = 动画髋部轨道把模型推飞）。
- GLTF 传 FBX-only 参数会 400 → 请求体必须按 `format` 分支拼装。
- ⇒ 前向轴差 90° 只能在**引擎侧**对齐，不要在 convert 参数上继续烧钱。

### 排障顺序（先归因再花钱）

0. **先定基准，且基准必须自证**：只认**运行时实际用的内置资产**；来历不明的「老样本」未经验证不得当基准（先看它配自己动画时是否自洽）。`bindDev` 不是判据（内置资产配自身动画也可能很高，但运行时正常）。
1. **资产级探针（0 花费）**：用 `__torsoFacing()` 量 `shouldersLat/forward`，与内置资产同口径对齐才算过；跨骨架不成立。
2. **归因到参数层**：`forward` 差 90° 且 `export_orientation` 是 GLTF 分支 → 改 FBX 全链。
3. **引擎 yaw 只是临时对照手段**，不是交付态；asset 侧对齐好就不该再靠它。
4. 真链路（花额度）只在 ①② 都过之后做，且**只用 convert，不重绑**（保住已验过的 rig 任务）。
5. 调 API 纪律：**提交与轮询拆成两次调用**（长轮询会撞 IPC 响应超时，而提交请求已发出且可能已扣费）；丢了 task_id 可用 `performance.getEntriesByType('resource')` 过滤 `/v3/tasks/` 反查。

## 十一、换产物格式 = 一次「契约切换」

只要产物字节形态变了（GLB↔FBX↔zip），任何**按旧格式解析**的本地校验/门禁都会静默降级为 no-op，而 warning 文案让它看起来像正常放过：

| 消费面 | 换 FBX 后的后果 | 修法 |
|---|---|---|
| 面数门禁 reader（只认 GLB magic） | FBX 恒 `null` → `decisionOf(null)=ok` → 「超面→重试」永远不可达 | 按形态分派 reader（FBX 用 `FBXLoader`）；**解析失败必须 throw 或退化为 retry，禁止静默 ok** |
| 上传白名单（`accept=".glb,.zip"`） | 没有 `.fbx` ⇒ 直传分支物理不可达 | accept 加 `.fbx` + 同步冻结表与 i18n 文案 |
| 落盘扩展名（硬编码 `zip`） | FBX 字节被命名成 `.zip` | 按字节嗅探（`Kaydara FBX Binary` / ASCII 头）决定扩展名与落槽名 |
| 死分支 / 死常量 | `format==="FBX"` 守卫与 GLTF 常量不可达 | 收窄类型到实际唯一值、删守卫与死导出 |
| 注释与文档 | 相邻注释同时写「产物就是 GLB」与「已兼容 FBX」 | 改成「形态三选一 + 字节嗅探分派」单一口径 |

配套：改格式同时**加一条能证伪的门禁测试**（超面 FBX 必须触发第二次更小 `face_limit`；损坏字节不得静默放过）。**改了分支就必须给该分支用例**：只测「无效字节被拒」的 else 分支 = 假覆盖。**文档也算传播面**（specs / 方案 / 相邻注释同轮改掉）。

## 十二、路线选择（最新推荐）

**Tripo 只出模型，绑骨 + 动画交外部（如 Mixamo）**，动机 = B 族根因是「动画源与 rig 不同谱系」，只要骨架与动画同源，问题从源头不存在，还省掉 rig 额度。

1. Tripo **只生成模型**（不调 rig）→ 导 FBX（`texture_packaging:"embedded"`、贴图 JPEG、面数按 LOD）；
2. 人工上传到绑骨服务 → 自动绑骨（仅双足人形；高模容易被拒，LOD1/2 已减面正合适）→ 挑动画 → 下载 **FBX Binary / With Skin / 30fps**；
3. 回来量「面朝 × 位移夹角」定 `modelYawDeg`（骨架换了常量必须重标，不要沿用旧值）→ 落槽 → 看正前方行走。

要点：与旧转换链路同族，但现产线已能直接吃 FBX，不需要再过度转换；代价是网页手动流程。**不能用 `/animations/retarget` 替代**：官方文档明确 `animation` / `animations` 只接受 `preset:*`、`input` 只收已绑骨任务的 task_id，没有自定义动画入口。

已定方案（实测通过）：`rig(model=<新版>, spec="vrm")` + `retarget(animation=preset:*)` + 引擎侧 `yaw=-90` = 零扭曲。注意 vrm 骨名是另一套命名 → 需要一个骨名规范化器（mixamo / VRM / Tripo / actorcore / unity → canonical key）给所有位置探针复用。
量化对照（归一化身高=1）：失败版 左手 x 0.416 / 脚 z ±0.6；通过版 左手 x 0.139 / 脚 z −0.20~0.15。**posedEdgeRatio 都 ≈0.99 → 没有拉伸 ≠ 姿势正确**。

## 判据

- `node scripts/model-distortion-check.mjs --self-test`：正常样本 exit 0 / 坏样本 exit 1。
- 末梢位置门禁（手 ≤0.15 / 脚 ≤0.25 相对身高）+ 面朝与位移夹角 ≈0° + 人目视正/侧视图。
- 基准必须来自运行时实际渲染的资产；基准先自证。
- 所有「姿势修复」先报末梢坐标，再动手；先证伪「是重定向问题还是资产问题」。
- 换格式时传播面逐项核过 + 新增分支有用例断言。

## 常见坑

- 骨名/矩阵全对就判蒙皮正确 → 真机扭曲；只信 stretch 与末梢坐标。
- 拿 `bindDev` 当判据 → 好样本也高。
- `bindDev` 类度量不先 `updateMatrixWorld(true, true)` → 得到「所有样本都坏」的假象。
- 拿非内置/来历不明的样本当基准 → 整条推理链建立错样本上。
- `spec` 一禁到底 → 直连动画链路本来需要 `spec:"vrm"`。
- `face_limit` / 布尔参数拼错 → 静默忽略，面数不对才发现。
- `export_orientation` 当朝向修复 → 零作用，白烧额度。
- 改完转换器不更新依赖副本 → 实验跑的是旧代码。
- 手写跨骨架重定向试到第 4 版 → 第一版不过就换成熟实现或换路线。
- 拿给别的骨架编的动作驱动新 rig → B 族，yaw 怎么调都好不了。

## 相关

- `glb-to-fbx-blender-headless`：转换与加载器层级差异。
- `glb-asset-normalization`：落槽后的层级/锚点/朝向契约。
