#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单体系 HOMO/LUMO 轨道图：解析波函数 -> 生成 cube -> VMD 渲染 -> 统一裁切。

用法示例：
  python make_orbitals.py mol.fchk --name CH3Cl -o out/
  python make_orbitals.py mol.fch --name 丁二烯 --orbs 15,16 --px-per-A 180 \\
         --view "rotate z by 90"

输出：
  out/<name>_HOMO_orb13.png
  out/<name>_LUMO_orb14.png
  out/<name>_orbitals.json      # 能量、轨道序号、视角、像素比例，供拼图使用
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mo_tools as mt

TPL_ORB = open(os.path.join(mt.HERE, "tpl", "orb.tcl"), encoding="utf-8").read()
TPL_CPK = open(os.path.join(mt.HERE, "tpl", "cpk.tcl"), encoding="utf-8").read()


# --------------------------------------------------------------------------
# 生成 cube
# --------------------------------------------------------------------------
def gen_cubes(wfn, orbs, outdir, quality=2, timeout=1200, force=False):
    """调 Multiwfn 200->3 生成分轨道的 cube。返回 {orb: path}。"""
    os.makedirs(outdir, exist_ok=True)
    found = {o: os.path.join(outdir, "orb%06d.cub" % o) for o in orbs}
    todo = [o for o in orbs if force or not os.path.exists(found[o])]
    if todo:
        wfn_abs = os.path.abspath(wfn)
        stdin = "200\n3\n%s\n%d\n1\n0\nq\n" % (",".join(str(o) for o in todo), quality)
        p = subprocess.run([mt.find_multiwfn(), wfn_abs], input=stdin,
                           cwd=outdir, capture_output=True, text=True, timeout=timeout)
        log = p.stdout + p.stderr
        missing = [o for o in todo if not os.path.exists(found[o])]
        if missing:
            tail = "\n".join(log.strip().split("\n")[-25:])
            raise RuntimeError("Multiwfn 未生成轨道 %s 的 cube。输出尾部：\n%s"
                               % (missing, tail))
    else:
        print("      cube 已存在，复用（--force-cube 可强制重建）")
    return found


# --------------------------------------------------------------------------
# 视角
# --------------------------------------------------------------------------
def pca_view_tcl(atoms, orient="h"):
    """自动求"分子平面正对视线"的视角。

    对原子坐标做 SVD：最小方差方向 = 分子平面法向，最大 = 面内长轴。
    构造 R 使 R·长轴=e_x、R·短轴=e_y、R·法向=e_z（视线）。
    
    VMD 的 rotate 是左乘复合（已实测 rotate x 再 rotate y 得 Rz·Ry·Rx），
    所以把 R 做标准 ZYX 欧拉分解，用三条 rotate 命令实现。
    """
    import math
    import numpy as np
    P = np.array([[a["x"], a["y"], a["z"]] for a in atoms], dtype=float)
    P -= P.mean(axis=0)
    # full_matrices=True 保证 Vt 恒为 3x3：单原子/双原子这类退化体系
    # （原子数 < 3）时 full_matrices=False 只会给出 N 行，Vt[1]/Vt[2] 越界。
    _, sv, Vt = np.linalg.svd(P, full_matrices=True)
    sv = np.pad(sv, (0, max(0, 3 - len(sv))))   # 补齐到 3 个奇异值
    p1, p2, n = Vt[0].copy(), Vt[1].copy(), Vt[2].copy()
    if np.dot(np.cross(p1, p2), n) < 0:
        n = -n
    R = np.array([p1, p2, n])
    if orient == "v":
        R = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]) @ R

    b = math.asin(max(-1.0, min(1.0, -R[2, 0])))
    a = math.atan2(R[2, 1], R[2, 2])
    c = math.atan2(R[1, 0], R[0, 0])
    ad, bd, cd = (math.degrees(v) for v in (a, b, c))
    # 几乎为 0 的角跳过，Tcl 里少一行噪声
    cmds = []
    for axis, ang in (("x", ad), ("y", bd), ("z", cd)):
        if abs(ang) > 0.01:
            cmds.append("rotate %s by %.4f" % (axis, ang))
    if not cmds:
        cmds = ["# 分子已在合适朝向，无需旋转"]
    # 严格平面分子会有 sv[2]≈0，用相对下限避免除零；
    # 单原子/所有原子重合时 sv[0]≈0，长宽比无定义，直接给 1.0（走"接近球形"提示）
    if sv[0] < 1e-12:
        spread = 1.0
    else:
        spread = sv[0] / max(sv[2], sv[0] * 1e-4)
    return "\n".join(cmds), spread


