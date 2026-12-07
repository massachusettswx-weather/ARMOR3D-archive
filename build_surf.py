"""Surface climatology for the map inset: Nov and Dec, 1993-2020."""
import json
import os
import sys
import time
import numpy as np
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract

ROOT = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(ROOT, "data", "surf_parts")
LOG = os.path.join(ROOT, "data", "surf_progress.log")
LAT0, LAT1 = 417, 899          # -30.0625 .. 30.0625 N
MONTHS = (11, 12)


def job(args):
    key, stamp = args
    out = os.path.join(PARTS, stamp + ".npy")
    if os.path.exists(out):
        return stamp, -1
    url = extract.key_url(key)
    vals, lat, lon, nb = extract.window(url, level=0, lat0=LAT0, lat1=LAT1)
    raw = np.round((vals - 20.0) / 0.001).astype(np.int16)
    np.save(out, raw)
    return stamp, nb


def main():
    os.makedirs(PARTS, exist_ok=True)
    keys = json.load(open(os.path.join(ROOT, "data", "keys_clim.json")))
    import re
    rx = re.compile(r"([0-9]{8}T[0-9]{4}Z)")
    jobs = []
    for k in keys:
        stamp = rx.search(os.path.basename(k)).group(1)
        if int(stamp[4:6]) in MONTHS:
            jobs.append((k, stamp))
    jobs.sort()
    t0 = time.time()
    done = 0
    with open(LOG, "a") as log:
        log.write("START %d jobs\n" % len(jobs))
        with Pool(8) as pool:
            for stamp, nb in pool.imap_unordered(job, jobs, chunksize=1):
                done += 1
                log.write("%s %d/%d %.1fs nb=%s\n" % (stamp, done, len(jobs),
                                                      time.time() - t0, nb))
                log.flush()
        log.write("DONE %d %.1fs\n" % (done, time.time() - t0))
    acc = {}
    cnt = {}
    for k in keys:
        stamp = rx.search(os.path.basename(k)).group(1)
        if int(stamp[4:6]) not in MONTHS:
            continue
        m = int(stamp[4:6]) - 1
        raw = np.load(os.path.join(PARTS, stamp + ".npy"))
        vals = raw.astype(np.float32) * 0.001 + 20.0
        good = ~np.isnan(vals)
        a = acc.setdefault(m, np.zeros(vals.shape, dtype=np.float64))
        c = cnt.setdefault(m, np.zeros(vals.shape, dtype=np.float32))
        a += np.where(good, vals, 0.0)
        c += good
    clim = np.full((2, list(acc.values())[0].shape[0], list(acc.values())[0].shape[1]),
                   np.nan, dtype=np.float32)
    for m, a in acc.items():
        clim[m] = np.where(cnt[m] > 0, a / np.maximum(cnt[m], 1), np.nan).astype(np.float32)
    np.savez_compressed(os.path.join(ROOT, "data", "clim_surf.npz"), clim=clim)
    print("surface climatology saved", clim.shape)


if __name__ == "__main__":
    main()
