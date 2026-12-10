# 踩坑记录

这份清单里的每一条都是实际调试出来的，不是文档抄的。改动脚本前请先读。

## Multiwfn：非交互式喂输入

`Multiwfn < input.txt` 的管道模式对输入格式很敏感：**菜单层级错一级就会一路跑偏，最后报 `severe (24): end-of-file`**。已实测可用的序列（生成分轨道 cube）：

```text
200          # Other functions (Part 2)
3            # Generate cube file for multiple orbital wavefunctions
13,14        # 轨道序号，支持 1,3-6,8 这种范围语法
2            # 网格质量：1 低 / 2 中 / 3 高
1            # 分轨道输出（2 = 合并成一个 cube）
0            # 返回上级菜单
q            # 退出
```

要点：

- 轨道序号**用数字，不要用 `h,l` 简写**。交互模式认 `h` 和 `l`，管道模式实测会被吞掉导致后续全部错位。
- 输出文件名固定是 `orb%06d.cub`，且**写在当前工作目录**，所以脚本必须先 `cd` 到目标目录再调用。
- 生成完如果直接 EOF，程序会打印一串 `forrtl: severe (24)` 崩溃回溯——但 cube 已经写好了，不影响结果。想让日志干净就补 `0\nq`。

## VMD：`display resetview` 会清空旋转矩阵

**症状**：写了 `rotate x by -90` 再 `display resetview`，渲染出来分子完全没转，读 `molinfo top get rotate_matrix` 得到单位阵。

**原因**：`resetview` 把视图恢复默认，`rotate_matrix` 一起被重置。

**所以顺序必须是**：`mol new` → `display resetview` → `rotate ...` → `translate ...` → `scale ...`。
代价是 resetview 的自动适配基于未旋转的朝向，旋转后内容可能出画，靠后续 `translate` 居中补偿。

## VMD：`rotate` 只能绕 x/y/z 三个轴

`rotate {1 1 0} by 30` 会直接报 `rotate usage:`。任意朝向只能用欧拉角拆成三条命令。

实测 `rotate x by 90` 再 `rotate y by 90`，得到的矩阵是 `Ry(90)·Rx(90)`——说明是**左乘**（世界坐标）。于是：

```tcl
rotate x by $a
rotate y by $b
rotate z by $c
```

等价于 `R = Rz(c)·Ry(b)·Rx(a)`，正好是标准 ZYX 欧拉分解：

```
b = asin(-R[2][0])
a = atan2(R[2][1], R[2][2])
c = atan2(R[1][0], R[0][0])
```

`molinfo top set rotate_matrix ...` **不可用**，任何格式都报 `argument and value lists have different sizes`——该字段只读。

## VMD：scale_matrix 的取值方式

`molinfo top get scale_matrix` 返回的是 `{{...4 行...}}` 这种**多包了一层**的列表（`llength` = 1）。
所以：

- `lindex $sm 0` → 4 行全拿到
- `lindex $sm 0 0` → 第一行，仍是 4 个数
- **`lindex $sm 0 0 0` → 才是标量**

早期用 `[lindex [lindex $sm 0] 0]` 只能退到第一行，把一行 4 个数当成一个值，导致 px/Å 反推偏 30%，
最后误判"scale_matrix 不可靠"而去搭标尺分子。实际上公式是准的。

## px/Å 的换算

正交投影下 `px_per_A = 图像宽度 × scale_matrix[0][0] / 4`。三个体系验证：

| 体系 | scale | 2000·scale/4 | 标尺实测 |
|---|---|---|---|
| 丁二烯 | 0.674671 | 337.34 | 337 |
| 联苯 | 0.362001 | 181.00 | 181 |
| CH3Cl | 0.484394 | 242.20 | 242 |

`scale by k` 是在 resetview 的 s0 上做乘法，所以求目标比例不必迭代，直接
`k = target × 4 / (W × s0)`。

## graphics 画的对象不会进 Tachyon

`graphics top line ...` 在交互窗口里能看到，但 `render Tachyon` 导出的场景文件里**完全没有**这些图元（`grep ^cylinder` 为空）。
所以不能用 graphics 画标尺、画箭头、画辅助线。要加标注就用 Tachyon 支持的对象，或者出图后用 ImageMagick / matplotlib 叠加。

`graphics top line` 的坐标必须是 6 个独立参数（`line x1 y1 z1 x2 y2 z2`），传两个三元素列表会静默失败。

