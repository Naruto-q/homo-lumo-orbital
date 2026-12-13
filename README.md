# HOMO/LUMO Orbital Visualization

**A DeepSeek Harness (DSH) plugin** that bundles the `homo-lumo-orbital` skill:
publication-quality HOMO/LUMO isosurfaces from Gaussian wavefunction files,
with a shared energy axis for comparing several molecules.

Pipeline: Multiwfn extracts per-orbital cubes → VMD + Tachyon renders the
isosurfaces → images are cropped with a single content bbox → matplotlib lays
several systems out on one energy axis. All systems are rendered at the same
`px/Å`, so atom sizes and molecular dimensions are directly comparable.

The figure text (axis, column headers) is **English by default**; `--lang zh`
switches it back to Chinese. The level figure has **no title** unless you pass
`--title "..."`, and its footnotes are written to a sidecar `levels.notes.txt`
next to the PNG instead of being drawn on the figure — pass `--notes-on-figure`
if you want them printed on the image.

## What the plugin does

On startup the bundle syncs its bundled skill into the user skill library:

```
~/.agents/skills/homo-lumo-orbital/
```

`dsh-skill-filesystem` scans that directory, so the skill appears in the DSH
catalog without a restart. The sync is `x-version`/hash gated: a plugin upgrade
refreshes the bundled copy, but a locally edited skill is left alone.

There is **no MCP server** and no npm runtime dependency. The Python scripts
drive external binaries: Multiwfn, VMD (with Tachyon) and ImageMagick; the
energy-level figure additionally needs `numpy` and `matplotlib`.

## Platform support

The scripts are plain Python 3 with no OS-specific code path left unguarded, so
the same commands work on all three platforms:

| Platform | Status | Platform-specific bits handled by the scripts |
|---|---|---|
| Linux | **Tested end-to-end** | `tachyon_LINUXAMD64` autodetected; `magick` or `convert` |
| Windows | **Tested end-to-end** | `Multiwfn.exe` / `vmd.exe` / `tachyon_WIN32.exe` autodetected; `convert.exe` (the Windows disk-conversion tool) is explicitly refused; Tcl templates receive bare cube filenames so backslashes never act as escapes; Tcl files are written with LF |
| macOS | **Supported** — same code path as Linux, not tested end-to-end yet | Tachyon found by glob inside the VMD tree (`tachyon_DARWINARM64` / `DARWINAMD64`); set `VMD_BIN` to the binary inside `VMD.app/Contents/MacOS` |

On Windows keep working paths free of spaces and non-ASCII characters — that is
a Multiwfn limitation (its Fortran `argv` parsing), not this skill's.

On a new machine, run one low-resolution smoke test
(`--res 600x450 --aasamples 1`) before the full-quality render: it takes
seconds and catches a mis-set `*_BIN` right away.

## Prerequisites

Four external pieces are required. Nothing is bundled: the skill is a thin
Python driver around binaries you install yourself. Check all four **before**
the first run — a missing one fails at a different stage and the error is easy
to misread.

| Component | Role | Required | Check it with |
|---|---|---|---|
| Multiwfn | Reads the wavefunction, exports one cube per orbital, reports orbital energies | always | `Multiwfn` starts, or `echo $MULTIWFN_BIN` is set |
| VMD + Tachyon | Renders the isosurfaces (Tachyon is the CPU ray tracer shipped with VMD) | always | `vmd -h` prints usage |
| ImageMagick | Measures the content bbox, crops the white margin, tints the BMP | always | `magick -version` (IM7) or `convert -version` (IM6) |
| Python 3.7+ with `numpy`, `matplotlib` | Parsing, orchestration, energy-level figure | numpy/matplotlib only for the figure | `python -c "import numpy, matplotlib; print('ok')"` |

Binary lookup is `$VAR` first, then `PATH`, then a few well-known install
locations. Override when autodetection misses:

