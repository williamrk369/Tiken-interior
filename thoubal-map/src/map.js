// Thoubal Bazar, Manipur — 2.5D colour map (orthographic three.js scene)
import * as THREE from 'three';
import { MapControls } from 'three/examples/jsm/controls/MapControls.js';
import DATA from './mapdata.json';

const [XMIN, XMAX, ZMIN, ZMAX] = DATA.extent;
const COARSE = matchMedia('(pointer: coarse)').matches;
const REDUCED = matchMedia('(prefers-reduced-motion: reduce)').matches;
const $ = (s) => document.querySelector(s);
const col = (s) => new THREE.Color(s);

// ------------------------------------------------------------------ renderer / scene / camera
const host = $('#map');
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
host.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const V = 1000; // world metres visible vertically at zoom 1
const camera = new THREE.OrthographicCamera(-V / 2, V / 2, V / 2, -V / 2, 1, 9000);
camera.zoom = 1.15;

const controls = new MapControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.12;
controls.zoomToCursor = true;
controls.minZoom = 0.45;
controls.maxZoom = 14;
controls.maxPolarAngle = 1.2;
controls.screenSpacePanning = false;

const HOME = { target: new THREE.Vector3(70, 0, 40), zoom: 1.15, phi: 0.86, theta: 0 };
function setView(v) {
  controls.target.copy(v.target);
  camera.position.copy(v.target).add(new THREE.Vector3().setFromSphericalCoords(2600, v.phi, v.theta));
  camera.zoom = v.zoom;
  camera.updateProjectionMatrix();
  controls.update();
}
setView(HOME);

// ------------------------------------------------------------------ light
scene.add(new THREE.HemisphereLight(0xe8f4ff, 0xb8a888, 1.35));
const sun = new THREE.DirectionalLight(0xfff1d6, 2.9);
const SUN_DIR = new THREE.Vector3(-0.55, 1, 0.35).normalize();
sun.castShadow = true;
const SM = Math.min(COARSE ? 2048 : 4096, renderer.capabilities.maxTextureSize);
sun.shadow.mapSize.set(SM, SM);
sun.shadow.bias = -0.00003;
sun.shadow.normalBias = 0.2;
scene.add(sun, sun.target);

function fitShadow() {
  const sph = new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
  const aspect = host.clientWidth / Math.max(1, host.clientHeight);
  const h = V / camera.zoom, w = h * aspect;
  const s = THREE.MathUtils.clamp(Math.max(w, h / Math.max(0.35, Math.cos(sph.phi))) * 0.72, 120, 1900);
  const c = sun.shadow.camera;
  c.left = -s; c.right = s; c.top = s; c.bottom = -s; c.near = 10; c.far = 4000;
  c.updateProjectionMatrix();
  sun.target.position.copy(controls.target);
  sun.position.copy(controls.target).addScaledVector(SUN_DIR, 1800);
}

// ------------------------------------------------------------------ geometry builder (flat-shaded, vertex coloured)
class GB {
  constructor() { this.p = []; this.n = []; this.c = []; }
  tri(a, b, c, color, inside) {
    let ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2];
    let vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
    let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    if (inside) {
      const mx = (a[0] + b[0] + c[0]) / 3 - inside[0], my = (a[1] + b[1] + c[1]) / 3 - inside[1], mz = (a[2] + b[2] + c[2]) / 3 - inside[2];
      if (nx * mx + ny * my + nz * mz < 0) { [b, c] = [c, b]; nx = -nx; ny = -ny; nz = -nz; }
    } else if (ny < 0) { [b, c] = [c, b]; nx = -nx; ny = -ny; nz = -nz; }
    const l = Math.hypot(nx, ny, nz) || 1;
    for (const v of [a, b, c]) {
      this.p.push(v[0], v[1], v[2]);
      this.n.push(nx / l, ny / l, nz / l);
      this.c.push(color.r, color.g, color.b);
    }
  }
  quad(a, b, c, d, color, inside) { this.tri(a, b, c, color, inside); this.tri(a, c, d, color, inside); }
  mesh(mat) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(this.p, 3));
    g.setAttribute('normal', new THREE.Float32BufferAttribute(this.n, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(this.c, 3));
    g.computeBoundingSphere();
    return new THREE.Mesh(g, mat);
  }
}

const frame = (cx, cz, ang) => {
  const c = Math.cos(ang), s = Math.sin(ang);
  return (x, y, z) => [cx + c * x - s * z, y, cz + s * x + c * z];
};

