// Write the license texts of the console's runtime npm packages next to the built bundle.
// The minifier drops license comments, so MIT's notice requirement is met by shipping
// web/console/dist/THIRD_PARTY_LICENSES.txt with the bundle (served at /THIRD_PARTY_LICENSES.txt,
// included in the cellenv-server wheel and the image). Node only, so it runs in the console build stage.
import { execFileSync } from 'node:child_process'
import { readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
let out = ''
try {
  out = execFileSync('npm', ['ls', '--omit=dev', '--all', '--parseable', '-w', 'web/console'], { cwd: root, encoding: 'utf8' })
} catch (e) { out = e.stdout ?? '' }
const seen = new Set(), parts = []
for (const dir of out.split('\n').filter(Boolean)) {
  const pkg = JSON.parse(readFileSync(join(dir, 'package.json'), 'utf8'))
  if (!pkg.version || pkg.name.startsWith('@cellenv/') || pkg.name.startsWith('@types/') || seen.has(pkg.name)) continue
  seen.add(pkg.name)
  const file = readdirSync(dir).filter(f => /^licen[cs]e/i.test(f)).sort()[0]
  if (!file) { console.error(`${pkg.name}: no license file to ship`); process.exit(1) }
  parts.push(`${pkg.name}@${pkg.version} (${pkg.license})\n\n${readFileSync(join(dir, file), 'utf8').trim()}\n`)
}
const target = join(root, 'web/console/dist/THIRD_PARTY_LICENSES.txt')
writeFileSync(target, 'Third-party software in this console bundle\n' + '='.repeat(44) + '\n\n' + parts.join('\n\n'))
console.log(`web/console/dist/THIRD_PARTY_LICENSES.txt: ${parts.length} packages`)