| Variable | Points at |
|---|---|
| `MULTIWFN_BIN` | Multiwfn executable |
| `VMD_BIN` | `vmd` executable |
| `TACHYON_BIN` | Tachyon executable |
| `MAGICK_BIN` | ImageMagick `magick` — on Windows `magick.exe`, never `convert.exe` |

### Installing ImageMagick

ImageMagick is the one prerequisite that is often missing, easy to install
wrong, or shadowed by an unrelated binary. Any version 6.9+ works; 7.x is
recommended.

**Windows**

```powershell
winget install --id ImageMagick.ImageMagick -e
# alternatives: choco install imagemagick | scoop install imagemagick
```

Then open a **new** terminal and check `magick -version`.

- Skip (and never rely on) the installer's "Install legacy utilities
  (e.g. convert)" option. `C:\Windows\System32\convert.exe` is the Windows
  FAT→NTFS conversion tool; the scripts refuse to call `convert` on Windows for
  exactly this reason.
- If `magick` is still not found (PATH not refreshed, or a non-default install
  directory), point the variable at the full path:

  ```bat
  set MAGICK_BIN=C:\Program Files\ImageMagick-7.1.1-Q16-HDRI\magick.exe
  ```

  In PowerShell: `$env:MAGICK_BIN="C:\Program Files\ImageMagick-7.1.1-Q16-HDRI\magick.exe"`.

**Linux**

```bash
sudo apt install imagemagick              # Debian / Ubuntu
sudo dnf install ImageMagick              # Fedora / RHEL
sudo pacman -S imagemagick                # Arch
conda install -c conda-forge imagemagick  # no root, or keep it inside a conda env
```

Debian/Ubuntu ship IM6 under `apt`, which provides `convert` but no `magick`;
on Linux and macOS the scripts fall back to `convert`, so that works as-is. For
`magick` install 7.x (conda-forge, or the official AppImage/source build).
Verify with `magick -version || convert -version`.

**macOS**

```bash
brew install imagemagick        # IM7, provides `magick`
port install ImageMagick        # MacPorts
conda install -c conda-forge imagemagick
```

If `magick -version` reports nothing (mixed IM6/IM7 Homebrew state), bypass
PATH: `export MAGICK_BIN="$(brew --prefix)/bin/magick"`.

Nothing in this skill needs ImageMagick's PDF/ghostscript delegates, so the
usual `policy.xml` restrictions on distro packages do not matter here — only
PNG/BMP are used.

### Installing Multiwfn and VMD

- **Multiwfn** — free download from the author's site (free for academic use,
  commercial licence required). It is a portable archive, not an installer.
  The Windows binary is `Multiwfn.exe`; keep its directory free of spaces and
  non-ASCII characters, because its Fortran `argv` parsing breaks otherwise.
- **VMD** — free for academic use after registration at the UIUC site. Tachyon
  ships inside the VMD installation. The binary is named differently per
  platform (`tachyon_LINUXAMD64`, `tachyon_WIN32.exe`, `tachyon_DARWINARM64`);
  the autodetect list covers all of them. `vmd -dispdev text` needs no display,
  which is what the scripts use.

## Install in DSH

From GitHub:

```bash
dsh plugin --profile <your-profile> add github:Naruto-q/homo-lumo-orbital
```

