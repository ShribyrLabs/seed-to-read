#!/bin/bash
# setup.sh: builds and fetches everything run_example.sh and run_seed.sh need, under WORK (see kit.conf). MIT.
# Needs Linux (tested Ubuntu 24.04), git and curl to start; then cmake >= 3.28, ninja, gcc/g++, gfortran, python3 with
# venv and villa's build packages (sudo once; the line is printed after the clone). README.txt gives the measured time.
# The default reader (READER=v3) is MIT throughout: HerculeX's tile reader and the Reader v3 weights, fetched here.
# READER=studio fetches Studio instead, whose weights are another author's, CC BY-NC 4.0 (non-commercial).
set -Eeuo pipefail   # -E: the stop message below also fires inside get()
KIT=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=kit.conf
source "$KIT/kit.conf"
say() { echo "[setup $(date -u +%H:%M:%SZ)] $*"; }
case $WORK in *[[:space:]]*)
  echo "WORK has a space in it ($WORK): villa's build stops on that. Put the kit, or WORK, in a folder without spaces."
  exit 1 ;;
esac
trap '[ "$BASHPID" = "$$" ] && echo "setup.sh stopped (line $LINENO). If the network dropped, run ./setup.sh again: it redoes any step that did not finish."' ERR
# get URL FILE: download to FILE.part and move it into place only when complete, so a cut download is redone.
get() { [ -f "$2" ] && return 0; curl -fsSL -o "$2.part" "$1"; mv "$2.part" "$2"; }

