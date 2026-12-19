// English console screenshots for the README: node scripts/docs/console_shots.mjs <server-url> docs/assets
import { chromium } from 'playwright-core'
const [base, outDir] = process.argv.slice(2)
const b = await chromium.launch({ channel: 'chrome', headless: true })
const ctx = await b.newContext({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 })
await ctx.addInitScript(() => localStorage.setItem('cellenv.lang', 'en'))
const p = await ctx.newPage()
for (const [route, name] of [['/compose?template=stim_response', 'console-compose']]) {
  await p.goto(base + route); await p.waitForTimeout(2500)
  await p.screenshot({ path: `${outDir}/${name}.png` })
}
await b.close()
