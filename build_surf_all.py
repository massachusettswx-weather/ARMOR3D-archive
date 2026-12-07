"""Pull the surface field for every calendar month 1993-2020 (tropics)."""
import json
import os
import re
import sys
import time
import numpy as np
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import armor
import extract

ROOT = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(ROOT, "data", "surf12_parts")
LAT = (498, 818)                       # -20 .. +20 N
LON = [(2240, 2880), (0, 880)]         # 100E-180, 180W-70W
RX = re.compile(r"([0-9]{8}T[0-9]{4}Z)")


def job(args):
    key, stamp = args
    out = os.path.join(PARTS, stamp + ".npy")
    if os.path.exists(out):
        return stamp, -1
    url = extract.key_url(key)
    rf, f, ds = armor.open_var(url, "to")
    try:
        blk = ds[0, 0:1, LAT[0]:LAT[1], LON[0][0]:LON[0][1]]
        m = blk[0] == extract.FILL
        v = blk[0].astype(np.float32) * 0.001 + 20.0
        v[m] = np.nan
        a = v
        blk = ds[0, 0:1, LAT[0]:LAT[1], LON[1][0]:LON[1][1]]
        m = blk[0] == extract.FILL
        v = blk[0].astype(np.float32) * 0.001 + 20.0
        v[m] = np.nan
        vals = np.concatenate([a, v], axis=1)
        raw = np.round((vals - 20.0) / 0.001).astype(np.int16)
        np.save(out, raw)
        return stamp, 1
    finally:
        try:
            f.close()
        except Exception:
            pass


def main():
    os.makedirs(PARTS, exist_ok=True)
    keys = json.load(open(os.path.join(ROOT, "data", "keys_clim.json")))
    jobs = sorted(((k, RX.search(os.path.basename(k)).group(1)) for k in keys),
                  key=lambda t: t[1])
    t0 = time.time()
    done = 0
    log = open(os.path.join(ROOT, "data", "surf12_progress.log"), "a")
    with Pool(8) as pool:
        for stamp, st in pool.imap_unordered(job, jobs, chunksize=1):
            done += 1
            if done % 20 == 0:
                log.write("%s %d/%d %.0fs\n" % (stamp, done, len(jobs), time.time() - t0))
                log.flush()
    log.write("DONE %d %.0fs\n" % (done, time.time() - t0))
    log.close()

    # combine with a land-aware repair
    daily = np.load(os.path.join(ROOT, "data", "surf_daily_20261130.npz"))
    dv = daily["vals"][LAT[0] - 417:LAT[1] - 417, :]
    land = np.isnan(dv)
    land = np.concatenate([land[:, 2240:2880], land[:, 0:880]], axis=1)

    acc = {}
    cnt = {}
    nyears = np.zeros(12, dtype=np.int32)
    for k in keys:
        stamp = RX.search(os.path.basename(k)).group(1)
        m = int(stamp[4:6]) - 1
        raw = np.load(os.path.join(PARTS, stamp + ".npy")).astype(np.float32)
        vals = raw * 0.001 + 20.0
        vals[(raw == 0) & land] = np.nan
        good = ~np.isnan(vals)
        a = acc.setdefault(m, np.zeros(vals.shape, dtype=np.float64))
        c = cnt.setdefault(m, np.zeros(vals.shape, dtype=np.float32))
        a += np.where(good, vals, 0.0)
        c += good
        nyears[m] = max(nyears[m], int(c.max()))
    clim = np.full((12,) + next(iter(acc.values())).shape, np.nan, dtype=np.float32)
    for m, a in acc.items():
        clim[m] = np.where(cnt[m] > 0, a / np.maximum(cnt[m], 1), np.nan).astype(np.float32)
    np.savez_compressed(os.path.join(ROOT, "data", "clim_surf12.npz"),
                        clim=clim, nyears=nyears)
    print("surface climatology (12 months) saved", clim.shape, nyears)


if __name__ == "__main__":
    main()
