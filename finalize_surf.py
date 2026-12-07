"""Combine the Nov/Dec surface parts into a surface climatology (land-aware)."""
import os
import re
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(ROOT, "data", "surf_parts")
RX = re.compile(r"([0-9]{8}T[0-9]{4}Z)")
MONTHS = (10, 11)          # zero-based November, December

daily = np.load(os.path.join(ROOT, "data", "surf_daily_20261130.npz"))
land_daily = np.isnan(daily["vals"])

acc = {}
cnt = {}
nyears = np.zeros(12, dtype=np.int32)
for fn in sorted(f for f in os.listdir(PARTS) if f.endswith(".npy")):
    stamp = RX.search(fn).group(1)
    m = int(stamp[4:6]) - 1
    if m not in MONTHS:
        continue
    m = int(stamp[4:6]) - 1
    raw = np.load(os.path.join(PARTS, fn)).astype(np.float32)
    vals = raw * 0.001 + 20.0
    # a 0 here is either land (the daily field's land mask) or a genuine
    # 20.000 degC cell; the ARMOR3D land mask is static, so the daily says
    # which is which.
    vals[(raw == 0) & land_daily] = np.nan
    good = ~np.isnan(vals)
    a = acc.setdefault(m, np.zeros(vals.shape, dtype=np.float64))
    c = cnt.setdefault(m, np.zeros(vals.shape, dtype=np.float32))
    a += np.where(good, vals, 0.0)
    c += good
    nyears[m] = max(nyears[m], int(c.max()))

clim = np.full((2, list(acc.values())[0].shape[0], list(acc.values())[0].shape[1]),
               np.nan, dtype=np.float32)
for m, a in acc.items():
    clim[MONTHS.index(m)] = np.where(cnt[m] > 0, a / np.maximum(cnt[m], 1), np.nan).astype(np.float32)
np.savez_compressed(os.path.join(ROOT, "data", "clim_surf.npz"),
                    clim=clim, nyears=nyears[list(MONTHS)])
print("surface climatology saved", clim.shape, "years", nyears[list(MONTHS)])
