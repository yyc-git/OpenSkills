# GLB 容器内部与体积账（实测）

## 1. 容器结构

```text
[0..12)        header: magic 'glTF'(0x46546C67) / version / totalLength
[+0..)         chunk0: length(4) type(4)='JSON' body=JSON(utf-8, 空格填充)
[+0..)         chunk1: length(4) type(4)='BIN ' body=binary buffer
```

解析要点：

- chunk 的 `length` **不包含** 8 字节头；下一 chunk 起点 = `off + 8 + length`。
- type 用 `struct.pack('<I', ctype).decode('ascii', 'ignore').strip('\x00')` 读，不要硬编码字节序。
- `bufferViews[].byteOffset` 是相对 **BIN chunk 起点**，不是文件起点。

## 2. accessor componentType 速查

| 值 | 类型 | 字节 |
|---|---|---|
| 5120 | BYTE | 1 |
| 5121 | UNSIGNED_BYTE | 1 |
| 5122 | SHORT | 2 |
| 5123 | UNSIGNED_SHORT | 2 |
| 5125 | UNSIGNED_INT | 4 |
| 5126 | FLOAT | 4 |

索引：顶点数 ≤ 65535 → 5123；否则 5125。属性：POSITION / NORMAL 用 5126 VEC3（12 B/顶点），TEXCOORD_0 用 5126 VEC2（8 B/顶点）。

预算公式（每个 prim）：`verts*12 (POSITION) + verts*12 (NORMAL) + verts*8 (UV) + indexCount*2 (uint16)`。
实测：1669+2032+393 = 4094 顶点 + 12,426 索引 → 155,860 B。若索引写 uint32 则 180,712 B（+24,852 B）。

## 3. 贴图尺寸读取（零依赖）

```python
# JPEG：扫到 SOF0/SOF2 段，接下来字节为 [precision][height][width]
if blob[:2] == b'\xff\xd8':
    i = 2
    while i < len(blob) - 1:
        if blob[i] != 0xFF:
            i += 1
            continue
        m = blob[i + 1]
        if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack('>HH', blob[i + 5:i + 9])
            break
        if m in (0xD8, 0xD9) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        i += 2 + struct.unpack('>H', blob[i + 2:i + 4])[0]
# PNG：IHDR 固定位置 w,h = >II at 16:24
# WebP：RIFF 头，VP8X 段 canvas 宽高在偏移 24:27 / 27:30（各 +1）
```

## 4. 真实体积拆解（同一模型的三种形态）

| 项 | 原始导出（190 个平铺部件） | 合并后（3 mesh，索引 uint32） | 合并后（索引 uint16） |
|---|---|---|---|
| 文件 | 648,356 B | 516,396 B | **491,548 B** |
| JSON chunk | 161,440 B | 3,224 B | 3,224 B |
| BIN chunk | 486,888 B | 513,144 B | 488,296 B |
| └ 贴图 JPEG | 332,430 B | 332,430 B（一字节未变） | 332,430 B |
| └ 几何 | 154,432 B | 180,712 B | 155,860 B（约） |
| nodes / meshes | 191 / 190 | 4 / 3 | 4 / 3 |
| accessors / bufferViews | 739 / 740 | 12 / 13 | 12 / 13 |
| 顶点 / 三角 | 4,094 / 4,142 | 4,094 / 4,142 | 4,094 / 4,142 |

**结论**：合并的收益几乎全在 **JSON 段**（每个部件一套 node/mesh/accessor/bufferView，190 套 → 3 套）；几何段**反而可能变大**（索引组件类型、顶点不再跨部件共享、每 prim 一套属性）。所以「合并后一定更小」是错的前提，要看拆解。

## 5. 锚点（pivot）在 glTF 里怎么表达

- 节点 `translation` = 该级 pivot 相对**父节点**的位置；mesh 的顶点坐标相对**自身 pivot**。
- 「pivot 移位、几何不动」：把 `local = world - anchor` 写进顶点，同时把 `anchor - parentAnchor` 写进 `translation`。
- 陷阱：改了一级的 pivot，**必须同步补偿它的所有子孙**，否则子孙跟着飞；断言方式 = 改动前后逐顶点世界坐标差 ≤1e-3。
- 层级里多一层空节点很常见（`Scene → Root(EMPTY) → Body → Turret → WeaponPart`）；消费端若用 `while (geometry == null && children.length) node = node.children[0]` 下钻，就能容忍这层差异，不用改模型。
