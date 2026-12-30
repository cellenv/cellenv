// English console screenshots for the README, from a server on the data demo_lab.py makes:
//   node scripts/docs/console_shots.mjs <server-url> docs/assets
import { chromium } from 'playwright-core'
const [base, outDir] = process.argv.slice(2)
// CHROME_PATH lets this run where Chrome is not installed under its own name, such as a container with
// only a headless shell. Without it the script asks for Chrome as before.
const b = await chromium.launch(process.env.CHROME_PATH
  ? { executablePath: process.env.CHROME_PATH, headless: true }
  : { channel: 'chrome', headless: true })
const ctx = await b.newContext({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 })
await ctx.addInitScript(() => localStorage.setItem('cellenv.lang', 'en'))
const p = await ctx.newPage()
const jobs = await (await fetch(`${base}/api/v1/jobs?limit=40`)).json()
const last = jobs.find((j) => j.template !== 'validation' && !j.film) ?? jobs[0]
// A validation is a run like any other, so its record is read on its own result page.
const check = jobs.find((j) => j.template === 'validation' && j.state === 'COMPLETED')
// A run submitted as a film, for the shot of the board and of where its holes sat.
const filmed = jobs.find((j) => j.film && j.state === 'COMPLETED')
const shots = [['/', 'console-plan', 1240], [`/compose?from=${last.id}`, 'console-workbench', 1230],
  [`/jobs/${last.id}/share`, 'console-share', 1080], ['/lab', 'console-devices', 880]]
if (filmed) shots.push([`/compose?from=${filmed.id}`, 'console-film', 1800, '.chanpick'],
                       [`/jobs/${filmed.id}/results`, 'console-film-result', 1600, '.filmrecord'])
if (check) shots.push([`/jobs/${check.id}/results`, 'console-validation', 1120])
// A shot named with a selector is of that part of the page: the film board sits well down the workbench,
// and a picture of the whole page would show everything except it.
for (const [route, name, height, around] of shots) {
  await p.setViewportSize({ width: 1280, height })
  await p.goto(base + route); await p.waitForTimeout(2500)
  if (around) {
    const box = await p.locator(around).first().boundingBox()
    const pad = 24
    await p.screenshot({ path: `${outDir}/${name}.png`, fullPage: true, clip: { x: Math.max(0, box.x - pad), y: Math.max(0, box.y - pad),
                                                                width: Math.min(1280, box.width + pad * 2), height: box.height + pad * 2 } })
  } else {
    await p.screenshot({ path: `${outDir}/${name}.png` })
  }
}
await b.close()
