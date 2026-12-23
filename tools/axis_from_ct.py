"""Rough scroll axis from the public masked CT, for a scroll with no published umbilicus. MIT.

Usage: axis_from_ct.py <masked CT zarr URL> <z_lo> <z_hi> <out.npy>
Reads level 4 (16x coarser) of the masked volume (outside the scroll is 0), one 128-plane chunk row at a
time, and writes rows [z, x, y] (full-resolution voxels): the centroid of the non-zero voxels of every
level-4 plane between z_lo and z_hi. The cut only uses it to point the normals inwards, so a rough centre
inside the innermost turns is enough.
"""

import json
import sys
import urllib.request

import numpy as np

url, z_lo, z_hi, outf = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
L, S = 4, 16
meta = json.load(urllib.request.urlopen(f"{url}/{L}/.zarray", timeout=60))
assert meta["compressor"] is None and meta["dtype"] == "|u1", meta
shape, ch = meta["shape"], meta["chunks"]
rows = []
for cz in range(z_lo // S // ch[0], z_hi // S // ch[0] + 1):
    blk = np.zeros((ch[0], shape[1], shape[2]), np.uint8)
    for cy in range(-(-shape[1] // ch[1])):
        for cx in range(-(-shape[2] // ch[2])):
            try:
                b = urllib.request.urlopen(f"{url}/{L}/{cz}/{cy}/{cx}", timeout=60).read()
            except urllib.error.HTTPError as e:
                if e.code in (403, 404):  # an absent chunk is all fill (0)
                    continue
                raise
            a = np.frombuffer(b, np.uint8).reshape(ch)
            y0, x0 = cy * ch[1], cx * ch[2]
            ny, nx = min(ch[1], shape[1] - y0), min(ch[2], shape[2] - x0)
            blk[:, y0 : y0 + ny, x0 : x0 + nx] = a[:, :ny, :nx]
    for k in range(ch[0]):
        z = (cz * ch[0] + k) * S
        if not (z_lo <= z <= z_hi):
            continue
        yy, xx = np.nonzero(blk[k])
        if len(xx) > 100:
            rows.append([z, xx.mean() * S, yy.mean() * S])
if not rows:
    sys.exit(f"no CT found between z {z_lo} and {z_hi}")
ax = np.array(rows, np.float64)
np.save(outf, ax)
print("AXIS", ax.shape, "first", ax[0].round(1).tolist(), "last", ax[-1].round(1).tolist())
