#!/usr/bin/env bash
# Rebuild the footballer bust end to end (headless Blender via the `bpy` pip module).
#
#   pip install bpy==5.3.0 numpy scipy pillow        # Python 3.13
#   MPFB_DATA=/path/to/mpfb/data MH_ASSETS=/path/to/makehuman_system_assets ./build.sh
#
# MPFB_DATA : the data/ folder of the MPFB 2.0.18 Blender extension (extensions.blender.org)
#             -> CC0 MakeHuman base mesh, shape targets, expression units, skeleton + weights
# MH_ASSETS : MakeHuman system asset pack (CC0) -> teeth / eye proxies and the base skin texture
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
S="$HERE/scripts"
MPFB_DATA="${MPFB_DATA:?set MPFB_DATA}"
MH_ASSETS="${MH_ASSETS:?set MH_ASSETS}"
WORK="${WORK:-$HERE/.build}"
OUT="${OUT:-$HERE/export}"
mkdir -p "$WORK" && cd "$WORK"

python3 -I "$S/mh_body.py" "$MPFB_DATA" "$MH_ASSETS" body.npz               # pose, shape, expression
python3 -I "$S/measure.py" body.npz | sed -n '/BUST/,$p'                    # landmark check vs spec
python3 -I "$S/skin_tex.py" body.npz \
  "$MH_ASSETS/skins/young_caucasian_male/young_lightskinned_male_diffuse.png" tex   # skin + hair maps
python3 "$S/build_geo.py" body.npz tex geo.blend jersey_mesh.npz             # hair volume, jersey, armband
python3 -I "$S/decals.py" decals                                             # shirt graphics
python3 -I "$S/jersey_tex.py" jersey_mesh.npz decals tex                     # shirt maps
python3 "$S/bake_export.py" geo.blend tex "$OUT" 1.4 4096                    # union, quads, UV, bake, export
python3 "$S/render_glb.py" "$OUT/footballer_bust.glb" "$HERE/renders/view" \
  front,left,right,back,threequarter,facecu 1200 128
