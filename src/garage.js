// Tiken garage – 2 cars + 2 motorcycles. Brick & cement floor, iron frame,
// cement-board walls, single-slope insulated metal roof.
// x: left → right (house side), y: up (0 = garage floor), z: back → front.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RectAreaLightUniformsLib } from 'three/addons/lights/RectAreaLightUniformsLib.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { noise, rng } from './textures.js';
import { FT, makePlan, quantities, VEHICLES, WALL_T, POST, OVERHANG, AIR_GAP, PLINTH, RAMP, BRICK_BASE_FT, FRONT_H_FT, BACK_H_FT } from './garage-plan.js';
import { drawSheets } from './garage-drawings.js';

const P = makePlan();
const { W, D } = P;
const BASE = BRICK_BASE_FT * FT;
const V = (x, y, z) => new THREE.Vector3(x, y, z);

// ---- Renderer -------------------------------------------------------------
const app = document.getElementById('app');
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
app.appendChild(renderer.domElement);
RectAreaLightUniformsLib.init();
const scene = new THREE.Scene();
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(renderer), 0.04).texture;
const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 200);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.minDistance = 1;
controls.maxDistance = 30;
controls.maxPolarAngle = Math.PI / 2 - 0.02;

// ---- Textures -------------------------------------------------------------
function paint(w, h, draw) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}
// 0.96 m × 0.96 m of brickwork: 4 × 240 mm long, `rows` courses
const brickTex = (rows) => paint(1024, 1024, (g, w, h) => {
  const r = rng(12), bw = w / 4, bh = h / rows;
  g.fillStyle = '#a9a39a'; g.fillRect(0, 0, w, h);
  for (let j = 0; j < rows; j++) for (let i = -1; i < 4; i++) {
    // keep the wrapped brick the same colour on both edges
    const x = i * bw + (j % 2 ? bw / 2 : 0);
    if (j % 2 === 0 && i < 0) continue;
    const s = rng(j * 31 + ((i + 4) % 4) * 7 + 5); s(); s();
    g.fillStyle = `hsl(${11 + s() * 8},${40 + s() * 14}%,${36 + s() * 11}%)`;
    g.fillRect(x + 5, j * bh + 5, bw - 10, bh - 10);
  }
  for (let i = 0; i < 9000; i++) { g.fillStyle = `rgba(${r() > .5 ? '255,235,215' : '40,15,10'},${r() * .1})`; g.fillRect(r() * w, r() * h, 3, 3); }
});
const mottled = (base, dark, light, n, seed) => paint(1024, 1024, (g, w, h) => {
  const r = rng(seed);
  g.fillStyle = base; g.fillRect(0, 0, w, h);
  for (let i = 0; i < n; i++) {
    const x = r() * w, y = r() * h, s = 30 + r() * 130, q = g.createRadialGradient(x, y, 0, x, y, s);
    const c = r() > .5 ? dark : light;
    q.addColorStop(0, `rgba(${c},.07)`); q.addColorStop(1, `rgba(${c},0)`);
    g.fillStyle = q; g.fillRect(x - s, y - s, s * 2, s * 2);
  }
  for (let i = 0; i < 14000; i++) { g.fillStyle = `rgba(${r() > .5 ? dark : light},${r() * .12})`; g.fillRect(r() * w, r() * h, 2, 2); }
});