def build_view(info, args):
    """优先级：--view 显式命令 > --view-mode pca > VMD 默认。"""
    if args.view:
        return args.view, "manual: " + args.view
    if args.view_mode == "pca":
        tcl, spread = pca_view_tcl(info["atoms"], args.orient)
        flat = " / ".join(l for l in tcl.split("\n") if l.startswith("rotate")) or "无旋转"
        note = "pca 长宽比=%.2f" % spread
        if spread >= 3.0:
            note += "（平面分子，正对分子平面）"
        elif spread < 1.35:
            note += "（接近球形，PCA 视角意义有限，建议 --view-mode default 或手动 --view）"
        return tcl, "%s  [%s]" % (flat, note)
    return "", "vmd-default"


# --------------------------------------------------------------------------
# 居中
# --------------------------------------------------------------------------
def _cpk_shot(workdir, cube, view_tcl, tx, ty, k, res, tag):
    tcl = (TPL_CPK.replace("__CUBE__", cube)
                   .replace("__ROTATE__", view_tcl)
                   .replace("__TRANSLATE__", "translate by %.6f %.6f 0" % (tx, ty))
                   .replace("__SCALE__", "scale by %.8f" % k))
    mt.run_vmd(workdir, tcl, tachyon_out=tag, res=res, aasamples=1)
    return mt.bbox(os.path.join(workdir, tag))


