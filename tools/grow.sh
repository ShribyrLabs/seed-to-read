#!/bin/bash
# grow.sh OUT NAME VOLUME x y z: grow OUT/grow with villa, settings from OUT/params.next.json. MIT.
# Reuses OUT/grow only if it holds a sheet grown from exactly the same settings, seed and villa commit
# (kept in OUT/grow/kit_inputs.txt); otherwise the old sheet is moved aside and a new one grown.
# Stops with villa's reason when villa keeps no sheet (it drops sheets under 0.3 cm2 and still exits 0).
set -euo pipefail
KIT=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source-path=SCRIPTDIR/..
# shellcheck source=kit.conf
source "$KIT/kit.conf"
OUT=$1; NAME=$2; VOL=$3; shift 3
SEG=$OUT/grow
{ cat "$OUT/params.next.json"; echo "seed $* rng $RNG_SEED volume $VOL name $NAME villa $VILLA_COMMIT"; } \
  > "$OUT/inputs.next"
mv "$OUT/params.next.json" "$OUT/params.json"
if [ -f "$SEG/meta.json" ] && cmp -s "$OUT/inputs.next" "$SEG/kit_inputs.txt"; then
  echo "reusing the sheet grown earlier with the same settings and seed ($SEG/kit_inputs.txt)"
  exit 0
fi
if [ -e "$SEG" ]; then
  OLD=$SEG.old-$(date -u +%Y%m%dT%H%M%SZ)
  mv "$SEG" "$OLD"
  echo "the sheet in $SEG was grown with other settings or seed, or has no record of them:"
  echo "  moved to $OLD (delete it when you like); growing a new one"
fi
cd "$OUT"
"$BIN/vc_grow_seg_from_seed" --volume "$VOL" --params "$OUT/params.json" --target-dir "$SEG" \
  --segment-name "$NAME" --rng-seed "$RNG_SEED" --seed "$@" > "$OUT/grow.log" 2>&1 \
  || { tail -20 "$OUT/grow.log"; exit 1; }
if [ ! -f "$SEG/meta.json" ]; then
  echo "villa kept no sheet. From grow.log:"
  grep -m1 'discarding' "$OUT/grow.log" || tail -3 "$OUT/grow.log"
  echo "villa keeps only sheets of 0.3 cm2 or more (its min_area_cm); try more generations or another seed"
  exit 1
fi
mv "$OUT/inputs.next" "$SEG/kit_inputs.txt"
