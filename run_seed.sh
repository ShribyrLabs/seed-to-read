#!/bin/bash
# run_seed.sh <scroll> x y z [generations]: the same chain from your own seed, on a scroll whose inputs are on the open bucket. MIT.
# Checks the scroll's inputs on the open bucket (tools/list_inputs.py), checks the seed is on the surface
# prediction, makes a rough scroll axis from the masked CT around the seed, grows a sheet, prints its area,
# cuts along it, reads it both ways with the kit's reader (READER in kit.conf: v3 default, or studio; real b, reversed a)
# and writes a picture with the seed marked. Nothing is scored: there is no published answer to compare with.
# Run setup.sh first (it needs the build, the venv and the reader). Seeds are x y z in full-size voxels.
# Writes only under $WORK/seed_<scroll>_<x>_<y>_<z>_g<generations>/.
set -euo pipefail
KIT=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=kit.conf
source "$KIT/kit.conf"
[ "$STEP_SIZE" = 20 ] || { echo "STEP_SIZE is $STEP_SIZE in kit.conf: it must be 20. villa refuses any step size but the one"
  echo "the normal grids were made with, and the public normal grids are made at 20"; exit 2; }
[ $# -ge 4 ] || { echo "usage: $0 <scroll> x y z [generations]   (list scrolls: python3 $KIT/tools/list_inputs.py)"; exit 2; }
SC=$1; SX=$2; SY=$3; SZ=$4; GEN=${5:-$GENERATIONS}
for v in "$SX" "$SY" "$SZ" "$GEN"; do
  [[ $v =~ ^[0-9]+$ ]] || { echo "x y z and generations must be whole numbers, not $v"; exit 2; }
done
SX=$((10#$SX)); SY=$((10#$SY)); SZ=$((10#$SZ)); GEN=$((10#$GEN))   # 012376 is 12376, not octal
say() { echo "[seed $(date -u +%H:%M:%SZ)] $*"; }
PY=("$VENV/bin/python" -I -B)   # -B: no __pycache__ in the kit
NEED=("$BIN/vc_grow_seg_from_seed" "$VENV/bin/python")
if [ "$READER" = v3 ]; then NEED+=("$HX/ink" "$V3_WEIGHTS"); else NEED+=("$STUDIO/hf/inference.py" "$WEIGHTS"); fi
for f in "${NEED[@]}"; do
  [ -e "$f" ] || { echo "missing $f: run setup.sh first"; exit 1; }
done
OUT=$WORK/seed_${SC}_${SX}_${SY}_${SZ}_g${GEN}
mkdir -p "$OUT" "$CFG" "$CACHE"
say "1/6 inputs for $SC on the open bucket"
KIT_S3=$S3 KIT_S3_CT=$S3_CT "${PY[@]}" "$KIT/tools/list_inputs.py" --scroll "$SC" > "$OUT/inputs.new" \
  || { echo "$SC lacks an input run_seed.sh needs, or the bucket could not be reached (see above)"; exit 1; }
mv "$OUT/inputs.new" "$OUT/inputs.sh"   # a failed check keeps the earlier inputs.sh
# shellcheck source=/dev/null
source "$OUT/inputs.sh"
cat "$OUT/inputs.sh"
read -r NZ _ _ <<< "$CT_SHAPE_ZYX"

say "2/6 seed on the surface prediction"
"${PY[@]}" "$KIT/tools/find_seed.py" "$S3/$SURFACE.zarr" "$SX" "$SY" "$SZ" | tee "$OUT/seed.txt"
read -r _ LX LY LZ _ _ _ D < "$OUT/seed.txt"
if [ "$D" != 0 ]; then
  echo "the seed is not on the surface prediction; the nearest lit voxel is $LX $LY $LZ: rerun with it"; exit 1
fi

say "3/6 rough axis from the masked CT, z $SZ +- 500"
ZLO=$((SZ > 500 ? SZ - 500 : 0)); ZHI=$((SZ + 500 < NZ - 1 ? SZ + 500 : NZ - 1))
AX=$OUT/axis.npy
[ -f "$AX" ] || "${PY[@]}" "$KIT/tools/axis_from_ct.py" "$S3_CT/$SC/volumes/$CT_VOLUME" "$ZLO" "$ZHI" "$AX"

# A run that stops part way must not leave an earlier run's picture beside its new settings. Cleared only here, after
# the input checks, so a rerun that cannot reach the bucket keeps the earlier picture.
rm -f "$OUT/area.txt" "$OUT/box.txt" "$OUT/pics.txt" "$OUT/seed_read.png" "$OUT/read/cut.npy" "$OUT/read/side.txt" \
  "$OUT/read/in_b.npy" "$OUT/read/in_a.npy" "$OUT/read/p_b.npy" "$OUT/read/p_a.npy" "$OUT/read/box.txt" \
  "$OUT/read/cut.log" "$OUT/read/read_b.log" "$OUT/read/read_a.log"

say "4/6 grow from $SX $SY $SZ, $GEN generations"
G=$CACHE/https/${S3#https://}/$SURFACE.normal-grids
mkdir -p "$G"
printf '{"url": "%s"}\n' "$S3/$SURFACE.normal-grids" > "$G/normal-grids-remote.json"
printf '{"version": 1, "root": "%s"}\n' "$CACHE" > "$CFG/cache.json"
export VC3D_CONFIG_DIR=$CFG KIT_S3_CT=$S3_CT KIT_SCROLL=$SC KIT_CT_VOLUME=$CT_VOLUME
cat > "$OUT/params.next.json" <<P
{"voxelsize": $VOXELSIZE, "step_size": $STEP_SIZE, "generations": $GEN, "normal_grid_path": "$G",
 "thread_limit": $THREADS, "cache_size": $CACHE_SIZE}
P
SEG=$OUT/grow
"$KIT/tools/grow.sh" "$OUT" "seed_$SC" "$S3/$SURFACE.zarr" "$SX" "$SY" "$SZ"
"${PY[@]}" -c 'import json, sys; m = json.load(open(sys.argv[1]))
print("AREA", round(float(m["area_cm2"]), 6), "cm2, gens", m.get("max_gen"), "stop", m.get("stop_reason"))' \
  "$SEG/meta.json" | tee "$OUT/area.txt"

say "5/6 cut along the grown sheet and read it with the $READER reader (real b, reversed a)"
read -r R0 C0 NR NC < <("${PY[@]}" -c "
import sys, numpy as np, tifffile; x = tifffile.imread(sys.argv[1]); v = x > 0
r = np.where(v.any(1))[0]; c = np.where(v.any(0))[0]; print(r[0], c[0], r[-1] - r[0], c[-1] - c[0])" "$SEG/x.tif")
echo "BOX r0 $R0 c0 $C0 nr $NR nc $NC" | tee "$OUT/box.txt"
R=$OUT/read; mkdir -p "$R"; cp "$OUT/box.txt" "$R/box.txt"
"${PY[@]}" "$KIT/tools/cut_sheet.py" "$SEG" "$AX" "$R/cut.npy" "$R0" "$C0" "$NR" "$CUT_F" "$CUT_LAYERS" "$NC" \
  > "$R/cut.log" 2>&1 || { tail -20 "$R/cut.log"; exit 1; }
"$KIT/tools/read_both.sh" "$R"

say "6/6 picture: real read on top, reversed below, one fixed 0-1 scale; the seed is ringed in both"
# The grid's own row/column order can give a mirror image. read/side.txt (from cut_sheet.py) holds the share of
# cells whose (column x row) normal points towards the axis: in w058's published frame it is 0. Above 0.65 the
# picture is flipped top to bottom (seed ring too); between 0.35 and 0.65 it is undecided and left as it is.
# Near the core the rough axis can sit on the wrong side of a small sheet: then the share is wrong with full
# confidence. No rule here catches that on every scroll, so it is printed as a warning and stated in README.txt.
PNG=$OUT/seed_read.part.png
"${PY[@]}" "$KIT/tools/pics_trace.py" "$R" "$PNG" | tee "$OUT/pics.txt"
"${PY[@]}" -c "
import sys, numpy as np, tifffile
from PIL import Image, ImageDraw
seg, png, r0, c0, f, sx, sy, sz = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:9])
sf = open(sys.argv[9]).read().split(); share = float(sf[1]); gen = int(sys.argv[10])
x, y, z = (tifffile.imread(f'{seg}/{a}.tif').astype(np.float64) for a in 'xyz')
d = np.where(x > 0, (x - sx) ** 2 + (y - sy) ** 2 + (z - sz) ** 2, np.inf)
r, c = np.unravel_index(np.argmin(d), d.shape)
Image.MAX_IMAGE_PIXELS = None; im = Image.open(png).convert('RGB'); h = (im.height - 30) // 2
pr, pc = (r - r0) * f, (c - c0) * f
if share > 0.65:
    a = np.array(im); a[:h] = a[:h][::-1].copy(); a[h + 30:] = a[h + 30:][::-1].copy(); im = Image.fromarray(a)
    pr = h - 1 - pr
    print(f'SIDE {share:.3f}: mirrored in the grid order; picture flipped top to bottom (assumes, as in w058, the written side faces the axis)')
elif share >= 0.35:
    print(f'SIDE {share:.3f}: undecided, the sheet faces both ways about equally; picture NOT flipped and may be a mirror image, and which read is called real is close to a coin toss')
else:
    print(f'SIDE {share:.3f}: not mirrored; picture not flipped')
print(f'the sheet is about {sf[3]} voxels from the rough axis (the rough axis was 60 to 1265 voxels off on the eight scrolls checked)')
if gen < 75:
    print(f'WARNING: {gen} generations is a small grow. Near the core small grows have been flipped or left the wrong way with')
    print('full confidence (9 of 12 seeds near PHerc0139\'s core at 20 generations); 6 near-core seeds at 75 were right.')
    print('When a sheet is the wrong way round the two reads are swapped too: the top panel, called the real read, is the reversed control')
dr = ImageDraw.Draw(im)
for off in (0, h + 30):
    dr.ellipse([pc - 40, pr + off - 40, pc + 40, pr + off + 40], outline=(255, 0, 0), width=4)
im.save(png)
print(f'seed at grid cell {r},{c} ({np.sqrt(d[r, c]):.1f} vox away), picture px row {pr} col {pc}')
" "$SEG" "$PNG" "$R0" "$C0" "$CUT_F" "$SX" "$SY" "$SZ" "$R/side.txt" "$GEN" | tee -a "$OUT/pics.txt"
mv "$PNG" "$OUT/seed_read.png"
say "done: $OUT/seed_read.png"