function prism(gb, cx, cz, w, d, ang, y0, y1, wall, top) {
  const L = frame(cx, cz, ang), hw = w / 2, hd = d / 2, ins = [cx, (y0 + y1) / 2, cz];
  const k = [[-hw, -hd], [hw, -hd], [hw, hd], [-hw, hd]];
  for (let i = 0; i < 4; i++) {
    const [x0, z0] = k[i], [x1, z1] = k[(i + 1) % 4];
    gb.quad(L(x0, y0, z0), L(x1, y0, z1), L(x1, y1, z1), L(x0, y1, z0), wall, ins);
  }
  if (top) gb.quad(L(-hw, y1, -hd), L(hw, y1, -hd), L(hw, y1, hd), L(-hw, y1, hd), top, ins);
}

function gable(gb, cx, cz, w, d, ang, h, rise, wall, roof) {
  // ridge runs along the longer side
  if (d > w) { [w, d] = [d, w]; ang += Math.PI / 2; }
  const L = frame(cx, cz, ang), hw = w / 2, hd = d / 2, o = 0.45, ins = [cx, h, cz];
  gb.quad(L(-hw - o, h - 0.2, -hd - o), L(hw + o, h - 0.2, -hd - o), L(hw + o, h + rise, 0), L(-hw - o, h + rise, 0), roof, ins);
  gb.quad(L(-hw - o, h - 0.2, hd + o), L(hw + o, h - 0.2, hd + o), L(hw + o, h + rise, 0), L(-hw - o, h + rise, 0), roof, ins);
  gb.tri(L(-hw, h, -hd), L(-hw, h, hd), L(-hw, h + rise - 0.1, 0), wall, ins);
  gb.tri(L(hw, h, -hd), L(hw, h, hd), L(hw, h + rise - 0.1, 0), wall, ins);
}

function bands(gb, cx, cz, w, d, ang, floors, color, y0 = 0) {
  const L = frame(cx, cz, ang), hw = w / 2 + 0.06, hd = d / 2 + 0.06, ins = [cx, 1, cz];
  for (let f = 0; f < floors; f++) {
    const a = y0 + f * 3.2 + 1.05, b = a + 1.15;
    const sides = [[[-hw + 0.7, -hd], [hw - 0.7, -hd]], [[hw, -hd + 0.7], [hw, hd - 0.7]],
                   [[hw - 0.7, hd], [-hw + 0.7, hd]], [[-hw, hd - 0.7], [-hw, -hd + 0.7]]];
    for (const [[x0, z0], [x1, z1]] of sides) {
      gb.quad(L(x0, a, z0), L(x1, a, z1), L(x1, b, z1), L(x0, b, z0), color, [cx, a, cz]);
    }
  }
}

const shade = (c, k) => c.clone().multiplyScalar(k);
const GLASS = col('#5f86ad');

// ------------------------------------------------------------------ ground (painted canvas: fields, settlement, banks)
const GWm = XMAX - XMIN, GHm = ZMAX - ZMIN;
const TS = 2048 / GWm;
const cv = document.createElement('canvas');
cv.width = 2048; cv.height = Math.round(GHm * TS);
const g2 = cv.getContext('2d');
const P = (x, z) => [(x - XMIN) * TS, (z - ZMIN) * TS];
let seed = 7;
const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);

