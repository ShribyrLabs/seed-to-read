"""Layer-stack sampler (MIT): a tifxyz sheet patch -> CT layers along the normal, 1 vx apart.

Grid pixel (i, j) of a patch maps to grid coords (r0 + i/F, c0 + j/F), F = 1/scale, bilinear in xyz and in the
per-vertex normal. Normals are central differences on the coarse grid, oriented once per patch towards the
scroll axis (xy centre of the sheet) by majority. CT is read from the native masked.zarr (zarr v2, 128^3 raw
uint8 chunks) on S3, only the chunks the sample points touch, then sampled trilinearly. With the default 31
layers, layer k sits at offset (k - 15) vx along the normal (the kit's cut asks for 17).
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests
import tifffile
from scipy.ndimage import map_coordinates

S3 = "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"
LAYERS = 31
CH = 128


def load_grid(d: Path):
    P = np.stack([tifffile.imread(d / f"{a}.tif") for a in "xyz"], -1).astype(np.float32)
    valid = (P > 0).all(-1) & np.isfinite(P).all(-1)
    meta = json.loads((d / "meta.json").read_text()) if (d / "meta.json").exists() else {}
    return P, valid, meta


def grid_normals(P, valid, centre_xy, with_share=False):
    """Unit normals at coarse vertices: cross of central (one-sided at holes) differences, towards the axis.

    with_share: also return the share of valid cells whose (column x row) normal points towards the axis
    (0 in w058's published frame; near 1 the grid's row/column order gives a mirror image)."""
    H, W, _ = P.shape
    Q = np.where(valid[..., None], P, np.nan)
    pad = np.pad(Q, ((1, 1), (1, 1), (0, 0)), constant_values=np.nan)
    c = pad[1:-1, 1:-1]
    dr = np.where(
        np.isfinite(pad[2:, 1:-1] - pad[:-2, 1:-1]),
        (pad[2:, 1:-1] - pad[:-2, 1:-1]) / 2,
        np.where(np.isfinite(pad[2:, 1:-1]), pad[2:, 1:-1] - c, c - pad[:-2, 1:-1]),
    )
    dc = np.where(
        np.isfinite(pad[1:-1, 2:] - pad[1:-1, :-2]),
        (pad[1:-1, 2:] - pad[1:-1, :-2]) / 2,
        np.where(np.isfinite(pad[1:-1, 2:]), pad[1:-1, 2:] - c, c - pad[1:-1, :-2]),
    )
    n = np.cross(dc, dr)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    toward = np.concatenate([centre_xy - P[..., :2], np.zeros((H, W, 1), np.float32)], -1)
    # One sign for the whole patch, by majority. Flipping each vertex on its own reverses the layer
    # order inside a patch wherever a crushed sheet faces away from the axis point.
    dot = np.einsum("hwk,hwk->hw", n, toward)
    share = float((dot[valid & np.isfinite(dot)] > 0).mean())
    if (dot[valid & np.isfinite(dot)] < 0).mean() > 0.5:
        n = -n
    return (n.astype(np.float32), share) if with_share else n.astype(np.float32)


def patch_points(P, N, valid, r0, c0, nr, nc, F):
    """xyz (h, w, 3) and unit normals of a patch of nr x nc grid cells at F pixels per cell; ok mask."""
    i = np.arange(nr * F) / F
    j = np.arange(nc * F) / F
    rf, cf = np.meshgrid(r0 + i, c0 + j, indexing="ij")
    r, c = np.floor(rf).astype(int), np.floor(cf).astype(int)
    fr, fc = (rf - r)[..., None], (cf - c)[..., None]
    ok = valid[r, c] & valid[r + 1, c] & valid[r, c + 1] & valid[r + 1, c + 1]

    def bil(A):
        return (
            A[r, c] * (1 - fr) * (1 - fc)
            + A[r + 1, c] * fr * (1 - fc)
            + A[r, c + 1] * (1 - fr) * fc
            + A[r + 1, c + 1] * fr * fc
        )

    x = bil(P)
    n = bil(N)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    ok &= np.isfinite(n).all(-1)
    return x.astype(np.float32), n.astype(np.float32), ok


def cover(zyx_sets, shape) -> set:
    """Every chunk key a trilinear sample of any point in the zyx sets touches, inside the volume. Exact: each point
    keys the chunks of its floor voxel and the voxel +1 on each axis (the 8 voxels order-1 interpolation reads).
    (The old strided rule kept only the far corners of a margin cube and missed chunks once the margin passed a
    chunk, e.g. at stretched hole edges.)"""
    lim = np.array(shape) // CH + (np.array(shape) % CH > 0)
    ids = []
    for zyx in zyx_sets:
        v = np.floor(np.asarray(zyx, np.float64).reshape(-1, 3))
        v = v[np.isfinite(v).all(1)].astype(np.int64)
        for d in np.array(np.meshgrid([0, 1], [0, 1], [0, 1], indexing="ij")).reshape(3, -1).T:
            k = (v + d) // CH
            k = k[((k >= 0) & (k < lim)).all(1)]
            ids.append(np.unique((k[:, 0] * lim[1] + k[:, 1]) * lim[2] + k[:, 2]))
    ids = np.unique(np.concatenate(ids)) if ids else np.zeros(0, np.int64)
    return {(int(i // (lim[1] * lim[2])), int(i // lim[2] % lim[1]), int(i % lim[2])) for i in ids}


class Volume:
    def __init__(self, scroll: str, volume: str):
        self.base = f"{S3}/{scroll}/volumes/{volume}/0"
        meta = requests.get(f"{self.base}/.zarray", timeout=60).json()
        assert meta["compressor"] is None and meta["chunks"] == [CH] * 3 and meta["dtype"] == "|u1", meta
        self.shape = meta["shape"]  # z, y, x
        self.cache: dict = {}
        self.http = requests.Session()
        self.http.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=32))

    def _get(self, key):
        url = f"{self.base}/{key[0]}/{key[1]}/{key[2]}"
        for _ in range(5):
            try:
                r = self.http.get(url, timeout=120)
                if r.status_code in (403, 404):
                    return key, np.zeros((CH,) * 3, np.uint8)
                r.raise_for_status()
                return key, np.frombuffer(r.content, np.uint8).reshape((CH,) * 3)
            except requests.RequestException:
                continue
        raise RuntimeError(f"chunk {url} failed 5 times")

    def load(self, zyx_sets) -> None:
        """Fetch every chunk any of the (M, 3) zyx point sets touches; build one box over them."""
        keys = cover(zyx_sets, self.shape)
        self.keys = keys
        want = [k for k in keys if k not in self.cache]
        with ThreadPoolExecutor(24) as ex:
            for k, a in ex.map(self._get, want):
                self.cache[k] = a
        K = np.array(sorted(keys))
        self.k0 = K.min(0)
        self.box = np.zeros(tuple((K.max(0) + 1 - self.k0) * CH), np.uint8)
        for k in keys:
            o = (np.array(k) - self.k0) * CH
            self.box[o[0] : o[0] + CH, o[1] : o[1] + CH, o[2] : o[2] + CH] = self.cache[k]
        self.cache.clear()

    def at(self, zyx: np.ndarray) -> np.ndarray:
        """Trilinear values at (M, 3) float zyx inside the loaded box; elsewhere 0."""
        probe = np.floor(zyx[::97]).astype(np.int64) // CH
        inside = (probe >= 0).all(1) & (probe < np.array(self.shape) // CH + 1).all(1)
        assert set(map(tuple, probe[inside])) <= self.keys, "a sample point falls in a chunk that was not fetched"
        return map_coordinates(self.box, (zyx - self.k0 * CH).T, order=1, mode="constant", cval=0.0)

    def drop(self):
        self.cache.clear()


def stack(vol: Volume, x, n, ok, layers: int = LAYERS) -> np.ndarray:
    """(layers, h, w) uint8; layer k at offset k - layers//2 vx along n; pixels outside ok are 0."""
    h, w = ok.shape
    out = np.zeros((layers, h, w), np.uint8)
    offs = [k - layers // 2 for k in range(layers)]
    xd, nd = x.astype(np.float64), n.astype(np.float64)
    nd[~ok] = 0  # invalid pixels: keep them finite and in place so they add no far-off chunks
    pts, nn = xd[ok], nd[ok]
    vol.load([(pts + o * nn)[:, ::-1] for o in offs])  # valid points only
    for k, o in enumerate(offs):
        out[k][ok] = np.clip(np.rint(vol.at((pts + o * nn)[:, ::-1])), 0, 255).astype(np.uint8)
    vol.box = None
    return out
