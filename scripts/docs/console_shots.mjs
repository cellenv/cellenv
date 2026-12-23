// English console screenshots for the README, from a server on the data demo_lab.py makes:
//   node scripts/docs/console_shots.mjs <server-url> docs/assets
import { chromium } from 'playwright-core'
const [base, outDir] = process.argv.slice(2)
const b = await chromium.launch({ channel: 'chrome', headless: true })
const ctx = await b.newContext({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 })
await ctx.addInitScript(() => localStorage.setItem('cellenv.lang', 'en'))
const p = await ctx.newPage()
const [last] = await (await fetch(`${base}/api/v1/jobs?limit=1`)).json()
for (const [route, name, height] of [[`/compose?from=${last.id}`, 'console-workbench', 1230], [`/jobs/${last.id}/share`, 'console-share', 1080]]) {
  await p.setViewportSize({ width: 1280, height })
  await p.goto(base + route); await p.waitForTimeout(2500)
  await p.screenshot({ path: `${outDir}/${name}.png` })
}
await b.close()
