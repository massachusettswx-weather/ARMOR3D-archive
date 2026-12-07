"""Rebuild only the surface-anomaly map inside each day file.

The map needs just the surface level, so it costs two chunk reads per day
instead of the six the full section needs.
"""
import datetime
import gzip
import json
import os
import re
import sys
import time
import numpy as np
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import armor
import armor_daily
import build_site
import extract

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = build_site.DATA          # follows ARMOR3D_SITE
RX = re.compile(r"([0-9]{8}T[0-9]{4}Z)")
LAT_MAP = (498, 818)
LON_MAP = [(2240, 2880), (0, 880)]


def pull_surface(url):
    rf, f, ds = armor.open_var(url, "to")
    try:
        out = np.full((LAT_MAP[1] - LAT_MAP[0], 1520), np.nan, dtype=np.float32)
        xoff = 0
        for cx0, cx1 in LON_MAP:
            blk = ds[0, 0:1, LAT_MAP[0]:LAT_MAP[1], cx0:cx1]
            m = blk[0] == extract.FILL
            v = blk[0].astype(np.float32) * 0.001 + 20.0
            v[m] = np.nan
            out[:, xoff:xoff + (cx1 - cx0)] = v
            xoff += cx1 - cx0
        return out
    finally:
        try:
            f.close()
        except Exception:
            pass


def job(args):
    key, stamp, doy = args
    iso = stamp[:8]
    path = os.path.join(DATA, "day_" + iso + ".bin.gz")
    if not os.path.exists(path):
        return iso, -1
    st = armor_daily.load_static()
    s_clim = armor_daily.interp_monthly(st["surf"], doy)
    surf = pull_surface(extract.key_url(key))
    mrows = np.nanmean((surf - s_clim).reshape(80, 4, 380, 4), axis=(1, 3))
    rec = build_site.load_day(iso)
    rec["map"] = armor_daily.quantise(mrows)
    tmp = path + ".tmp"
    with gzip.open(tmp, "wb", compresslevel=6) as fh:
        fh.write(armor_daily.pack_day(rec))
    os.replace(tmp, path)
    return iso, 1


def main():
    keys = json.load(open(os.path.join(ROOT, "data", "keys_nrt.json")))
    jobs = []
    for k in keys:
        m = RX.search(os.path.basename(k))
        if not m:
            continue
        stamp = m.group(1)
        dt = datetime.datetime.strptime(stamp[:8], "%Y%m%d")
        jobs.append((k, stamp, dt.timetuple().tm_yday))
    jobs.sort(key=lambda t: t[1])
    t0 = time.time()
    done = 0
    log = open(os.path.join(ROOT, "data", "maps_progress.log"), "a")
    log.write("START %s %d\n" % (time.ctime(), len(jobs)))
    log.flush()
    with Pool(4) as pool:
        for iso, st in pool.imap_unordered(job, jobs, chunksize=1):
            done += 1
            if done % 20 == 0:
                log.write("%s %d/%d %.0fs\n" % (iso, done, len(jobs), time.time() - t0))
                log.flush()
    log.write("DONE %d %.0fs\n" % (done, time.time() - t0))
    log.close()
    print("maps rebuilt", done)


if __name__ == "__main__":
    main()
