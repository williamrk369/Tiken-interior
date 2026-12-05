// Thoubal Bazar terrain model viewer. Loads terrain.glb (embedded as base64 by terrain.glb.js).
import * as THREE from 'three';
import { MapControls } from 'three/examples/jsm/controls/MapControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { LineSegments2 } from 'three/examples/jsm/lines/LineSegments2.js';
import { LineSegmentsGeometry } from 'three/examples/jsm/lines/LineSegmentsGeometry.js';
import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js';

const $ = (s) => document.querySelector(s);
const PREVIEW = /[?&]preview/.test(location.search);
const REDUCED = matchMedia('(prefers-reduced-motion: reduce)').matches;
if (PREVIEW) document.body.classList.add('preview');

const host = $('#stage');
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: PREVIEW });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.12;
host.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 20000);
const controls = new MapControls(camera, renderer.domElement);
Object.assign(controls, { enableDamping: true, dampingFactor: 0.1, zoomToCursor: true, minZoom: 0.6, maxZoom: 9,
  minPolarAngle: 0.02, maxPolarAngle: 1.22, screenSpacePanning: false });

// soft studio light: key from the north-west (cartographic convention), cool fill, sky/ground bounce
scene.add(new THREE.HemisphereLight(0xf6f4ee, 0x8d8473, 0.95));
const key = new THREE.DirectionalLight(0xfff3e2, 2.1);
key.castShadow = true;
key.shadow.mapSize.set(4096, 4096);
key.shadow.bias = -0.0002; key.shadow.normalBias = 1.5;
const fill = new THREE.DirectionalLight(0xdfe8f2, 0.35);
scene.add(key, key.target, fill);

// ------------------------------------------------------------------ load model
const b64 = window.TERRAIN_GLB;
const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
new GLTFLoader().parse(bytes.buffer, '', (gltf) => init(gltf), (e) => { $('#status').textContent = 'Could not load the terrain model.'; console.error(e); });

let BASE_Y = -12, root, meta, EXT, zones = [], hovered = null, selected = null, exag = 6, zoneColours = false;
const zoneById = new Map();

function tintable(mat) {
  mat.userData.u = { uTint: { value: new THREE.Color(1, 1, 1) }, uTintAmt: { value: 0 }, uHover: { value: 0 }, uDim: { value: 0 } };
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, mat.userData.u);
    sh.fragmentShader = 'uniform vec3 uTint; uniform float uTintAmt; uniform float uHover; uniform float uDim;\n' + sh.fragmentShader.replace(
      '#include <color_fragment>',
      `#include <color_fragment>
       float lum = dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722));
       diffuseColor.rgb = mix(diffuseColor.rgb, uTint * (0.55 + 2.2 * lum), uTintAmt);
       diffuseColor.rgb = mix(diffuseColor.rgb, vec3(1.0), 0.16 * uHover);
       diffuseColor.rgb = mix(diffuseColor.rgb, vec3(lum) * 0.92, 0.5 * uDim);`);
  };
  mat.customProgramCacheKey = () => 'tint';
}

function init(gltf) {
  meta = gltf.scenes[0].userData;
  root = gltf.scene.getObjectByName('ThoubalTerrain');
  EXT = root.userData.extent_m;
  BASE_Y = root.userData.base_y ?? BASE_Y;
  exag = root.scale.y;
  scene.add(gltf.scene);
  root.traverse((o) => {
    if (o.isMesh) {
      o.castShadow = o.receiveShadow = true;
      o.material.vertexColors = true;
      o.material.envMapIntensity = 0;
      if (o.name.startsWith('Zone_')) { o.material = o.material.clone(); tintable(o.material); }
    }
  });
  // zone boundaries as screen-space lines so they can thicken on hover
  const lineMats = [];
  for (const L of root.getObjectByName('ZoneBoundaries').children.slice()) {
    const g = new LineSegmentsGeometry().setPositions(L.geometry.attributes.position.array);
    const m = new LineMaterial({ color: 0xfaf8f2, linewidth: 1.1, transparent: true, opacity: 0.5, depthTest: true });
    const seg = new LineSegments2(g, m);
    seg.name = L.name; seg.renderOrder = 2;
    L.parent.add(seg); L.parent.remove(L);
    lineMats.push(m);
  }
  for (const node of root.getObjectByName('Zones').children) {
    const z = { ...node.userData, mesh: node, line: root.getObjectByName('Boundary_' + node.userData.id) };
    zones.push(z); zoneById.set(z.id, z);
  }
  root.getObjectByName('River').material.roughness = 0.38;
  buildBackdrop();
  buildZoneList();
  fitAll(false);
  resize();
  $('#status').remove();
  document.body.classList.add('ready');
  window.thoubalTerrain = api;
  dispatchEvent(new CustomEvent('terrainready', { detail: { zones: zones.map(publicZone) } }));
  window.__lineMats = lineMats;
}