g2.fillStyle = '#b4d688'; g2.fillRect(0, 0, cv.width, cv.height);
// paddy plots
const FIELD = ['#acd37c', '#bddf96', '#a2c96f', '#c7e4a2', '#b2d98a', '#d1e7a9'];
for (let z = ZMIN; z < ZMAX; z += 26) for (let x = XMIN; x < XMAX; x += 34) {
  g2.fillStyle = FIELD[Math.floor(rand() * FIELD.length)];
  const [px, pz] = P(x, z);
  g2.fillRect(px + 0.6, pz + 0.6, 34 * TS - 1.2, 26 * TS - 1.2);
}
// settlement tint along streets
const sc = document.createElement('canvas'); sc.width = cv.width; sc.height = cv.height;
const s2 = sc.getContext('2d');
s2.lineCap = s2.lineJoin = 'round';
const SET = { trunk: 70, trunk_link: 40, secondary: 52, tertiary: 52, unclassified: 46, residential: 44, service: 30, track: 14, living_street: 40 };
function strokePath(ctx, pts) { ctx.beginPath(); pts.forEach((p, i) => { const [x, y] = P(p[0], p[1]); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }); ctx.stroke(); }
s2.strokeStyle = '#ece3cb';
for (const r of DATA.roads) { if (!SET[r.c]) continue; s2.lineWidth = SET[r.c] * 2 * TS; strokePath(s2, r.p); }
if ('filter' in g2) g2.filter = 'blur(5px)';
g2.drawImage(sc, 0, 0);
g2.filter = 'none';
g2.globalAlpha = 0.55;
g2.drawImage(sc, 0, 0);
g2.globalAlpha = 1;
// lush river banks
g2.lineCap = g2.lineJoin = 'round';
for (const w of DATA.water) { g2.strokeStyle = '#7db45a'; g2.lineWidth = (w.w + (w.c === 'river' ? 46 : 12)) * TS; strokePath(g2, w.p); }
for (const w of DATA.water) { g2.strokeStyle = '#d9cfa6'; g2.lineWidth = (w.w + 6) * TS; strokePath(g2, w.p); }
// special grounds
for (const [x, z, w, d, ang, kind] of DATA.zones) {
  g2.save(); const [px, pz] = P(x, z); g2.translate(px, pz); g2.rotate(ang);
  g2.fillStyle = kind === 'ground' ? '#8fcf6c' : '#e4d3a4';
  g2.fillRect(-w / 2 * TS, -d / 2 * TS, w * TS, d * TS);
  g2.strokeStyle = kind === 'ground' ? '#f2fbe6' : '#c9b47e'; g2.lineWidth = 1.2;
  g2.strokeRect(-w / 2 * TS + 3, -d / 2 * TS + 3, w * TS - 6, d * TS - 6);
  if (kind === 'ground') { g2.beginPath(); g2.arc(0, 0, 9 * TS, 0, 7); g2.stroke(); }
  g2.restore();
}
const groundTex = new THREE.CanvasTexture(cv);
groundTex.colorSpace = THREE.SRGBColorSpace;
groundTex.anisotropy = renderer.capabilities.getMaxAnisotropy();
const ground = new THREE.Mesh(new THREE.PlaneGeometry(GWm, GHm), new THREE.MeshLambertMaterial({ map: groundTex }));
ground.rotation.x = -Math.PI / 2;
ground.position.set((XMIN + XMAX) / 2, 0, (ZMIN + ZMAX) / 2);
ground.receiveShadow = true;
scene.add(ground);
const outer = new THREE.Mesh(new THREE.PlaneGeometry(GWm * 6, GHm * 6), new THREE.MeshLambertMaterial({ color: '#a9cd80' }));
outer.rotation.x = -Math.PI / 2; outer.position.copy(ground.position); outer.position.y = -0.4;
scene.add(outer);

// ------------------------------------------------------------------ ribbons (roads, water)
function ribbon(gb, pts, width, y, color, round = true) {
  const hw = width / 2;
  for (let i = 0; i < pts.length - 1; i++) {
    const [ax, az] = pts[i], [bx, bz] = pts[i + 1];
    const dx = bx - ax, dz = bz - az, l = Math.hypot(dx, dz) || 1;
    const nx = -dz / l * hw, nz = dx / l * hw;
    gb.quad([ax + nx, y, az + nz], [bx + nx, y, bz + nz], [bx - nx, y, bz - nz], [ax - nx, y, az - nz], color);
  }
  if (!round) return;
  const seg = width > 8 ? 12 : 8;
  for (const [x, z] of pts) for (let k = 0; k < seg; k++) {
    const a0 = (k / seg) * Math.PI * 2, a1 = ((k + 1) / seg) * Math.PI * 2;
    gb.tri([x, y, z], [x + Math.cos(a0) * hw, y, z + Math.sin(a0) * hw], [x + Math.cos(a1) * hw, y, z + Math.sin(a1) * hw], color);
  }
}

const flat = new THREE.MeshLambertMaterial({ vertexColors: true });
const water = new GB();
for (const w of DATA.water) {
  ribbon(water, w.p, w.w + 5, 0.05, col('#9ccdee'));
  ribbon(water, w.p, w.w, 0.08, col('#3f98d9'));
}
const waterMesh = water.mesh(new THREE.MeshPhongMaterial({ vertexColors: true, shininess: 90, specular: 0x9fd0ff }));
waterMesh.receiveShadow = true;
scene.add(waterMesh);

