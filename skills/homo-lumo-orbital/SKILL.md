---
name: homo-lumo-orbital
x-version: 3
description: 从 Gaussian 波函数文件（.fch/.fchk）出发，用 Multiwfn 生成轨道 cube、VMD 渲染 HOMO/LUMO 等值面图，并可按统一像素比例拼成共享能量轴的能级图。触发词：HOMO、LUMO、分子轨道、轨道图、能级图、波函数可视化、Multiwfn、VMD、cube 文件、isosurface。
whenToUse: The user asks for HOMO/LUMO or frontier-orbital visualization, molecular-orbital isosurfaces, orbital energy levels and gaps, or mentions Multiwfn, VMD, cube files, fch/fchk wavefunctions.
metadata:
  title: "HOMO/LUMO Orbital Visualization"
  engines: "Multiwfn; VMD + Tachyon; ImageMagick; Python + matplotlib"
version: 1.1.0
description_zh: "HOMO/LUMO 轨道可视化：Multiwfn 抽 cube + VMD 渲染 + 统一比例 + 能级拼图"
description_en: "HOMO/LUMO orbital visualization: Multiwfn cubes, VMD isosurfaces, consistent scale, energy-level figure."
display_name: "HOMO/LUMO 轨道可视化"
allowed-tools: Bash, Read, Write, Glob
argument-hint: <波函数文件 .fch/.fchk> 或 "把这几张图拼成能级图"
visibility: "public"
---

# HOMO/LUMO 轨道可视化

把 Gaussian 波函数变成可发表质量的轨道等值面图。核心是**一条能跑通的流水线**加上**一套把多个体系的原子大小统一起来的标定方法**——后者是这类图最容易出错、也最容易被忽略的地方。

## 什么时候用

- 用户给 `.fch` / `.fchk` / `.wfn` / `.molden`，要"画 HOMO/LUMO""看分子轨道""画前线轨道"
- 已经有若干轨道图，要"标注能级""拼成一张图""比较不同分子的能隙"
- 用户点名 Multiwfn / VMD / Tachyon / cube 文件

## 前置依赖

| 组件 | 说明 |
|---|---|
| Multiwfn | 本机 `/home/uer/soft/Multiwfn/Multiwfn`，可用 `MULTIWFN_BIN` 覆盖 |
| VMD + Tachyon | 本机在 conda `atoms` 环境，先 `conda activate atoms`；`VMD_BIN` / `TACHYON_BIN` 可覆盖 |
| ImageMagick | 量包围盒、裁图，`magick` 或 `convert` |
| matplotlib | 仅拼图需要，本机在 `atoms` 环境 |

跑之前先激活环境：

```bash
source /home/uer/soft/miniconda3/etc/profile.d/conda.sh && conda activate atoms
```

## 平台：Linux / macOS / Windows

脚本只依赖 Python 3 + 三个外部可执行文件，本身不绑定系统。需要准备的只是**可执行文件定位**：
`MULTIWFN_BIN`、`VMD_BIN`、`TACHYON_BIN`、`MAGICK_BIN` 四个环境变量优先于自动探测。

| 用途 | Linux | Windows 注意点 |
|---|---|---|
| Multiwfn | `Multiwfn` | `Multiwfn.exe`；**路径别带空格和中文**，老 Fortran 读 argv 会出问题 |
| VMD | `vmd` | `vmd.exe`，`-dispdev text -e x.tcl` 可无窗口跑完自动退出 |
| Tachyon | `lib/vmd/tachyon_LINUXAMD64` | VMD 安装目录下叫 `tachyon_WIN32.exe`（名字不同，已加进探测列表） |
| ImageMagick | `magick` 或 `convert` | **必须 `magick`**；Windows 的 `convert.exe` 是系统磁盘转换工具，脚本已禁掉这条回退 |
| 字体 | 系统 / conda 自带 | 英文图用 matplotlib 自带 DejaVu Sans；中文自动挑 Microsoft YaHei |

Windows（cmd）先把四个变量设好再跑：

```bat
set MULTIWFN_BIN=C:\Multiwfn\Multiwfn.exe
set VMD_BIN=C:\Program Files\VMD\vmd.exe
set TACHYON_BIN=C:\Program Files\VMD\tachyon_WIN32.exe
set MAGICK_BIN=C:\Program Files\ImageMagick-7.1.1-Q16-HDRI\magick.exe
```

脚本里所有路径都走 `os.path`，写 tcl 时只传 cube 的**文件名**（在 `_work` 目录里以 cwd 打开），
所以 Windows 反斜杠不会在 Tcl 里被当转义符——这是刻意设计，**不要把绝对路径塞进 tcl 模板**。

## 两条命令

### 1. 单体系出 HOMO/LUMO

