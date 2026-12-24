# Garage: design and build plan

**Intent:** replace the old hut (removed completely) with a modern, minimal garage for 2 cars and 2 motorcycles.
**Status:** design approved by the owner in conversation. Site size is an ESTIMATE from video, not a tape measurement.

## Decided
- Footprint 25 × 20 ft. Starts at the drum (house side), ends just past the hut, back to the bamboo.
- Bays from the left: car 9.5 ft, car 9.5 ft, motorcycles 6 ft (one behind the other). Open front.
- Owner's materials: brick + cement floor, iron pillars and frame, board walls.
- Roof (our suggestion): single slope, dark grey insulated metal sheet, 10 ft front to 8.5 ft back, rear gutter, slim iron fascia.
- No pillar between the two cars. 2 ft brick base, then cement board, then an air gap under the roof.
- Floor raised above the yard, falling forward. Covered drain on the house side. One warm LED line on the front beam.

## Approaches
1. **Single slope to the back (chosen):** cleanest look, one gutter, water leaves away from the opening.
2. Gable roof: familiar, but taller and less minimal, and drains toward the house.
3. Flat concrete slab: heavy, costly, needs much larger foundations.

## Non-goals
Structural calculations, permits, prices. Iron sizes and footings are indicative; a local engineer confirms them.

## Build
- `src/garage-plan.js`: all dimensions + `quantities()`; no three.js. Tested by `test/garage-plan.test.mjs`
  (bays add up to the width; vehicles fit with door room; roof falls enough; quantities follow the size).
- `src/garage.js`: 3D model, views, day/evening, roof and vehicle toggles, plus plan/front/side drawings from the same numbers.
- `garage.html`: page with 3D, Plan & sizes, Materials tabs. Must work on a phone.
- Check: tests pass, no console errors, look at every view on desktop and phone sizes.
