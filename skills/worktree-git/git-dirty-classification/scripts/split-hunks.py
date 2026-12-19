"""按 hunk 拆分 git diff patch：保留自己的 hunk，剔除他人并行任务的 hunk。

用法：
    git diff -- <file> > scratch/full.patch
    python scripts/split-hunks.py --in scratch/full.patch --out scratch/mine.patch \
        --drop 'BONE_GUARD|BONE-GUARD'
    git apply --cached --recount scratch/mine.patch     # 只写索引，工作区不动

设计要点：
- 按 `@@` 切 hunk，逐 hunk 检查 body 是否含 --drop 正则 → 含则整块丢弃。
- 保留原 patch header（diff --git / index / --- / +++ 行）。
- 去掉 hunk 后行号会偏，应用时必须配 `git apply --recount`。
- 打印 total/keep/drop 与被丢弃的 hunk 头，供人工核对归属判断对不对。
- 退出码：0 = 产出成功；1 = 没有 hunk / 没有保留任何 hunk（说明 --drop 写错了，别硬 apply）。
"""
import argparse
import re
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst", required=True)
    ap.add_argument("--drop", dest="drop", required=True,
                    help="正则：命中该正则的 hunk 整块丢弃（他人任务的特征串）")
    args = ap.parse_args()

    drop_re = re.compile(args.drop)
    lines = open(args.src, encoding="utf-8").read().splitlines(keepends=True)

    first = next((i for i, ln in enumerate(lines) if ln.startswith("@@")), None)
    if first is None:
        print("NO_HUNK: 输入里没有 @@ 行，可能不是 git diff 输出")
        return 1

    header, hunks, cur = lines[:first], [], None
    for ln in lines[first:]:
        if ln.startswith("@@"):
            if cur:
                hunks.append(cur)
            cur = [ln]
        elif cur is not None:
            cur.append(ln)
    if cur:
        hunks.append(cur)

    keep, drop = [], []
    for h in hunks:
        body = "".join(h)
        if drop_re.search(body):
            drop.append(h[0].rstrip())
        else:
            keep.append(h)

    print("hunks total=%d keep=%d drop=%d" % (len(hunks), len(keep), len(drop)))
    for d in drop:
        print("  dropped:", d)
    for k in keep:
        print("  kept   :", k[0].rstrip())

    if not keep:
        print("NO_KEEP: --drop 把所有 hunk 都剔掉了，检查正则")
        return 1

    with open(args.dst, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(header) + "".join("".join(h) for h in keep))
    print("WROTE", args.dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
