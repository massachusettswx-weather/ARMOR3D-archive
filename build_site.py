"""Build the site's data files: static.bin, day_*.bin.gz, hovmol.bin, manifest.json."""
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
import extract

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("ARMOR3D_SITE", os.path.join(ROOT, "site"))
DATA = os.path.join(SITE, "data")
KEYS = os.path.join(ROOT, "data", "keys_nrt.json")
RX = re.compile(r"([0-9]{8}T[0-9]{4}Z)")

LAT_SEC = (618, 698)
LAT_MAP = (498, 818)
LON_MAP0, LON_MAP1 = 2240, 2880


def static_bin():
    depth = np.arange(37, dtype=np.float32)  # placeholder, replaced below
    lat = np.arange(LAT_MAP[1] - LAT_MAP[0], dtype=np.float64)
    import armor as _a
    return None


def write_static():
    """depth / section lons / map lats / map lons."""
    st = armor_daily.load_static()
    nlev = st["band"].shape[1]
    nlon = st["band"].shape[2]
    # section display longitudes: 120.0625E .. 280.0625 (continuous)
    lons = (120.0625 + 0.125 * np.arange(nlon)).astype(np.float32)
    lat = -82.1875 + 0.125 * np.arange(1378)
    map_lats = lat[LAT_MAP[0]:LAT_MAP[1]:4].astype(np.float32)
    map_lons = (100.0625 + 0.5 * np.arange(380)).astype(np.float32)
    out = bytearray()
    out += np.array([nlev, nlon, len(map_lats), len(map_lons)], dtype="<u4").tobytes()
    depth = np.array([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 80, 90,
                      100, 125, 150, 175, 200, 225, 250, 275, 300, 350, 400, 450, 500,
                      550, 600, 700, 800, 900, 1000, 1100], dtype=np.float32)
    out += depth.tobytes()
    out += lons.tobytes()
    out += map_lats.tobytes()
    out += map_lons.tobytes()
    with open(os.path.join(DATA, "static.bin"), "wb") as fh:
        fh.write(bytes(out))
    return nlev, nlon


def job(args):
    key, stamp, doy = args
    iso = stamp[:8]
    path = os.path.join(DATA, "day_" + iso + ".bin.gz")
    if os.path.exists(path):
        return iso, -1
    rec = armor_daily.build_record(extract.key_url(key), doy)
    armor_daily.write_day(iso, rec)
    # keep the band profile for the Hovmöller (not published)
    band = rec["band"].astype(np.uint8)
    os.makedirs(os.path.join(ROOT, "data", "bands"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "bands", "band_" + iso + ".bin"), "wb") as fh:
        fh.write(band.tobytes())
    return iso, 1


def all_days():
    keys = json.load(open(KEYS))
    out = []
    for k in keys:
        m = RX.search(os.path.basename(k))
        if not m:
            continue
        stamp = m.group(1)
        dt = datetime.datetime.strptime(stamp[:8], "%Y%m%d")
        out.append((k, stamp, dt.timetuple().tm_yday))
    out.sort(key=lambda t: t[1])
    return out


def write_manifest():
    days = sorted(f[4:12] for f in os.listdir(DATA)
                  if f.startswith("day_") and f.endswith(".bin.gz"))
    bands = {}
    banddir = os.path.join(ROOT, "data", "bands")
    for iso in days:
        p = os.path.join(banddir, "band_" + iso + ".bin")
        if os.path.exists(p):
            bands[iso] = np.fromfile(p, dtype=np.uint8)
    nlev = 37
    for iso in days:
        if iso in bands:
            nlev = bands[iso].size
            break
    hov = np.zeros((len(days), nlev), dtype=np.uint8)
    hov[:] = 255
    for i, iso in enumerate(days):
        if iso in bands:
            hov[i] = bands[iso]
    with open(os.path.join(DATA, "hovmol.bin"), "wb") as fh:
        fh.write(np.array(len(days), dtype="<u4").tobytes())
        fh.write(hov.tobytes())

    latest = days[-1] if days else None
    maxs = mins = ""
    if latest:
        rec = load_day(latest)
        vals = (rec["sec"].astype(np.float32) / 254.0 * (armor_daily.AMAX - armor_daily.AMIN)
                + armor_daily.AMIN)
        maxs = "%+.1f °C" % np.nanmax(vals)
        mins = "%+.1f °C" % np.nanmin(vals)
    manifest = {
        "days": days,
        "latest": latest,
        "updated": datetime.datetime.utcnow().strftime("%d %b %Y %H:%M UTC"),
        "baseline": "1993-2020 ARMOR3D monthly climatology",
        "latest_max": maxs,
        "latest_min": mins,
        "source": ("Copernicus Marine Service, ARMOR3D (CLS), "
                   "MULTIOBS_GLO_PHY_TSUV_3D_MYNRT_015_012 (DOI 10.48670/moi-00052)"),
    }
    with open(os.path.join(DATA, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    return manifest


def load_day(iso):
    import struct
    with gzip.open(os.path.join(DATA, "day_" + iso + ".bin.gz"), "rb") as fh:
        buf = fh.read()
    dv = np.frombuffer(buf, dtype="<u4", count=4)
    nlev, nlon, nrow, ncol = [int(v) for v in dv]
    p = 16
    sec = np.frombuffer(buf, dtype=np.uint8, count=nlev * nlon, offset=p)
    p += nlev * nlon
    iso1 = np.frombuffer(buf, dtype=np.uint8, count=nlon, offset=p)
    p += nlon
    iso2 = np.frombuffer(buf, dtype=np.uint8, count=nlon, offset=p)
    p += nlon
    mp = np.frombuffer(buf, dtype=np.uint8, count=nrow * ncol, offset=p)
    return {"sec": sec, "iso": iso1, "isoc": iso2, "map": mp}


def main():
    os.makedirs(DATA, exist_ok=True)
    t0 = time.time()
    jobs = all_days()
    print("days available:", len(jobs))
    write_static()
    done = 0
    log = open(os.path.join(ROOT, "data", "site_progress.log"), "a")
    log.write("START %s %d days\n" % (time.ctime(), len(jobs)))
    log.flush()
    with Pool(4) as pool:
        for iso, st in pool.imap_unordered(job, jobs, chunksize=1):
            done += 1
            if done % 10 == 0:
                log.write("%s %d/%d %.0fs\n" % (iso, done, len(jobs), time.time() - t0))
                log.flush()
    log.write("DONE %d %.0fs\n" % (done, time.time() - t0))
    log.close()
    man = write_manifest()
    print("built", len(man["days"]), "days, latest", man["latest"])


if __name__ == "__main__":
    main()
