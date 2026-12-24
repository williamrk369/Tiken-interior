// Plan, front and side drawings plus the materials list, all from the plan object.
import { FT, quantities, VEHICLES, POST, WALL_T, OVERHANG, AIR_GAP, RAMP, BRICK_BASE_FT, FRONT_H_FT, BACK_H_FT } from './garage-plan.js';

export const feet = (ft) => { const i = Math.round(ft * 12), f = Math.floor(i / 12); return i % 12 ? `${f}′ ${i % 12}″` : `${f}′`; };
const S = 48; // drawing units per metre

const rect = (x, y, w, h, c) => `<rect class="${c}" x="${x}" y="${y}" width="${w}" height="${h}"/>`;
const text = (x, y, s, c = '') => `<text class="${c}" x="${x}" y="${y}">${s}</text>`;
function dimH(x0, x1, y, s) {
  return `<path class="dim" d="M${x0} ${y}H${x1}M${x0} ${y - 5}v10M${x1} ${y - 5}v10"/>${text((x0 + x1) / 2, y - 7, s, 'dimt')}`;
}
function dimV(y0, y1, x, s) {
  const m = (y0 + y1) / 2;
  return `<path class="dim" d="M${x} ${y0}V${y1}M${x - 5} ${y0}h10M${x - 5} ${y1}h10"/><text class="dimt" transform="translate(${x - 7} ${m}) rotate(-90)">${s}</text>`;
}
const svg = (w, h, label, body) => `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${label}">${body}</svg>`;

function planSheet(p) {
  const w = p.W * S, d = p.D * S, ox = 50, oy = 30, t = WALL_T * S, rp = RAMP * S;
  const X = (m) => ox + (m + p.W / 2) * S, Y = (m) => oy + (m + p.D / 2) * S;
  let b = text(ox + w / 2, 16, 'Bamboo (back)', 'soft') + rect(ox, oy, w, d, 'floor') + rect(ox, oy + d, w, rp, 'brick') + text(ox + w / 2, oy + d + rp / 2 + 5, 'Brick ramp ' + feet(RAMP / FT), 'onb');
  const edges = [0, p.bays[0], p.bays[0] * 2, p.widthFt].map((f) => X(p.x(f)));
  b += rect(ox, oy + d - .23 * S, w, .23 * S, 'brick');
  for (const x of edges.slice(1, 3)) b += rect(x - .115 * S, oy, .23 * S, d, 'brick');
  b += rect(ox + w - t - .3 * S, oy + t, .28 * S, d - t - 12, 'drain');
  b += `<path class="wall" d="M${ox} ${oy + d}V${oy}H${ox + w}V${oy + d}h${-t}V${oy + t}H${ox + t}V${oy + d}z"/>`;
  const veh = (v, cx, cy, c) => `<rect class="veh" rx="${v.w * S * .25}" x="${cx - v.w * S / 2}" y="${cy - v.l * S / 2}" width="${v.w * S}" height="${v.l * S}"/>${c.map((s, i) => text(cx, cy + i * 16, s, i ? 'soft' : 'lab')).join('')}`;
  const cy = oy + d / 2 + 5, bx = (edges[2] + edges[3] - .3 * S) / 2;
  b += veh(VEHICLES.suv, (edges[0] + t + edges[1]) / 2, cy, ['Car 1', 'XUV300']) + veh(VEHICLES.car, (edges[1] + edges[2]) / 2, cy, ['Car 2']);
  b += veh(VEHICLES.bike, bx, oy + d * .26, ['Bike']) + veh(VEHICLES.bike, bx, oy + d * .75, ['Bike']);
  for (const [x, z] of p.posts) b += rect(X(x) - POST * S * .75, Y(z) - POST * S * .75, POST * S * 1.5, POST * S * 1.5, 'post');
  edges.slice(0, 3).forEach((x, i) => (b += dimH(x, edges[i + 1], oy + d + rp + 30, feet(p.bays[i]))));
  b += dimH(ox, ox + w, oy + d + rp + 58, feet(p.widthFt)) + dimV(oy, oy + d, 30, feet(p.depthFt));
  b += `<text class="soft" transform="translate(${ox + w + 18} ${oy + d / 2}) rotate(90)">House side (drum)</text>` + text(ox + w / 2, oy + d + rp + 82, 'Open front, to the yard', 'soft');
  return svg(w + 84, d + rp + 122, 'Floor plan', b);
}