const RSTYLE = {
  trunk: ['#f7c948', '#cf9417', 0.36], trunk_link: ['#f7d36a', '#cf9417', 0.34],
  primary: ['#fbe08a', '#cfa34a', 0.32], secondary: ['#ffffff', '#b7ae9c', 0.3], tertiary: ['#ffffff', '#b7ae9c', 0.29],
  unclassified: ['#fdfcf8', '#c8bfae', 0.26], residential: ['#fbfaf5', '#cfc6b4', 0.22], living_street: ['#fbfaf5', '#cfc6b4', 0.22],
  service: ['#f5f2ea', '#d3cab8', 0.18], track: ['#e3cfa0', null, 0.14], footway: ['#efe7d3', null, 0.12], path: ['#efe7d3', null, 0.12],
};
const roads = new GB();
const sorted = [...DATA.roads].sort((a, b) => RSTYLE[a.c][2] - RSTYLE[b.c][2]);
for (const r of sorted) { const [f, c, y] = RSTYLE[r.c]; if (c && !r.b) ribbon(roads, r.p, r.w + 1.8, y - 0.06, col(c)); }
for (const r of sorted) { const [f, , y] = RSTYLE[r.c]; if (!r.b) ribbon(roads, r.p, r.w, y, col(f)); }
// lane markings on NH-102
for (const r of DATA.roads) if (r.c === 'trunk' && !r.b) ribbon(roads, r.p, 0.35, 0.4, col('#ffffff'), false);
const roadMesh = roads.mesh(flat);
roadMesh.receiveShadow = true;
scene.add(roadMesh);

// bridges: raised deck, parapets, piers
const bridge = new GB();
for (const r of DATA.roads) if (r.b) {
  const [f] = RSTYLE[r.c];
  ribbon(bridge, r.p, r.w + 2, 1.2, col('#cfc8ba'));
  ribbon(bridge, r.p, r.w, 1.25, col(f));
  for (let i = 0; i < r.p.length - 1; i++) {
    const [ax, az] = r.p[i], [bx, bz] = r.p[i + 1];
    const dx = bx - ax, dz = bz - az, l = Math.hypot(dx, dz), ang = Math.atan2(dz, dx);
    for (const s of [-1, 1]) {
      const ox = -dz / l * (r.w / 2 + 0.7) * s, oz = dx / l * (r.w / 2 + 0.7) * s;
      prism(bridge, (ax + bx) / 2 + ox, (az + bz) / 2 + oz, l + 1, 0.5, ang, 1.2, 2.3, col('#e9e4d8'), col('#f6f3ec'));
    }
    for (let t = 0.2; t < 1; t += 0.3) prism(bridge, ax + dx * t, az + dz * t, 1.6, r.w, ang, -1, 1.2, col('#b8b0a0'), null);
  }
}
const bridgeMesh = bridge.mesh(flat);
bridgeMesh.castShadow = bridgeMesh.receiveShadow = true;
scene.add(bridgeMesh);

// ------------------------------------------------------------------ houses
const PAL = DATA.palette;
const wallOf = (i) => col(i >= 100 ? PAL.shopWalls[i - 100] : PAL.walls[i]);
const roofOf = (i) => col(i >= 100 ? PAL.shopRoofs[i - 100] : PAL.roofs[i]);
const town = new GB();
const tanks = [];
for (const [x, z, w, d, ang, h, roof, wi, ri] of DATA.houses) {
  const wall = wallOf(wi), rc = roofOf(ri);
  if (roof) {
    prism(town, x, z, w, d, ang, 0, h, wall, null);
    gable(town, x, z, w, d, ang, h, Math.min(w, d) * 0.22 + 0.5, shade(wall, 0.96), rc);
    bands(town, x, z, w, d, ang, 1, shade(GLASS, 1.05));
  } else {
    const floors = Math.max(1, Math.round(h / 3.2));
    prism(town, x, z, w, d, ang, 0, h, wall, rc);
    prism(town, x, z, w, d, ang, h - 0.01, h + 0.7, shade(wall, 0.92), null); // parapet band
    bands(town, x, z, w, d, ang, floors, GLASS);
    if (((x * 7 + z * 13) | 0) % 5 < 2) tanks.push([x + Math.cos(ang) * w * 0.25, h, z + Math.sin(ang) * w * 0.25]);
  }
}

