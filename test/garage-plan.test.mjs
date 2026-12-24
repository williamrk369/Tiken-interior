import test from 'node:test';
import assert from 'node:assert/strict';
import { makePlan, quantities, VEHICLES, FT, WALL_T } from '../src/garage-plan.js';

const p = makePlan();

test('approved size and bays', () => {
  assert.deepEqual([p.widthFt, p.depthFt], [25, 20]);
  assert.deepEqual(p.bays, [9.5, 9.5, 6]);
});

test('vehicles fit, with at least 0.6 m of door room beside each car', () => {
  const carBay = p.bays[0] * FT - WALL_T;
  assert.ok(carBay - VEHICLES.suv.w >= 0.6);
  assert.ok(p.D - VEHICLES.suv.l >= 1);
  assert.ok(p.D >= 2 * VEHICLES.bike.l + 0.5);
  assert.ok(p.bays[2] * FT - WALL_T - VEHICLES.bike.w >= 0.6);
});

test('no pillar at the front between the two cars', () => {
  const mid = p.x(p.bays[0]);
  assert.ok(!p.posts.some(([x, z]) => z > 0 && Math.abs(x - mid) < 0.5));
});

test('roof falls to the back by at least 4 degrees', () => {
  assert.ok(p.roofY(p.D / 2) > p.roofY(-p.D / 2));
  assert.ok(p.slopeDeg >= 4);
});

test('quantities follow the size', () => {
  const q = quantities(p), big = quantities(makePlan(28, 22));
  assert.equal(q.floorSqft, 500);
  for (const k of ['concreteM3', 'bricks', 'boards', 'roofSqft']) assert.ok(big[k] > q[k], k);
});
