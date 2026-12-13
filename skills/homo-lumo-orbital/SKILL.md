---
name: homo-lumo-orbital
x-version: 7
description: 从 Gaussian 波函数文件（.fch/.fchk）出发，用 Multiwfn 生成轨道 cube、VMD 渲染 HOMO/LUMO 等值面图，并可按统一像素比例拼成共享能量轴的能级图。触发词：HOMO、LUMO、分子轨道、轨道图、能级图、波函数可视化、Multiwfn、VMD、cube 文件、isosurface。
whenToUse: The user asks for HOMO/LUMO or frontier-orbital visualization, molecular-orbital isosurfaces, orbital energy levels and gaps, or mentions Multiwfn, VMD, cube files, fch/fchk wavefunctions.
metadata:
  title: "HOMO/LUMO Orbital Visualization"
  engines: "Multiwfn; VMD + Tachyon; ImageMagick; Python + matplotlib"
version: 1.3.0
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

## 前置依赖（先决条件）

这个 skill 本身只是一层 Python 调度，**不打包任何计算/渲染程序**。四样外部东西缺一样就跑不通，
而且报错出现在不同阶段、很容易看错原因，所以**动手前先按这张表自检**：

| 组件 | 干什么用 | 必需性 | 怎么确认装好了 |
|---|---|---|---|
| Multiwfn | 读波函数、逐轨道导出 cube、给轨道能量 | 必需（第一步就用到） | 直接敲 `Multiwfn` 能进交互界面，或 `echo $MULTIWFN_BIN` 有值 |
| VMD + Tachyon | 渲染等值面；Tachyon 是 VMD 自带的光线追踪器（CPU 渲染，不需要显卡） | 必需（出图环节） | `vmd -h` 有 output；Tachyon 就在 VMD 安装目录里 |
| ImageMagick | 量内容包围盒、裁白边、给 BMP 上色 | 必需（裁图环节） | `magick -version`（IM7）或 `convert -version`（IM6） |
| Python 3.9+ 及 `numpy`、`matplotlib` | 解析 fch、批量调度、拼能级图 | numpy/matplotlib 只有拼图那步要 | `python -c "import numpy, matplotlib; print('ok')"` |

Linux 和 Windows 上都实测跑通过整条流水线（Windows 见下面的平台表）；macOS 走 Linux 同一套代码，尚未实测。

装到非标准位置时用环境变量指过去（**变量优先于自动探测**）：

| 变量 | 指向 |
|---|---|
| `MULTIWFN_BIN` | Multiwfn 可执行文件 |
| `VMD_BIN` | vmd 可执行文件 |
| `TACHYON_BIN` | Tachyon 可执行文件 |
| `MAGICK_BIN` | ImageMagick 的 `magick`；**Windows 必须给 `magick.exe`，绝不要给 `convert.exe`** |

### 装 ImageMagick（Windows / Linux / macOS）

这是四个依赖里最容易"以为装了其实没装对"的一个。6.9 以上都行，推荐 7.x。

**Windows**

```powershell
winget install --id ImageMagick.ImageMagick -e
# 或者 choco install imagemagick / scoop install imagemagick
```

装完**重新开一个终端**再验证，三条注意：

- 安装向导里的 "Install legacy utilities (e.g. convert)" 不用勾、也别去用：
  `C:\Windows\System32\convert.exe` 是系统的 FAT→NTFS 磁盘转换工具，撞名会干出蠢事。
  脚本因此在 Windows 上一律只认 `magick`，不回退 `convert`。
- `magick` 还是 not found（PATH 没刷新，或装在默认目录），直接把全路径交给变量：

  ```bat
  set MAGICK_BIN=C:\Program Files\ImageMagick-7.1.1-Q16-HDRI\magick.exe
  ```

  PowerShell 里写法是 `$env:MAGICK_BIN="C:\Program Files\ImageMagick-7.1.1-Q16-HDRI\magick.exe"`。
- 第三方管家/杀软有时会把 `magick.exe` 拦进隔离区，`-version` 无输出先看隔离记录。

**Linux**

```bash
sudo apt install imagemagick              # Debian / Ubuntu
sudo dnf install ImageMagick              # Fedora / RHEL
sudo pacman -S imagemagick                # Arch
conda install -c conda-forge imagemagick  # 没有 root，或想跟 conda 环境绑在一起
```

`apt` 装的通常是 IM6，只有 `convert` 没有 `magick`——Linux/macOS 上脚本会自动回退到 `convert`，
直接能用；想要 `magick` 就上 7.x（conda-forge 最省事）。验证：`magick -version || convert -version`。

**macOS**

```bash
brew install imagemagick        # IM7，装完就有 magick
port install ImageMagick        # MacPorts
conda install -c conda-forge imagemagick
```

Homebrew 偶尔会处在 IM6/IM7 混着的状态，`magick -version` 没反应就绕开 PATH：
`export MAGICK_BIN="$(brew --prefix)/bin/magick"`。

本 skill 只用到 PNG/BMP，不碰 PDF 和 ghostscript，所以发行版 `policy.xml` 那些限制不影响这里。