// landmarks
const landmarkMeshes = [];
for (const [x, z, w, d, ang, h, roofC, wallC, kind] of DATA.landmarks) {
  const wall = col(wallC), roof = col(roofC);
  if (kind === 'market') {
    prism(town, x, z, w, d, ang, 0, h - 3, wall, null);
    bands(town, x, z, w, d, ang, 1, GLASS);
    prism(town, x, z, w + 0.2, d + 0.2, ang, 2.6, 3.3, roof, null); // signage band
    gable(town, x, z, w, d, ang, h - 3, 3.4, wall, roof);
  } else if (kind === 'shed') {
    const L = frame(x, z, ang);
    for (const [sx, sz] of [[-1, -1], [1, -1], [1, 1], [-1, 1], [0, -1], [0, 1]]) {
      const [px, , pz] = L(sx * (w / 2 - 0.5), 0, sz * (d / 2 - 0.5));
      prism(town, px, pz, 0.45, 0.45, ang, 0, h - 1.2, col('#6b5b4b'), null);
    }
    for (let k = -2; k <= 2; k++) {
      const [px, , pz] = L(0, 0, k * d / 5.6);
      prism(town, px, pz, w * 0.62, 2.2, ang, 0, 0.9, col(['#f2c14e', '#e86a5a', '#7cc17a', '#5aa6e0', '#f08fb5'][k + 2]), col('#fff3d6'));
    }
    gable(town, x, z, w, d, ang, h - 1.2, 1.6, wall, roof);
  } else if (kind === 'canopy') {
    const L = frame(x, z, ang);
    for (const [sx, sz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      const [px, , pz] = L(sx * w / 3, 0, sz * d / 3);
      prism(town, px, pz, 0.6, 0.6, ang, 0, h - 0.6, col('#f4f4f4'), null);
    }
    prism(town, x, z, w, d, ang, h - 0.7, h, roof, col('#fafafa'));
    for (const sx of [-1, 1]) { const [px, , pz] = L(sx * w / 5, 0, 0); prism(town, px, pz, 1.2, 0.8, ang, 0, 1.8, col('#ff7a1a'), col('#2c3e80')); }
    const [kx, , kz] = L(0, 0, d / 2 + 6); prism(town, kx, kz, 9, 5, ang, 0, 3.4, wall, col('#ff7a1a'));
  } else if (kind === 'stage') {
    prism(town, x, z, w, d, ang, 0, 1.2, col('#d9cdb2'), col('#efe5cc'));
    gable(town, x, z, w, d, ang, h, 1.4, wall, roof);
  } else if (kind === 'school') {
    const floors = Math.max(1, Math.round(h / 3.2));
    prism(town, x, z, w, d, ang, 0, h - 1, wall, null);
    bands(town, x, z, w, d, ang, floors, GLASS);
    gable(town, x, z, w, d, ang, h - 1, 2.2, wall, roof);
  } else {
    const floors = Math.max(1, Math.round(h / 3.2));
    prism(town, x, z, w, d, ang, 0, h, wall, col('#ebe7df'));
    prism(town, x, z, w + 0.3, d + 0.3, ang, h - 1.6, h + 0.5, roof, roof); // coloured fascia / sign
    bands(town, x, z, w, d, ang, floors - 1, GLASS);
  }
}
const townMesh = town.mesh(flat);
townMesh.castShadow = townMesh.receiveShadow = true;
scene.add(townMesh);

// rooftop water tanks (black, as on most flat roofs in Manipur)
{
  const g = new THREE.CylinderGeometry(0.75, 0.75, 1.4, 10);
  const m = new THREE.InstancedMesh(g, new THREE.MeshLambertMaterial({ color: '#2b2f33' }), tanks.length);
  const o = new THREE.Object3D();
  tanks.forEach(([x, y, z], i) => { o.position.set(x, y + 1.4, z); o.updateMatrix(); m.setMatrixAt(i, o.matrix); });
  m.castShadow = true;
  scene.add(m);
}

// trees
{
  const n = DATA.trees.length;
  const crown = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 0), new THREE.MeshLambertMaterial({ flatShading: true }), n);
  const trunk = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.22, 0.32, 1, 5), new THREE.MeshLambertMaterial({ color: '#7a5a3c' }), n);
  const GREENS = ['#3f8f3a', '#4e9e3f', '#2f7d3a', '#5aa845', '#367f2f', '#6bb24c'].map(col);
  const o = new THREE.Object3D();
  DATA.trees.forEach(([x, z, r], i) => {
    o.position.set(x, r * 0.55, z); o.scale.set(1, r * 1.1, 1); o.rotation.set(0, 0, 0); o.updateMatrix(); trunk.setMatrixAt(i, o.matrix);
    o.position.set(x, r * 1.05 + r * 0.55, z); o.scale.set(r, r * 1.05, r); o.rotation.y = i; o.updateMatrix(); crown.setMatrixAt(i, o.matrix);
    crown.setColorAt(i, GREENS[i % GREENS.length]);
  });
  crown.castShadow = trunk.castShadow = true;
  scene.add(crown, trunk);
}

