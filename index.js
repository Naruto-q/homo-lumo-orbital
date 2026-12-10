/**
 * homo-lumo-orbital — DeepSeek Harness (DSH) plugin bundle.
 *
 * Ships one skill, `homo-lumo-orbital`, and syncs it into the user
 * skill library on startup (~/.agents/skills by default, like qvasp-skill).
 * The skill itself has no npm runtime dependency: it drives Multiwfn, VMD +
 * Tachyon and ImageMagick external binaries from Python. Their install paths
 * and the Python requirements are documented in SKILL.md.
 *
 * Pure plugin: public seams only, no MCP server, no npm dependencies.
 *
 * The version/hash-gated sync is adapted from qvasp-skill (MIT) so that a
 * plugin upgrade refreshes the bundled skill without overwriting local edits.
 * @module homo-lumo-orbital
 */

import { createHash } from 'node:crypto'
import {
  cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync,
  writeFileSync,
} from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

/** Package root (contains package.json, skills/). */
const PKG = fileURLToPath(new URL('.', import.meta.url))

/** Bundled skill directories (must match skills/). */
const BUILTIN_SKILLS = ['homo-lumo-orbital']

/** Default user skill library, scanned by dsh-skill-filesystem. */
const DEFAULT_SKILL_DIR = join(homedir(), '.agents', 'skills')

function skillVersion(text) {
  const m = String(text).match(/^---\r?\n[\s\S]*?^x-version:[ \t]*(\d+)[ \t]*\r?$/m)
  return m ? Number(m[1]) : 0
}

const hashMarker = (userSkillsDir, name) => join(userSkillsDir, `.${name}.skill-hash`)

function treeHash(dir) {
  const h = createHash('md5')
  const walk = (d) => {
    for (const name of readdirSync(d).sort()) {
      const p = join(d, name)
      const st = statSync(p)
      if (st.isDirectory()) walk(p)
      else h.update(name).update(readFileSync(p))
    }
  }
  walk(dir)
  return h.digest('hex')
}

/**
 * Copy a bundled skill into the user skill library.
 * Missing target -> copy; newer x-version -> overwrite; content differs but
 * the installed copy is exactly what we wrote last time -> overwrite; a
 * user-edited copy is left alone.
 * @param {string} pluginSkillsDir package-internal skills/ directory
 * @param {string} userSkillsDir user skill library
 * @returns {Array<{name: string, action: 'synced'|'unchanged'|'missing'}>}
 */
export function syncBuiltinSkills(pluginSkillsDir, userSkillsDir) {
  const results = []
  for (const name of BUILTIN_SKILLS) {
    const srcDir = join(pluginSkillsDir, name)
    const srcFile = join(srcDir, 'SKILL.md')
    if (!existsSync(srcFile)) {
      results.push({ name, action: 'missing' })
      continue
    }
    const destDir = join(userSkillsDir, name)
    const destFile = join(destDir, 'SKILL.md')
    const srcText = readFileSync(srcFile, 'utf8')
    let action = 'unchanged'
    let needsCopy = !existsSync(destFile)
      || skillVersion(srcText) > skillVersion(readFileSync(destFile, 'utf8'))
    if (!needsCopy && treeHash(srcDir) !== treeHash(destDir)) {
      const marker = hashMarker(userSkillsDir, name)
      const recorded = existsSync(marker) ? readFileSync(marker, 'utf8').trim() : null
      if (recorded && recorded === treeHash(destDir)) needsCopy = true
    }
    if (needsCopy) {
      rmSync(destDir, { recursive: true, force: true })
      mkdirSync(destDir, { recursive: true })
      cpSync(srcDir, destDir, { recursive: true })
      writeFileSync(hashMarker(userSkillsDir, name), treeHash(destDir) + '\n')
      action = 'synced'
    } else if (!existsSync(hashMarker(userSkillsDir, name))) {
      writeFileSync(hashMarker(userSkillsDir, name), treeHash(destDir) + '\n')
    }
    results.push({ name, action })
  }
  return results
}

/**
 * Plugin entry point.
 * @param {object} ctx Cordis context (unused beyond lifecycle logging)
 * @param {{skillDir?: string}} [config]
 */
export function apply(ctx, config = {}) {
  try {
    const results = syncBuiltinSkills(
      join(PKG, 'skills'),
      config.skillDir ?? DEFAULT_SKILL_DIR,
    )
    for (const r of results) {
      if (r.action === 'missing') {
        console.warn(`homo-lumo-orbital: bundled skill ${r.name} missing SKILL.md`)
      } else if (r.action === 'synced') {
        console.log(`homo-lumo-orbital: synced skill ${r.name}`)
      }
    }
  } catch (error) {
    // A failed sync must not block the rest of the composition.
    console.warn('homo-lumo-orbital: skill sync failed:', error?.message ?? error)
  }
}