// backdrop: soft shadow catcher under the block
let backdrop;
function buildBackdrop() {
  const w = EXT[1] - EXT[0], d = EXT[3] - EXT[2];
  backdrop = new THREE.Mesh(new THREE.PlaneGeometry(w * 8, d * 8), new THREE.ShadowMaterial({ opacity: 0.16 }));
  backdrop.rotation.x = -Math.PI / 2;
  backdrop.receiveShadow = true;
  const cv = document.createElement('canvas'); cv.width = cv.height = 256;
  const g = cv.getContext('2d'), gr = g.createRadialGradient(128, 128, 30, 128, 128, 128);
  gr.addColorStop(0, 'rgba(40,36,28,0.32)'); gr.addColorStop(1, 'rgba(40,36,28,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
  const contact = new THREE.Mesh(new THREE.PlaneGeometry(w * 1.5, d * 1.4), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(cv), transparent: true, depthWrite: false }));
  contact.rotation.x = -Math.PI / 2;
  backdrop.add(contact); contact.rotation.x = 0; contact.position.z = 0.1;
  backdrop.position.set((EXT[0] + EXT[1]) / 2, 0, (EXT[2] + EXT[3]) / 2);
  scene.add(backdrop);
  placeBackdrop();
}
function placeBackdrop() { if (backdrop) backdrop.position.y = BASE_Y * exag - 0.6; }

function fitLights() {
  const c = new THREE.Vector3((EXT[0] + EXT[1]) / 2, 0, (EXT[2] + EXT[3]) / 2);
  const r = Math.hypot(EXT[1] - EXT[0], EXT[3] - EXT[2]) * 0.62;
  key.position.copy(c).add(new THREE.Vector3(-0.62, 0.9, -0.48).normalize().multiplyScalar(3000));
  key.target.position.copy(c);
  const sc = key.shadow.camera;
  sc.left = -r; sc.right = r; sc.top = r; sc.bottom = -r; sc.near = 100; sc.far = 6500; sc.updateProjectionMatrix();
  fill.position.copy(c).add(new THREE.Vector3(0.7, 0.5, 0.6).multiplyScalar(3000)); fill.target = key.target;
}

// ------------------------------------------------------------------ camera
const BASE_PHI = 1.0;              // camera tilted ~57 degrees from straight down
const BASE_THETA = 0.286;          // turned 16.4 degrees, as in the Apple Maps screenshot
const sph = () => new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
let viewH = 2600;
function frustum() {
  const a = host.clientWidth / Math.max(1, host.clientHeight);
  camera.left = -viewH * a / 2; camera.right = viewH * a / 2; camera.top = viewH / 2; camera.bottom = -viewH / 2;
  camera.updateProjectionMatrix();
}
// Fit a box (x0,z0,x1,z1 plus heights) to the screen for a given view direction, exactly, by projecting its corners.
const probe = new THREE.OrthographicCamera();
function fitBox([x0, z0, x1, z1], phi = BASE_PHI, theta = BASE_THETA, pad = 1.15, yb = BASE_Y, yt = 12, shiftPx = 0) {
  const c = new THREE.Vector3((x0 + x1) / 2, 0, (z0 + z1) / 2);
  probe.position.copy(c).add(new THREE.Vector3().setFromSphericalCoords(6000, phi, theta));
  probe.up.set(0, 1, 0); probe.lookAt(c); probe.updateMatrixWorld(true);
  const inv = probe.matrixWorldInverse, p = new THREE.Vector3();
  let mnx = Infinity, mxx = -Infinity, mny = Infinity, mxy = -Infinity;
  for (const x of [x0, x1]) for (const z of [z0, z1]) for (const y of [yb * exag, yt * exag]) {
    p.set(x, y, z).applyMatrix4(inv);
    mnx = Math.min(mnx, p.x); mxx = Math.max(mxx, p.x); mny = Math.min(mny, p.y); mxy = Math.max(mxy, p.y);
  }
  const W = host.clientWidth, H = Math.max(1, host.clientHeight), a = W / H;
  const zoom = THREE.MathUtils.clamp(Math.min(viewH * a * (1 - 2 * shiftPx / W) / (mxx - mnx), viewH / (mxy - mny)) / pad, controls.minZoom, controls.maxZoom);
  const right = new THREE.Vector3().setFromMatrixColumn(probe.matrixWorld, 0), up = new THREE.Vector3().setFromMatrixColumn(probe.matrixWorld, 1);
  const shiftWorld = shiftPx * (viewH / H) / zoom;
  const target = c.clone().addScaledVector(right, (mnx + mxx) / 2 - shiftWorld).addScaledVector(up, (mny + mxy) / 2);
  return { target, zoom, phi, theta };
}
function fitAll(animate = true) {
  const panel = !PREVIEW && host.clientWidth > 900 ? 160 : 0;
  const v = fitBox([EXT[0], EXT[2], EXT[1], EXT[3]], BASE_PHI, BASE_THETA, PREVIEW ? 1.06 : 1.12, BASE_Y, 12, panel);
  if (animate) return animateTo(v);
  controls.target.copy(v.target);
  camera.position.copy(v.target).add(new THREE.Vector3().setFromSphericalCoords(6000, v.phi, v.theta));
  camera.zoom = v.zoom; camera.updateProjectionMatrix(); controls.update();
}

