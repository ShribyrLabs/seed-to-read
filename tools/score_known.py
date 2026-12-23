"""Score a grown sheet and its two reads against a published segment and its published ink image. MIT.

Usage: score_known.py GROWN_TIFXYZ READ_DIR KNOWN_TIFXYZ KNOWN_INK_IMG OUT_PNG TITLE MIN_FIT MAX_MED MARGIN [F]
READ_DIR holds box.txt (r0 c0 of the cut), cut.npy (layers, rows, cols), p_b.npy (real order) and p_a.npy
(reversed control); the cut is F pixels per grid cell (10th argument, else CUT_F from the environment, else
20). Both grids are upsampled 4x. Fit: share of grown samples within 8 vox of the known sheet and
their median distance. Ink match: each known sample within 8 vox of the grown sheet takes the read pixel of its nearest
grown sample (both reads warped into the known sheet's frame); pixel correlation with the published ink image of
b, of a (reversed control), of b against the ink image shifted by a quarter width (shift baseline) and of the raw
CT (mean of the five middle cut layers; CT baseline).
PASS: fit >= MIN_FIT, median <= MAX_MED and corr(b) beats each of corr(a), corr(b shifted) and corr(CT) by MARGIN.
Picture: published ink / b / a, same frame and contrast for b and a. Exit 0 on PASS, 1 on FAIL.
"""

import os
import sys

import numpy as np
import tifffile
from PIL import Image, ImageDraw
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree

UP = 4
F = int(sys.argv[10]) if len(sys.argv) > 10 else int(os.environ.get("CUT_F", "20"))


def grid(d):
    P = np.stack([tifffile.imread(f"{d}/{a}.tif").astype(np.float64) for a in "xyz"], -1)
    P[~(P > 0).all(-1)] = np.nan
    return P


def up(P):
    H, W, _ = P.shape
    rr, cc = np.meshgrid(np.arange(0, H - 1 + 1e-9, 1 / UP), np.arange(0, W - 1 + 1e-9, 1 / UP), indexing="ij")
    Q = np.stack([map_coordinates(P[..., i], [rr, cc], order=1, mode="nearest") for i in range(3)], -1)
    return Q, rr, cc


g, rd, kn, ink, out, title = sys.argv[1:7]
min_fit, max_med, margin = (float(v) for v in sys.argv[7:10])
with open(f"{rd}/box.txt") as fh:
    r0, c0 = (int(v) for v in fh.read().split()[2:5:2])
S, _, _ = up(grid(kn))
okS = np.isfinite(S).all(-1)
C, cr, cc = up(grid(g))
okC = np.isfinite(C).all(-1)
dC, _ = cKDTree(S[okS]).query(C[okC])
fit, med = float((dC < 8).mean()), float(np.median(dC))
dd, ii = cKDTree(C[okC]).query(S[okS])
on = np.zeros(S.shape[:2], bool)
on[okS] = dd < 8
pr = np.full(S.shape[:2], np.nan)
pc = np.full(S.shape[:2], np.nan)
pr[okS], pc[okS] = (cr[okC][ii] - r0) * F, (cc[okC][ii] - c0) * F
B = np.load(f"{rd}/p_b.npy").astype(np.float32).squeeze()
A = np.load(f"{rd}/p_a.npy").astype(np.float32).squeeze()
while B.ndim > 2:
    B, A = B.max(0), A.max(0)
cut = np.load(f"{rd}/cut.npy", mmap_mode="r")
if cut.ndim != 3 or cut.shape[1:] != B.shape:
    sys.exit(f"cut.npy shape {cut.shape} does not match the read {B.shape}")
mid = cut.shape[0] // 2
CT = np.asarray(cut[mid - 2 : mid + 3], np.float32).mean(0)


def warp(img):
    v = np.full(pr.shape, np.nan)
    m = on & (pr >= 0) & (pc >= 0) & (pr < img.shape[0] - 1) & (pc < img.shape[1] - 1)
    v[m] = map_coordinates(img, [pr[m], pc[m]], order=1)
    return v


h, w = S.shape[:2]
rv = np.asarray(Image.open(ink).convert("L").resize((w, h), Image.BILINEAR), np.float32)
rvs = np.roll(rv, w // 4, axis=1)
wb, wa, wct = warp(B), warp(A), warp(CT)
m = np.isfinite(wb) & np.isfinite(wa)


def cor(x, y):
    return float(np.corrcoef(x[m], y[m])[0, 1])


cb, ca, cs, cc = cor(wb, rv), cor(wa, rv), cor(wb, rvs), cor(wct, rv)
ok = fit >= min_fit and med <= max_med and cb > ca + margin and cb > cs + margin and cb > cc + margin
print(
    f"{title}: FIT grown samples within 8 vox of the known sheet {fit:.3f} (gate >= {min_fit}), median {med:.2f} vox "
    f"(gate <= {max_med})"
)
print(
    f"INK MATCH on {m.sum()} samples: corr(b,ink) {cb:.4f}  corr(a,ink) {ca:.4f} (reversed control)  "
    f"corr(b,ink shifted) {cs:.4f} (shift baseline)  corr(CT,ink) {cc:.4f} (CT baseline)  "
    f"margin {margin} -> {'PASS' if ok else 'FAIL'}"
)

ys, xs = np.nonzero(m)
y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
lo, hi = 0.0, 1.0  # fixed: no per-picture stretch


def gray(im, vmin, vmax):
    v = np.clip((np.nan_to_num(im[y0:y1, x0:x1], nan=vmin) - vmin) / max(vmax - vmin, 1e-6), 0, 1)
    return Image.fromarray((255 * v).astype(np.uint8))


panels = [
    ("published ink image on the known sheet", gray(rv, 0, 255)),
    ("grown sheet, read b (real order)", gray(wb, lo, hi)),
    ("grown sheet, read a (reversed control)", gray(wa, lo, hi)),
]
pw, ph, top = x1 - x0, y1 - y0, 18
sheet = Image.new("L", (pw, 3 * (ph + top)), 255)
d = ImageDraw.Draw(sheet)
for k, (t, im) in enumerate(panels):
    d.text((4, k * (ph + top) + 3), f"{title}: {t}", fill=0)
    sheet.paste(im, (0, k * (ph + top) + top))
sheet.save(out)
print("png", out, sheet.size)
sys.exit(0 if ok else 1)
