---
name: glb-to-fbx-blender-headless
description: Use when 用 Blender 无头把 glb 转成 fbx 并验证。层级/贴图内嵌/加载器差异的硬判据与踩坑。
license: MIT
tags: [blender, fbx, glb, headless, 3d-assets]
---

# glb → fbx（Blender headless）

## 何时用

- 目标运行时 / 资源目录只吃 **FBX**，源模型却只有 `.glb`
- 用户说「暂时用这个 glb，后面再换正式模型」—— 机制不吃 glb，先用 Blender 转一份
- 转换后「模型丢纹理 / 层级没了 / 加载出来少一层」
- 要在没有 GUI 的机器上装 Blender 扩展或渲截图

## 怎么用

### 1. 找 Blender 与选版

```bash
# 不在 PATH 上，which blender 为空 ≠ 没装
find /c/Program\ Files "/c/Program Files (x86)" /d/ -maxdepth 4 -iname "blender.exe" 2>/dev/null
```

选版判据：

- 要装扩展 / 用新版 glTF 导入器 / 要 EEVEE Next → 新版（4.5 LTS 一类）
- 只跑老的 `export_scene.fbx` 参数集 → 旧版（2.93 一类）也能跑，但优先新版（下文参数在新版仍兼容）

### 2. 转换脚本

```python
# usage: blender -b -P convert-fbx.py -- <in.glb> <out.fbx>
import sys
import bpy

argv = sys.argv
argv = argv[argv.index("--") + 1:] if "--" in argv else []
src, dst = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)   # 清场：避免默认 Cube/Camera 混进 FBX
bpy.ops.import_scene.gltf(filepath=src)

def walk(ob, depth=0):
    mesh_name = ob.data.name if ob.type == "MESH" else "-"
    print("  " * depth + "- %s [%s] mesh=%s" % (ob.name, ob.type, mesh_name))
    for c in ob.children:
        walk(c, depth + 1)

for ob in bpy.context.scene.objects:
    if ob.parent is None:
        walk(ob)

bpy.ops.export_scene.fbx(
    filepath=dst,
    use_selection=False,
    global_scale=1.0,
    apply_unit_scale=True,
    apply_scale_options='FBX_SCALE_NONE',
    bake_space_transform=False,
    object_types={'EMPTY', 'MESH'},
    use_mesh_modifiers=True,
    mesh_smooth_type='OFF',
    use_tspace=False,
    use_custom_props=False,
    path_mode='AUTO',          # 内嵌贴图用 COPY/AUTO + embed_textures=True，避免散落 png
    embed_textures=True,
    batch_mode='OFF',
    use_metadata=True,
)
print("=== EXPORTED: %s ===" % dst)
```

运行（原生程序，路径用正斜杠 + 引号）：

```bash
"<blender>/blender.exe" -b -P build/convert-fbx.py -- \
  "C:/work/in.glb" \
  "C:/work/asset/<cat>/model_<Model>_lod1.fbx"
```

### 3. 反向导入验证（必须做，不验 = 不知道层级有没有保住）

```python
# verify-fbx.py 关键段
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=src)
roots = [o for o in bpy.context.scene.objects if o.parent is None]
print("root_count=%d" % len(roots))
# 逐层 walk 打印 name/type
```

判据：

- **`root_count` 必须 = 1**（对应 glb 的单一根 EMPTY）
- 各层 `MESH` 数量与源 glb 一致
- 层级链与源一致（例：`RootVehicle_Tank[EMPTY] → Body.001[MESH] → Turret[MESH] → GunBarrel[MESH]`）

### 4. 先解析 glb 结构再转

glb 头 12 字节，`byteLength` 在 offset 12（uint32 LE），JSON chunk 从 offset 20 开始。读出来 `gltf.nodes` / `gltf.scenes[0].nodes` 就能打印完整节点树、确认 `skins` / `animations` 为 0（机械类模型无骨骼/无动画的判据）。

### 5. 贴图必须内嵌（最常见的「导出后丢纹理」）

**根因**：Blender 的 FBX 导出器**只能内嵌「能从磁盘读到」的贴图**。glTF 导入的贴图只是 `packed=True` 在内存里，`img.filepath` 指向**临时目录**（`%TEMP%/gltfimg-xxxx/xx.png`）→ 导出时读不到 → FBX 里只写外部相对路径（`RelativeFilename`），**位图数据为空**。

`bpy.ops.file.pack_all()` 不够：实测 pack_all 成功 + `embed_textures=True` 后 FBX **字节数一模一样**、依然 `Content=0`。

正解：导出前把 packed 图 **save() 落盘**：