const mat = (o) => new THREE.MeshStandardMaterial(o);
const bump = noise(256, 4, 0.3);
const M = {
  brick: mat({ map: brickTex(12), roughness: .92 }),
  paver: mat({ map: brickTex(8), roughness: .9 }),
  concrete: mat({ map: mottled('#b3b1ac', '80,78,74', '225,224,220', 160, 3), roughness: .72 }),
  yard: mat({ map: mottled('#a39e93', '80,85,65', '205,200,190', 220, 9), roughness: .95 }),
  board: mat({ map: mottled('#c9c9c5', '130,130,128', '235,235,232', 90, 5), roughness: .88, bumpMap: bump, bumpScale: .1 }),
  iron: mat({ color: '#1f2123', roughness: .5, metalness: .55 }),
  roof: mat({ color: '#3b4045', roughness: .45, metalness: .5 }),
  roofUnder: mat({ color: '#dcdcd8', roughness: .7 }),
  gravel: mat({ color: '#6e6a60', roughness: 1 }),
  soil: mat({ map: mottled('#75664b', '50,45,28', '140,130,90', 260, 15), roughness: 1 }),
  led: new THREE.MeshBasicMaterial({ color: '#fff' }),
  rubber: mat({ color: '#17181a', roughness: .9 }),
  alloy: mat({ color: '#a7abb0', roughness: .3, metalness: .9 }),
  glass: mat({ color: '#14181c', roughness: .08, metalness: .4 }),
  dark: mat({ color: '#232528', roughness: .7 }),
  chrome: mat({ color: '#d5d8db', roughness: .2, metalness: 1 }),
  tail: mat({ color: '#a11318', roughness: .25, emissive: '#50060a' }),
  lamp: mat({ color: '#eef2f5', roughness: .15 }),
  seat: mat({ color: '#2a2421', roughness: .8 }),
  bamboo: mat({ color: '#8b8a4c', roughness: .8 }),
  leaf: mat({ color: '#6a8a42', roughness: .8, side: THREE.DoubleSide }),
  houseWall: mat({ color: '#dccb93', roughness: .95 }),
  maroon: mat({ color: '#6d3436', roughness: .9 }),
  redWood: mat({ color: '#6b3a2e', roughness: .85 }),
  redRoof: mat({ color: '#a13a42', roughness: .6 }),
};

// ---- Helpers --------------------------------------------------------------
// Texture coordinates in metres so bricks stay brick-sized on every part.
function metricUV(geo, size) {
  const p = geo.attributes.position, n = geo.attributes.normal, uv = geo.attributes.uv;
  for (let i = 0; i < p.count; i++) {
    const ax = Math.abs(n.getX(i)), ay = Math.abs(n.getY(i)), az = Math.abs(n.getZ(i));
    const [u, v] = ay > ax && ay > az ? [p.getX(i), p.getZ(i)] : ax > az ? [p.getZ(i), p.getY(i)] : [p.getX(i), p.getY(i)];
    uv.setXY(i, u / size, v / size);
  }
}
function add(parent, geo, m, x = 0, y = 0, z = 0, shadow = true) {
  const o = new THREE.Mesh(geo, m);
  o.position.set(x, y, z);
  o.castShadow = shadow; o.receiveShadow = true;
  parent.add(o);
  return o;
}
// Box from min corner to max corner
function box(parent, m, x0, x1, y0, y1, z0, z1) {
  const g = new THREE.BoxGeometry(x1 - x0, y1 - y0, z1 - z0);
  g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
  if (m.map) metricUV(g, m === M.brick || m === M.paver ? .96 : 2.6);
  return add(parent, g, m);
}
// Solid from a side outline [[z,y]…] between x0 and x1
function sideSolid(parent, m, pts, x0, x1) {
  const s = new THREE.Shape(pts.map(([z, y]) => new THREE.Vector2(-z, y)));
  const g = new THREE.ExtrudeGeometry(s, { depth: x1 - x0, bevelEnabled: false });
  g.rotateY(Math.PI / 2); g.translate(x0, 0, 0);
  if (m.map) metricUV(g, 2.6);
  return add(parent, g, m);
}
function rod(parent, m, a, b, r) {
  const d = b.clone().sub(a);
  const o = add(parent, new THREE.CylinderGeometry(r, r, d.length(), 10), m);
  o.position.copy(a).addScaledVector(d, .5);
  o.quaternion.setFromUnitVectors(V(0, 1, 0), d.normalize());
  return o;
}
const group = (parent = scene) => { const g = new THREE.Group(); parent.add(g); return g; };

// ---- Garage ---------------------------------------------------------------
const L = -W / 2, R = W / 2, B = -D / 2, F = D / 2;
const garage = group(), frame = group(), roof = group(), vehicles = group(), context = group();
const xCar = P.x(P.bays[0]), xBike = P.x(P.bays[0] * 2);
const BAND = .115; // half-width of a brick border

