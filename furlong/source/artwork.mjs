// Draws the pack artwork (front, back, side, top) as PNG textures for render.py.
// Usage: node artwork.mjs <output-dir>        (needs playwright)
import { createRequire } from 'node:module'
import { mkdirSync, readFileSync } from 'node:fs'
import path from 'node:path'
const require = createRequire(import.meta.url)
const { chromium } = require('playwright')

const out = path.resolve(process.argv[2] ?? 'textures')
mkdirSync(out, { recursive: true })
const font = readFileSync(new URL('../fonts/inter.woff2', import.meta.url)).toString('base64')

export const PACKS = [
  { mm: 70, h: 74, ground: '#d79a24', letters: '#3a1a38', warn: 'Tobacco smoke can harm your children.' },
  { mm: 84, h: 88, ground: '#174634', letters: '#f3b3b4', warn: 'Smoking causes head and neck cancer.' },
  { mm: 100, h: 103, ground: '#671a29', letters: '#a8cce2', warn: 'Smoking causes COPD, a lung disease that can be fatal.' },
]

// The wordmark is seven stroked letters. Stems stretch with `h`; curves never change.
export function wordmark(h, { w = 5.9, gap = 0.95, s = 1.95, r = 1.7 } = {}) {
  const a = s / 2, b = w - s / 2, t = s / 2, f = h - s / 2, m = h / 2
  const glyphs = [
    `M${w} ${t}H${a}V${h}M${a} ${m}H${w - 0.7}`,
    `M${a} 0V${f - r}a${r} ${r} 0 0 0 ${r} ${r}H${b - r}a${r} ${r} 0 0 0 ${r} ${-r}V0`,
    `M${a} ${h}V${t}H${b - r}a${r} ${r} 0 0 1 ${r} ${r}V${m - r}a${r} ${r} 0 0 1 ${-r} ${r}H${a}M${b - r} ${m}a${r} ${r} 0 0 1 ${r} ${r}V${h}`,
    `M${a} 0V${f}H${w}`,
    `M${a} ${t + r}a${r} ${r} 0 0 1 ${r} ${-r}H${b - r}a${r} ${r} 0 0 1 ${r} ${r}V${f - r}a${r} ${r} 0 0 1 ${-r} ${r}H${a + r}a${r} ${r} 0 0 1 ${-r} ${-r}Z`,
    `M${a} ${h}V${t}H${b - r}a${r} ${r} 0 0 1 ${r} ${r}V${h}`,
    `M${b} ${m - 3}V${t + r}a${r} ${r} 0 0 0 ${-r} ${-r}H${a + r}a${r} ${r} 0 0 0 ${-r} ${r}V${f - r}a${r} ${r} 0 0 0 ${r} ${r}H${b - r}a${r} ${r} 0 0 0 ${r} ${-r}V${m}H${w * 0.46}`,
  ]
  return glyphs.map((d, i) => `<path transform="translate(${(i * (w + gap)).toFixed(3)} 0)" d="${d}"/>`).join('')
}

const W = 55, D = 22.5, PX = 32
const css = `@font-face{font-family:I;src:url(data:font/woff2;base64,${font});font-weight:100 900}
*{margin:0;box-sizing:border-box}body{font-family:I}
.warn{position:absolute;inset:0 0 50% 0;background:#fff;color:#000;padding:4mm;font-weight:700;font-size:5.4mm;line-height:1.16;letter-spacing:-.012em}
.foot{position:absolute;left:4mm;right:4mm;bottom:3.6mm;display:flex;justify-content:space-between;font-weight:600;font-size:2.7mm;line-height:1}`

function face(p, kind) {
  const half = p.h / 2, wh = half - 4 - 4 - 5
  const mark = `<svg style="position:absolute;left:4mm;top:${half + 4}mm" width="47mm" height="${wh}mm" viewBox="0 0 47 ${wh}" fill="none" stroke="${p.letters}" stroke-width="1.95">${wordmark(wh)}</svg>`
  const foot = `<div class="foot" style="color:${p.letters}"><span>${p.mm} mm</span><span>20 cigarettes</span></div>`
  if (kind === 'front') return [W, p.h, `<div class="warn">WARNING:<br>${p.warn}</div>${mark}${foot}`]
  if (kind === 'side') return [D, p.h, `<div style="position:absolute;left:0;right:0;bottom:5mm;text-align:center;color:${p.letters};font-weight:700;font-size:11mm;line-height:1;letter-spacing:-.05em">${p.mm}</div>`]
  return [W, D, `<div style="position:absolute;inset:0;display:grid;place-items:center;color:${p.letters};font-weight:700;font-size:11mm;letter-spacing:-.05em">${p.mm}</div>`]
}

const browser = await chromium.launch()
// 1 CSS mm is 3.7795 px, so scale up to PX texture pixels per millimetre.
const page = await browser.newPage({ deviceScaleFactor: PX / 3.7795 })
for (const p of PACKS) for (const kind of ['front', 'side', 'top']) {
  const [w, h, body] = face(p, kind)
  await page.setContent(`<style>${css}</style><div id="f" style="position:relative;overflow:hidden;width:${w}mm;height:${h}mm;background:${p.ground}">${body}</div>`)
  await page.evaluate(() => document.fonts.ready)
  await page.locator('#f').screenshot({ path: path.join(out, `${p.mm}-${kind}.png`) })
}
await browser.close()