function frontSheet(p) {
  const w = p.W * S, ox = 50, top = 34, h = p.frontH * S, g = top + h, o = OVERHANG.side * S, base = BRICK_BASE_FT * FT * S;
  const Y = (m) => g - m * S, X = (m) => ox + (m + p.W / 2) * S;
  const bt = p.backH - .25 - AIR_GAP;
  let b = rect(ox, Y(bt), w, bt * S - base, 'board') + rect(ox, g - base, w, base, 'brick');
  const n = Math.round(p.W / 1.22);
  for (let i = 1; i < n; i++) b += `<path class="joint" d="M${ox + w * i / n} ${Y(bt)}V${g - base}"/>`;
  for (const [x, z] of p.posts) if (z > 0) b += rect(X(x) - POST * S / 2, Y(p.frontH - .1), POST * S, (p.frontH - .1) * S, 'post');
  b += rect(ox, Y(p.frontH - .1), w, .2 * S, 'post') + rect(ox + 6, Y(p.frontH - .3), w - 12, 3, 'led');
  b += rect(ox - o, Y(p.frontH + .08), w + 2 * o, .22 * S, 'roof') + `<path class="ground" d="M10 ${g}H${ox + w + 24}"/>`;
  const a = X(p.x(0)) + POST * S, c = X(p.x(p.bays[0] * 2)) - POST * S / 2;
  b += text((a + c) / 2, Y(1.5), 'No pillar between the cars', 'lab');
  b += dimH(a, c, Y(.86), feet((c - a) / S / FT) + ' clear') + dimV(Y(p.frontH), g, 28, feet(FRONT_H_FT));
  return svg(w + 84, g + 16, 'Front view', b);
}

function sideSheet(p) {
  const w = p.D * S, ox = 78, top = 40, g = top + p.frontH * S, base = BRICK_BASE_FT * FT * S;
  const X = (z) => ox + (z + p.D / 2) * S, Y = (m) => g - m * S, B = -p.D / 2, F = p.D / 2;
  const poly = (c, pts) => `<polygon class="${c}" points="${pts.map(([z, y]) => `${X(z)},${Y(y)}`).join(' ')}"/>`;
  const r0 = B - OVERHANG.back, r1 = F + OVERHANG.front, bt = (z) => p.roofY(z) - .25 - AIR_GAP;
  let b = poly('board', [[B, 0], [F, 0], [F, bt(F)], [B, bt(B)]]) + rect(ox, g - base, w, base, 'brick');
  for (let i = 1; i < 5; i++) b += `<path class="joint" d="M${ox + w * i / 5} ${Y(bt(B + p.D * i / 5))}V${g - base}"/>`;
  for (const z of [B + .05, 0, F - .05]) b += rect(X(z) - POST * S / 2, Y(p.roofY(z) - .1), POST * S, (p.roofY(z) - .1) * S, 'post');
  b += poly('roof', [[r0, p.roofY(r0) - .2], [r1, p.roofY(r1) - .2], [r1, p.roofY(r1) + .05], [r0, p.roofY(r0) + .05]]);
  b += rect(X(r0) - .14 * S, Y(p.roofY(r0) - .02), .14 * S, .16 * S, 'post') + `<path class="ground" d="M10 ${g}H${X(r1) + 30}"/>`;
  b += dimV(Y(p.backH), g, 30, feet(BACK_H_FT)) + dimV(Y(p.frontH), g, X(r1) + 24, feet(FRONT_H_FT));
  b += text(X(-1.5), Y(1.35), 'Cement board', 'lab') + text(X(-1.5), Y(.25), 'Brick base ' + feet(BRICK_BASE_FT), 'onb') + text(X(-1.5), Y(1.0), 'air gap above', 'soft');
  b += text(X(B) + 4, 18, '← Rain runs to the back gutter', 'soft start') + dimH(ox, ox + w, g + 30, feet(p.depthFt));
  return svg(X(r1) + 36, g + 46, 'Side view', b);
}

export function drawSheets(p) {
  const q = quantities(p), $ = (id) => document.getElementById(id);
  $('sheet-plan').innerHTML = planSheet(p);
  $('sheet-front').innerHTML = frontSheet(p);
  $('sheet-side').innerHTML = sideSheet(p);
  const ft = (m) => `${Math.ceil(m / FT / 5) * 5} ft`;
  const rows = [
    ['Floor', 'Cement concrete, 5″ thick, with steel mesh', `${q.concreteM3.toFixed(1)} m³`],
    ['Floor + base', 'Red clay bricks, for the borders and the 2′ wall base', `about ${q.bricks}`],
    ['Pillars', 'Square iron tube 100 × 100 × 4 mm', `${q.posts} pillars, ${ft(q.postLen)}`],
    ['Main beams', 'Iron I-beam, 200 mm deep, front and back', ft(q.beamLen)],
    ['Rafters', 'Iron box 150 × 75 × 4 mm', `${p.rafters.length} pieces, ${ft(q.rafterLen)}`],
    ['Purlins', 'Iron tube 50 × 50 × 3 mm', `${q.purlins} lines, ${ft(q.purlinLen)}`],
    ['Walls', 'Cement fibre board, 8′ × 4′ sheets, 12 mm, outdoor grade', `${q.boards} sheets`],
    ['Roof', 'Insulated metal sheet, 50 mm, dark grey', `${q.roofSqft} sq ft`],
    ['Rainwater', 'Metal gutter with leaf guard, and one down-pipe', `${q.gutterFt} ft`],
    ['Drain', 'Covered channel with iron grating', `${p.depthFt} ft`],
    ['Light', 'Warm LED strip in a metal channel, outdoor rated (IP65)', `${q.ledFt} ft`],
    ['Paint', 'Anti-rust primer and matte black paint for all iron', '2 coats each'],
  ];
  $('materials-rows').innerHTML = rows.map(([a, b, c]) => `<tr><th scope="row">${a}</th><td>${b}</td><td>${c}</td></tr>`).join('');
}
