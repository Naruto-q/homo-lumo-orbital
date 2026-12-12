#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""homo-lumo-orbital 公用工具。

包含四件事：
  1. 解析 Gaussian .fch / .fchk（电子数、轨道能量、几何）
  2. 定位 Multiwfn / VMD / Tachyon 可执行文件
  3. 封装一次 VMD 无头渲染（写 tcl -> vmd -dispdev text -> tachyon）
  4. 用 ImageMagick 量内容包围盒 + 裁图

所有路径都可以用环境变量覆盖：
  MULTIWFN_BIN, VMD_BIN, TACHYON_BIN, MAGICK_BIN
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

BOHR2A = 0.529177210903
HARTREE2EV = 27.211386245988

HERE = os.path.dirname(os.path.abspath(__file__))


# --------------------------------------------------------------------------
# 可执行文件定位
# --------------------------------------------------------------------------
def _first_existing(paths):
    for p in paths:
        if p and os.path.exists(p):
            return p
    return None


def find_multiwfn():
    p = os.environ.get("MULTIWFN_BIN")
    if p and os.path.exists(p):
        return p
    cand = [
        shutil.which("Multiwfn"), shutil.which("Multiwfn.exe"),
        os.path.expanduser("~/soft/Multiwfn/Multiwfn"),
        os.path.expanduser("~/soft/Multiwfn/Multiwfn.exe"),
        "/opt/Multiwfn/Multiwfn",
        "C:/Multiwfn/Multiwfn.exe", "D:/Multiwfn/Multiwfn.exe",
    ]
    hit = _first_existing(cand)
    if not hit:
        sys.exit("找不到 Multiwfn。请设置环境变量 MULTIWFN_BIN 指向可执行文件"
                 "（Windows 如 C:\\Multiwfn\\Multiwfn.exe）。")
    return hit


def find_vmd():
    p = os.environ.get("VMD_BIN")
    if p and os.path.exists(p):
        return p
    cand = [
        shutil.which("vmd"), shutil.which("vmd.exe"),
        os.path.expanduser("~/soft/miniconda3/envs/atoms/bin/vmd"),
        os.path.expanduser("~/miniconda3/envs/atoms/bin/vmd"),
        "/usr/local/bin/vmd",
        "/usr/bin/vmd",
        "C:/Program Files/VMD/vmd.exe", "C:/VMD/vmd.exe",
    ]
    hit = _first_existing(cand)
    if not hit:
        sys.exit("找不到 VMD。请设置环境变量 VMD_BIN 指向可执行文件"
                 "（Windows 如 C:\\Program Files\\VMD\\vmd.exe）。")
    return hit


def find_tachyon():
    p = os.environ.get("TACHYON_BIN")
    if p and os.path.exists(p):
        return p
    vmd = find_vmd()
    vd = os.path.dirname(vmd)
    dirs = [vd, os.path.normpath(os.path.join(vd, "..", "lib", "vmd"))]
    names = ["tachyon_LINUXAMD64", "tachyon_LINUXAMD64.exe",
             "tachyon_WIN32.exe", "tachyon_WIN64.exe", "tachyon.exe", "tachyon"]
    cand = [os.path.join(d, n) for d in dirs for n in names]
    cand.append(shutil.which("tachyon"))
    cand.append(shutil.which("tachyon.exe"))
    # 兜底：在同一目录下按 glob 找 tachyon*（各平台文件名差异大）
    import glob
    for d in dirs:
        cand += sorted(glob.glob(os.path.join(d, "tachyon*")))
    hit = _first_existing([os.path.normpath(c) for c in cand if c
                           and os.path.isfile(c)])
    if not hit:
        sys.exit("找不到 Tachyon。请设置环境变量 TACHYON_BIN"
                 "（Windows 通常是 VMD 安装目录下的 tachyon_WIN32.exe）。")
    return hit


def magick():
    p = os.environ.get("MAGICK_BIN")
    if p and os.path.exists(p):
        return p
    p = shutil.which("magick") or shutil.which("magick.exe")
    if not p and os.name != "nt":
        # Windows 自带的 C:\Windows\System32\convert.exe 是磁盘转换工具，
        # 绝不能当成 ImageMagick 的 convert 调起来
        p = shutil.which("convert")
    if not p:
        sys.exit("找不到 ImageMagick（magick / convert）。")
    return p


