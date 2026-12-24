// Garage dimensions – the single source for the 3D model, the drawings and the
// materials list. Change WIDTH_FT / DEPTH_FT once the site has been taped.
export const FT = 0.3048;

export const WIDTH_FT = 25;   // drum (house side) → just past the old hut (estimated from video)
export const DEPTH_FT = 20;   // front edge → bamboo (estimated from video)
export const BIKE_BAY_FT = 6;
export const FRONT_H_FT = 10;
export const BACK_H_FT = 8.5;
export const BRICK_BASE_FT = 2;

export const WALL_T = 0.115;      // half-brick base wall
export const POST = 0.1;          // square iron pillar
export const OVERHANG = { front: 0.6, back: 0.3, side: 0.15 };
export const AIR_GAP = 0.25;      // open strip between board and rafters
export const SLAB_T = 0.125;
export const PLINTH = 0.15;       // floor above yard
export const RAMP = 3 * FT;         // brick ramp down to the yard

// Real vehicle sizes in metres (length × width × height)
export const VEHICLES = {
  suv: { l: 3.995, w: 1.821, h: 1.627 },
  car: { l: 3.99, w: 1.75, h: 1.5 },
  bike: { l: 2.05, w: 0.75, h: 1.1 },
};

export function makePlan(widthFt = WIDTH_FT, depthFt = DEPTH_FT) {
  const car = (widthFt - BIKE_BAY_FT) / 2;
  const bays = [car, car, BIKE_BAY_FT];
  const W = widthFt * FT, D = depthFt * FT;
  const x = (ft) => -W / 2 + ft * FT; // feet from the left corner → metres
  const inset = POST / 2;
  const xs = { left: -W / 2 + inset, mid: x(car), bike: x(car * 2), right: W / 2 - inset };
  const zF = D / 2 - inset, zB = -D / 2 + inset;
  return {
    widthFt, depthFt, bays, W, D, x,
    frontH: FRONT_H_FT * FT,
    backH: BACK_H_FT * FT,
    slopeDeg: (Math.atan(((FRONT_H_FT - BACK_H_FT) * FT) / D) * 180) / Math.PI,
    posts: [
      [xs.left, zF], [xs.bike, zF], [xs.right, zF],                 // front: none between the cars
      [xs.left, 0], [xs.right, 0],
      [xs.left, zB], [xs.mid, zB], [xs.bike, zB], [xs.right, zB],
    ],
    rafters: [xs.left, x(car / 2), xs.mid, x(car * 1.5), xs.bike, x(car * 2 + BIKE_BAY_FT / 2), xs.right],
    // top of roof sheet at depth z
    roofY(z) { return this.backH + ((z + D / 2) / D) * (this.frontH - this.backH); },
  };
}

// Indicative quantities, 10 % waste where material is cut.
export function quantities(p) {
  const wallRun = p.W + 2 * p.D;
  const base = BRICK_BASE_FT * FT;
  const boardTop = (z) => p.roofY(z) - 0.25 - AIR_GAP;
  const sideArea = p.D * ((boardTop(p.D / 2) + boardTop(-p.D / 2)) / 2 - base);
  const boardArea = 2 * sideArea + p.W * (boardTop(-p.D / 2) - base);
  const bandArea = (p.W + 2 * p.D) * 0.23;
  const paverArea = bandArea + p.W * RAMP;
  const roofArea = (p.W + 2 * OVERHANG.side) * (p.D + OVERHANG.front + OVERHANG.back);
  const postLen = p.posts.reduce((s, [, z]) => s + p.roofY(z) - 0.1, 0);
  const rafterLen = p.rafters.length * (p.D + OVERHANG.front + OVERHANG.back);
  const purlins = Math.ceil((p.D + OVERHANG.front + OVERHANG.back) / 1.22) + 1;
  return {
    floorSqft: p.widthFt * p.depthFt,
    concreteM3: (p.W * p.D - bandArea) * SLAB_T,
    bricks: Math.ceil(((wallRun * base * 57 + paverArea * 38) * 1.1) / 50) * 50,
    boards: Math.ceil((boardArea * 1.1) / 2.97),
    roofSqft: Math.ceil((roofArea * 1.05) / (FT * FT) / 10) * 10,
    posts: p.posts.length,
    postLen, rafterLen, purlins,
    purlinLen: purlins * (p.W + 2 * OVERHANG.side),
    beamLen: p.W * 2,
    gutterFt: Math.ceil((p.W + 2 * OVERHANG.side) / FT),
    ledFt: p.widthFt,
  };
}
