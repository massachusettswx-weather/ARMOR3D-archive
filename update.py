"""Daily update: pull any ARMOR3D NRT days that are not in the site yet."""
import datetime
import json
import os
import re
import sys
import time
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site
import extract
import keys as keymod

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "site", "data")
RX = re.compile(r"([0-9]{8}T[0-9]{4}Z)")


def nrt_days():
    """Every NRT daily file the store currently holds."""
    idx = keymod.index(extract.armor.NRT_D if hasattr(extract, "armor") else
                       __import__("armor").NRT_D, [2024, 2025, 2026, 2027])
    out = []
    for k, url in idx.items():
        m = RX.search(os.path.basename(k))
        if not m:
            continue
        stamp = m.group(1)
        dt = datetime.datetime.strptime(stamp[:8], "%Y%m%d")
        out.append((url, stamp, dt.timetuple().tm_yday))
    out.sort(key=lambda t: t[1])
    return out


def main():
    have = set(f[4:12] for f in os.listdir(DATA) if f.startswith("day_"))
    days = nrt_days()
    todo = [(u, s, d) for u, s, d in days if s[:8] not in have]
    print("archive has %d days, store offers %d, %d new"
          % (len(have), len(days), len(todo)))
    if todo:
        t0 = time.time()
        with Pool(6) as pool:
            for i, (iso, st) in enumerate(pool.imap_unordered(build_site.job, todo,
                                                                chunksize=1)):
                if st == 1:
                    print("  + %s (%.0fs)" % (iso, time.time() - t0))
    man = build_site.write_manifest()
    print("manifest: %d days, latest %s, updated %s"
          % (len(man["days"]), man["latest"], man["updated"]))


if __name__ == "__main__":
    main()