// selection ring
const ring = new THREE.Mesh(new THREE.RingGeometry(16, 20, 48), new THREE.MeshBasicMaterial({ color: '#e2574c', transparent: true, opacity: 0.85, depthWrite: false }));
ring.rotation.x = -Math.PI / 2; ring.position.y = 0.6; ring.visible = false;
scene.add(ring);

// ------------------------------------------------------------------ labels
const ICON = {
  market: '<path d="M3 4h2.2l2.2 10.5h10.2L20 7.5H6.3"/><circle cx="9" cy="19" r="1.4"/><circle cx="16.5" cy="19" r="1.4"/>',
  school: '<path d="M12 4 2 9l10 5 10-5-10-5z"/><path d="M6 11.2V15c0 1.6 2.7 3 6 3s6-1.4 6-3v-3.8"/>',
  shop: '<path d="M5.5 8h13l-1 12h-11z"/><path d="M9 8a3 3 0 0 1 6 0"/>',
  fuel: '<path d="M5 20V4h8v16M4 20h10M5 10h8"/><path d="M13 8h2l2 2v6.5a1.5 1.5 0 0 0 3 0V9l-3-3"/>',
  bank: '<path d="M3 10 12 4l9 6z"/><path d="M6 11v6M10 11v6M14 11v6M18 11v6M3 20h18"/>',
  park: '<path d="M12 3 6.5 11H9l-3.5 5.5h13L15 11h2.5z"/><path d="M12 16.5V21"/>',
  courier: '<path d="M3 7.5 12 3.5l9 4v9l-9 4-9-4z"/><path d="M3 7.5l9 4 9-4M12 11.5v9"/>',
  office: '<path d="M4 8h16v11H4z"/><path d="M9 8V5h6v3M4 13h16"/>',
};
const CATC = { market: '#e2574c', school: '#7b4bb3', shop: '#e8961a', fuel: '#f26b1d', bank: '#3b5ba9', park: '#2f9e55', courier: '#2b8fd6', office: '#13a89e' };
const CATN = { market: 'Market', school: 'School', shop: 'Shop', fuel: 'Fuel station', bank: 'Bank', park: 'Open ground', courier: 'Courier', office: 'Office', area: 'Locality' };
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const layer = $('#labels');
const LABELS = [];
DATA.places.forEach((p, i) => {
  const el = document.createElement('button');
  el.type = 'button';
  if (p.cat === 'area') { el.className = 'lbl area'; el.textContent = p.name; }
  else {
    el.className = 'lbl pin';
    el.style.setProperty('--c', CATC[p.cat]);
    el.innerHTML = `<span class="ic"><svg viewBox="0 0 24 24">${ICON[p.cat]}</svg></span><span class="tx">${esc(p.name)}</span>`;
  }
  el.addEventListener('click', (e) => { e.stopPropagation(); select(i); });
  layer.appendChild(el);
  LABELS.push({ el, v: new THREE.Vector3(p.x, p.cat === 'area' ? 2 : 14, p.z), pri: p.cat === 'area' ? 1 : p.cat === 'market' ? 4 : 3, idx: i });
});
for (const l of DATA.labels) {
  const el = document.createElement('div');
  el.className = 'lbl ' + l.cat;
  el.textContent = l.name;
  layer.appendChild(el);
  LABELS.push({ el, v: new THREE.Vector3(l.x, 1, l.z), pri: l.cat === 'river' ? 2 : 0 });
}
LABELS.sort((a, b) => b.pri - a.pri);
const tmp = new THREE.Vector3();
function placeLabels() {
  const W = host.clientWidth, H = host.clientHeight, taken = [];
  for (const L of LABELS) {
    tmp.copy(L.v).project(camera);
    const x = (tmp.x * 0.5 + 0.5) * W, y = (-tmp.y * 0.5 + 0.5) * H;
    const w = L.w || (L.w = L.el.offsetWidth), h = L.h || (L.h = L.el.offsetHeight);
    const isPin = L.el.classList.contains('pin');
    const r = isPin ? [x - 14, y - h / 2, x - 14 + w, y + h / 2] : [x - w / 2, y - h / 2, x + w / 2, y + h / 2];
    let show = x > -40 && x < W + 40 && y > -20 && y < H + 20;
    if (show && !(L.idx !== undefined && L.idx === selected)) for (const t of taken) if (r[0] < t[2] && r[2] > t[0] && r[1] < t[3] && r[3] > t[1]) { show = false; break; }
    if (show) taken.push(r);
    L.el.style.transform = `translate(${(isPin ? x - 14 : x - w / 2).toFixed(1)}px,${(y - h / 2).toFixed(1)}px)`;
    L.el.classList.toggle('hide', !show);
    L.el.classList.toggle('sel', L.idx !== undefined && L.idx === selected);
  }
}