## 居中：translate 的增益要现测

`translate by tx ty 0` 的像素效果与 scale 耦合，没有稳定的解析式。脚本的做法是：
先用 `tx=ty=0` 和 `tx=ty=0.05` 两次探针测出 `gain(px/单位)`，再按 `tx = -offset_x/gain` 迭代。
比硬编码增益稳得多，换分辨率、换分子都不用改。

方向：`translate +y` 让内容在画面里**下移**。

## fchk 解析：数据行不是字段行

`.fchk` 是定宽 40 列标签 + `I/R/C` 类型标记。但如果按 `line[:40]` 硬切，会踩两个坑：

1. 有些标签行总长不足 40 字符，切完 `rest` 为空，字段丢失；
2. **数组的数据行（纯数字）也会被切成"标签"，导致数组值全部读成空**——表现为 HOMO/LUMO 能量解析不出来、`IndexError`。

正确做法是用正则识别字段头（要求标签与类型标记之间至少两个空格），数组值则从下一行起逐行尝试 `float()`，遇到非数字行停止。

另外 `D` 指数（`1.234D+02`）要替换成 `E` 再转 float。

## 物理层面的两个提醒

- **简并轨道**：CH₃Cl 的 HOMO 是 e 简并对（orb 12 和 13 能量相同）。取哪一个图都是对的，但图注要写明，否则读者会以为漏了一张。
- **小基组下的正 LUMO**：CH₃Cl 在 6-31G(d) 下 LUMO = +0.70 eV。虚轨道本征值为正不代表真的束缚了电子，是基组不完备的常见现象，图注应说明。

## Tachyon 与 GPU

本机 VMD 无 CUDA（`No CUDA accelerator devices available`），Tachyon 走 CPU 多线程。
2000×1500 + `-aasamples 24` 大约 20 秒一张，`-aasamples 1` 的探针不到 1 秒——
**取景阶段一定用低分辨率低采样**，否则调一次参数等半天。

## 居中的探针必须用最终画布尺寸（2026-12 修正）

`center_at` 原来固定用 400×300 的探针。在 180 px/Å 下这个画布只有 **2.2 Å 视场**，
只要体系比甲烷大，内容就一定溢出，`bbox` 退化成"整张画布"，
算出的偏移恒为 0——于是**被裁掉的图会被判定为"已经居中"**，最终大图边缘缺一块。

现在探针直接取最终 `--res`（`aasamples=1`，2600×1950 一张约 1 s，可以接受）。
代价是取景阶段不再"低分辨率"，但换来的是裁剪框与最终图完全一致。

配套经验：**画布宁可比内容大 30%**。反正最后按内容 bbox 统一裁切，
大画布只多花一点渲染时间，却不会出现"轨道弥散到画框外被切平"。
N-苯基吡咯（9.2 Å）用 2400×1800 有富余，乙醇三重态的里德伯型 SOMO 用 2400×1800 刚好不切。

## 拼图脚本的三处修正

- `images` 里存的是相对 cwd 的路径（含输出目录），直接与 json 所在目录 join 会得到
  `out/out/xxx.png`。现在 `_resolve()` 依次试 原样 / 相对 json 目录 / 只取文件名。
- `--font-scale`：画布宽到 3000 px 时，脚本里 13–24 px 的固定字号会小到看不清。
  该系数统一乘到所有字号上，**并且标注偏移（±17、±15、x+16）与脚注行距一起缩放**，
  否则字号放大后 HOMO/LUMO 两行标签会叠在一起。画布 2969×2220 用 1.25 比较稳。
- `--note`（可多次）/ `--margin-bot`：脚注多了以后底部 110 px 不够，
  最低能级的轨道图会压到脚注上，需要显式加大（本例 330）。

## PCA 视角对"平面骨架 + 面外氢"会选错法向

环氧乙烷 fchk 给的几何里碳上的两个 H 分居环平面两侧（x=±1.74 bohr），
于是 x 方向的方差被抬高，最小方差方向变成 z——而真正的环平面法向是 x。
`--view-mode pca` 因此给出"沿 z 看"的边视：C–C 与 O 叠成一条线，环完全看不出来。

判别方法：看 `extent_A`。环氧乙烷是 `[1.84, 2.55, 1.45]`，三个方向都不小、比值只有 1.7，
却被判成"平面分子"（按 `sv[0]/sv[2]`），说明它并不真平面，PCA 不可信。
此时手动 `--view "rotate y by 90\nrotate z by 90"`（沿 x 看，环面正对视线）最干净。

