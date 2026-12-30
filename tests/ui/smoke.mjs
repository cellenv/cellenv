// UI smoke test: open every console screen in Chrome and fail on render errors, failed API calls,
// console errors, request storms, or content that runs off the side of the page or its card. Runs against a live server.
//   node tests/ui/smoke.mjs [base-url] [routes-file]      (env CELLENV_UI_TOKEN for an API key)
//   CELLENV_UI_LANG=en|ko picks the console language; with en, any Korean text on a screen is a failure.
// Needs Google Chrome installed (playwright-core with channel "chrome", no browser download).
import { readFileSync } from 'node:fs'
import { chromium } from 'playwright-core'

const BASE = (process.argv[2] ?? 'http://127.0.0.1:8700').replace(/\/$/, '')
const TOKEN = process.env.CELLENV_UI_TOKEN ?? ''
const LANG = process.env.CELLENV_UI_LANG ?? ''
const routesFile = process.argv[3]
const STORM = 8             // more requests than this to one URL while a page sits idle is a bug
const SETTLE_MS = 2500
const WIDTHS = [1280, 1024, 390]

// Runs in the page. What scrolls inside its own box is fine; what pushes past the page or a card is not.
function tooWide() {
  const out = new Set(), page = document.documentElement
  if (page.scrollWidth > page.clientWidth) out.add(`the page is ${page.scrollWidth}px wide`)
  for (const e of document.querySelectorAll('.card *, .room *')) {
    if (e.closest('svg') || e.closest('.scroll, .tl, .tl-list, pre, .in-bar')) continue
    const r = e.getBoundingClientRect(), over = Math.round(r.right - e.closest('.card, .room').getBoundingClientRect().right)
    if (r.width && over > 1) out.add(`${e.tagName.toLowerCase()} runs ${over}px past its card: ${e.textContent.trim().slice(0, 30)}`)
  }
  return [...out].slice(0, 5)
}

const api = async (path) => {
  const r = await fetch(BASE + path, { headers: TOKEN ? { Authorization: `Bearer ${TOKEN}` } : {} })
  if (!r.ok) throw new Error(`${path} → ${r.status}`)
  return r.json()
}

// Fill :job with the newest completed job, so detail and results screens are covered.
const jobs = await api('/api/v1/jobs?limit=50').catch(() => [])
const done = jobs.find((j) => j.state === 'COMPLETED')
const routes = (routesFile ? JSON.parse(readFileSync(routesFile, 'utf8'))
  : ['/', '/catalog', '/compose', '/compose?template=reservoir_features', '/compose?template=baseline', '/compose?template=activity_clamp', '/compose?from=:job',
     '/jobs', '/jobs/:job', '/jobs/:job/results', '/jobs/:job/share', '/studies', '/policy', '/audit', '/ontology', '/ontology?job=none', '/ontology?view=culture', '/lab'])
  .filter((r) => !r.includes(':job') || done)
  .map((r) => r.replace(':job', done?.id ?? ''))

const browser = await chromium.launch({ channel: 'chrome', headless: true })
const ctx = await browser.newContext({ viewport: { width: WIDTHS[0], height: 900 } })
if (TOKEN) await ctx.addInitScript((t) => localStorage.setItem('cellenv.apiToken', t), TOKEN)
if (LANG) await ctx.addInitScript((l) => localStorage.setItem('cellenv.lang', l), LANG)
const page = await ctx.newPage()

let failed = 0
for (const route of routes) {
  const problems = []
  const counts = new Map()
  const onReq = (req) => { const u = req.url().split('?')[0]; counts.set(u, (counts.get(u) ?? 0) + 1) }
  const onResp = (res) => { if (res.status() >= 400) problems.push(`HTTP ${res.status()} ${res.request().method()} ${res.url().replace(BASE, '')}`) }
  const onErr = (e) => problems.push(`page error: ${e.message.split('\n')[0]}`)
  const onConsole = (m) => { if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) problems.push(`console: ${m.text().split('\n')[0]}`) }
  page.on('request', onReq); page.on('response', onResp); page.on('pageerror', onErr); page.on('console', onConsole)
  await page.goto(BASE + route, { waitUntil: 'load' })
  await page.waitForTimeout(SETTLE_MS)
  const body = await page.locator('body').innerText()
  if (/Unexpected Application Error|Something went wrong|오류가 발생/.test(body)) problems.push('error screen shown')
  if (body.trim().length < 20) problems.push('blank page')
  if (LANG === 'en') {
    const ko = [...new Set(body.split('\n').filter((l) => /[\uac00-\ud7a3]/.test(l) && l.trim() !== '한국어'))]
    for (const l of ko.slice(0, 5)) problems.push(`Korean text: ${l.trim().slice(0, 80)}`)
  }
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 })
    await page.waitForTimeout(150)
    for (const p of await page.evaluate(tooWide)) problems.push(`${width}px: ${p}`)
  }
  await page.setViewportSize({ width: WIDTHS[0], height: 900 })
  for (const [u, n] of counts) if (n > STORM) problems.push(`request storm: ${n}× ${u.replace(BASE, '')}`)
  page.off('request', onReq); page.off('response', onResp); page.off('pageerror', onErr); page.off('console', onConsole)
  console.log(`${problems.length ? 'FAIL' : 'ok  '}  ${route}`)
  for (const p of problems) console.log(`        ${p}`)
  failed += problems.length ? 1 : 0
}
await browser.close()
console.log(`\n${routes.length - failed}/${routes.length} screens clean`)
process.exit(failed ? 1 : 0)
