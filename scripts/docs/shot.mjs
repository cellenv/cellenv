// Screenshot a local HTML file or URL: node scripts/docs/shot.mjs <file-or-url> <out.png> [width] [css selector]
// Needs Google Chrome (playwright-core, channel "chrome"). deviceScaleFactor 2 for README images.
import { chromium } from 'playwright-core'
const [src, out, width = '900', sel] = process.argv.slice(2)
const b = await chromium.launch({ channel: 'chrome', headless: true })
const p = await b.newPage({ viewport: { width: +width, height: 600 }, deviceScaleFactor: 2 })
await p.goto(src.startsWith('http') ? src : 'file://' + src)
await p.waitForTimeout(src.startsWith('http') ? 9000 : 300)
if (sel) await p.locator(sel).first().screenshot({ path: out })
else await p.screenshot({ path: out, fullPage: true })
await b.close()
