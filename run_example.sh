#!/bin/bash
# run_example.sh: the worked example end to end. MIT.
# Regrow the published segment w058 of PHerc1447 from one seed, check the grown area, cut 17 layers along the grown
# sheet, read it twice (real order b, reversed order a; READER in kit.conf: v3 default, or studio) and score both
# reads against w058's published ink image. Run setup.sh first. Writes only under $WORK/example_w058 (see kit.conf).
set -euo pipefail
KIT=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=kit.conf
source "$KIT/kit.conf"
[ "$STEP_SIZE" = 20 ] || { echo "STEP_SIZE is $STEP_SIZE in kit.conf: it must be 20. villa refuses any step size but the one"
  echo "the normal grids were made with, and the public normal grids are made at 20"; exit 2; }
say() { echo "[example $(date -u +%H:%M:%SZ)] $*"; }
PY=("$VENV/bin/python" -I -B)   # -B: no __pycache__ in the kit
NEED=("$BIN/vc_grow_seg_from_seed" "$VENV/bin/python" "$AXIS" "$KNOWN" "$INK")
if [ "$READER" = v3 ]; then NEED+=("$HX/ink" "$V3_WEIGHTS"); else NEED+=("$STUDIO/hf/inference.py" "$WEIGHTS"); fi
for f in "${NEED[@]}"; do
  [ -e "$f" ] || { echo "missing $f: run setup.sh first, with the same WORK and READER (export them)"; exit 1; }
done
mkdir -p "$OUT"
# A run that stops part way must not leave an earlier run's score or picture beside its new settings.
rm -f "$OUT/area.txt" "$OUT/score.txt" "$OUT/box.txt" "$OUT/w058_read.png" "$OUT/read/cut.npy" "$OUT/read/side.txt" \
  "$OUT/read/in_b.npy" "$OUT/read/in_a.npy" "$OUT/read/p_b.npy" "$OUT/read/p_a.npy" "$OUT/read/box.txt" \
  "$OUT/read/cut.log" "$OUT/read/read_b.log" "$OUT/read/read_a.log"
export VC3D_CONFIG_DIR=$CFG KIT_S3_CT=$S3_CT KIT_SCROLL=$SCROLL KIT_CT_VOLUME=$CT_VOLUME

say "1/4 grow from seed $SEED_XYZ, $GENERATIONS generations"
cat > "$OUT/params.next.json" <<P
{"voxelsize": $VOXELSIZE, "step_size": $STEP_SIZE, "generations": $GENERATIONS, "normal_grid_path": "$GRIDS",
 "thread_limit": $THREADS, "cache_size": $CACHE_SIZE}
P
SEG=$OUT/grow   # with --segment-name villa writes into target-dir itself
# shellcheck disable=SC2086
"$KIT/tools/grow.sh" "$OUT" w058 "$S3/$SURFACE.zarr" $SEED_XYZ

say "2/4 area check (a repeat check against the first run of this example)"
if [ "$GENERATIONS" != 75 ] || [ "$SEED_XYZ" != "4087 2834 12376" ]; then
  echo "note: the area check holds only for the default 75 generations and seed 4087 2834 12376; with"
  echo "GENERATIONS $GENERATIONS and seed $SEED_XYZ it compares with a grow it was not made for: its"
  echo "PASS or FAIL proves nothing: on FAIL the run stops there, on PASS the FIT line in step 4 decides"
fi
"${PY[@]}" "$KIT/tools/area_check.py" "$SEG/meta.json" "$KNOWN_AREA_CM2" "$GATE_PCT" | tee "$OUT/area.txt"

say "3/4 cut along the grown sheet and read it with the $READER reader (real b, reversed a)"
read -r R0 C0 NR NC < <("${PY[@]}" -c "
import sys, numpy as np, tifffile; x = tifffile.imread(sys.argv[1]); v = x > 0
r = np.where(v.any(1))[0]; c = np.where(v.any(0))[0]; print(r[0], c[0], r[-1] - r[0], c[-1] - c[0])" "$SEG/x.tif")
echo "BOX r0 $R0 c0 $C0 nr $NR nc $NC" | tee "$OUT/box.txt"
R=$OUT/read; mkdir -p "$R"; cp "$OUT/box.txt" "$R/box.txt"
"${PY[@]}" "$KIT/tools/cut_sheet.py" "$SEG" "$AXIS" "$R/cut.npy" "$R0" "$C0" "$NR" "$CUT_F" "$CUT_LAYERS" "$NC" \
  > "$R/cut.log" 2>&1 || { tail -20 "$R/cut.log"; exit 1; }
"$KIT/tools/read_both.sh" "$R"

say "4/4 score against the published answer: fit to w058, reads against its ink image; picture ink / b / a"
"${PY[@]}" "$KIT/tools/score_known.py" "$SEG" "$R" "$KNOWN" "$INK" "$OUT/w058_read.png" "w058 regrow" \
  "$FIT_MIN" "$MED_MAX" "$MARGIN" "$CUT_F" | tee "$OUT/score.txt"
say "done: $OUT/w058_read.png"