```python
for img in bpy.data.images:
    name = os.path.basename(img.name)
    if not name.lower().endswith(('.png', '.jpg', '.jpeg')):
        name += '.png'
    p = os.path.join(outdir, '_tex_' + name)
    img.filepath_raw = p
    img.file_format = 'PNG'
    img.save()          # ← 关键：真正写盘后导出器才能读到并 embed
```

再 `export_scene.fbx(..., path_mode='COPY', embed_textures=True)`。

材质诊断（先确认贴图真的接上了）：

```python
for mat in bpy.data.materials:
    for node in mat.node_tree.nodes:
        if node.type == 'TEX_IMAGE':
            links = [l.to_node.name + '.' + l.to_socket.name
                     for l in mat.node_tree.links if l.from_node == node]
            print('mat=%s image=%s -> %s' % (mat.name, node.image.name, links))
```

应看到 `-> ['Principled BSDF.Base Color']`；没接上则贴图不会被导出。

校验判据（不验 = 不知道贴图在不在）：在 FBX 二进制里搜 PNG/JPEG 魔数 + 数 `Content=` 出现次数：

```js
// inspect-fbx.cjs
const png = [0x89, 0x50, 0x4e, 0x47];
let hits = 0;
for (let i = 0; i < b.length - 4; i++)
  if (b[i] === png[0] && b[i+1] === png[1] && b[i+2] === png[2] && b[i+3] === png[3]) hits++;
console.log('PNG_magic_hits=' + hits, 'Content=' + (s.split('Content').length - 1));
```

- 合格：`PNG_magic_hits >= 1` **且** `Content >= 1`（对照一个已知可用的内嵌 fbx：`Content=1`、约 2 MB）
- 不合格：`PNG_magic_hits=0`、`Content=0`（即使 `Media` / `Video` / `RelativeFilename` 有值 —— 那只是外部引用壳子）

产物要干净：`path_mode='COPY'` 会把落盘的贴图复制到 fbx 同目录 → 资源目录里多出 `_tex_*.png` 杂物。做法：导出到临时输出目录，然后**只把 `.fbx` 搬进**资源目录。

### 6. FBXLoader 会折叠「单 Group 根」→ 固定 `children[N]` 会错位

**现象**：同一套模型，走 glb 时层级是 `Scene(wrapper) → root(EMPTY) → Body → Turret → GunBarrel`，走 FBX（three 的 `FBXLoader`）时变成 `root → Body → Turret → GunBarrel` —— **少了一层 wrapper**。

原因：three 的 `FBXLoader` 对「只有一个 Group 作为根」的 FBX 会把它折叠掉（见 `FBXLoader.js` 的 `parseScene`）。

**后果**：代码里写死 `group.children[0].children[0]` 时：

- glb 路径：`children[0]` = root(EMPTY) → `.children[0]` = Body ✅
- fbx 路径：`children[0]` = Body（已上移一层）→ `.children[0]` = **Turret**（或直接 `undefined`）❌

**正解（下钻式解析，兼容两种树）**：

```ts
// 沿 children[0] 下钻到第一个带 geometry 的节点（= 真正要测量的 Body），再取子层级
export let getRigidBodyParts = (group) => {
    let body = group
    while (body != null && body.geometry == null && body.children.length > 0) {
        body = body.children[0]
    }
    if (body == null || body.geometry == null) {
        throw new Error(`模型层级不符合约定：在 "${group?.name}" 中找不到带 geometry 的 Body 节点。`)
    }
    let turret = body.children[0]
    if (turret == null) throw new Error(`Body "${body.name}" 下没有 Turret 子节点。`)
    let gunBarrel = turret.children[0]
    if (gunBarrel == null) throw new Error(`Turret "${turret.name}" 下没有 GunBarrel 子节点。`)
    return [body, turret, gunBarrel]
}
```

口诀：**禁按固定 `children[N]` 索引取模型层级**（glb/fbx 加载器包装层数不同）；改「下钻到特征节点」+ **结构不符直接抛错**（不要静默传 `undefined`）。

### 7. 配套：lod2 与 snapshot

- 用户确认「lod2 和 lod1 暂时用同一个模型」→ `cp model_X_lod1.fbx model_X_lod2.fbx`
- snapshot：`cp <已有快照>.png snapshot_<Model>.png`

### 8. headless 装插件 / 渲截图

**插件（extension）在 headless 下装不了 → 手动解压**：`bpy.ops.preferences.extension_install(...)` 在 `-b` 模式下报 `could not be found`（只存在于 GUI 上下文）。正确做法：把扩展 zip **解压到用户扩展目录**，再 `addon_enable`：

```bash
EXT="$APPDATA/Blender Foundation/Blender/4.5/extensions/user_default/<addon-id>"
mkdir -p "$EXT" && unzip -q -o <addon>.zip -d "$EXT"
```