顺带：该体系的 HOMO 是氧上垂直环面的孤对电子（p 沿 x），正对环面看会变成一个盖住氧的圆盘，
图注要说明"这是一个垂直于纸面的 p 轨道"，否则读者会以为画错了。

## 图内文字改英文（默认语言，2026-12）

`make_level_figure.py` 的所有画布文字现在默认英文（`--lang zh` 保留中文分支）：
主标题 `Frontier orbitals and orbital energy levels`、纵轴 `Orbital energy / eV`、
脚注三句（本征值含义 / 同一比例 / 简并 / 正 LUMO）。列标题取自 json 的 `name`，
所以**英文体系名从 `--name` 传最省事**；已有中文 json 用 `--label 旧名=新名` 翻译即可，不用重渲。

改语言时踩到的三个坑：

- **英文脚注比中文长一倍以上，固定的单行排布会溢出画布**。现在按像素量宽折行
  （`_wrap()`：CJK 逐字断、拉丁按词断，用 `get_window_extent` 实测而非估字宽），
  并且按实际行数把底边留白加高——`--margin-bot` 降级为"最小值"。
  改字宽相关逻辑时记住：`fig.canvas.draw()` 必须先调，否则 renderer 未就绪。
- **列标题会横向挤爆**。`"Hydrogen peroxide"` 在 24 pt ×1.25 下比该列 250 px 的轨道图还宽，
  会压到相邻列。现在按列间距（下一列的 `x_bar`）实测宽度、超过就按 0.92 递减缩字号。
- **自动脚注要合并同类项**。逐体系各生成一句 "The LUMO eigenvalue is positive for X ..."，
  三个正 LUMO 体系就重复三遍同一句、白占三行。现在合并为
  "Positive LUMO eigenvalues (A +6.08 eV, B +2.87 eV, C +2.37 eV) are a common feature…"。
  简并那句同理，改用 "The HOMO is degenerate for X (orb a/b); orb N is shown."

**HF 体系别写成 Kohn–Sham**：脚注原句是"能量为 Kohn–Sham 本征值"，但过氧化氢是 RHF，
现改为 "Kohn–Sham or HF orbital eigenvalues"。

**改名要连 `images` 一起改**：把中文产物改成英文名时，json 里的 `name` 与
`images` 两个数组都得同步，否则拼图会 `找不到轨道图`。
`name_pretty` 字段（下划线转空格）只是备忘，脚本不读它。

## 跨平台：三个只在 Windows 才会踩的坑（2026-12 补）

脚本是纯 Python + 外部可执行文件，换系统要改的只有"找程序"和"写文件"两件事。

- **`convert` 在 Windows 上是 `C:\Windows\System32\convert.exe`**（FAT→NTFS 磁盘转换工具），
  `shutil.which("convert")` 会命中它。现在只在非 Windows 上才回退到 `convert`，
  Windows 一律要求 `magick.exe`。
- **Tachyon 文件名各平台不同**：Linux `tachyon_LINUXAMD64`、Windows `tachyon_WIN32.exe`、
  macOS `tachyon_DARWINAMD64`，且 Windows 版直接躺在 VMD 安装根目录（不在 `lib/vmd/`）。
  定位逻辑改成"在 VMD 目录与 `../lib/vmd` 里按固定名单 + `tachyon*` glob 扫"。
- **文本编码**：Windows 的 `open()` 默认 cp936，`json.dump(..., ensure_ascii=False)`
  遇到 GBK 里没有的字符（如 `Å`、部分希腊字母）会直接抛 `UnicodeEncodeError`。
  所有 json / tcl 读写现在都显式 `encoding="utf-8"`；tcl 另加 `newline="\n"`，避免 CRLF 进 Tcl 解释器。

**已实测**：Linux 下四个定位函数与新 glob 逻辑正常（tachyon 仍解析到
`envs/atoms/lib/vmd/tachyon_LINUXAMD64`），`make_orbitals.py` 与 `make_level_figure.py` 均回归通过。
**未实测**：Windows 上 VMD `-dispdev text` 的退出行为、Multiwfn.exe 的 stdin 管道、tachyon_WIN32 的
`-format BMP -o` 输出。第一次在 Windows 跑建议 `--res 600x450 --aasamples 1` 冒烟一遍再上正式参数。
