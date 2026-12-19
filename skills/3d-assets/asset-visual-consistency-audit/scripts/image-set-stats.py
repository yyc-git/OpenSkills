#!/usr/bin/env python3
"""Batch pixel statistics for a set of rendered images.

Usage:
  python image-set-stats.py <path>... [--thumb 140x92] [--pattern '*.png'] [--json out.json]

<path> may be a directory (pattern applied inside) or explicit files.
Prints an aligned per-file table plus a cross-set span block.

Designed for the asset-visual-consistency-audit skill: group by 
(size, alpha_cov, colored) BEFORE comparing colours.
"""
import argparse
import glob
import json
import math
import os
import sys

from PIL import Image, ImageFilter, ImageStat

QUANT = 16          # colour quantisation step for unique-colour / top3 share
MAX_SAMPLES = 400000  # pixel sampling cap (speed on big canvases)


def load(path, thumb):
    im = Image.open(path)
    im.load()
    if thumb:
        W, H = thumb
        iw, ih = im.size
        if (iw, ih) != (W, H):
            sc = max(W / float(iw), H / float(ih))
            nw = max(W, int(round(iw * sc)))
            nh = max(H, int(round(ih * sc)))
            im = im.resize((nw, nh), Image.LANCZOS)
            left, top = (nw - W) // 2, (nh - H) // 2
            im = im.crop((left, top, left + W, top + H))
    return im


def hue_deg(r, g, b, mx, mn):
    if mx == mn:
        return None
    d = float(mx - mn)
    if mx == r:
        h = (60.0 * ((g - b) / d)) % 360.0
    elif mx == g:
        h = 60.0 * ((b - r) / d) + 120.0
    else:
        h = 60.0 * ((r - g) / d) + 240.0
    return h % 360.0


def circ_dist(a, b):
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def stats(im):
    w, h = im.size
    px = im.convert("RGBA").load()
    px_total = float(w * h)
    step = max(1, int(math.sqrt(px_total / float(MAX_SAMPLES))))

    lums, ss, vs, hues = [], [], [], []
    sampled = opaque = colored = 0
    colors = {}

    for y in range(0, h, step):
        for x in range(0, w, step):
            r, g, b, a = px[x, y]
            sampled += 1
            if a < 8:
                continue
            opaque += 1
            mx, mn = max(r, g, b), min(r, g, b)
            v = mx / 255.0
            s = 0.0 if mx == 0 else (mx - mn) / float(mx)
            lums.append((0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0)
            ss.append(s)
            vs.append(v)
            if s > 0.25 and v < 0.92:
                colored += 1
            if s > 0.25:
                hd = hue_deg(r, g, b, mx, mn)
                if hd is not None:
                    hues.append(hd)
            key = (r // QUANT * QUANT, g // QUANT * QUANT, b // QUANT * QUANT)
            colors[key] = colors.get(key, 0) + 1

    n = float(max(1, opaque))
    lums.sort()

    def pct(p):
        if not lums:
            return 0.0
        i = min(len(lums) - 1, max(0, int(round(p * (len(lums) - 1)))))
        return lums[i]

    l_mean = sum(lums) / n if lums else 0.0
    l_sd = (sum((x - l_mean) ** 2 for x in lums) / n) ** 0.5 if lums else 0.0

    g_im = im.convert("L")
    gw, gh = g_im.size
    if max(gw, gh) > 512:
        sc = 512.0 / max(gw, gh)
        g_im = g_im.resize((max(1, int(gw * sc)), max(1, int(gh * sc))), Image.LANCZOS)
    edge = ImageStat.Stat(g_im.filter(ImageFilter.FIND_EDGES)).mean[0]

    dom = None
    if hues:
        bins = [0] * 36
        for hd in hues:
            bins[int(hd // 10) % 36] += 1
        k = max(range(36), key=lambda i: bins[i])
        dom = k * 10 + 5

    tot = float(max(1, sum(colors.values())))
    top3 = sum(sorted(colors.values(), reverse=True)[:3]) / tot

    return dict(
        size="%dx%d" % (w, h),
        alpha_cov=round(opaque / float(max(1, sampled)), 3),
        L_mean=round(l_mean, 3),
        L_sd=round(l_sd, 3),
        L_p05=round(pct(0.05), 3),
        L_p95=round(pct(0.95), 3),
        S_mean=round(sum(ss) / n, 3),
        V_mean=round(sum(vs) / n, 3),
        colored=round(colored / n, 4),
        edge=round(edge, 1),
        hue=dom,
        top3=round(top3, 3),
        _hues=hues,
    )


COLS = ["file", "size", "a_cov", "L_mean", "L_sd", "L_p05", "L_p95",
        "S_mean", "V_mean", "colored", "edge", "hue", "top3"]


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--thumb", default=None, help="WxH, e.g. 140x92 (object-fit:cover crop then resize)")
    ap.add_argument("--pattern", default="*.png")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)

    thumb = None
    if a.thumb:
        W, H = a.thumb.lower().split("x")
        thumb = (int(W), int(H))

    files = []
    for p in a.paths:
        if os.path.isdir(p):
            files.extend(sorted(glob.glob(os.path.join(p, a.pattern))))
        else:
            files.extend(sorted(glob.glob(p)))
    if not files:
        print("no files matched", file=sys.stderr)
        return 2

    rows = []
    for f in files:
        try:
            st = stats(load(f, thumb))
        except Exception as e:  # keep going: one bad file must not kill the audit
            print("SKIP %s (%s)" % (os.path.basename(f), e), file=sys.stderr)
            continue
        st["file"] = os.path.basename(f)
        rows.append(st)
    if not rows:
        return 2

    print(" | ".join(COLS))
    for r in rows:
        print(" | ".join(str(r[c]) for c in COLS))

    # ---- cross-set spans: consistency is max-min, never the mean ----
    def span(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return (min(vals), max(vals), max(vals) - min(vals)) if vals else (0, 0, 0)

    print("\n--- spans (max - min) ---")
    for key in ("L_mean", "L_sd", "S_mean", "V_mean", "colored", "edge", "top3"):
        lo, hi, d = span(key)
        print("%-8s %8.3f .. %8.3f   span %8.3f" % (key, lo, hi, d))

    hues = [r["hue"] for r in rows if r["hue"] is not None]
    if len(hues) > 1:
        worst = max(circ_dist(x, y) for x in hues for y in hues)
        print("%-8s circular max pairwise span = %.0f deg" % ("hue", worst))

    # ---- grouping hint: these three decide what may be compared ----
    groups = {}
    for r in rows:
        k = (r["size"], r["alpha_cov"], r["colored"] > 0.005)
        groups[k] = groups.get(k, 0) + 1
    if len(groups) > 1:
        print("\n!! %d groups detected (size, alpha_cov, has_colour) - compare WITHIN each group only:" % len(groups))
        for k, cnt in sorted(groups.items(), key=lambda kv: -kv[1]):
            print("   %-24s alpha=%.3f colour=%s  n=%d" % (k[0], k[1], k[2], cnt))

    if a.json:
        for r in rows:
            r.pop("_hues", None)
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2)
        print("\njson -> %s" % a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