### 另外两个上游软件

- **Multiwfn**：作者主页下载，学术免费、商用需授权，解压即用，没有安装过程。
  Windows 版是 `Multiwfn.exe`；**目录不要带空格和中文**（老式 Fortran 解析 argv 会挂），
  工作目录同理。这是 Multiwfn 的限制，不是本 skill 的。
- **VMD**：需在 UIUC 站点注册后下载，学术免费，Tachyon 随 VMD 一起装好。
  三个平台的二进制名字都不同（`tachyon_LINUXAMD64` / `tachyon_WIN32.exe` / `tachyon_DARWINARM64`），
  探测逻辑里有 glob 兜底，装在 VMD 目录下就能自己找到。`vmd -dispdev text` 不需要图形界面，
  脚本走的就是这条无窗口路径。

### 本机现状（示例，不是通用要求）

这台开发机上：Multiwfn 在 `/home/uer/soft/Multiwfn/Multiwfn`；VMD 和 matplotlib 在 conda 的
`atoms` 环境里。所以跑之前先：

```bash
source /home/uer/soft/miniconda3/etc/profile.d/conda.sh && conda activate atoms
```

换机器时把这条换成你自己环境的激活命令（Windows 上是 `conda activate atoms` 或
`C:\path\to\env\Scripts\activate.bat`），或者干脆不动 conda、只用四个 `*_BIN` 变量指路。

## 平台：Linux / macOS / Windows

脚本只依赖 Python 3 + 三个外部可执行文件，本身不绑定系统
（**Windows 已适配，整条流水线实测通过**；Linux 同样实测通过，见下表）。
需要准备的只是**可执行文件定位**：
`MULTIWFN_BIN`、`VMD_BIN`、`TACHYON_BIN`、`MAGICK_BIN` 四个环境变量优先于自动探测。

| 用途 | Linux / macOS | Windows 注意点 |
|---|---|---|
| Multiwfn | `Multiwfn` | `Multiwfn.exe`；**路径别带空格和中文**，老 Fortran 读 argv 会出问题 |
| VMD | `vmd`（macOS 常在 `VMD.app/Contents/MacOS/` 里，用 `VMD_BIN` 指过去） | `vmd.exe`，`-dispdev text -e x.tcl` 可无窗口跑完自动退出 |
| Tachyon | `lib/vmd/tachyon_LINUXAMD64`、`tachyon_DARWINARM64` | VMD 安装目录下叫 `tachyon_WIN32.exe`（名字不同，已加进探测列表 + glob 兜底） |
| ImageMagick | `magick` 或 `convert` | **必须 `magick`**；Windows 的 `convert.exe` 是系统磁盘转换工具，脚本已禁掉这条回退 |
| 字体 | 系统 / conda 自带 | 英文图用 matplotlib 自带 DejaVu Sans；中文自动挑 Microsoft YaHei |

Windows（cmd）先把四个变量设好再跑：

```bat
set MULTIWFN_BIN=C:\Multiwfn\Multiwfn.exe
set VMD_BIN=C:\Program Files\VMD\vmd.exe
set TACHYON_BIN=C:\Program Files\VMD\tachyon_WIN32.exe
set MAGICK_BIN=C:\Program Files\ImageMagick-7.1.1-Q16-HDRI\magick.exe
```

PowerShell 用 `$env:VMD_BIN="C:\Program Files\VMD\vmd.exe"` 这种写法；想一劳永逸就写进
「系统属性 → 环境变量」。**换到新机器或新版本 VMD 时，先 `--res 600x450 --aasamples 1`
出一张试片**，确认三个二进制都调得起来，再跑全质量——几秒钟的事，比在 180 px/Å 上渲到一半
才失败划算。

脚本里所有路径都走 `os.path`，写 tcl 时只传 cube 的**文件名**（在 `_work` 目录里以 cwd 打开），
所以 Windows 反斜杠不会在 Tcl 里被当转义符——这是刻意设计，**不要把绝对路径塞进 tcl 模板**。
tcl 文件也统一按 LF 写出，不受系统换行影响。

## 两条命令

下面用 `$SKILL` 代表这个 skill 的目录（DSH 里是 `~/.agents/skills/homo-lumo-orbital`，
WorkBuddy 里是 `~/.workbuddy/skills/homo-lumo-orbital`，Windows 上是
`%USERPROFILE%\.agents\skills\homo-lumo-orbital`）。先 `cd` 进去再跑最省事。

### 1. 单体系出 HOMO/LUMO

```bash
cd "$SKILL"
python scripts/make_orbitals.py mol.fchk \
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
| `--img-format tif` | 直接出 TIFF（默认 png）；文件扩展名与 json 里的路径一起变 |
| `--img-dpi 300` | 写进图像的分辨率标签（默认 300 ppi；只改元数据，不改像素数） |

**投稿要 TIFF 就全程用 tif**：`--img-format tif` 出的单图带 300 ppi 标签、LZW 无损压缩；
拼图那步 `-o levels.tif` 也是 300 ppi + LZW。单图本身是 180 px/Å 渲染的位图，
300 ppi 下 1 in 打印宽度对应 300 px，180 px/Å 的 5 Å 分子有 900 px，足够。

### 2. 拼能级图

```bash
cd "$SKILL"
python scripts/make_level_figure.py \
    -o levels.png A/A_orbitals.json B/B_orbitals.json C/C_orbitals.json