From a release tarball (grab `homo-lumo-orbital-<version>.tgz` from the
[releases page](https://github.com/Naruto-q/homo-lumo-orbital/releases); npm
installs it globally, then the plugin manager finds the package by name):

```bash
npm install -g ./homo-lumo-orbital-<version>.tgz
dsh plugin --profile <your-profile> add homo-lumo-orbital
```

After the next start, the skill is available as `homo-lumo-orbital`.

## Use as a plain skill (no DSH)

The skill is self-contained under `skills/homo-lumo-orbital/`. Copy that
directory into any agent skill root (`~/.agents/skills/`, a project skills
folder, or another agent's skills folder). `SKILL.md` has the full
instructions.

## Quick start

```bash
source /path/to/conda/etc/profile.d/conda.sh && conda activate <env-with-vmd>

python scripts/make_orbitals.py mol.fchk --name "Chloromethane" \
    -o out/ --px-per-A 180

python scripts/make_level_figure.py -o levels.png \
    out/Chloromethane_orbitals.json other/Water_orbitals.json \
    --px-per-ev 95 --img-scale 0.5
```

For journal submission, ask for TIFF and keep the rasters native:

```bash
python scripts/make_orbitals.py mol.fchk --name "Chloromethane" \
    -o out/ --px-per-A 180 --img-format tif      # TIFF, 300 ppi tag, LZW
python scripts/make_level_figure.py -o levels.tif out/*_orbitals.json \
    --px-per-ev 95 --img-scale 0.33              # 300 ppi output, LZW
```

The level figure is written at **300 ppi by default** (`--dpi 100` reproduces the old
pixel size). `--img-scale ≈ 100/--dpi` (0.33 at 300 ppi) lands the orbital bitmaps at
native pixels; larger values upsample them and the script warns on stderr.

Paths above are relative to `skills/homo-lumo-orbital/`. The figure text is English
by default (`--lang zh` for Chinese); use `--label OLD=NEW` to give a system a
display name that differs from the `--name` stored in its `*_orbitals.json`.
The figure is title-less by default and drops its footnotes into
`levels.notes.txt` (same stem as `-o`), so the PNG stays clean for papers.

`--ylabel "Energy/eV"` overrides the vertical-axis caption (default `Energy / eV`).
Opaque TIFFs are written as plain 24-bit RGB, because matplotlib's default RGBA
output is rejected as an anomalous format by some submission systems.
`--transparent-bg` makes the canvas fully transparent and flood-fills the
border-connected white behind every orbital bitmap to `alpha=0` (white specular
highlights inside the spheres are enclosed by coloured pixels and survive), which
is what you want when the figure is pasted onto a slide.

## Changelog

**1.3.0**

- `make_level_figure.py`: new `--transparent-bg` (transparent canvas + per-image
  white cutout, TIFF keeps alpha); opaque TIFF now converted to RGB with the dpi
  tag preserved.
- `make_level_figure.py`: English axis caption shortened to `Energy / eV`.
- `make_orbitals.py`: PCA view no longer crashes for degenerate geometries
  (single atom / all atoms coincident) — SVD is taken with `full_matrices=True`
  and singular values are padded before the aspect ratio is computed.

**1.2.3** — 300 ppi by default, TIFF output for both scripts.

## Layout

```
package.json                 DSH plugin manifest (dsh.bundle.patch)
index.js                     syncs the bundled skill into ~/.agents/skills
cordis.patch.yml             plugin insertion row
skills/homo-lumo-orbital/
  SKILL.md                   full agent instructions
  scripts/make_orbitals.py   wavefunction -> cube -> VMD render -> crop
  scripts/make_level_figure.py  shared-axis energy-level figure
  scripts/mo_tools.py        parsing, binary lookup, rendering helpers
  scripts/tpl/*.tcl          VMD rendering templates
  references/pitfalls.md     failure modes and fixes
```

## Tested on

- **Linux (Debian/Ubuntu)** — end to end: Multiwfn (Linux build), VMD 1.9.3 with
  Tachyon 0.99.1 (CPU renderer), ImageMagick 7.1.2, Python 3.12.
- **Windows** — end to end, same pipeline (wavefunction → cubes → VMD/Tachyon
  render → cropped PNGs → energy-level figure) with `Multiwfn.exe`, `vmd.exe`,
  `tachyon_WIN32.exe` and ImageMagick 7 `magick.exe`. What makes it work there:
  per-platform binary names in the autodetect list, `convert.exe` refused, bare
  cube filenames in the Tcl templates (no backslash escapes), Tcl written with
  LF.
- **macOS** — not verified end to end yet; it shares the Linux code path and
  Tachyon is located by glob inside the VMD tree.

## License

MIT. The bundled skill is also usable outside DSH.
