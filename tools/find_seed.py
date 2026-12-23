"""find_seed.py: is a seed voxel on the surface prediction? If not, the nearest one that is. MIT.

Usage: find_seed.py SURFACE_ZARR_URL x y z
Reads the one level-0 chunk (192^3, blosc) of the surface prediction that holds the point and prints
  SEED x y z value d
where (x, y, z) is the point itself when it is lit, else the nearest lit voxel in that chunk (d = distance in
voxels). Exits 1 when the chunk has no lit voxel. Seeds are villa's order (x y z); the zarr is z, y, x.
"""

import json
import sys
import urllib.error
import urllib.request

import imagecodecs
import numpy as np


def get(url: str) -> bytes | None:
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return None
        raise


def main() -> int:
    url, x, y, z = sys.argv[1], *map(int, sys.argv[2:5])
    za = json.loads(get(f"{url}/0/.zarray") or b"{}")
    ch = za["chunks"]
    if za.get("dtype") != "|u1" or (za.get("compressor") or {}).get("id") not in (None, "blosc"):
        print("unexpected surface format:", za)
        return 2
    sep = za.get("dimension_separator", ".")
    cz, cy, cx = z // ch[0], y // ch[1], x // ch[2]
    raw = get(f"{url}/0/{sep.join(map(str, (cz, cy, cx)))}")
    if raw is None:
        print(f"SEED none: chunk {cz},{cy},{cx} is empty (fill 0) at {x} {y} {z}")
        return 1
    buf = imagecodecs.blosc_decode(raw) if za.get("compressor") else raw
    a = np.frombuffer(buf, np.uint8).reshape(ch)
    lz, ly, lx = z - cz * ch[0], y - cy * ch[1], x - cx * ch[2]
    if a[lz, ly, lx] > 0:
        print(f"SEED {x} {y} {z} value {a[lz, ly, lx]} d 0")
        return 0
    lit = np.argwhere(a > 0)
    if not len(lit):
        print(f"SEED none: no lit voxel in chunk {cz},{cy},{cx}")
        return 1
    d = np.sqrt(((lit - [lz, ly, lx]) ** 2).sum(1))
    k = int(d.argmin())
    nz, ny, nx = lit[k] + [cz * ch[0], cy * ch[1], cx * ch[2]]
    print(f"SEED {nx} {ny} {nz} value {a[tuple(lit[k])]} d {d[k]:.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
