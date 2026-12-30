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
// A shot is of the whole page, or of the part a selector names. Heights are not written down here: a
// picture cut off at a number somebody typed last year is how the readme came to show a workbench with no
// allowed range in it. The page says how tall it is.
const shots = [['/', 'console-plan'], [`/compose?from=${last.id}`, 'console-workbench'],
  [`/jobs/${last.id}/share`, 'console-share'], ['/lab', 'console-devices']]
if (filmed) shots.push([`/compose?from=${filmed.id}`, 'console-film', '.chanpick'],
                       [`/jobs/${filmed.id}/results`, 'console-film-result', '.filmrecord'])
if (check) shots.push([`/jobs/${check.id}/results`, 'console-validation'])
await p.setViewportSize({ width: 1280, height: 1000 })
for (const [route, name, around] of shots) {
  await p.goto(base + route); await p.waitForTimeout(2500)
  // A part of a page is reached by scrolling it into view first, so that whatever it holds has drawn.
  if (around) await p.locator(around).first().scrollIntoViewIfNeeded()
  await p.waitForTimeout(500)
  const clip = around ? await p.locator(around).first().boundingBox() : null
  const pad = 24
  await p.screenshot({
    path: `${outDir}/${name}.png`, fullPage: true,
    ...(clip ? { clip: { x: Math.max(0, clip.x - pad), y: Math.max(0, clip.y + await p.evaluate(() => window.scrollY) - pad),
                         width: Math.min(1280, clip.width + pad * 2), height: clip.height + pad * 2 } } : {}),
  })
}
await b.close()