say "0/7 tools"
# Only git, curl and sha256sum are needed before the clone; the build tools are checked after it,
# because the package script that installs them is inside the villa clone.
miss=()
for t in git curl sha256sum; do command -v "$t" >/dev/null || miss+=("$t"); done
if ((${#miss[@]})); then
  echo "missing: ${miss[*]}  (on Debian/Ubuntu: sudo apt-get install git curl coreutils)"
  exit 1
fi
mkdir -p "$SRC" "$WORK/weights" "$WORK/data" "$CFG" "$CACHE"
NEED_GB=25   # the build, the venv, the reader and the streamed slices; README.txt gives the measured size
free_gb=$(df -P -BG "$WORK" | awk 'NR == 2 {sub("G", "", $4); print $4}')
if [ "$free_gb" -lt "$NEED_GB" ]; then echo "only $free_gb GB free under $WORK; the kit needs about $NEED_GB GB"; exit 1; fi

say "1/7 villa at $VILLA_COMMIT"
# Fetch unless the clone is complete at the pinned commit (a cut fetch leaves a .git with no HEAD).
if [ "$(git -C "$SRC/villa" rev-parse -q --verify HEAD 2>/dev/null || true)" != "$VILLA_COMMIT" ]; then
  git init -q "$SRC/villa"
  git -C "$SRC/villa" fetch -q --depth 1 "$VILLA_REPO" "$VILLA_COMMIT"
  git -C "$SRC/villa" checkout -q FETCH_HEAD
fi
test "$(git -C "$SRC/villa" rev-parse HEAD)" = "$VILLA_COMMIT"
DEPS="sudo $SRC/villa/volume-cartographer/scripts/install_build_deps.sh minimal-build"
miss=()
for t in cmake ninja gcc g++ gfortran python3; do command -v "$t" >/dev/null || miss+=("$t"); done
if ((${#miss[@]})); then
  echo "missing: ${miss[*]}"
  echo "Run villa's own package script once (Debian/Ubuntu), then run setup.sh again:"
  echo "  $DEPS"
  echo "  sudo apt-get install gfortran python3-venv"
  exit 1
fi
cv=$(cmake --version | head -1 | awk '{print $3}')
if [ "$cv" != 3.28 ] && printf '%s\n3.28\n' "$cv" | sort -V -C; then echo "cmake $cv is older than 3.28"; exit 1; fi
python3 -c "import venv, ensurepip" || { echo "python3 venv missing: sudo apt-get install python3-venv"; exit 1; }
echo "If the configure below fails on a missing package, run once: $DEPS"

say "2/7 build vc_grow_seg_from_seed (CPU only; the CUDA reader is off, as in the tested build)"
if [ ! -x "$BIN/vc_grow_seg_from_seed" ]; then
  cmake -S "$SRC/villa/volume-cartographer" -B "$BUILD" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DVC_BUILD_APPS=ON -DVC_BUILD_FLATBOI=OFF -DVC_BUILD_PYTHON=OFF -DVC_TESTING=OFF \
    -DVC_READER_ENABLE_CUDA=OFF > "$WORK/build_configure.log" 2>&1 || { tail -30 "$WORK/build_configure.log"; exit 1; }
  cmake --build "$BUILD" --target vc_grow_seg_from_seed -j "$JOBS" > "$WORK/build.log" 2>&1 || { tail -30 "$WORK/build.log"; exit 1; }
fi
test -x "$BIN/vc_grow_seg_from_seed"

say "3/7 python venv"
# The marker is written only after every install finished, so a cut install is redone on the next run.
if [ ! -f "$VENV/.kit_installed" ]; then
  [ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q --upgrade pip
  # shellcheck disable=SC2086
  "$VENV/bin/pip" install -q -c "$KIT/requirements.lock" --extra-index-url "$TORCH_INDEX" $PY_PINS
  touch "$VENV/.kit_installed"
fi
if [ "$READER" = v3 ] && ! "$VENV/bin/python" -c "import torchvision, timm, zarr, aiohttp" 2>/dev/null; then
  # shellcheck disable=SC2086
  "$VENV/bin/pip" install -q --no-deps -c "$KIT/requirements.lock" --extra-index-url "$TORCH_INDEX" $V3_PINS
fi
"$VENV/bin/python" -c "import sys, torch, numpy, scipy, tifffile, requests, PIL, safetensors; ok = torch.cuda.is_available()
print('torch', torch.__version__, 'cuda', ok)
sys.exit(0 if ok or sys.argv[1] == 'cpu' else 'torch sees no CUDA card (driver too old for cu130?); set DEVICE=cpu to go on (slower)')" "$DEVICE"

if [ "$READER" = v3 ]; then
  say "4/7 reader: HerculeX (MIT) at $HX_COMMIT; it fetches Reader v3 (MIT) and villa's ink code, and checks them"
  if [ "$(git -C "$HX" rev-parse -q --verify HEAD 2>/dev/null || true)" != "$HX_COMMIT" ]; then
    git init -q "$HX"
    git -C "$HX" fetch -q --depth 1 "$HX_REPO" "$HX_COMMIT"
    git -C "$HX" checkout -q FETCH_HEAD
  fi
  test "$(git -C "$HX" rev-parse HEAD)" = "$HX_COMMIT"
  # HerculeX fetches villa's ink code and the ink_9um checkpoint only when the path is missing, so a fetch cut half way
  # would stay broken. A half-done one is moved aside (nothing is deleted) and fetched again by the build below.
  aside() { local to; to="$1.cut-$(date -u +%Y%m%dT%H%M%SZ)"; mv -T "$1" "$to"; say "half-done fetch moved aside to $to (delete it when you like)"; }
  if [ -e "$HX_INK_CODE" ] && [ "$(git -C "$HX_INK_CODE" rev-parse -q --verify HEAD 2>/dev/null || true)" != "$HX_INK_COMMIT" ]; then
    aside "$HX_INK_CODE"
  fi
  if [ -e "$HX_CKPT" ] && [ "$(sha256sum < "$HX_CKPT" | cut -c1-64)" != "$HX_CKPT_SHA256" ]; then
    aside "$HX_CKPT"
  fi
  # fetch() checks Reader v3's sha256; building the reader once fetches villa's ink code at HerculeX's pinned commit
  # and its checkpoint (digest checked), and compiles HerculeX's small C kernels.
  (cd "$WORK" && HERCULEX_DATA=$HX_DATA "$VENV/bin/python" -I -c "
import sys; sys.path.insert(0, sys.argv[1])
from ink.model import weights
from ink.model.reader_cuda.tile_reader import TileReader
w = weights.fetch(); assert str(w) == sys.argv[2], (w, sys.argv[2])
TileReader(sys.argv[2], device='cpu'); print('Reader v3 builds')" "$HX" "$V3_WEIGHTS")
  echo "$V3_SRC_SHA256  $V3_SRC" | sha256sum -c -          # the kit's own check of the download
  echo "$V3_WEIGHTS_SHA256  $V3_WEIGHTS" | sha256sum -c -  # and of the file the reader loads
else
say "4/7 reader: Studio code (MIT) at $STUDIO_COMMIT and weights (CC BY-NC 4.0, non-commercial)"
if [ ! -f "$STUDIO/hf/inference.py" ]; then
  mkdir -p "$STUDIO.part"   # the tarball's top folder is dropped, so the one folder kept lands here by name
  curl -fsSL "$STUDIO_TARBALL" | tar -xz -C "$STUDIO.part" --strip-components=1 --wildcards '*/studio-multiscroll-cpt-20261023'
  mv "$STUDIO.part/studio-multiscroll-cpt-20261023" "$STUDIO"
  rmdir "$STUDIO.part"
fi
get "$WEIGHTS_URL" "$WEIGHTS"
echo "$WEIGHTS_SHA256  $WEIGHTS" | sha256sum -c -
fi

say "5/7 axis file: a rough PHerc1447 scroll axis made from its masked CT (it has no public umbilicus)"
# shellcheck disable=SC2086
"$VENV/bin/python" -I -B "$KIT/tools/axis_from_ct.py" "$S3_CT/$SCROLL/volumes/$CT_VOLUME" $AXIS_Z "$AXIS"

say "6/7 streamed normal grids (villa fetches only the chunks it touches, not the whole folder)"
mkdir -p "$GRIDS"
printf '{"url": "%s"}\n' "$S3/$SURFACE.normal-grids" > "$GRIDS/normal-grids-remote.json"
printf '{"version": 1, "root": "%s"}\n' "$CACHE" > "$CFG/cache.json"
say "7/7 the published answer for the example: segment w058 (mesh) and its reader-v4 ink image"
mkdir -p "$KNOWN"
for f in meta.json x.tif y.tif z.tif; do
  get "$S3_CT/$KNOWN_URL/$f" "$KNOWN/$f"
done
(cd "$KNOWN" && echo "$KNOWN_SHA256" | sed 's/ /  /' | sha256sum -c -)
get "$S3_CT/$INK_URL" "$INK"
echo "$INK_SHA256  $INK" | sha256sum -c -
say "setup done; now run: $KIT/run_example.sh"
say "your own seed: $VENV/bin/python $KIT/tools/list_inputs.py lists the scrolls that have the inputs, then $KIT/run_seed.sh <scroll> x y z (see README.txt for its limits)"