// Floor: concrete with brick borders
box(garage, M.concrete, L, R, -PLINTH - .05, 0, B, F - .23);
box(garage, M.paver, L, R, -PLINTH - .05, .003, F - .23, F);
for (const x of [xCar, xBike]) box(garage, M.paver, x - BAND, x + BAND, -.02, .003, B + WALL_T, F - .23);
// Short brick ramp down to the yard
{
  const m = sideSolid(garage, M.concrete, [[F, 0], [F + RAMP, -PLINTH + .005], [F, -PLINTH + .005]], L, R);
  m.material = M.paver; metricUV(m.geometry, .96);
}
// Covered drain, house side
box(garage, M.iron, R - WALL_T - .3, R - WALL_T - .02, -.02, .006, B + WALL_T, F - .25);
for (let z = B + .2; z < F - .3; z += .06) box(garage, M.gravel, R - WALL_T - .27, R - WALL_T - .05, 0, .0075, z, z + .022);

// Brick base
box(garage, M.brick, L, L + WALL_T, 0, BASE, B, F);
box(garage, M.brick, R - WALL_T, R, 0, BASE, B, F);
box(garage, M.brick, L + WALL_T, R - WALL_T, 0, BASE, B, B + WALL_T);

// Boards with thin dark joints; tops follow the roof, leaving an air gap
const RAFTER = .15, PURLIN = .05, SHEET = .05;
const under = (z) => P.roofY(z) - SHEET - PURLIN - RAFTER; // rafter underside
const boardTop = (z) => under(z) - AIR_GAP;
const J = .006, BT = .03, bx = WALL_T / 2;
const cuts = (a, b) => { const n = Math.round((b - a) / 1.22); return Array.from({ length: n }, (_, i) => [a + (b - a) * i / n, a + (b - a) * (i + 1) / n]); };
for (const [a, b] of cuts(B, F)) for (const cx of [L + bx, R - bx])
  sideSolid(garage, M.board, [[a + J, BASE + .02], [b - J, BASE + .02], [b - J, boardTop(b)], [a + J, boardTop(a)]], cx - BT / 2, cx + BT / 2);
for (const [a, b] of cuts(L + WALL_T, R - WALL_T)) box(garage, M.board, a + J, b - J, BASE + .02, boardTop(B), B + bx - BT / 2, B + bx + BT / 2);
// Dark strips behind the joints
for (const [, b] of cuts(B, F).slice(0, -1)) for (const cx of [L + bx, R - bx]) box(garage, M.iron, cx - .008, cx + .008, BASE, boardTop(b), b - .02, b + .02);
for (const [, b] of cuts(L + WALL_T, R - WALL_T).slice(0, -1)) box(garage, M.iron, b - .02, b + .02, BASE, boardTop(B), B + bx - .008, B + bx + .008);
// Iron rails: over the brick and over the boards
for (const cx of [L + bx, R - bx]) {
  box(garage, M.iron, cx - .03, cx + .03, BASE, BASE + .02, B, F);
  sideSolid(garage, M.iron, [[B, boardTop(B)], [F, boardTop(F)], [F, boardTop(F) + .04], [B, boardTop(B) + .04]], cx - .025, cx + .025);
}
box(garage, M.iron, L, R, BASE, BASE + .02, B + bx - .03, B + bx + .03);
box(garage, M.iron, L, R, boardTop(B), boardTop(B) + .04, B + bx - .025, B + bx + .025);

// Pillars, front/back beams, rafters, purlins
const PH = POST / 2 + .008; // stands just proud of the brick
for (const [x, z] of P.posts) box(garage, M.iron, x - PH, x + PH, 0, under(z) + .02, z - PH, z + PH);
const beamTop = P.roofY(F - POST / 2) - SHEET - PURLIN, beamBot = beamTop - .2;
box(frame, M.iron, L, R, beamBot, beamTop, F - POST, F);
box(frame, M.iron, L, R, P.roofY(B) - SHEET - PURLIN - .16, P.roofY(B) - SHEET - PURLIN, B, B + POST);
const slab = (parent, m, x0, x1, z0, z1, off, t) =>
  sideSolid(parent, m, [[z0, P.roofY(z0) - off - t], [z1, P.roofY(z1) - off - t], [z1, P.roofY(z1) - off], [z0, P.roofY(z0) - off]], x0, x1);