```python
import bpy
r = bpy.ops.preferences.addon_enable(module='bl_ext.user_default.<addon-id>')  # FINISHED = 可用
```

- 仓库内源码也可 `sys.path` 直加载，绕过安装（依赖工具自带 `load_addon()` 的话优先用它）。
- **`--factory-startup` 会连 glTF 导入器一起禁掉**：此时 `bpy.ops.import_scene.gltf(filepath=...)` 报 **`Error: Please select a file`**（看着像参数没传，实则导入器没注册）。修法二选一：**不加 `--factory-startup`**，或加 `--python-expr "import bpy; bpy.ops.preferences.addon_enable(module='io_scene_gltf2')"`。判据：先跑 `blender -b --python-expr "import bpy;print('GLTF_OK', hasattr(bpy.ops.import_scene,'gltf'))"` 确认，再谈路径对不对。

**渲截图：引擎选错会得到「干净但无色」或「全白」的图**：

| 引擎 | 出图 | 纹理 | 用途 |
|---|---|---|---|
| `BLENDER_WORKBENCH` | 快 | **不显示贴图**（纯灰体块） | 只看轮廓/几何/破面 |
| `BLENDER_EEVEE_NEXT` | 可以 | 显贴图（需 world + 灯光） | **验收截图 / 材质对账用这个** |

最小 EEVEE 截图骨架（自动框相机 + 白背景 + 太阳光）：

```python
bpy.ops.import_scene.gltf(filepath=p)
ob = [o for o in bpy.data.objects if o.type == 'MESH'][0]
bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
ctr = sum(bb, Vector()) / 8
size = max(max(v[i] for v in bb) - min(v[i] for v in bb) for i in range(3))
cam_data = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cam_data); sc.collection.objects.link(cam)
d = size * 2.2; cam.location = ctr + Vector((d * 0.7, -d * 0.85, d * 0.7))
cam.rotation_euler = (ctr - cam.location).normalized().to_track_quat('-Z', 'Y').to_euler()
sc.camera = cam
w = bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True   # 不建 world 会 AttributeError
w.node_tree.nodes['Background'].inputs[0].default_value = (1, 1, 1, 1)
sun = bpy.data.lights.new('s', 'SUN'); so = bpy.data.objects.new('s', sun); sc.collection.objects.link(so); sun.energy = 3.0
sc.render.engine = 'BLENDER_EEVEE_NEXT'; sc.render.resolution_x = 400; sc.render.resolution_y = 400
```

**`read_factory_settings(use_empty=True)` 后 `scene.world` 是 `None`** —— 不先建 world 就改 `sc.world.color` 必定 AttributeError（不是渲染器问题）。

自研渲染器出全白 ≠ 模型坏了，先用 Blender 证伪：

1. Blender 导入该 glb，打印 `len(data.vertices) / len(data.polygons) / dimensions` —— 读得出来 ⇒ 文件是好的；
2. 看 glb 的 accessor 是否缺 `bufferView`（sparse / 直接引用结构）→ 自研渲染器不支持这类布局；
3. 结论落成「哪条工具不能用于该资产」而不是「资产坏了」。

## 判据

- 反向导入 `root_count == 1`，各层 `MESH` 数量与层级链与源 glb 一致。
- FBX 内 `PNG_magic_hits >= 1` 且 `Content >= 1`；资源目录内无散落 `_tex_*.png`。
- 消费端解析用下钻式，不依赖固定 `children[N]`；结构不符直接抛错。
- headless 跑 glTF 导入前先确认 `hasattr(bpy.ops.import_scene, 'gltf')` 为真。

## 常见坑

- `export_scene.fbx` 不认 `version='BIN7400'`（旧版报 `TypeError: keyword "version" unrecognized`）→ 删掉该参数，默认就是二进制 FBX。
- `.py` 注释必须 `#`，写成 `--` 会 Python 语法错。
- 脚本路径参数用正斜杠 + 引号（Blender 是原生程序，MSYS 路径不转换）。
- 导出后模型丢纹理：先按「贴图必须内嵌」查 packed 图有没有 save() 落盘，别只加 `pack_all()`。
- FBX 里 `Media` / `Video` / `RelativeFilename` 有值 ≠ 有贴图，必须数 `Content=` 与魔数。
- 加载树少一层：是 loader 折叠了单 Group 根，不是资产错 —— 改解析写法，不要回去改资产层级。
- `--factory-startup` 下导入器缺失的报错是 `Error: Please select a file`，别去怀疑路径。

## 相关

- 同族：`gltf-glb-asset-pipeline`（规范化与判定）、`glb-asset-normalization`（层级/锚点契约）。
