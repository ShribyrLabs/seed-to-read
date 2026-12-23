"""Two-read pictures (MIT): real (b) over reversed (a) reads of either reader at full size,
one fixed scale for every picture (read 0 = black, 1 = white).

Usage: pics_trace.py READ_DIR OUT_PNG [scale=1]. Also prints mean ink of each and the share above 0.5.
"""

import sys

import numpy as np
from PIL import Image

d, out = sys.argv[1], sys.argv[2]
s = int(sys.argv[3]) if len(sys.argv) > 3 else 1
b = np.load(f"{d}/p_b.npy").astype(np.float32).squeeze()
a = np.load(f"{d}/p_a.npy").astype(np.float32).squeeze()
while b.ndim > 2:
    b, a = b.max(0), a.max(0)
lo, hi = 0.0, 1.0  # fixed: no per-picture stretch


def img(x):
    return np.clip((x - lo) / (hi - lo + 1e-6) * 255, 0, 255).astype(np.uint8)


H, W = b.shape
im = Image.fromarray(np.vstack([img(b), np.full((30, W), 128, np.uint8), img(a)]))
if s > 1:
    im = im.resize((W // s, (2 * H + 30) // s), Image.LANCZOS)
im.save(out)
# Share above a fixed 0.5, not above a pooled percentile (that pair always sums to 0.10). Brightness is
# not evidence of ink; judge arrangement against real-order blank spots.
print(
    "shape",
    b.shape,
    "mean b",
    round(float(b.mean()), 4),
    "mean a",
    round(float(a.mean()), 4),
    "frac>0.5 b",
    round(float((b > 0.5).mean()), 4),
    "a",
    round(float((a > 0.5).mean()), 4),
    "png",
    im.size,
)