const zR0 = B - OVERHANG.back, zR1 = F + OVERHANG.front, xR0 = L - OVERHANG.side, xR1 = R + OVERHANG.side;
for (const x of P.rafters) slab(frame, M.iron, x - .0375, x + .0375, zR0 + .05, zR1 - .05, SHEET + PURLIN, RAFTER);
const nP = quantities(P).purlins;
for (let i = 0; i < nP; i++) { const z = zR0 + .1 + (zR1 - zR0 - .25) * i / (nP - 1); slab(frame, M.iron, xR0 + .03, xR1 - .03, z, z + .05, SHEET, PURLIN); }

// Roof sheet: pale underside, dark top with standing ribs, fascia, gutter
slab(roof, M.roofUnder, xR0, xR1, zR0, zR1, .012, SHEET - .012);
slab(roof, M.roof, xR0, xR1, zR0, zR1, 0, .012);
for (let x = xR0 + .15; x < xR1 - .05; x += .3) slab(roof, M.roof, x - .012, x + .012, zR0, zR1, -.03, .03);
const yF = P.roofY(zR1), yB = P.roofY(zR0);
box(roof, M.iron, xR0 - .02, xR1 + .02, yF - .22, yF + .05, zR1 - .01, zR1 + .03);
for (const x of [xR0 - .02, xR1]) slab(roof, M.iron, x, x + .02, zR0, zR1, -.05, .27);
box(roof, M.iron, xR0, xR1, yB - .16, yB - .02, zR0 - .14, zR0);
rod(roof, M.iron, V(R - .1, yB - .12, zR0 - .07), V(R - .1, -PLINTH, zR0 - .07), .045);

// Warm LED line on the inside face of the front beam
box(frame, M.led, L + .15, R - .15, beamBot - .012, beamBot, F - POST / 2 - .012, F - POST / 2 + .012);
const ledLights = [[W * .95, 0, 0], [W * .95, .55, -.9]].map(([w, dz, tilt], i) => {
  const l = new THREE.RectAreaLight('#ffc58a', 1, w, .12);
  l.position.set(0, beamBot - .03, F - POST / 2);
  l.lookAt(i ? V(0, 0, -D * .35) : V(0, 0, F + .6));
  scene.add(l);
  return l;
});
const fill = [-W / 3, 0, W / 3].map((x) => { const l = new THREE.PointLight('#ffc58a', 1, 9, 1.6); l.position.set(x, 2.1, F - 1.1); scene.add(l); return l; });

