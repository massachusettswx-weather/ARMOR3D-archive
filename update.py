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
DATA = build_site.DATA          # follows ARMOR3D_SITE (the CI writes into docs/)
RX = re.compile(r"([0-9]{8}T[0-9]{4}Z)")


NRT_FAMILY = "cmems_obs-mob_glo_phy_nrt_0.125deg_P1D-m_"
START = "20250101"             # the archive starts here


def nrt_days():
    """Every NRT daily file the store currently holds.

    Walks the published dataset versions newest-first and takes the first one
    that actually carries daily files, so a version bump cannot stall the feed."""
    cands = keymod.versions(NRT_FAMILY)
    if not cands:
        raise IOError("no ARMOR3D NRT dataset directory found")
    for prod in reversed(cands):
        idx = keymod.index(prod, [2024, 2025, 2026, 2027])
        out = []
        for k in idx:
            m = RX.search(os.path.basename(k))
            if not m:
                continue
            stamp = m.group(1)
            if stamp[:8] < START:
                continue
            dt = datetime.datetime.strptime(stamp[:8], "%Y%m%d")
            out.append((k, stamp, dt.timetuple().tm_yday))
        if out:
            print("dataset version %s -> %d daily files" % (prod, len(out)))
            out.sort(key=lambda t: t[1])
            return out
    raise IOError("no daily files in any ARMOR3D NRT dataset version")


def main():
    have = set(f[4:12] for f in os.listdir(DATA) if f.startswith("day_"))
    days = nrt_days()
    todo = [(u, s, d) for u, s, d in days if s[:8] not in have]
    print("archive has %d days, store offers %d, %d new"
          % (len(have), len(days), len(todo)))
    failed = []
    if todo:
        t0 = time.time()
        with Pool(6) as pool:
            for i, (iso, st) in enumerate(pool.imap_unordered(build_site.job, todo,
                                                                chunksize=1)):
                if st == 1:
                    print("  + %s (%.0fs)" % (iso, time.time() - t0))
                elif st == -2:
                    failed.append(iso)
                    print("  ! %s not readable yet, will retry" % iso)
    man = build_site.write_manifest()
    print("manifest: %d days, latest %s, updated %s"
          % (len(man["days"]), man["latest"], man["updated"]))
    if failed:
        print("WARNING: %d day(s) still missing: %s"
              % (len(failed), ", ".join(failed)))


if __name__ == "__main__":
    main()