// ------------------------------------------------------------------ camera motion helpers
let anim = null;
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
function animateTo({ target, zoom, phi, theta }, ms = 900) {
  const off = camera.position.clone().sub(controls.target);
  const s0 = new THREE.Spherical().setFromVector3(off);
  let dTheta = (theta ?? s0.theta) - s0.theta;
  dTheta = Math.atan2(Math.sin(dTheta), Math.cos(dTheta));
  anim = {
    t0: performance.now(), ms: REDUCED ? 1 : ms,
    a: { target: controls.target.clone(), zoom: camera.zoom, phi: s0.phi, theta: s0.theta, r: s0.radius },
    b: { target: target ? target.clone() : controls.target.clone(), zoom: zoom ?? camera.zoom, phi: phi ?? s0.phi, theta: s0.theta + dTheta },
  };
}
function stepAnim(now) {
  if (!anim) return false;
  const k = Math.min(1, (now - anim.t0) / anim.ms), e = ease(k), { a, b } = anim;
  controls.target.lerpVectors(a.target, b.target, e);
  camera.zoom = a.zoom + (b.zoom - a.zoom) * e;
  const sph = new THREE.Spherical(a.r, a.phi + (b.phi - a.phi) * e, a.theta + (b.theta - a.theta) * e);
  camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(sph));
  camera.updateProjectionMatrix();
  if (k >= 1) anim = null;
  return true;
}
const sphNow = () => new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));

// ------------------------------------------------------------------ selection / info card
let selected = -1;
const card = $('#card');
function select(i, fly = true) {
  selected = i;
  if (i < 0) { card.hidden = true; ring.visible = false; dirty = true; return; }
  const p = DATA.places[i];
  const lat = DATA.origin.lat - p.z / 110574;
  const lon = DATA.origin.lon + p.x / (Math.cos(DATA.origin.lat * Math.PI / 180) * 111320);
  $('#c-cat').textContent = CATN[p.cat];
  $('#c-cat').style.setProperty('--c', CATC[p.cat] || '#5b6470');
  $('#c-name').textContent = p.name;
  $('#c-desc').textContent = p.desc;
  $('#c-meta').textContent = `${lat.toFixed(5)}° N, ${lon.toFixed(5)}° E · approx., placed from your ${p.src} screenshot`;
  $('#c-link').href = `https://www.google.com/maps/search/?api=1&query=${lat.toFixed(6)},${lon.toFixed(6)}`;
  card.hidden = false;
  ring.position.set(p.x, 0.6, p.z); ring.visible = p.cat !== 'area';
  if (fly) animateTo({ target: new THREE.Vector3(p.x, 0, p.z), zoom: Math.max(camera.zoom, p.cat === 'area' ? 2.4 : 4.2) });
  dirty = true;
}
$('#c-close').addEventListener('click', () => select(-1));

// search
const q = $('#q'), list = $('#results');
function renderResults() {
  const s = q.value.trim().toLowerCase();
  const hits = DATA.places.map((p, i) => ({ p, i })).filter(({ p }) => !s || p.name.toLowerCase().includes(s) || (CATN[p.cat] || '').toLowerCase().includes(s));
  list.innerHTML = hits.length
    ? hits.map(({ p, i }) => `<li><button type="button" data-i="${i}"><span class="dot" style="--c:${CATC[p.cat] || '#5b6470'}"></span><span>${esc(p.name)}</span><small>${esc(CATN[p.cat])}</small></button></li>`).join('')
    : '<li class="empty">No place with that name on this map</li>';
}
q.addEventListener('focus', () => { renderResults(); list.hidden = false; });
q.addEventListener('input', () => { renderResults(); list.hidden = false; });
q.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') { const b = list.querySelector('button'); if (b) b.click(); }
  if (e.key === 'Escape') { list.hidden = true; q.blur(); }
});
list.addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; select(+b.dataset.i); list.hidden = true; q.value = ''; q.blur(); });
document.addEventListener('pointerdown', (e) => { if (!e.target.closest('.search')) list.hidden = true; });

