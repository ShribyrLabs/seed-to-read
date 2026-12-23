#!/bin/bash
# read_both.sh READ_DIR: read READ_DIR/cut.npy with the kit's reader (READER in kit.conf) both ways. MIT.
# Writes in_b.npy (the layers in the real order) and in_a.npy (reversed, the control), then p_b.npy and p_a.npy.
# Reader v3 reads all 17 layers of the cut; Studio reads layers 1..16. Stops on an empty cut or a blank read.
set -euo pipefail
KIT=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source-path=SCRIPTDIR/..
# shellcheck source=kit.conf
source "$KIT/kit.conf"
R=$1
PY=("$VENV/bin/python" -I -B)   # -B: no __pycache__ in the kit
if [ "$READER" = v3 ]; then L0=0; else L0=1; fi
"${PY[@]}" -c "
import sys, numpy as np; d, l0 = sys.argv[1], int(sys.argv[2]); c = np.load(d + '/cut.npy', mmap_mode='r')
if c.shape[0] != 17: sys.exit(f'the cut has {c.shape[0]} layers; the readers need 17 (CUT_LAYERS=17 in kit.conf)')
w = np.asarray(c[l0:17])
nz = float((w > 0).mean()); print('cut non-zero share', round(nz, 4))
if nz < 0.05: sys.exit('blank read: the cut is empty (CT chunks missing or refused); see cut.log')
sd = float(w[w > 0].std()); print('cut contrast (std of non-zero voxels)', round(sd, 2))
if sd < 2: sys.exit('flat cut: the CT has no contrast here, so any read would be the reader painting on nothing')
np.save(d + '/in_b.npy', w); np.save(d + '/in_a.npy', np.ascontiguousarray(w[::-1]))" "$R" "$L0"
LOCKCMD=(); [ -n "$GPU_LOCK" ] && LOCKCMD=(flock "$GPU_LOCK")
for o in b a; do
  rm -f "$R/p_$o.npy"   # Studio's inference.py refuses to write over an existing output
  if [ "$READER" = v3 ]; then
    KIT_HX=$HX HERCULEX_DATA=$HX_DATA KIT_V3_WEIGHTS=$V3_WEIGHTS KIT_DEVICE=$DEVICE \
      "${LOCKCMD[@]}" "${PY[@]}" "$KIT/tools/read_v3.py" "$R/in_$o.npy" "$R/p_$o.npy" > "$R/read_$o.log" 2>&1 \
      || { tail -20 "$R/read_$o.log"; exit 1; }
  else
    "${LOCKCMD[@]}" "$VENV/bin/python" "$STUDIO/hf/inference.py" --input "$R/in_$o.npy" --output "$R/p_$o.npy" \
      --checkpoint "$WEIGHTS" --device "$DEVICE" --batch-size 32 --amp bf16 --stride 64 --blend hann > "$R/read_$o.log" 2>&1 \
      || { tail -20 "$R/read_$o.log"; exit 1; }
  fi
done
"${PY[@]}" -c "
import sys, numpy as np; m = max(float(np.load(sys.argv[1] + '/p_' + o + '.npy').max()) for o in 'ba'); print('read max', round(m, 4), sys.argv[2])
if m < 0.05: sys.exit('blank read: the reader found nothing above 0.05 in either read; see read_b.log')" "$R" "$READER"
