#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把多套 HOMO/LUMO 拼成一张共享能量轴的能级图。

输入是 make_orbitals.py 产出的 *_orbitals.json（每套一个）。
所有体系必须用同一个 --px-per-A 渲染，拼图里的原子大小才可比。

图内文字默认英文（--lang zh 切回中文）：
  - 列标题取自 json 的 name，可用 --label 旧名=新名 覆盖（英文体系名从 --name 传英文最省事）
  - 默认不画主标题（需要时 --title "..." 显式给）
  - 脚注默认不进图：自动脚注（等值面取值、像素比例、简并、正 LUMO 等）写到与
    输出同名的 <out>.notes.txt 里，图面保持干净；确实要印在图上时加 --notes-on-figure

用法：
  python make_level_figure.py -o levels.png a_orbitals.json b_orbitals.json
  python make_level_figure.py -o levels.tif a_orbitals.json b_orbitals.json   # 投稿用，300 ppi
  python make_level_figure.py -o levels.png */../*_orbitals.json --px-per-ev 80 \
      --img-scale 0.31 --font-scale 1.25 --label "过氧化氢=Hydrogen peroxide"

透明背景：--transparent-bg 会把画布设为全透明，并把每张轨道图与边缘连通的
近白背景抠成 alpha=0（球体内部的白色高光不受影响），可直接叠在 PPT/深色板书上。

输出默认 300 ppi；写 .tif/.tiff 时是 TIFF + LZW 无损压缩，可直接投稿；--dpi 可改。
--img-scale 取约 100/dpi（300 ppi 时 0.33）时，轨道图刚好按原始像素落地，不会被放大糊掉。

需要 matplotlib（本机在 conda atoms 环境里有）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch

# ---------------- 版式常量 ----------------
C_HOMO = "#C0392B"
C_LUMO = "#1F6FB2"
C_TEXT = "#1a1a1a"
C_GREY = "#8a8a8a"
C_RULE = "#c8c8c8"

AX_X = 150          # 能量轴横坐标
LAB_R = 288         # 能级数值右对齐处
X_START = 300       # 第一列能级短棒起点
BAR_W = 92          # 能级短棒长度
GAP_IMG = 10        # 短棒到轨道图
GAP_ARR = 24        # 轨道图到 ΔE 箭头
GAP_COL = 95        # 列间距
ARROW_W = 120       # ΔE 箭头区宽度
MARGIN_TOP = 130    # 画布顶部留白（列标题）
MARGIN_BOT = 110    # 画布底部留白的最小值（脚注多时会自动加高）
NOTE_LH = 26        # 脚注行距（乘以 font-scale）
NOTE_PAD = 30       # 最后一行脚注到画布底边的距离

# ---------------- 图内文字 ----------------
TEXT = {
    "en": dict(
        axis="Energy / eV",
        zero="0 eV",
        title="Frontier orbitals and orbital energy levels",
        note_eig="Energies are Kohn–Sham or HF orbital eigenvalues, not ionization "
                 "potentials or electron affinities; isosurfaces are drawn at %s a.u.",
        note_scale="All orbital images share the same pixel-per-Å scale, so atom sizes "
                   "and molecular dimensions are directly comparable.",
        degen="The HOMO is degenerate for %s (orb %s); orb %d is shown.",
        posl="Positive LUMO eigenvalues (%s) are a common feature of virtual orbitals "
             "in small basis sets.",
        nodesc="HOMO/LUMO images in column %s overlap by %.0f%%; reduce --img-scale "
               "or raise --px-per-ev.",
        noname="no --label given for %r; column header uses it verbatim.",
        pxwarn="px-per-A differs across systems %s; atom sizes will not be comparable.",
        notes_head="Notes for %s",
    ),
    "zh": dict(
        axis="轨道能量 / eV",
        zero="0 eV",
        title="前线轨道与轨道能级",
        note_eig="能量为 Kohn–Sham 或 HF 轨道本征值，不等同于电离能 / 电子亲和能；"
                 "等值面取 %s a.u.。",
        note_scale="所有轨道图按同一像素比例渲染，图中原子大小与分子相对尺寸可直接比较。",
        degen="%s 的 HOMO 为简并对（orb %s），图中取 orb %d。",
        posl="LUMO 本征值为正（%s），这是小基组下虚轨道的常见现象。",
        nodesc="%s 的 HOMO/LUMO 图在拼图里会有 %.0f%% 重叠，可调小 --img-scale "
               "或调大 --px-per-ev。",
        noname="%r 没有对应的 --label，列标题原样使用。",
        pxwarn="各体系的 px_per_A 不一致 %s，原子大小将不可直接比较。",
        notes_head="%s 的图注",
    ),
}


def pick_font(has_cjk=True):
    import matplotlib.font_manager as fm
    names = {f.name for f in fm.fontManager.ttflist}
    cands = (("Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC",
              "WenQuanYi Zen Hei", "SimHei") if has_cjk else ()) + ("DejaVu Sans",)
    for cand in cands:
        if cand in names:
            return cand
    return "DejaVu Sans"


def _resolve(p, base):
    """make_orbitals.py 早期版本把 images 记成相对 cwd 的路径（含输出目录），
    所以依次试：原样 / 相对 json 所在目录 / 只取文件名再相对 json 目录。"""
    for c in (p, os.path.join(base, p), os.path.join(base, os.path.basename(p))):
        if os.path.exists(c):
            return c
    return p


def _cutout_white(path, thresh=24):
    """把与图像边缘连通的近白背景抠成透明，返回 RGBA ndarray。

    只从四个角做 floodfill：球体内部的白色高光被彩色像素包住，不会被误抠；
    等值面与白底之间的抗锯齿过渡像素差值 > thresh，也不会蔓延进去。
    """
    from PIL import Image, ImageDraw
    im = Image.open(path).convert("RGBA")
    w, h = im.size
    px = im.load()
    for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        r, g, b, a = px[xy]
        if a and min(r, g, b) >= 255 - thresh:
            ImageDraw.floodfill(im, xy, (255, 255, 255, 0), thresh=thresh)
    return np.asarray(im)


def _load_img(path, transparent_bg):
    if transparent_bg:
        return _cutout_white(path)
    from PIL import Image
    return np.asarray(Image.open(path).convert("RGB"))


def _tw(fig, s, fontsize, family, weight="normal"):
    """量一段文字在画布上的像素宽度（dpi 与 figsize 已按 100 dpi 对齐）。"""
    t = fig.text(0.0, 0.0, s, fontsize=fontsize, family=family, fontweight=weight)
    w = t.get_window_extent(renderer=fig.canvas.get_renderer()).width
    t.remove()
    return w


def _wrap(fig, s, max_px, fontsize, family):
    """按像素宽度折行；CJK 逐字断行，拉丁文按词断行。返回行列表。"""
    toks, buf = [], ""
    for ch in s:
        if ch == " ":
            toks.append(buf + " ")
            buf = ""
        elif ord(ch) > 0x2E80:          # CJK / 全角标点：独立成 token
            if buf:
                toks.append(buf)
                buf = ""
            toks.append(ch)
        else:
            buf += ch
    if buf:
        toks.append(buf)

    lines, cur = [], ""
    for t in toks:
        cand = cur + t
        if cur and _tw(fig, cand.rstrip(), fontsize, family) > max_px:
            lines.append(cur.rstrip())
            cur = t.lstrip()
        else:
            cur = cand
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [""]


def load_specs(paths, img_scale, labels, T):
    specs = []
    for p in paths:
        d = json.load(open(p, encoding="utf-8"))
        base = os.path.dirname(os.path.abspath(p))
        imgs = d["images"]
        if len(imgs) != 2:
            sys.exit("%s 里不是 HOMO/LUMO 两张图（%d 张），拼图需要恰好两张。" % (p, len(imgs)))
        hp = _resolve(imgs[0], base)
        lp = _resolve(imgs[1], base)
        for f in (hp, lp):
            if not os.path.exists(f):
                sys.exit("找不到轨道图：%s" % f)
        ih, il = d["orbs"][0], d["orbs"][1]
        eh = d["energies_eV"][str(ih)]
        el = d["energies_eV"][str(il)]
        raw = d.get("name") or os.path.basename(p)
        if labels and raw in labels:
            show = labels[raw]
        elif labels:
            show = labels.get(raw, raw)
            print(T["noname"] % raw, file=sys.stderr)
        else:
            show = raw
        specs.append(dict(
            name=show, raw=raw,
            method=d.get("method") or "", basis=d.get("basis") or "",
            iH=ih, iL=il, EH=eh, EL=el,
            imgH=hp, imgL=lp,
            degenerate=d.get("degenerate_with_homo") or [],
            px_per_A=d.get("px_per_A"),
        ))
    return specs


def main():
    ap = argparse.ArgumentParser(description="HOMO/LUMO 能级拼图")
    ap.add_argument("specs", nargs="+", help="make_orbitals.py 产出的 *_orbitals.json")
    ap.add_argument("-o", "--out", default="HOMO_LUMO_levels.png")
    ap.add_argument("--px-per-ev", type=float, default=95.0, help="每 eV 的像素高度")
    ap.add_argument("--img-scale", type=float, default=0.5,
                    help="轨道图相对原始像素的缩放（0.5 = 与 90 px/Å 对应）")
    ap.add_argument("--e-min", type=float, default=None)
    ap.add_argument("--e-max", type=float, default=None)
    ap.add_argument("--col-gap", type=int, default=GAP_COL)
    ap.add_argument("--title", default=None,
                    help="图的主标题；默认不画，需要时显式给文字")
    ap.add_argument("--no-title", action="store_true",
                    help="（保留兼容）不画主标题——这已是默认行为")
    ap.add_argument("--lang", choices=("en", "zh"), default="en",
                    help="图内文字语言（默认英文）")
    ap.add_argument("--label", action="append", default=[], metavar="NAME=DISPLAY",
                    help="覆盖列标题：json 里的 name=想显示的英文名，可多次给出")
    ap.add_argument("--font-scale", type=float, default=1.0,
                    help="所有字号统一乘以此系数；画布很宽/很高时按需放大")
    ap.add_argument("--note", action="append", default=[],
                    help="追加脚注（可多次），排在自动脚注之前；默认写入 .notes.txt")
    ap.add_argument("--no-note", action="store_true",
                    help="连 .notes.txt 也不生成（默认只写 txt，不画在图上）")
    ap.add_argument("--note-out", default=None,
                    help="脚注 txt 路径，默认取输出名 + .notes.txt")
    ap.add_argument("--notes-on-figure", action="store_true",
                    help="把脚注印在图底部（旧版行为）；默认只写 txt，图面留干净")
    ap.add_argument("--ylabel", default=None, help="纵轴标签，默认按 --lang 取文案")
    ap.add_argument("--no-sub", action="store_true",
                    help="列标题只留体系名，不画下面的 method/basis 小字")
    ap.add_argument("--margin-bot", type=int, default=MARGIN_BOT,
                    help="底部留白的最小像素；脚注行数多时会自动加高")
    ap.add_argument("--dpi", type=int, default=300,
                    help="输出分辨率（默认 300 ppi，投稿够用）；100 等于旧版像素尺寸")
    ap.add_argument("--transparent-bg", action="store_true",
                    help="画布全透明，并把每张轨道图边缘连通的白底抠成 alpha=0"
                         "（球体内部高光保留）；写 .tif 时仍是 LZW")
    args = ap.parse_args()

    FS = args.font_scale
    T = TEXT[args.lang]
    zh = pick_font(has_cjk=(args.lang == "zh"))
    plt.rcParams["font.sans-serif"] = [zh, "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    labels = {}
    for kv in args.label:
        if "=" not in kv:
            sys.exit("--label 需要 NAME=DISPLAY 形式：%r" % kv)
        k, v = kv.split("=", 1)
        labels[k.strip()] = v.strip()

    specs = load_specs(args.specs, args.img_scale, labels, T)

    pxas = {s["px_per_A"] for s in specs if s["px_per_A"]}
    if len(pxas) > 1:
        print(T["pxwarn"] % sorted(pxas), file=sys.stderr)

    PXEV = args.px_per_ev
    all_e = [e for s in specs for e in (s["EH"], s["EL"])]
    e_min = args.e_min if args.e_min is not None else (min(all_e) - 1.3)
    e_max = args.e_max if args.e_max is not None else (max(all_e) + 1.3)
    e_min = float(int(e_min) - (0 if e_min == int(e_min) else 1))
    e_max = float(int(e_max) + (0 if e_max == int(e_max) else 1))

    title = "" if args.no_title else (args.title or "")
    TITLE_H = 74 * FS if title else 0
    Y0 = MARGIN_TOP + TITLE_H

    def y_of(e):
        return Y0 + (e_max - e) * PXEV

    # 量图（透明模式下顺带把白底抠掉，缓存数组避免重复解码）
    for s in specs:
        s["im"] = {}
        for k in ("imgH", "imgL"):
            im = _load_img(s[k], args.transparent_bg)
            s["im"][k] = im
            s.setdefault("wh", {})[k] = (im.shape[1] * args.img_scale,
                                         im.shape[0] * args.img_scale)

    # 布局
    cursor = X_START
    for s in specs:
        s["x_bar"] = cursor
        s["x_img"] = cursor + BAR_W + GAP_IMG
        s["x_arr"] = s["x_img"] + s["wh"]["imgH"][0] + GAP_ARR
        s["x_end"] = s["x_arr"] + ARROW_W
        cursor = s["x_end"] + args.col_gap

    W = int(cursor - args.col_gap + 80)
    H = int(y_of(e_min) + args.margin_bot)

    fig = plt.figure(figsize=(W / 100.0, H / 100.0), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    fig.patch.set_facecolor("none" if args.transparent_bg else "white")
    ax.set_facecolor("none")
    fig.canvas.draw()          # 让 renderer 就绪，后面量字宽要用

    # 主标题
    if title:
        ax.text(W / 2, 40, title, ha="center", va="bottom", fontsize=23 * FS,
                fontweight="bold", color=C_TEXT, family=zh)

    # 能量轴
    ax.plot([AX_X, AX_X], [Y0 - 20, y_of(e_min)], color=C_TEXT, lw=1.6, zorder=3)
    for e in range(int(e_min), int(e_max) + 1):
        y = y_of(e)
        ax.plot([AX_X - 7, AX_X], [y, y], color=C_TEXT, lw=1.4, zorder=3)
        ax.text(AX_X - 13, y, "%d" % e, ha="right", va="center", fontsize=15 * FS,
                color=C_GREY, family=zh)
    ax.text(46, (Y0 + y_of(e_min)) / 2,
            args.ylabel if args.ylabel is not None else T["axis"], rotation=90, ha="center",
            va="center", fontsize=17 * FS, color=C_TEXT, family=zh)

    # 0 eV 虚线
    if e_min < 0 < e_max:
        ax.plot([X_START - 34, W - 50], [y_of(0)] * 2, ls=(0, (7, 6)), lw=1.0,
                color=C_RULE, zorder=0)
        ax.text(W - 46, y_of(0), T["zero"], ha="right", va="bottom", fontsize=12 * FS,
                color=C_GREY, family=zh)

    # 各列
    for i, s in enumerate(specs):
        xb, xi = s["x_bar"], s["x_img"]
        wH, hH = s["wh"]["imgH"]
        wL, hL = s["wh"]["imgL"]
        xc = xi + max(wH, wL) / 2

        # 列标题：过宽时自动缩字号，避免压到相邻列
        col_pitch = (specs[i + 1]["x_bar"] if i + 1 < len(specs) else W) - xb
        avail = col_pitch - 26
        fs_name = 24 * FS
        while fs_name > 12 and _tw(fig, s["name"], fs_name, zh, "bold") > avail:
            fs_name *= 0.92

        sub = "  ".join(t for t in (s["method"], s["basis"]) if t)
        ax.text(xc, Y0 - 80, s["name"], ha="center", va="bottom", fontsize=fs_name,
                fontweight="bold", color=C_TEXT, family=zh)
        if not args.no_sub:
            ax.text(xc, Y0 - 46, sub, ha="center", va="bottom", fontsize=13 * FS,
                    color=C_GREY, family=zh)

        for tag, E, idx, col, key, wh in (
                ("LUMO", s["EL"], s["iL"], C_LUMO, "imgL", (wL, hL)),
                ("HOMO", s["EH"], s["iH"], C_HOMO, "imgH", (wH, hH))):
            y = y_of(E)
            ax.plot([xb, xb + BAR_W], [y, y], color=col, lw=8,
                    solid_capstyle="butt", zorder=4)
            ax.text(xb - 10, y - 17 * FS, "%s (%d)" % (tag, idx), ha="right", va="center",
                    fontsize=13.5 * FS, color=col, family=zh)
            ax.text(xb - 10, y + 9 * FS, "%+.2f" % E, ha="right", va="center",
                    fontsize=19 * FS, color=C_TEXT, family=zh)
            im = s["im"][key]
            w, h = wh
            ax.imshow(im, extent=(xi, xi + w, y + h / 2, y - h / 2),
                      interpolation="lanczos", zorder=2, aspect="auto")

        gap_px = (y_of(s["EH"]) - y_of(s["EL"]))
        need = (hH + hL) / 2
        if need > abs(gap_px):
            print(T["nodesc"] % (s["name"], 100 * (need - abs(gap_px)) / need),
                  file=sys.stderr)

        # ΔE
        ya, yb = y_of(s["EH"]), y_of(s["EL"])
        xa = s["x_arr"] + 6
        ax.add_patch(FancyArrowPatch((xa, ya), (xa, yb), arrowstyle="<|-|>",
                                     mutation_scale=13, lw=1.5, color="#555555", zorder=5))
        ym = (ya + yb) / 2
        ax.text(xa + 16 * FS, ym - 15 * FS, "ΔE", ha="left", va="center", fontsize=15 * FS,
                color="#333333", family=zh)
        ax.text(xa + 16 * FS, ym + 15 * FS, "%.2f eV" % (s["EL"] - s["EH"]), ha="left",
                va="center", fontsize=15 * FS, color="#333333", family=zh)

    # 脚注：默认只落盘成 txt，图面保持干净；--notes-on-figure 才印在底部
    if args.no_note:
        notes = []
    else:
        notes = list(args.note) + [
        T["note_eig"] % _isoval_of(args.specs),
        T["note_scale"]]
    degen = [s for s in specs if s["degenerate"]] if not args.no_note else []
    if degen:
        notes.append("  ".join(T["degen"] % (s["name"],
                                             "/".join(str(x) for x in s["degenerate"]), s["iH"])
                               for s in degen))
    posl = [s for s in specs if s["EL"] > 0] if not args.no_note else []
    if posl:
        notes.append(T["posl"] % ", ".join("%s (%+.2f eV)" % (s["name"], s["EL"])
                                           for s in posl))

    notes_txt = None
    if notes:
        notes_txt = args.note_out or (os.path.splitext(args.out)[0] + ".notes.txt")
        head = [T["notes_head"] % os.path.basename(args.out),
                "-" * 60]
        with open(notes_txt, "w", encoding="utf-8") as fh:
            fh.write("\n".join(head + ["- " + n for n in notes]) + "\n")

    fs_note = 13 * FS
    lh = NOTE_LH * FS
    max_px = W - (X_START - 30) - 44
    lines = []
    if args.notes_on_figure:
        for n in notes:
            lines.extend(_wrap(fig, n, max_px, fs_note, zh))

    y_first = H - NOTE_PAD - lh * (len(lines) - 1)
    need_top = y_of(e_min) + 26
    if lines and y_first < need_top:                    # 脚注放不下 → 底部加高
        H = int(need_top + NOTE_PAD + lh * (len(lines) - 1) + 1)
        fig.set_size_inches(W / 100.0, H / 100.0)
        ax.set_ylim(H, 0)
        y_first = H - NOTE_PAD - lh * (len(lines) - 1)

    y = y_first
    for n in lines:
        ax.text(X_START - 30, y, n, ha="left", va="center", fontsize=fs_note,
                color="#666666", family=zh)
        y += lh

    # 输出：.tif/.tiff 存 TIFF（LZW 无损压缩），其余走 matplotlib 默认格式。
    # 版式按 100 dpi 的像素坐标设计，改 --dpi 只放大栅格密度，物理尺寸与排版不变；
    # 轨道图是位图，--img-scale ≈ 100/--dpi 时刚好按原始像素落地，不会被放大糊掉。
    ext = os.path.splitext(args.out)[1].lower()
    save_kw = dict(dpi=args.dpi,
                   facecolor="none" if args.transparent_bg else "white",
                   transparent=args.transparent_bg)
    if ext in (".tif", ".tiff"):
        save_kw["pil_kwargs"] = {"compression": "tiff_lzw"}
    fig.savefig(args.out, **save_kw)
    # matplotlib 写 TIFF 一律带 alpha 通道；不透明模式下转回纯 RGB，
    # 免得投稿系统/某些排版软件把 24-bit+alpha 当异常格式。
    if ext in (".tif", ".tiff") and not args.transparent_bg:
        from PIL import Image
        im = Image.open(args.out)
        if im.mode != "RGB":
            im.convert("RGB").save(args.out, compression="tiff_lzw",
                                   dpi=(args.dpi, args.dpi))
            im.close()
    Wpx, Hpx = int(round(W * args.dpi / 100.0)), int(round(H * args.dpi / 100.0))
    print("saved %s  %d x %d px @ %d ppi  (%.2f x %.2f in)%s"
          % (args.out, Wpx, Hpx, args.dpi, Wpx / float(args.dpi), Hpx / float(args.dpi),
             "  (%d note lines on figure)" % len(lines) if lines else ""))
    if args.img_scale * args.dpi / 100.0 > 1.05:
        print("hint: --img-scale %.2f at %d ppi enlarges the orbital bitmaps by %.2fx; "
              "use --img-scale %.2f for native pixels"
              % (args.img_scale, args.dpi, args.img_scale * args.dpi / 100.0,
                 100.0 / args.dpi), file=sys.stderr)
    if notes_txt:
        print("notes -> %s  (%d lines)" % (notes_txt, len(notes)))


def _isoval_of(paths):
    try:
        d = json.load(open(paths[0], encoding="utf-8"))
        return "%g" % d.get("isoval", 0.05)
    except Exception:
        return "0.05"


if __name__ == "__main__":
    main()
