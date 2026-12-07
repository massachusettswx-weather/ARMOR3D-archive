"""Build the 1993-2020 ARMOR3D monthly climatology for the equatorial section."""
import json
import os
import re
import sys
import time
import numpy as np
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract

ROOT = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(ROOT, "data", "clim_parts")
LOG = os.path.join(ROOT, "data", "clim_progress.log")


STAMP_RE = re.compile(r"(\d{8}T\d{4}Z)")


def stamp_of(key):
    m = STAMP_RE.search(os.path.basename(key))
    if not m:
        raise ValueError("no stamp in %s" % key)
    return m.group(1)


def job(args):
    key, stamp = args
    out = os.path.join(PARTS, stamp + ".npy")
    if os.path.exists(out):
        return stamp, -1, os.path.getsize(out)
    url = extract.key_url(key)
    temp, depth, lat, lon, nb = extract.section(url)
    raw = np.round((temp - 20.0) / 0.001).astype(np.int16)
    np.save(out, raw)
    return stamp, nb, os.path.getsize(out)


def main():
    os.makedirs(PARTS, exist_ok=True)
    keys = json.load(open(os.path.join(ROOT, "data", "keys_clim.json")))
    jobs = []
    for k in keys:
        jobs.append((k, stamp_of(k)))
    jobs.sort()
    t0 = time.time()
    done = 0
    with open(LOG, "a") as log:
        log.write("START %d jobs %s\n" % (len(jobs), time.ctime()))
        with Pool(8) as pool:
            for stamp, nb, size in pool.imap_unordered(job, jobs, chunksize=1):
                done += 1
                log.write("%s %d/%d %.1fs nb=%s\n" % (stamp, done, len(jobs),
                                                      time.time() - t0, nb))
                log.flush()
        log.write("DONE %d files %.1fs\n" % (done, time.time() - t0))
    # ---- combine ---------------------------------------------------------
    acc = np.zeros((12, 30, 80, 1280), dtype=np.float64)
    cnt = np.zeros((12, 30, 80, 1280), dtype=np.float32)
    for k in keys:
        raw = np.load(os.path.join(PARTS, stamp_of(k) + ".npy"))
        vals = raw.astype(np.float32) * 0.001 + 20.0
        m = int(stamp[4:6]) - 1
        good = ~np.isnan(vals)
        acc[m] += np.where(good, vals, 0.0)
        cnt[m] += good
    clim = np.where(cnt > 0, acc / np.maximum(cnt, 1), np.nan).astype(np.float32)
    np.savez_compressed(os.path.join(ROOT, "data", "clim_monthly.npz"),
                        clim=clim, cnt=cnt.astype(np.uint8))
    print("climatology saved", clim.shape)


if __name__ == "__main__":
    main()