let anim = null;
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
function animateTo({ target, zoom, phi, theta }, ms = 1100) {
  const s0 = sph();
  let dT = (theta ?? s0.theta) - s0.theta; dT = Math.atan2(Math.sin(dT), Math.cos(dT));
  anim = { t0: performance.now(), ms: REDUCED ? 1 : ms,
    a: { t: controls.target.clone(), z: camera.zoom, p: s0.phi, th: s0.theta, r: s0.radius },
    b: { t: target ?? controls.target.clone(), z: zoom ?? camera.zoom, p: phi ?? s0.phi, th: s0.theta + dT } };
}
function stepAnim(now) {
  if (!anim) return false;
  const k = Math.min(1, (now - anim.t0) / anim.ms), e = ease(k), { a, b } = anim;
  controls.target.lerpVectors(a.t, b.t, e);
  camera.zoom = a.z + (b.z - a.z) * e;
  camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(new THREE.Spherical(a.r, a.p + (b.p - a.p) * e, a.th + (b.th - a.th) * e)));
  camera.updateProjectionMatrix();
  if (k >= 1) anim = null;
  return true;
}

// ------------------------------------------------------------------ zones: hover, select, colour
const ZONE_HUES = { 'north-bank': '#8aa37a', wangmataba: '#b59a6a', bazar: '#c07a5a', 'mi-road': '#7f93a8', river: '#6f93ad' };
const publicZone = (z) => ({ id: z.id, name: z.name, desc: z.desc, places: z.places, area_ha: z.area_ha, elev_m: z.elev_m, cover_pct: z.cover_pct });

function paint() {
  for (const z of zones) {
    const u = z.mesh.material.userData.u;
    const on = z === hovered || z === selected;
    u.uHover.value = z === hovered ? 1 : z === selected ? 0.5 : 0;
    u.uDim.value = selected && z !== selected && z !== hovered ? 1 : 0;
    if (z.line) {
      z.line.material.linewidth = on ? 2.6 : 1.1;
      z.line.material.opacity = on ? 1 : 0.5;
      z.line.material.color.set(on ? 0xffffff : 0xfaf8f2);
      z.line.renderOrder = on ? 3 : 2;
    }
    const row = document.querySelector(`[data-zone="${z.id}"]`);
    if (row) { row.classList.toggle('hot', z === hovered); row.setAttribute('aria-pressed', String(z === selected)); }
  }
  dirty = true;
}
function setZoneColor(id, css, amount = 0.85) {
  const z = zoneById.get(id); if (!z) return;
  const u = z.mesh.material.userData.u;
  u.uTint.value.set(css); u.uTintAmt.value = amount; dirty = true;
}
function clearZoneColor(id) { const z = zoneById.get(id); if (z) { z.mesh.material.userData.u.uTintAmt.value = 0; dirty = true; } }
function hover(z) { if (z !== hovered) { hovered = z; paint(); tooltip(z); dispatchEvent(new CustomEvent('zonehover', { detail: z ? publicZone(z) : null })); } }
function select(z, fly = true) {
  selected = z; paint(); showCard(z);
  if (z && fly) {
    const [x0, z0, x1, z1] = z.bbox;
    const v = fitBox([x0, z0, x1, z1], 0.9, sph().theta, 1.3, 0, z.elev_m[2] - 770, host.clientWidth > 900 ? 180 : 0);
    animateTo(v);
  }
  dispatchEvent(new CustomEvent('zoneselect', { detail: z ? publicZone(z) : null }));
}

