// English console screenshots for the README, from a server on the data demo_lab.py makes:
//   node scripts/docs/console_shots.mjs <server-url> docs/assets
import { chromium } from 'playwright-core'
const [base, outDir] = process.argv.slice(2)
const b = await chromium.launch({ channel: 'chrome', headless: true })
const ctx = await b.newContext({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 })
await ctx.addInitScript(() => localStorage.setItem('cellenv.lang', 'en'))
const p = await ctx.newPage()
const jobs = await (await fetch(`${base}/api/v1/jobs?limit=40`)).json()
const last = jobs.find((j) => j.template !== 'validation') ?? jobs[0]
// A validation is a run like any other, so its record is read on its own result page.
const check = jobs.find((j) => j.template === 'validation' && j.state === 'COMPLETED')
const shots = [[`/compose?from=${last.id}`, 'console-workbench', 1230], [`/jobs/${last.id}/share`, 'console-share', 1080],
  ['/lab', 'console-devices', 1180]]
if (check) shots.push([`/jobs/${check.id}/results`, 'console-validation', 1080])
for (const [route, name, height] of shots) {
  await p.setViewportSize({ width: 1280, height })
  await p.goto(base + route); await p.waitForTimeout(2500)
  await p.screenshot({ path: `${outDir}/${name}.png` })
}
await b.close()