// ---- Vehicles (simple, true to size) --------------------------------------
function wheel(parent, x, y, z, r, w) {
  const t = add(parent, new THREE.CylinderGeometry(r, r, w, 32), M.rubber, x, y, z); t.rotation.z = Math.PI / 2;
  const a = add(parent, new THREE.CylinderGeometry(r * .66, r * .66, w + .012, 24), M.alloy, x, y, z); a.rotation.z = Math.PI / 2;
  const c = add(parent, new THREE.CylinderGeometry(r * .5, r * .5, w + .016, 5), M.dark, x, y, z); c.rotation.z = Math.PI / 2;
}
// Local frame: nose toward -z
function makeCar({ l, w, h }, color, suv) {
  const g = group(vehicles), body = mat({ color, roughness: .28, metalness: .25 });
  const a = l / 2, r = suv ? .34 : .31, g0 = suv ? .24 : .2, belt = h * .58;
  const wf = -a + l * .19, wb = a - l * .2;
  const bevelled = (m, draw, width, bev) => {
    const s = new THREE.Shape(); draw(s);
    const geo = new THREE.ExtrudeGeometry(s, { depth: width - 2 * bev, bevelEnabled: true, bevelThickness: bev, bevelSize: bev, bevelOffset: -bev, bevelSegments: 5, curveSegments: 18 });
    geo.rotateY(-Math.PI / 2); geo.translate(width / 2 - bev, 0, 0); // shape x → z
    return add(g, geo, m);
  };
  const lower = (s) => {
    const ar = r + .05;
    s.moveTo(-a + .06, g0 + .05);
    s.lineTo(wf - ar, g0); s.absarc(wf, r, ar, Math.PI, 0, true); s.lineTo(wf + ar, g0);
    s.lineTo(wb - ar, g0); s.absarc(wb, r, ar, Math.PI, 0, true); s.lineTo(wb + ar, g0);
    s.lineTo(a - .04, g0 + .08);
    s.quadraticCurveTo(a, h * .4, a - .05, belt);
    s.lineTo(-a + l * .27, belt + .02);
    s.quadraticCurveTo(-a + .1, belt - .02, -a + .02, h * .42);
    s.closePath();
  };
  bevelled(body, lower, w, .07);
  const cab = (inset, top) => (s) => {
    s.moveTo(-a + l * .25 + inset, belt - .04);
    s.quadraticCurveTo(-a + l * .37 + inset, h * .93, -a + l * .46, top);
    s.lineTo(a - l * .15, top - .03);
    s.quadraticCurveTo(a - .14 - inset, top - .08, a - .06 - inset, belt - .04);
    s.closePath();
  };
  bevelled(M.glass, cab(0, h - .035), w - .2, .1);
  bevelled(body, (s) => { s.moveTo(-a + l * .42, h - .07); s.lineTo(-a + l * .46, h - .01); s.lineTo(a - l * .15, h - .03); s.lineTo(a - l * .09, h - .1); s.closePath(); }, w - .24, .025);
  // pillars
  for (const sx of [-1, 1]) for (const z of [-.02 * l, .2 * l]) {
    const q = add(g, new THREE.BoxGeometry(.03, h - belt - .1, .07), body, sx * (w / 2 - .115), (h + belt) / 2 - .05, z); q.rotation.z = sx * .06;
  }
  // skirts, bumpers, lights, handles, mirrors
  add(g, new THREE.BoxGeometry(w - .1, .2, .1), M.dark, 0, g0 + .17, a - .04);
  add(g, new THREE.BoxGeometry(w * .6, .07, .06), M.alloy, 0, g0 + .13, a + .005);
  add(g, new THREE.BoxGeometry(w - .2, .22, .08), M.dark, 0, g0 + .2, -a + .04);
  for (const sx of [-1, 1]) {
    add(g, new THREE.BoxGeometry(.42, .15, .1), M.tail, sx * (w / 2 - .25), belt - .13, a - .055).rotation.y = sx * .12;
    add(g, new THREE.BoxGeometry(.36, .1, .12), M.lamp, sx * (w / 2 - .25), h * .42, -a + .1).rotation.y = -sx * .3;
    add(g, new THREE.BoxGeometry(.1, .11, .17), body, sx * (w / 2 + .03), belt + .07, -a + l * .33);
    for (const z of [.06 * l, .25 * l]) add(g, new THREE.BoxGeometry(.02, .025, .16), M.chrome, sx * (w / 2 + .002), belt - .1, z);
    for (const z of [wf, wb]) wheel(g, sx * (w / 2 - .12), r, z, r, .2);
    if (suv) add(g, new THREE.BoxGeometry(.03, .03, l * .34), M.chrome, sx * (w / 2 - .22), h + .01, l * .1);
  }
  add(g, new THREE.BoxGeometry(.46, .11, .02), M.lamp, 0, belt - .17, a - .015);
  add(g, new THREE.BoxGeometry(w - .5, .02, .25), M.dark, 0, .2, 0);
  return g;
}
function makeBike(color, scooter) {
  const g = group(vehicles), paintM = mat({ color, roughness: .3, metalness: .3 });
  const r = scooter ? .23 : .31, zf = -.66, zb = .62;
  for (const z of [zf, zb]) {
    const t = add(g, new THREE.TorusGeometry(r - .045, .05, 12, 32), M.rubber, 0, r, z); t.rotation.y = Math.PI / 2;
    const c = add(g, new THREE.CylinderGeometry(r * .62, r * .62, .03, scooter ? 24 : 10), M.alloy, 0, r, z); c.rotation.z = Math.PI / 2;
  }
  const bar = V(0, 1.0, zf + .3);
  if (scooter) {
    rod(g, M.dark, V(0, r, zf), bar, .03);
    const sh = add(g, new THREE.BoxGeometry(.4, .62, .07), paintM, 0, .62, zf + .24); sh.rotation.x = .28;
    add(g, new THREE.SphereGeometry(.2, 20, 14), paintM, 0, .98, zf + .3).scale.set(.9, .6, .7);
    add(g, new THREE.SphereGeometry(.26, 20, 14), paintM, 0, r + .16, zf).scale.set(.42, .55, 1);
    add(g, new THREE.BoxGeometry(.34, .06, .5), M.dark, 0, .3, -.12);
    add(g, new THREE.SphereGeometry(.5, 24, 16), paintM, 0, .5, .46).scale.set(.38, .48, .95);
    add(g, new THREE.SphereGeometry(.5, 24, 16), M.seat, 0, .73, .36).scale.set(.34, .16, .8);
    add(g, new THREE.BoxGeometry(.2, .08, .05), M.tail, 0, .6, .9);
  } else {
    for (const s of [-.09, .09]) { rod(g, M.chrome, V(s, r, zf), V(s, .95, zf + .28), .022); rod(g, M.dark, V(s, r, zb), V(s, .5, .05), .025); }
    add(g, new THREE.BoxGeometry(.24, .34, .38), M.dark, 0, .42, -.06);
    add(g, new THREE.SphereGeometry(.3, 24, 16), paintM, 0, .8, -.14).scale.set(.55, .52, 1.05);
    add(g, new THREE.SphereGeometry(.4, 24, 16), M.seat, 0, .78, .42).scale.set(.36, .2, 1.05);
    add(g, new THREE.SphereGeometry(.3, 20, 14), paintM, 0, .66, .6).scale.set(.4, .36, .9);
    const lamp = add(g, new THREE.CylinderGeometry(.09, .07, .1, 20), M.lamp, 0, .88, zf + .16); lamp.rotation.x = -Math.PI / 2;
    rod(g, M.chrome, V(.16, .3, -.05), V(.17, .36, .72), .04);
    add(g, new THREE.BoxGeometry(.14, .05, .05), M.tail, 0, .7, .88);
  }
  rod(g, M.dark, V(-.34, 1.04, zf + .36), V(.34, 1.04, zf + .36), .016);
  for (const s of [-1, 1]) {
    rod(g, M.dark, V(s * .24, 1.04, zf + .36), V(s * .3, 1.2, zf + .33), .007);
    add(g, new THREE.SphereGeometry(.06, 14, 10), M.dark, s * .3, 1.22, zf + .33).scale.set(1, .75, .3);
  }
  rod(g, M.dark, V(-.05, .28, .1), V(-.24, .01, .16), .014);
  g.rotation.z = .05;
  return g;
}
const mid = (a, b) => (a + b) / 2;
const suv = makeCar(VEHICLES.suv, '#f0f1f0', true); suv.position.set(mid(L + WALL_T, xCar), 0, .1);
const car2 = makeCar(VEHICLES.car, '#7d8489', false); car2.position.set(mid(xCar, xBike), 0, .1);
const bikeX = mid(xBike, R - WALL_T - .3) + .02;
makeBike('#7b5a60', true).position.set(bikeX, 0, F - 1.45);
makeBike('#8f2321', false).position.set(bikeX, 0, B + 1.55);

