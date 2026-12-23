"""Layer cut along any tifxyz grid at a chosen pixel scale (MIT; uses sampler.py, CT names from kit.conf).

Usage: cut_sheet.py <tifxyz dir> <axis.npy> <out.npy> <r0> <c0> <ncells> <F> [layers=24] [ncols=ncells]
Cuts ncells x ncells grid cells from (r0, c0) at F pixels per cell, LAY layers 1 vox apart along the normal
(towards the axis), layer k at offset k - LAY//2. One normal direction per patch (the majority side facing the axis).
"""

import os
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sampler  # noqa: E402
from sampler import Volume, grid_normals, load_grid, patch_points, stack  # noqa: E402

sampler.S3 = os.environ["KIT_S3_CT"]

d, axf, outf = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
r0, c0, nc, F = map(int, sys.argv[4:8])
LAY = int(sys.argv[8]) if len(sys.argv) > 8 else 24
NCOL = int(sys.argv[9]) if len(sys.argv) > 9 else nc
P, valid, _ = load_grid(d)
ax = np.load(axf)
zc = float(np.median(P[..., 2][valid]))
centre = np.array([np.interp(zc, ax[:, 0], ax[:, 1]), np.interp(zc, ax[:, 0], ax[:, 2])], np.float32)
N, share = grid_normals(P, valid, centre, with_share=True)
# Share of cells whose (column x row) normal points towards the axis: run_seed.sh flips its picture above 0.65.
# DIST: median distance of the sheet from the rough axis in xy (voxels), printed by run_seed.sh with a warning.
dist = float(np.median(np.hypot(P[..., 0][valid] - centre[0], P[..., 1][valid] - centre[1])))
(Path(outf).parent / "side.txt").write_text(f"SIDE {share:.4f} DIST {dist:.0f}\n")
print("SIDE", round(share, 4), "DIST", round(dist), flush=True)
V = Volume(os.environ["KIT_SCROLL"], os.environ["KIT_CT_VOLUME"])
out = np.zeros((LAY, nc * F, NCOL * F), np.uint8)
t0 = time.time()
for r in range(r0, r0 + nc, 4):
    nr = min(4, r0 + nc - r)
    x, nn, ok = patch_points(P, N, valid, r, c0, nr, NCOL, F)
    if ok.any():
        out[:, (r - r0) * F : (r - r0 + nr) * F] = stack(V, x, nn, ok, layers=LAY)
    print("rows", r, f"{time.time() - t0:.0f}s", flush=True)
np.save(outf, out)
print("CUT DONE", out.shape, "F", F, flush=True)
