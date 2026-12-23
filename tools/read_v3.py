"""read_v3.py IN.npy OUT.npy: read a 17-layer CT stack with Reader v3, in the layer order given. MIT.

IN.npy is a (17, rows, cols) uint8 stack; the caller reverses it for the control read, as with any reader.
OUT.npy is float32 ink probability, (rows, cols). The reader is HerculeX's tile reader (Adam Betka, MIT,
https://github.com/adambetka2/HerculeX, pinned in kit.conf) with Reader v3 weights (MIT, fetched and checked
at setup). Needs KIT_HX (the HerculeX clone), HERCULEX_DATA (where setup put the weights), KIT_V3_WEIGHTS
and KIT_DEVICE (cuda or cpu). tools/read_both.sh and run_example.sh set all four from kit.conf.
"""

import os
import sys

import numpy as np

inp, outp = sys.argv[1:3]
sys.path.insert(0, os.environ["KIT_HX"])
from ink.model.reader_cuda.tile_reader import TileReader  # noqa: E402

st = np.ascontiguousarray(np.load(inp))
if st.ndim != 3 or st.shape[0] != 17 or st.dtype != np.uint8:
    sys.exit(f"read_v3 needs a (17, rows, cols) uint8 stack, got {st.shape} {st.dtype}")
p = np.asarray(TileReader(os.environ["KIT_V3_WEIGHTS"], device=os.environ.get("KIT_DEVICE") or None).read(st))
p = np.clip(np.nan_to_num(p.astype(np.float32)), 0, 1)
np.save(outp, p)
print(
    "read_v3",
    inp,
    "->",
    outp,
    p.shape,
    "max",
    round(float(p.max()), 4),
    "share>=0.5",
    round(float((p >= 0.5).mean()), 4),
)