// ---- Surroundings (simplified from the video) -----------------------------
const yardY = -PLINTH;
{
  const g = add(context, new THREE.PlaneGeometry(60, 60), M.soil, 0, yardY - .02, 0, false);
  g.rotation.x = -Math.PI / 2; const u = g.geometry.attributes.uv; for (let i = 0; i < u.count; i++) u.setXY(i, u.getX(i) * 14, u.getY(i) * 14);
  box(context, M.yard, L - .4, R + 6, yardY - .1, yardY, F, F + 9);
  // yellow house, right
  const hx = R + .75;
  box(context, M.houseWall, hx, hx + 5, yardY, 3.2, B - .5, F - .4);
  box(context, M.maroon, hx - .06, hx + 5.05, yardY, .5, B - .55, F - .35);
  box(context, M.dark, hx - .02, hx + .1, 1.35, 2.35, -.6, .3);
  sideSolid(context, M.roof, [[B - 1, 3.2], [F, 3.2], [(B + F) / 2, 4.4]], hx - .4, hx + 5.4);
  // red timber house on stilts, left
  const rx = L - 2.4;
  box(context, M.redWood, rx - 4, rx, .45, 3.1, B - .5, F - 1.2);
  for (const z of [B, 0, F - 1.6]) box(context, M.gravel, rx - .4, rx - .1, yardY, .45, z - .15, z + .15);
  for (let z = B - .4; z < F - 1.2; z += .9) box(context, M.maroon, rx, rx + .05, .45, 3.1, z, z + .07);
  const rr = box(context, M.redRoof, rx - 4.3, rx + .35, 3.1, 3.16, B - .8, F - .8); rr.position.y = .05;
  // bamboo behind
  const r = rng(44), n = 420, stem = new THREE.InstancedMesh(new THREE.CylinderGeometry(.018, .026, 1, 6), M.bamboo, n);
  const lg = new THREE.PlaneGeometry(.07, .42), leaves = new THREE.InstancedMesh(lg, M.leaf, n * 9), o = new THREE.Object3D(), c = new THREE.Color();
  let k = 0;
  for (let i = 0; i < n; i++) {
    const h = 2.6 + r() * 2.2, x = L - 7 + r() * (W + 14), z = B - 1.1 - r() * 2.2, tx = (r() - .5) * .2, tz = (r() - .5) * .16;
    o.position.set(x, yardY + h / 2, z); o.rotation.set(tz, 0, tx); o.scale.set(1, h, 1); o.updateMatrix(); stem.setMatrixAt(i, o.matrix);
    stem.setColorAt(i, c.setHSL(.13 + r() * .07, .35, .5 + r() * .25));
    for (let j = 0; j < 9; j++, k++) {
      const t = .35 + r() * .65; o.position.set(x - tx * h * (t - .5) + (r() - .5) * .5, yardY + h * t, z + (r() - .5) * .5);
      o.rotation.set((r() - .5) * 2, r() * 6, (r() - .5) * 2.4); o.scale.setScalar(.7 + r() * .9); o.updateMatrix(); leaves.setMatrixAt(k, o.matrix);
      leaves.setColorAt(k, c.setHSL(.2 + r() * .06, .4, .55 + r() * .35));
    }
  }
  stem.castShadow = leaves.castShadow = true; context.add(stem, leaves);
}