const ray = new THREE.Raycaster(), ptr = new THREE.Vector2();
let ptrPending = null, downAt = null;
renderer.domElement.addEventListener('pointermove', (e) => { ptrPending = e; });
renderer.domElement.addEventListener('pointerleave', () => { ptrPending = null; hover(null); });
renderer.domElement.addEventListener('pointerdown', (e) => { downAt = [e.clientX, e.clientY]; });
renderer.domElement.addEventListener('pointerup', (e) => {
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 6) return;
  const z = pick(e); select(z && z === selected ? null : z);
});
function pick(e) {
  if (!zones.length) return null;
  const r = renderer.domElement.getBoundingClientRect();
  ptr.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ptr, camera);
  const hit = ray.intersectObjects(zones.map((z) => z.mesh), false)[0];
  return hit ? zones.find((z) => z.mesh === hit.object) : null;
}
const tip = $('#tip');
let lastPtr = null;
function tooltip(z) {
  tip.hidden = !z || PREVIEW;
  if (z) tip.textContent = z.name;
}
function moveTip(e) { tip.style.transform = `translate(${e.clientX + 14}px, ${e.clientY + 14}px)`; }

// ------------------------------------------------------------------ UI
function buildZoneList() {
  $('#zones').innerHTML = zones.map((z) => `<li><button type="button" data-zone="${z.id}" aria-pressed="false"><span class="sw" style="--c:${ZONE_HUES[z.id] || '#999'}"></span><span>${esc(z.name)}</span><small>${z.area_ha.toFixed(0)} ha</small></button></li>`).join('');
  $('#zones').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { const z = zoneById.get(b.dataset.zone); select(z === selected ? null : z); } });
  $('#zones').addEventListener('pointerover', (e) => { const b = e.target.closest('button'); if (b) hover(zoneById.get(b.dataset.zone)); });
  $('#zones').addEventListener('pointerleave', () => hover(null));
  $('#zones').addEventListener('focusin', (e) => { const b = e.target.closest('button'); if (b) hover(zoneById.get(b.dataset.zone)); });
  $('#zones').addEventListener('focusout', () => hover(null));
}
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
function showCard(z) {
  const card = $('#card');
  card.hidden = !z;
  if (!z) return;
  $('#c-name').textContent = z.name;
  $('#c-desc').textContent = z.desc;
  $('#c-area').textContent = `${z.area_ha.toFixed(1)} ha`;
  $('#c-elev').textContent = `${z.elev_m[0].toFixed(0)}–${z.elev_m[2].toFixed(0)} m`;
  const cov = Object.entries(z.cover_pct).filter(([, v]) => v > 0);
  $('#c-cover').innerHTML = cov.map(([k, v]) => `<div class="bar"><span>${esc(k)}</span><i style="width:${v}%"></i><b>${v}%</b></div>`).join('');
  $('#c-places').textContent = z.places.length ? z.places.join(' · ') : '';
  $('#c-places').hidden = !z.places.length;
}
$('#c-close').addEventListener('click', () => select(null));
$('#reset').addEventListener('click', () => { select(null, false); fitAll(true); });
$('#colour').addEventListener('click', (e) => {
  zoneColours = !zoneColours;
  e.currentTarget.setAttribute('aria-pressed', String(zoneColours));
  for (const z of zones) zoneColours ? setZoneColor(z.id, ZONE_HUES[z.id] || '#999', 0.55) : clearZoneColor(z.id);
});
const ex = $('#exag');
ex.addEventListener('input', () => setExaggeration(+ex.value));
function setExaggeration(v) {
  exag = v; if (root) root.scale.y = v; placeBackdrop();
  $('#exag-v').textContent = `×${v}`;
  $('#scale-note').textContent = v === 1 ? 'true vertical scale' : `vertical scale ×${v}`;
  dirty = true;
}
addEventListener('keydown', (e) => { if (e.key === 'Escape') select(null); });

const api = {
  get zones() { return zones.map(publicZone); },
  setZoneColor, clearZoneColor,
  highlightZone: (id) => hover(zoneById.get(id) || null),
  selectZone: (id) => select(zoneById.get(id) || null),
  setExaggeration: (v) => { ex.value = v; setExaggeration(v); },
  resetView: () => { select(null, false); fitAll(true); },
};

// ------------------------------------------------------------------ loop
let dirty = true;
function resize() {
  const w = host.clientWidth, h = host.clientHeight;
  renderer.setSize(w, h, false);
  frustum();
  if (window.__lineMats) for (const m of window.__lineMats) m.resolution.set(w, h);
  dirty = true;
}
new ResizeObserver(() => { resize(); }).observe(host);
controls.addEventListener('change', () => { dirty = true; });

function loop(now) {
  let moved = stepAnim(now);
  if (controls.update()) moved = true;
  if (ptrPending && zones.length) {
    const e = ptrPending; ptrPending = null; moveTip(e);
    if (!e.buttons) hover(pick(e));
  }
  if (root && (moved || dirty)) {
    fitLights();
    renderer.render(scene, camera);
    dirty = false;
  }
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
