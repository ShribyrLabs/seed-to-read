"""Area gate: the grown sheet's area (villa's meta.json area_cm2) within PCT % of the known answer. MIT.

Usage: area_check.py <meta.json> <known_cm2> <pct>. Exit 0 on PASS, 1 on FAIL.
"""

import json
import sys
from pathlib import Path

m = json.loads(Path(sys.argv[1]).read_text())
known, pct = float(sys.argv[2]), float(sys.argv[3])
a = float(m["area_cm2"])
dev = 100 * (a - known) / known
ok = abs(dev) <= pct
print(
    f"AREA {a:.6f} cm2 known {known:.6f} dev {dev:+.3f} % gate +-{pct} % -> {'PASS' if ok else 'FAIL'}"
    f" (gens {m.get('max_gen')}, stop {m.get('stop_reason')})"
)
sys.exit(0 if ok else 1)