# --------------------------------------------------------------------------
# 解析 .fch / .fchk
# --------------------------------------------------------------------------
_FIELD_RE = re.compile(r"^(.{1,40}?)\s{2,}([IRC])(?:\s+N=\s*(\d+))?(?:\s+(\S.*))?$")


def _fields(lines):
    """识别 "标签  类型  N=  内联值" 形式的字段头。

    返回 [(label, type, n, inline_tokens, line_idx)]。
    要求标签与类型标记之间至少两个空格，所以纯数字的数据行不会被误判。
    """
    out = []
    for i, l in enumerate(lines):
        m = _FIELD_RE.match(l)
        if m and m.group(1).strip():
            out.append((m.group(1).strip(), m.group(2),
                        int(m.group(3)) if m.group(3) else None,
                        m.group(4).split() if m.group(4) else [], i))
    return out


def _read_array(lines, start, n):
    """从 start 行之后逐行收集纯数字，直到凑够 n 个或遇到非数字行。"""
    vals, j = [], start + 1
    while len(vals) < n and j < len(lines):
        toks = lines[j].split()
        try:
            chunk = [float(t.replace("D", "E").replace("d", "e")) for t in toks]
        except ValueError:
            break
        vals += chunk
        j += 1
    return vals[:n]


def parse_wfn(path):
    """返回 dict：电子数 / 占据数 / 轨道能量 / 几何 / 方法基组。"""
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.read().split("\n")
    flds = _fields(lines)

    def scalar(key, default=None):
        for label, typ, n, inline, li in flds:
            if label == key and inline:
                try:
                    return int(inline[0])
                except ValueError:
                    try:
                        return float(inline[0].replace("D", "E"))
                    except ValueError:
                        return default
        return default

    def array(key):
        for label, typ, n, inline, li in flds:
            if label == key and n:
                try:
                    head = [float(t.replace("D", "E")) for t in inline]
                except ValueError:
                    head = []
                head = head[:n]
                vals = head + _read_array(lines, li, n - len(head))
                return vals[:n]
        return None

    na = scalar("Number of alpha electrons")
    nb = scalar("Number of beta electrons")
    ne = scalar("Number of electrons")
    if ne is None and na is not None:
        ne = na + (nb or 0)

    e_alpha = array("Alpha Orbital Energies") or []
    e_beta = array("Beta Orbital Energies")

    closed = (na is not None and nb is not None and na == nb)
    nocc = na if na is not None else ne // 2

    coord = array("Current cartesian coordinates")
    znums = array("Atomic numbers")

    atoms = []
    extent = [0.0, 0.0, 0.0]
    if coord and znums:
        for i, z in enumerate(znums):
            atoms.append({
                "Z": int(z),
                "x": coord[3 * i] * BOHR2A,
                "y": coord[3 * i + 1] * BOHR2A,
                "z": coord[3 * i + 2] * BOHR2A,
            })
        for k in range(3):
            vals = [a["xyz"[k]] for a in atoms]
            extent[k] = max(vals) - min(vals)

    method = basis = None
    if len(lines) > 1:
        seg = lines[1].split()
        if len(seg) >= 3:
            method, basis = seg[1], " ".join(seg[2:])

    out = {
        "file": os.path.abspath(path),
        "format": "fchk" if os.path.splitext(path)[1].lower() == ".fchk" else "fch",
        "method": method,
        "basis": basis,
        "charge": scalar("Charge"),
        "multiplicity": scalar("Multiplicity"),
        "nelec": ne,
        "nalpha": na,
        "nbeta": nb,
        "closed_shell": bool(closed),
        "nocc": nocc,
        "homo": nocc,
        "lumo": nocc + 1,
        "norb_alpha": len(e_alpha),
        "norb_beta": len(e_beta) if e_beta else 0,
        "energies_Ha": e_alpha,
        "energies_beta_Ha": e_beta,
        "natom": len(atoms),
        "extent_A": extent,
        "atoms": atoms,
    }
    if e_alpha and 1 <= nocc <= len(e_alpha):
        eh = e_alpha[nocc - 1]
        out["eHOMO_Ha"] = eh
        out["eHOMO_eV"] = eh * HARTREE2EV
        if nocc < len(e_alpha):
            el = e_alpha[nocc]
            out["eLUMO_Ha"] = el
            out["eLUMO_eV"] = el * HARTREE2EV
            out["gap_eV"] = (el - eh) * HARTREE2EV
        # 简并检测：与 HOMO 能量差 < 0.5 meV 的相邻轨道
        degen = [i + 1 for i, e in enumerate(e_alpha) if abs(e - eh) < 2e-5]
        out["degenerate_with_homo"] = degen if len(degen) > 1 else []
    return out