```bash
python ~/.workbuddy/skills/homo-lumo-orbital/scripts/make_orbitals.py mol.fchk \
    --name "Chloromethane" -o out/ --px-per-A 180
```

产出 `out/Chloromethane_HOMO_orb13.png`、`out/Chloromethane_LUMO_orb14.png`（同一分子共用裁切框，可像素级叠看）、
以及 `out/Chloromethane_orbitals.json`（能量、轨道号、视角、比例，供拼图读取）。

**文件名与拼图的列标题都直接取 `--name`，图内文字默认英文**——所以除非用户明确要中文图，
`--name` 就给英文（`"Hydrogen peroxide"`、`"Ethanol (triplet)"`），一步到位；
已经用中文名出好的图，可以在拼图那一步用 `--label 旧名=新名` 翻译，不必重渲。

**多个体系要比大小、要拼图时，务必用同一个 `--px-per-A`。** 180 是常规发表质量下的推荐值。

常用参数：

| 参数 | 作用 |
|---|---|
| `--orbs 15,16` | 指定轨道号；默认自动取 HOMO/LUMO |
| `--px-per-A 180` | 目标像素/埃，跨体系必须一致 |
| `--view "rotate z by 90"` | 手动指定视角，优先级最高 |
| `--view-mode pca` | 默认：自动找分子平面正对视线 |
| `--orient h\|v` | 面内长轴水平/竖直 |
| `--isoval 0.05` | 等值面阈值，常用 0.02–0.05 |
| `--quality 2` | Multiwfn 网格 1/2/3，2 够用 |
| `--clean` | 渲染完删掉临时 .dat/.bmp（cube 默认保留） |

### 2. 拼能级图

```bash
python ~/.workbuddy/skills/homo-lumo-orbital/scripts/make_level_figure.py \
    -o levels.png A/A_orbitals.json B/B_orbitals.json C/C_orbitals.json
```

共享一根能量轴，每套体系一列：左侧能级短棒 + 数值，右侧 HOMO/LUMO 图垂直居中于对应能级，末端双箭头标 ΔE。

- **图内文字默认英文**（主标题、纵轴 `Orbital energy / eV`、`0 eV`、脚注）：`--lang zh` 切回中文
- `--label NAME=DISPLAY` 覆盖列标题（可多次），中文名 json 也能出英文图
- `--no-title` 不画主标题；`--title "..."` 自定义主标题
- `--ylabel "Energy(eV)"` 覆盖纵轴标签（默认 `Orbital energy / eV`，`--lang zh` 时为 `轨道能量 / eV`）
- `--no-sub` 列标题只留体系名，不画下面的 method/basis 小字
- `--no-note` 不画底部脚注（自动的能量说明、比例说明、简并提示、正 LUMO 提示一并去掉）
- `--px-per-ev 95` 控制能量刻度疏密
- `--img-scale 0.5` 控制轨道图缩放；**0.5 配 180 px/Å 恰好让常规体系的两张图不重叠**（等效 90 px/Å）
- `--font-scale 1.25` 画布很宽（≥2000 px）时放大全部字号；标注偏移与脚注行距会一起缩放
- `--note "..."` 追加脚注（可多次），排在自动脚注之前
- 出现重叠时脚本会在 stderr 提示，调小 `--img-scale` 或调大 `--px-per-ev`

**脚注会自动折行**（英文比中文长得多）：按画布宽度断行，行数多到压住最低能级的轨道图时，
底边留白自动加高，`--margin-bot` 只是最小值。所以英文长脚注不必再手调 `--margin-bot`。

## 两个必须知道的技术点

### px/Å 的精确换算

VMD 正交投影下：

```
px_per_A = 图像像素宽度 × scale_matrix[0][0] / 4
```

三个体系交叉验证，误差 < 0.1%。所以"让不同分子的原子一样大"只需一次矩阵查询，
不用摆标尺、不用反推。`scale by k` 是乘在 resetview 得到的 s0 上的，因此：

```
k = 目标px_per_A × 4 / (图像宽度 × s0)
```

### 视角

`--view-mode pca` 对原子坐标做 SVD：最大奇异向量=面内长轴，最小=分子平面法向。
构造旋转 `R·长轴=e_x, R·法向=e_z`（视线），再分解成 VMD 的三条 `rotate`。

对平面分子（丁二烯、联苯、芳环）效果很好，正对 π 体系，节面一目了然。
对接近球形或高对称分子（CH₄、C₃ᵥ 的 CH₃Cl），两个小奇异值相等、法向不唯一，
PCA 意义有限——脚本会打印长宽比提示，此时建议 `--view` 手动指定。

## 更多

踩过的坑、坐标系约定、常见报错的处理方式都在 `references/pitfalls.md`。
开始调参前值得先扫一眼，尤其是 `display resetview` 会清空旋转矩阵这一条。