// buttons
const ROT = Math.PI / 6;
$('#zin').onclick = () => animateTo({ zoom: Math.min(controls.maxZoom, camera.zoom * 1.6) }, 350);
$('#zout').onclick = () => animateTo({ zoom: Math.max(controls.minZoom, camera.zoom / 1.6) }, 350);
$('#rl').onclick = () => animateTo({ theta: sphNow().theta - ROT }, 450);
$('#rr').onclick = () => animateTo({ theta: sphNow().theta + ROT }, 450);
$('#north').onclick = () => animateTo({ theta: 0 }, 500);
const tiltBtn = $('#tilt');
tiltBtn.onclick = () => animateTo({ phi: sphNow().phi > 0.3 ? 0.001 : 0.86 }, 600);
$('#home').onclick = () => { select(-1); animateTo(HOME, 900); };

// keyboard
const keys = new Set();
addEventListener('keydown', (e) => {
  if (e.target.closest && e.target.closest('input')) return;
  const k = e.key.toLowerCase();
  if (['arrowup', 'arrowdown', 'arrowleft', 'arrowright', 'w', 'a', 's', 'd', 'q', 'e', 'r', 'f'].includes(k)) { keys.add(k); e.preventDefault(); }
  if (k === '+' || k === '=') $('#zin').click();
  if (k === '-') $('#zout').click();
  if (k === 'escape') select(-1);
});
addEventListener('keyup', (e) => keys.delete(e.key.toLowerCase()));
function stepKeys(dt) {
  if (!keys.size) return false;
  const sph = sphNow();
  const f = new THREE.Vector3(-Math.sin(sph.theta), 0, -Math.cos(sph.theta)), r = new THREE.Vector3(-f.z, 0, f.x);
  const sp = (420 / camera.zoom) * dt, mv = new THREE.Vector3();
  if (keys.has('w') || keys.has('arrowup')) mv.add(f);
  if (keys.has('s') || keys.has('arrowdown')) mv.sub(f);
  if (keys.has('d') || keys.has('arrowright')) mv.add(r);
  if (keys.has('a') || keys.has('arrowleft')) mv.sub(r);
  mv.multiplyScalar(sp);
  controls.target.add(mv); camera.position.add(mv);
  if (keys.has('q') || keys.has('e') || keys.has('r') || keys.has('f')) {
    sph.theta += (keys.has('q') ? -1 : keys.has('e') ? 1 : 0) * dt * 1.4;
    sph.phi = THREE.MathUtils.clamp(sph.phi + (keys.has('f') ? 1 : keys.has('r') ? -1 : 0) * dt * 0.9, 0.001, controls.maxPolarAngle);
    camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(sph));
  }
  return true;
}

// hint
const hint = $('#hint');
const hideHint = () => { hint.classList.add('gone'); };
renderer.domElement.addEventListener('pointerdown', hideHint, { once: true });
setTimeout(hideHint, 9000);

// ------------------------------------------------------------------ resize & loop
let dirty = true;
function resize() {
  const w = host.clientWidth, h = host.clientHeight, a = w / Math.max(1, h);
  renderer.setSize(w, h, false);
  camera.left = -V * a / 2; camera.right = V * a / 2; camera.top = V / 2; camera.bottom = -V / 2;
  camera.updateProjectionMatrix();
  LABELS.forEach((L) => { L.w = 0; });
  dirty = true;
}
new ResizeObserver(resize).observe(host);
resize();
controls.addEventListener('change', () => { dirty = true; });

const needle = $('#needle');
let last = performance.now();
function loop(now) {
  const dt = Math.min(0.05, (now - last) / 1000); last = now;
  let moved = stepAnim(now);
  moved = stepKeys(dt) || moved;
  if (moved) controls.update(); else if (controls.update()) moved = true;
  // keep the view over the map
  const t = controls.target, cx = THREE.MathUtils.clamp(t.x, XMIN, XMAX) - t.x, cz = THREE.MathUtils.clamp(t.z, ZMIN, ZMAX) - t.z;
  if (cx || cz) { t.x += cx; t.z += cz; camera.position.x += cx; camera.position.z += cz; }
  if (ring.visible) { const s = 1 + 0.12 * Math.sin(now / 260); ring.scale.set(s, s, 1); dirty = true; }
  if (moved || dirty) {
    fitShadow();
    renderer.render(scene, camera);
    placeLabels();
    const sph = sphNow();
    needle.style.transform = `rotate(${sph.theta}rad)`;
    tiltBtn.setAttribute('aria-pressed', String(sph.phi > 0.3));
    tiltBtn.querySelector('span').textContent = sph.phi > 0.3 ? '2D' : '2.5D';
    dirty = false;
  }
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
document.body.classList.add("ready");