def center_at(workdir, cube, view_tcl, k, res, verbose=True):
    """在固定 k 下把内容挪到画面正中，返回 (tx, ty)。"""
    W, H = res

    def offset(tx, ty):
        w, h, x0, y0 = _cpk_shot(workdir, cube, view_tcl, tx, ty, k, res, "probe.bmp")
        return x0 + w / 2.0 - W / 2.0, y0 + h / 2.0 - H / 2.0

    c0 = offset(0.0, 0.0)
    step = 0.05
    c1 = offset(step, step)
    gx = (c1[0] - c0[0]) / step
    gy = (c1[1] - c0[1]) / step
    if abs(gx) < 1e-6 or abs(gy) < 1e-6:
        return 0.0, 0.0

    tx, ty = 0.0, 0.0
    c = c0
    for it in range(8):
        ntx = tx - c[0] / gx
        nty = ty - c[1] / gy
        nc = offset(ntx, nty)
        if abs(ntx - tx) > 1e-9:
            gx = (nc[0] - c[0]) / (ntx - tx)
        if abs(nty - ty) > 1e-9:
            gy = (nc[1] - c[1]) / (nty - ty)
        tx, ty, c = ntx, nty, nc
        if verbose:
            print("    center it%d t=(%+.4f,%+.4f) off=(%+.1f,%+.1f)" % (it, tx, ty, c[0], c[1]))
        if abs(c[0]) < 1.0 and abs(c[1]) < 1.0:
            break
    return tx, ty


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="HOMO/LUMO 轨道单图渲染")
    ap.add_argument("wfn", help="Gaussian .fch 或 .fchk")
    ap.add_argument("--name", help="体系显示名，默认取文件名")
    ap.add_argument("-o", "--outdir", default="orbital_out")
    ap.add_argument("--orbs", help="轨道序号，如 13,14；默认 HOMO/LUMO")
    ap.add_argument("--px-per-A", type=float, default=180.0,
                    help="目标像素/埃（默认 180，多个体系共用同一值即可直接比大小）")
    ap.add_argument("--view", default="", help='VMD 旋转命令，如 "rotate z by 90"')
    ap.add_argument("--view-mode", choices=["pca", "default"], default="pca",
                    help="pca=自动找分子平面正对视线（默认）；default=VMD 本身朝向")
    ap.add_argument("--orient", choices=["h", "v"], default="h", help="面内长轴水平/竖直")
    ap.add_argument("--isoval", type=float, default=0.05)
    ap.add_argument("--res", default="2000x1500")
    ap.add_argument("--quality", type=int, default=2, choices=[1, 2, 3],
                    help="Multiwfn 网格质量 1/2/3")
    ap.add_argument("--margin", type=int, default=40, help="裁切后四周留白像素")
    ap.add_argument("--aasamples", type=int, default=24)
    ap.add_argument("--force-cube", action="store_true", help="强制重建 cube")
    ap.add_argument("--clean", action="store_true",
                    help="渲染完成后删掉临时 .dat/.bmp（cube 默认保留，方便复用）")
    ap.add_argument("--img-format", choices=["png", "tif"], default="png",
                    help="单轨道图格式（默认 png；tif 是 TIFF，投稿用）")
    ap.add_argument("--img-dpi", type=int, default=300,
                    help="写入图像的分辨率标签（默认 300 ppi），不影响像素数")
    args = ap.parse_args()
    args.img_ext = "tif" if args.img_format in ("tif", "tiff") else "png"

    W, H = (int(x) for x in args.res.lower().split("x"))
    name = args.name or os.path.splitext(os.path.basename(args.wfn))[0]
    work = os.path.join(args.outdir, "_work")
    os.makedirs(work, exist_ok=True)

    print("[1/4] 解析 %s" % args.wfn)
    info = mt.parse_wfn(args.wfn)
    print("      %s / %s | %d e- | nocc=%d | HOMO=%d LUMO=%d"
          % (info["method"], info["basis"], info["nelec"], info["nocc"],
             info["homo"], info["lumo"]))
    if "eHOMO_eV" in info:
        print("      E(HOMO)=%+.3f eV  E(LUMO)=%+.3f eV  gap=%.3f eV"
              % (info["eHOMO_eV"], info["eLUMO_eV"], info["gap_eV"]))

    if args.orbs:
        orbs = [int(x) for x in args.orbs.replace(" ", "").split(",")]
    else:
        orbs = [info["homo"], info["lumo"]]

    print("[2/4] 生成 cube（Multiwfn 200->3, quality=%d）" % args.quality)
    cubes = gen_cubes(args.wfn, orbs, work, args.quality, force=args.force_cube)

    view_tcl, view_desc = build_view(info, args)
    print("[3/4] 渲染，视角 = %s" % view_desc)

    results = []
    for o in orbs:
        cube = os.path.basename(cubes[o])
        print("  轨道 %d:" % o)
        s0 = mt.probe_scale(work, cube, view_tcl)
        k = args.px_per_A * 4.0 / (W * s0)
        print("    resetview scale=%.6f -> scale by %.6f" % (s0, k))
        # 探针必须用最终画布尺寸：400x300 在 180 px/A 下只有 2.2 A 视场，
        # 任何大于小分子的体系都会被裁掉，bbox 退化成满画布 -> 误判为"已居中"。
        tx, ty = center_at(work, cube, view_tcl, k, (W, H))
        tcl = (TPL_ORB.replace("__ISOVAL__", "%.4f" % args.isoval)
                      .replace("__CUBE__", cube)
                      .replace("__ROTATE__", view_tcl)
                      .replace("__TRANSLATE__", "translate by %.6f %.6f 0" % (tx, ty))
                      .replace("__SCALE__", "scale by %.8f" % k))
        raw = "raw_%06d.bmp" % o
        mt.run_vmd(work, tcl, tachyon_out=raw, res=(W, H), aasamples=args.aasamples)
        bx = mt.bbox(os.path.join(work, raw))
        print("    bbox=%dx%d+%d+%d" % bx)
        results.append(dict(orb=o, raw=raw, bbox=bx))

    print("[4/4] 统一裁切")
    box = mt.union_bbox([r["bbox"] for r in results], W, H, args.margin)
    print("    union crop = %dx%d+%d+%d" % box)

    tags = ["HOMO", "LUMO"] if len(results) == 2 else ["orb%d" % r["orb"] for r in results]
    outs = []
    for r, tag in zip(results, tags):
        fn = "%s_%s_orb%d.%s" % (name, tag, r["orb"], args.img_ext)
        dst = os.path.join(args.outdir, fn)
        mt.crop(os.path.join(work, r["raw"]), dst, box, dpi=args.img_dpi)
        print("    -> %s" % dst)
        outs.append(dst)

    meta = dict(name=name, wfn=os.path.abspath(args.wfn), method=info["method"],
                basis=info["basis"], nelec=info["nelec"], nocc=info["nocc"],
                orbs=orbs, view=view_desc, px_per_A=args.px_per_A,
                isoval=args.isoval, crop=box,
                energies_eV={str(r["orb"]): round(info["energies_Ha"][r["orb"] - 1] * mt.HARTREE2EV, 4)
                             for r in results},
                energies_Ha={str(r["orb"]): info["energies_Ha"][r["orb"] - 1] for r in results},
                gap_eV=round(info.get("gap_eV", 0.0), 4),
                degenerate_with_homo=info.get("degenerate_with_homo", []),
                img_dpi=args.img_dpi, images=outs)
    mpath = os.path.join(args.outdir, "%s_orbitals.json" % name)
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print("    meta -> %s" % mpath)

    if args.clean:
        for f in os.listdir(work):
            if f.endswith((".dat", ".bmp", ".tga")) or f == "_run.tcl":
                os.remove(os.path.join(work, f))
    return 0


if __name__ == "__main__":
    sys.exit(main())
