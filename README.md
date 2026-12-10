# HOMO/LUMO Orbital Visualization

**A DeepSeek Harness (DSH) plugin** that bundles the `homo-lumo-orbital` skill:
publication-quality HOMO/LUMO isosurfaces from Gaussian wavefunction files,
with a shared energy axis for comparing several molecules.

Pipeline: Multiwfn extracts per-orbital cubes → VMD + Tachyon renders the
isosurfaces → images are cropped with a single content bbox → matplotlib lays
several systems out on one energy axis. All systems are rendered at the same
`px/Å`, so atom sizes and molecular dimensions are directly comparable.

The figure text (title, axis, column headers, notes) is **English by default**;
`--lang zh` switches it back to Chinese.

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

## Install in DSH

From GitHub:

```bash
dsh plugin --profile <your-profile> add github:Naruto-q/homo-lumo-orbital
```

From a release tarball (npm installs it globally, then the plugin manager
finds the package by name):

```bash
npm install -g https://github.com/Naruto-q/homo-lumo-orbital/releases/download/v1.0.1/homo-lumo-orbital-1.0.1.tgz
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

Paths above are relative to `skills/homo-lumo-orbital/`. The figure text is English
by default (`--lang zh` for Chinese); use `--label OLD=NEW` to give a system a
display name that differs from the `--name` stored in its `*_orbitals.json`.

## External requirements

| Component | Notes |
|---|---|
| Multiwfn | Set `MULTIWFN_BIN` if not on PATH |
| VMD + Tachyon | `VMD_BIN`, `TACHYON_BIN`; `vmd -dispdev text` needs no display |
| ImageMagick | `MAGICK_BIN`; on Windows use `magick`, never `convert` |
| Python | `numpy`, `matplotlib` (for the level figure) |

Scripts work on Linux, macOS and Windows. On Windows, set the four environment
variables shown in `SKILL.md` and keep file paths free of spaces and non-ASCII
characters (Multiwfn's Fortran argument parsing).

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

Multiwfn (Linux build), VMD 1.9.3 with Tachyon 0.99.1 (CPU renderer),
ImageMagick 7.1.2, Python 3.12, Debian/Ubuntu Linux. Windows/macOS code paths
are supported but not yet tested end-to-end; run a low-resolution smoke test
(`--res 600x450 --aasamples 1`) before the full-quality run.

## License

MIT. The bundled skill is also usable outside DSH.