# --------------------------------------------------------------------------
# VMD 渲染
# --------------------------------------------------------------------------
def run_vmd(workdir, tcl_text, tachyon_out=None, scene="vmdscene.dat",
            res=(2000, 1500), aasamples=24, timeout=300):
    """在 workdir 里跑一段 tcl；若给 tachyon_out 则接着调 Tachyon 出 BMP。"""
    tcl_path = os.path.join(workdir, "_run.tcl")
    with open(tcl_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(tcl_text)
    p = subprocess.run([find_vmd(), "-dispdev", "text", "-e", "_run.tcl"],
                       cwd=workdir, capture_output=True, text=True, timeout=timeout)
    log = p.stdout + p.stderr
    if tachyon_out:
        t = subprocess.run([find_tachyon(), scene, "-format", "BMP", "-o", tachyon_out,
                            "-res", str(res[0]), str(res[1]),
                            "-numthreads", str(os.cpu_count() or 4),
                            "-aasamples", str(aasamples)],
                           cwd=workdir, capture_output=True, text=True, timeout=timeout)
        if not os.path.exists(os.path.join(workdir, tachyon_out)):
            raise RuntimeError("Tachyon 渲染失败：\n" + t.stdout + t.stderr + "\n" + log)
    return log


_SCALE_RE = re.compile(r"^VMDSCALE\s+([-\d.eE+]+)\s*$", re.M)


def probe_scale(workdir, cube, view_tcl, k=None):
    """返回 resetview（可选再 scale by k）后的 scale_matrix 对角值。"""
    body = [
        "color Display Background white",
        "display depthcue off",
        "axes location Off",
        "display projection Orthographic",
        "mol new %s" % cube,
        "display resetview",
    ]
    if view_tcl:
        body.append(view_tcl)
    if k is not None:
        body.append("scale by %.6f" % k)
    body.append('puts "VMDSCALE [lindex [molinfo top get scale_matrix] 0 0 0]"')
    body.append("quit")
    log = run_vmd(workdir, "\n".join(body) + "\n")
    m = _SCALE_RE.search(log)
    if not m:
        raise RuntimeError("读取 scale_matrix 失败，VMD 输出：\n" + log[-2000:])
    return float(m.group(1))


def px_per_angstrom(width_px, scale):
    """正交投影下的换算关系（已用标尺法在 3 个体系上交叉验证，误差 <0.1%）。"""
    return width_px * scale / 4.0


# --------------------------------------------------------------------------
# 图像测量
# --------------------------------------------------------------------------
def bbox(png, fuzz=2):
    out = subprocess.run([magick(), png, "-fuzz", "%d%%" % fuzz, "-format", "%@", "info:"],
                         capture_output=True, text=True).stdout.strip()
    m = re.match(r"(\d+)x(\d+)\+(\d+)\+(\d+)", out)
    if not m:
        raise RuntimeError("量取包围盒失败：%s -> %r" % (png, out))
    return tuple(int(v) for v in m.groups())


def union_bbox(boxes, w, h, margin):
    x0 = min(b[2] for b in boxes) - margin
    y0 = min(b[3] for b in boxes) - margin
    x1 = max(b[2] + b[0] for b in boxes) + margin
    y1 = max(b[3] + b[1] for b in boxes) + margin
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    return x1 - x0, y1 - y0, x0, y0


def crop(src, dst, box, dpi=None):
    w, h, x, y = box
    args = [magick(), src, "-crop", "%dx%d+%d+%d" % (w, h, x, y), "+repage"]
    if dpi:
        args += ["-units", "PixelsPerInch", "-density", str(int(dpi))]
    if dst.lower().endswith((".tif", ".tiff")):
        args += ["-compress", "lzw"]          # TIFF 默认不压缩，一张就上 MB
    subprocess.run(args + [dst], check=True)


def label_bottom(bmp, out, text, font=None, pointsize=34, color="#333333"):
    """在图像底部加一条说明（白底黑字），返回新高度。"""
    args = [magick(), bmp, "-background", "white", "-fill", color,
            "-gravity", "center", "-splice", "0x%d" % (pointsize * 2),
            "-pointsize", str(pointsize)]
    if font:
        args += ["-font", font]
    args += ["-annotate", "+0+0", text, out]
    subprocess.run(args, check=True)