```

投稿版直接写 `.tif`，默认就是 300 ppi：

```bash
python scripts/make_level_figure.py -o levels.tif ... --img-scale 0.33
```

`--img-scale` 取约 `100/--dpi`（300 ppi 时 **0.33**）时，轨道图正好按原始像素落地、不会被
上采样放大糊掉；取 0.5 会放大到 1.5 倍，脚本会在 stderr 提醒。

共享一根能量轴，每套体系一列：左侧能级短棒 + 数值，右侧 HOMO/LUMO 图垂直居中于对应能级，末端双箭头标 ΔE。

- **图内文字默认英文**（列标题、纵轴 `Energy / eV`、`0 eV`）：`--lang zh` 切回中文
- **默认不画主标题**：图面最上面直接就是列标题；需要标题时显式 `--title "..."`（`--no-title` 保留兼容）
- `--label NAME=DISPLAY` 覆盖列标题（可多次），中文名 json 也能出英文图
- `--ylabel "Energy/eV"` 覆盖纵轴标签（默认 `Energy / eV`，`--lang zh` 时为 `轨道能量 / eV`）
- `--transparent-bg` 画布全透明，并把每张轨道图**与边缘连通的**近白背景 floodfill 成 `alpha=0`
  （球体内部的白色高光被彩色像素包住，不会误抠），适合叠在 PPT/深色板书上
  - 默认白底；透明模式写 `.tif` 时保留 alpha（TrueColorAlpha + LZW）
- `--no-sub` 列标题只留体系名，不画下面的 method/basis 小字
- **脚注默认不进图**：自动脚注（等值面取值、像素比例、简并提示、正 LUMO 提示）写到与输出同名的
  `<输出名>.notes.txt`（如 `levels.notes.txt`），图面保持干净，投稿/排版时脚注另贴图注即可
  - `--no-note` 连 txt 也不生成
  - `--note-out PATH` 指定 txt 路径
  - `--notes-on-figure` 回到旧行为：把脚注折行印在图底部（此时底边留白会按行数自动加高）
- `--px-per-ev 95` 控制能量刻度疏密
- `--dpi 300` 输出分辨率（**默认 300 ppi**，投稿够用）；`--dpi 100` 等于旧版像素尺寸
  - 输出 `.tif/.tiff` 时用 TIFF + LZW 无损压缩；**不透明模式下自动转纯 RGB**（matplotlib 默认
    写出的 32-bit RGBA 常被投稿系统判为异常格式），dpi 标签同步写回
  - 版式按 100 dpi 的像素坐标设计，改 dpi 只提高栅格密度，物理尺寸与排版不变
- `--img-scale 0.5` 控制轨道图缩放；**0.5 配 180 px/Å 恰好让常规体系的两张图不重叠**（等效 90 px/Å）
- `--font-scale 1.25` 画布很宽（≥2000 px）时放大全部字号；标注偏移与脚注行距会一起缩放
- `--note "..."` 追加脚注（可多次），排在自动脚注之前，同样写入 txt
- 出现重叠时脚本会在 stderr 提示，调小 `--img-scale` 或调大 `--px-per-ev`

**只有 `--notes-on-figure` 时脚注才折行**（英文比中文长得多）：按画布宽度断行，行数多到压住
最低能级的轨道图时底边留白自动加高，`--margin-bot` 只是最小值。默认的 txt 不折行，一行一条。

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

**这条式子只在 4:3 画布（默认 `--res 2000x1500`）成立。** VMD 正交投影的可见高度只由
`scale_matrix` 决定、与画布高度挂钩，可见宽度再按宽高比推出，所以实际像素密度是
`px_per_A = 图像高度 × s / 3`，与宽度无关。用 1:1 或 16:9 画布时，上面两式会按
`(W/H)/(4/3)` 的比例把尺度算偏（1:1 偏大 33%，会出现静默裁切）。目前**请让 `--res` 保持 4:3**。

### 视角

`--view-mode pca` 对原子坐标做 SVD：最大奇异向量=面内长轴，最小=分子平面法向。
构造旋转 `R·长轴=e_x, R·法向=e_z`（视线），再分解成 VMD 的三条 `rotate`。

对平面分子（丁二烯、联苯、芳环）效果很好，正对 π 体系，节面一目了然。
对接近球形或高对称分子（CH₄、C₃ᵥ 的 CH₃Cl），两个小奇异值相等、法向不唯一，
PCA 意义有限——脚本会打印长宽比提示，此时建议 `--view` 手动指定。

## 更多

踩过的坑、坐标系约定、常见报错的处理方式都在 `references/pitfalls.md`。
开始调参前值得先扫一眼，尤其是 `display resetview` 会清空旋转矩阵这一条。
