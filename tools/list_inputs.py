"""list_inputs.py: which scrolls on the open bucket have what run_seed.sh needs. MIT. Stdlib only.

run_seed.sh needs, for one scan of a scroll:
  - a surface prediction (representations/predictions/surfaces/<stamp>-surface-...zarr) with its
    normal grids (<same name>.normal-grids/metadata.json), and
  - the masked CT of the same stamp (volumes/<stamp>-<vox>um-...-masked.zarr) whose levels 0 and 4 are
    uncompressed uint8 in 128-voxel chunks (what the cut and the CT-made axis read).

Usage:
  list_inputs.py                 one line per scroll: OK or MISSING and why (and a WARNING line under a scan far from 9 um)
  list_inputs.py --scroll NAME   shell lines for run_seed.sh (exit 1 if the scroll lacks an input)
Env: KIT_S3 (listing and surfaces), KIT_S3_CT (the CT); defaults are the public bucket.
"""

import json
import os
import re
import shlex
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

S3 = os.environ.get("KIT_S3", "https://vesuvius-challenge-open-data.s3.amazonaws.com")
S3_CT = os.environ.get("KIT_S3_CT", "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com")
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
SKIP_TOP = {"_test", "_thumbnails", "metadata"}
READER_UM = (8.0, 10.0)  # both readers are made for scans of about 9 um


def size_warning(vox: str) -> str:
    """A plain warning when the scan's voxel size is far from the readers' (empty when it is not)."""
    if READER_UM[0] <= float(vox) <= READER_UM[1]:
        return ""
    return (f"WARNING: this scan is {vox} um; the readers are made for about 9 um scans and the kit cuts "
            "the full-size level, so strokes and layers come out at the wrong scale")


def get(url: str) -> bytes | None:
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return None
        raise


def prefixes(prefix: str) -> list[str]:
    """Sub-folder names directly under prefix (S3 ListObjectsV2 with delimiter)."""
    out, token = [], None
    while True:
        q = {"list-type": "2", "prefix": prefix, "delimiter": "/"}
        if token:
            q["continuation-token"] = token
        root = ET.fromstring(get(f"{S3}/?{urllib.parse.urlencode(q)}") or b"<x/>")
        for p in root.iter(f"{NS}CommonPrefixes"):
            name = p.findtext(f"{NS}Prefix") or ""
            out.append(name[len(prefix) :].rstrip("/"))
        t = root.find(f"{NS}NextContinuationToken")
        if t is None:
            return out
        token = t.text


def raw_level(vol_url: str, level: int) -> tuple[bool, list[int]]:
    b = get(f"{vol_url}/{level}/.zarray")
    if b is None:
        return False, []
    z = json.loads(b)
    ok = z.get("compressor") is None and z.get("chunks") == [128] * 3 and z.get("dtype") == "|u1"
    return ok, z.get("shape", [])


def check(scroll: str) -> dict:
    """Return {'ok': bool, 'why': str, ...values run_seed.sh needs}."""
    surf_dir = f"{scroll}/representations/predictions/surfaces/"
    names = prefixes(surf_dir)
    grids = {n[: -len(".normal-grids")] for n in names if n.endswith(".normal-grids")}
    surfs = sorted(n[: -len(".zarr")] for n in names if n.endswith(".zarr"))
    paired = [s for s in surfs if s in grids]
    if not surfs:
        return {"ok": False, "why": "no surface prediction"}
    if not paired:
        return {"ok": False, "why": f"{len(surfs)} surface prediction(s), none with normal grids"}
    paired.sort(key=lambda s: ("-m7-" not in s, s))  # the m7 surface first, as in the examples
    vols = [v for v in prefixes(f"{scroll}/volumes/") if v.endswith("-masked.zarr")]
    why = []
    for s in paired:
        if get(f"{S3}/{surf_dir}{s}.normal-grids/metadata.json") is None:
            why.append(f"{s}: normal grids without metadata.json")
            continue
        stamp = s.split("-", 1)[0]
        for v in sorted(x for x in vols if x.startswith(stamp + "-")):
            url = f"{S3_CT}/{scroll}/volumes/{v}"
            ok0, shape = raw_level(url, 0)
            ok4, _ = raw_level(url, 4)
            m = re.search(r"-([0-9.]+)um-", v)
            sb = get(f"{S3}/{surf_dir}{s}.zarr/0/.zarray")
            sshape = json.loads(sb).get("shape", []) if sb else []
            if ok0 and ok4 and m and sshape != shape:
                why.append(f"{s}: surface grid {sshape} is not the CT's full-size grid {shape}")
                continue
            if ok0 and ok4 and m:
                return {
                    "ok": True,
                    "why": "",
                    "SCROLL": scroll,
                    "CT_VOLUME": v,
                    "SURFACE": surf_dir + s,
                    "VOXELSIZE": m.group(1),
                    "CT_SHAPE_ZYX": " ".join(map(str, shape)),
                }
            why.append(f"{v}: levels 0/4 not raw uint8 in 128 chunks")
        if not any(x.startswith(stamp + "-") for x in vols):
            why.append(f"{s}: no masked CT with stamp {stamp}")
    return {"ok": False, "why": "; ".join(why) or "no usable pair"}


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--scroll":
        r = check(sys.argv[2])
        if not r["ok"]:
            print(f"MISSING {sys.argv[2]}: {r['why']}", file=sys.stderr)
            return 1
        for k in ("SCROLL", "CT_VOLUME", "SURFACE", "VOXELSIZE", "CT_SHAPE_ZYX"):
            print(f"{k}={shlex.quote(str(r[k]))}")
        if w := size_warning(r["VOXELSIZE"]):
            print(w, file=sys.stderr)
        return 0
    if len(sys.argv) != 1:
        print(__doc__)
        return 2
    scrolls = [p for p in prefixes("") if p not in SKIP_TOP]
    n_ok = n_far = 0
    for sc in scrolls:
        r = check(sc)
        n_ok += r["ok"]
        if r["ok"]:
            w = size_warning(r["VOXELSIZE"])
            far = "  WARNING: far from the readers' 9 um" if w else ""
            print(f"OK       {sc:<14} {r['VOXELSIZE']} um  {r['CT_VOLUME']}  surface {r['SURFACE'].rsplit('/', 1)[1]}{far}")
            if w:
                n_far += 1
                print(f"         {w}")
        else:
            print(f"MISSING  {sc:<14} {r['why']}")
    print(f"{n_ok} of {len(scrolls)} scrolls have every input run_seed.sh needs")
    if n_far:
        print(f"{n_far} of them are scans far from the readers' 9 um (WARNING above): their reads are not to be trusted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
