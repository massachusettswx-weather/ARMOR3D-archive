"""Combine the 336 monthly parts into the 1993-2020 climatology (land-aware)."""
import os
import re
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import anom

ROOT = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(ROOT, "data", "clim_parts")
RX = re.compile(r"([0-9]{8}T[0-9]{4}Z)")

files = sorted(f for f in os.listdir(PARTS) if f.endswith(".npy"))
acc = {}
cnt = {}
nyears = np.zeros(12, dtype=np.int32)
for fn in files:
    stamp = RX.search(fn).group(1)
    m = int(stamp[4:6]) - 1
    vals = anom.decode_part(os.path.join(PARTS, fn))
    good = ~np.isnan(vals)
    a = acc.setdefault(m, np.zeros(vals.shape, dtype=np.float64))
    c = cnt.setdefault(m, np.zeros(vals.shape, dtype=np.float32))
    a += np.where(good, vals, 0.0)
    c += good
    nyears[m] = max(nyears[m], int(c.max()))

nlev = next(iter(acc.values())).shape[0]
clim = np.full((12, nlev, 80, 1280), np.nan, dtype=np.float32)
cnts = np.zeros((12, nlev, 80, 1280), dtype=np.float32)
for m, a in acc.items():
    clim[m] = np.where(cnt[m] > 0, a / np.maximum(cnt[m], 1), np.nan).astype(np.float32)
    cnts[m] = cnt[m]
np.savez_compressed(os.path.join(ROOT, "data", "clim_monthly.npz"),
                    clim=clim, cnt=cnts, nyears=nyears)
print("climatology saved", clim.shape, "years per month", nyears)