// ---- Light ----------------------------------------------------------------
const sky = (a, b, c) => paint(16, 512, (g, w, h) => { const q = g.createLinearGradient(0, 0, 0, h); q.addColorStop(0, a); q.addColorStop(.42, b); q.addColorStop(.52, c); g.fillStyle = q; g.fillRect(0, 0, w, h); });
const dome = new THREE.Mesh(new THREE.SphereGeometry(90, 24, 24), new THREE.MeshBasicMaterial({ side: THREE.BackSide, toneMapped: false }));
scene.add(dome);
const hemi = new THREE.HemisphereLight('#dfe9f2', '#8d8674', 1), sun = new THREE.DirectionalLight('#fff', 1);
sun.position.set(-7, 11, 12); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -11, right: 11, top: 10, bottom: -10, far: 45 });
sun.shadow.bias = -.0004; sun.shadow.normalBias = .03;
scene.add(hemi, sun);
const SCENES = {
  day: { sky: sky('#7fa9cf', '#d6e4ec', '#e6e8e0'), hemi: 1.15, hemiC: '#dfe9f2', sun: 3.2, sunC: '#fff2dd', env: .5, exp: .85, led: .35 },
  evening: { sky: sky('#26334f', '#8c7f95', '#d9a98a'), hemi: .38, hemiC: '#93a3c8', sun: .25, sunC: '#ffb48a', env: .13, exp: 1.05, led: 1 },
};
const state = { scene: 'day', roof: true, vehicles: true };
let planView = false;
function apply() {
  const s = SCENES[state.scene];
  dome.material.map = s.sky; dome.material.needsUpdate = true;
  hemi.intensity = s.hemi; hemi.color.set(s.hemiC); sun.intensity = s.sun; sun.color.set(s.sunC);
  renderer.toneMappingExposure = s.exp;
  scene.traverse((o) => { if (o.material && 'envMapIntensity' in o.material) o.material.envMapIntensity = s.env; });
  M.led.color.set('#ffc98f').multiplyScalar(1 + 3 * s.led);
  ledLights.forEach((l) => (l.intensity = s.led > .5 ? 38 : 0));
  fill.forEach((l) => (l.intensity = s.led > .5 ? 7 : 0));
  roof.visible = state.roof && !planView;
  frame.visible = !planView;
  vehicles.visible = state.vehicles;
  document.querySelectorAll('[data-scene]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.scene === state.scene));
  document.querySelectorAll('[data-toggle]').forEach((b) => b.setAttribute('aria-pressed', state[b.dataset.toggle]));
}

// ---- Views ----------------------------------------------------------------
const VIEWS = {
  corner: { pos: V(-6.2, 2.5, 10.2), target: V(.1, 1.15, .3), w: 10 },
  front: { pos: V(0, 1.6, 12.5), target: V(0, 1.4, 0), w: 9.4 },
  inside: { pos: V(2.05, 2.1, -2.75), target: V(-1.1, 1.05, 1.6), w: 0 },
  bikes: { pos: V(1.4, 1.7, 6.6), target: V(2.95, .75, .4), w: 0 },
  above: { pos: V(-7.2, 8.2, 9.6), target: V(0, .8, 0), w: 11 },
  top: { pos: V(0, 13, .02), target: V(0, 0, 0), w: 9.6 },
};
let tween = null, view = 'corner';
// On narrow screens step back so the whole width (w metres) still fits
function place(v) {
  const p = v.pos.clone();
  if (v.w) {
    const need = v.w / (2 * Math.tan((camera.fov * Math.PI) / 360) * camera.aspect), d = p.distanceTo(v.target);
    if (need > d) p.sub(v.target).multiplyScalar(need / d).add(v.target);
  }
  return p;
}
function goTo(name, instant) {
  view = name; planView = name === 'top';
  const v = VIEWS[name], p1 = place(v);
  if (instant || matchMedia('(prefers-reduced-motion: reduce)').matches) { camera.position.copy(p1); controls.target.copy(v.target); tween = null; }
  else tween = { t: 0, p0: camera.position.clone(), t0: controls.target.clone(), p1, t1: v.target };
  document.querySelectorAll('[data-view]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.view === name));
  apply();
}
document.querySelectorAll('[data-view]').forEach((b) => b.addEventListener('click', () => goTo(b.dataset.view)));
document.querySelectorAll('[data-scene]').forEach((b) => b.addEventListener('click', () => { state.scene = b.dataset.scene; apply(); }));
document.querySelectorAll('[data-toggle]').forEach((b) => b.addEventListener('click', () => { state[b.dataset.toggle] = !state[b.dataset.toggle]; apply(); }));
controls.addEventListener('start', () => { tween = null; if (planView) { planView = false; apply(); } });

// ---- Tabs (#model, #plan, #materials) -------------------------------------
drawSheets(P);
const TABS = ['model', 'plan', 'materials'];
function showTab() {
  const t = TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'model';
  document.body.dataset.tab = t;
  document.querySelectorAll('nav a').forEach((a) => (a.hash === '#' + t ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
  scrollTo(0, 0);
}
addEventListener('hashchange', showTab);
showTab();

function resize() {
  const w = app.clientWidth, h = app.clientHeight;
  if (!w || !h) return;
  camera.aspect = w / h; camera.updateProjectionMatrix();
  renderer.setSize(w, h);
}
new ResizeObserver(() => { resize(); goTo(view, true); }).observe(app);
resize(); goTo('corner', true);
const clock = new THREE.Clock();
renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), .05);
  if (document.body.dataset.tab !== 'model') return;
  if (tween) {
    tween.t = Math.min(1, tween.t + dt / 1.2);
    const e = tween.t * tween.t * (3 - 2 * tween.t);
    camera.position.lerpVectors(tween.p0, tween.p1, e); controls.target.lerpVectors(tween.t0, tween.t1, e);
    if (tween.t >= 1) tween = null;
  }
  controls.update();
  renderer.render(scene, camera);
});
window.__garage = { state, goTo, apply };
