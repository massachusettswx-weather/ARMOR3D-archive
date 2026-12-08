"""One ARMOR3D NRT day -> a site-ready record."""
import os
import re
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import armor
import extract

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("ARMOR3D_SITE", os.path.join(ROOT, "site"))
DATA = os.path.join(SITE, "data")

LAT_SEC = (618, 698)
LAT_MAP = (498, 818)
LON_SEC = [(2400, 2880), (0, 800)]
LON_MAP = [(2240, 2880), (0, 880)]
NLEV = 37
AMIN, AMAX = -8.0, 15.0
MAP_STEP = 0.25        # degC: finer than the narrowest colour band
DZ = 5.0              # m: the section's depth grid
ZMAX = 500.0          # m
MONTH_MID = []
_d = 0
for _nd in (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31):
    MONTH_MID.append(_d + _nd / 2.0 + 1.0)
    _d += _nd

_STATIC = {}


def load_static():
    if _STATIC:
        return _STATIC
    z = np.load(os.path.join(DATA, "clim_band.npz"))
    band = z["band"]
    shape = tuple(int(v) for v in z["mask_shape"])
    mask = np.unpackbits(z["mask"], axis=1)[:, :shape[1]].reshape(shape).astype(bool)
    iso = np.load(os.path.join(DATA, "clim_iso.npz"))["iso"]
    codes = np.load(os.path.join(DATA, "clim_surf.npz"))["codes"]
    surf = codes.astype(np.float32) * 0.001 + 20.0
    surf[codes == -32768] = np.nan
    _STATIC.update(band=band, mask=mask, iso=iso, surf=surf)
    return _STATIC


def interp_monthly(arr, doy):
    """(12, ...) monthly values -> the value at a day of year."""
    mid = np.asarray(MONTH_MID, dtype=float)
    n = len(mid)
    d = doy
    if d < mid[0]:
        d, i = doy + 365.0, n - 1
    elif d > mid[-1]:
        d, i = doy - 365.0, n - 1
    else:
        i = min(max(int(np.searchsorted(mid, d) - 1), 0), n - 2)
    j = (i + 1) % n
    span = (mid[j] - mid[i]) % 365.0 or (365.0 - mid[i] + mid[0])
    f = min(max((d - mid[i]) / span, 0.0), 1.0)
    return (1 - f) * arr[i] + f * arr[j]


def quantise(a):
    q = np.round((a - AMIN) / (AMAX - AMIN) * 254.0)
    q = np.clip(q, 0, 254)
    out = np.full(np.shape(a), 255, dtype=np.uint8)
    ok = ~np.isnan(a)
    out[ok] = q[ok].astype(np.uint8)
    return out


def quantise_depth(d):
    q = np.round(np.asarray(d, dtype=np.float32) / 2.0)
    q = np.clip(q, 0, 250)
    out = np.full(np.shape(d), 255, dtype=np.uint8)
    ok = ~np.isnan(d)
    out[ok] = q[ok].astype(np.uint8)
    return out


def pull(url):
    """(sec[nlev,80,1280], smap[320,1520], depth, lat, lon) from one file."""
    rf, f, ds = armor.open_var(url, "to")
    try:
        depth, lat, lon = armor.geo(f)
        sec = np.full((NLEV, LAT_SEC[1] - LAT_SEC[0], 1280), np.nan, dtype=np.float32)
        smap = np.full((LAT_MAP[1] - LAT_MAP[0], 1520), np.nan, dtype=np.float32)
        xoff = 0
        for cx0, cx1 in LON_SEC:
            w0 = cx1 - cx0
            blk = ds[0, 0:13, LAT_MAP[0]:LAT_MAP[1], cx0:cx1]
            m = blk == extract.FILL
            v = blk.astype(np.float32) * 0.001 + 20.0
            v[m] = np.nan
            smap[:, xoff:xoff + w0] = v[0]
            r0 = LAT_SEC[0] - LAT_MAP[0]
            sec[0:13, :, xoff:xoff + w0] = v[:, r0:r0 + 80, :]
            for cz in (1, 2):
                z0 = cz * 13
                z1 = min(z0 + 13, NLEV)
                blk = ds[0, z0:z1, LAT_SEC[0]:LAT_SEC[1], cx0:cx1]
                m = blk == extract.FILL
                v = blk.astype(np.float32) * 0.001 + 20.0
                v[m] = np.nan
                sec[z0:z1, :, xoff:xoff + w0] = v
            xoff += w0
        # the map window is wider than the section window and has its own
        # longitude axis, so the surface is read over LON_MAP separately
        xoff = 0
        for cx0, cx1 in LON_MAP:
            blk = ds[0, 0:1, LAT_MAP[0]:LAT_MAP[1], cx0:cx1]
            m = blk == extract.FILL
            v = blk.astype(np.float32) * 0.001 + 20.0
            v[m] = np.nan
            smap[:, xoff:xoff + (cx1 - cx0)] = v[0]
            xoff += cx1 - cx0
        return sec, smap, depth[:NLEV], lat, lon
    finally:
        try:
            f.close()
        except Exception:
            pass


def build_record(url, doy):
    """One file -> the arrays the site needs."""
    import anom
    st = load_static()
    sec, smap, depth, lat, lon = pull(url)
    w = np.cos(np.deg2rad(lat[LAT_SEC[0]:LAT_SEC[1]]))[:, None]

    band = anom.band_mean_masked(sec, st["mask"], w)
    clim_band = interp_monthly(st["band"], doy)
    anomaly = band - clim_band

    z20 = anom.isotherm_depth_cells(depth, sec, 20.0)
    iso = anom.band_mean_masked(z20, ~np.isnan(z20), w)
    isoc = interp_monthly(st["iso"], doy)

    # The surface map is kept at the source resolution (1/8 deg).  The value
    # is rounded to MAP_STEP, which is finer than the narrowest colour band,
    # so the picture is unchanged but the payload compresses far better.
    s_clim = interp_monthly(st["surf"], doy)
    manom = smap - s_clim
    manom = np.round(manom / MAP_STEP) * MAP_STEP

    # The section is put on a regular 5 m grid from 0 to 500 m, the same
    # treatment the static figure gets: the panel's depth axis is then the
    # real depth of every row.
    znew, A = anom.regular_depth(depth, anomaly, step=DZ, zmax=ZMAX)

    return {
        "sec": quantise(A),
        "iso": quantise_depth(iso),
        "isoc": quantise_depth(isoc),
        "map": quantise(manom),
        "depth": znew,
    }


def pack_day(rec):
    nlev, nlon = rec["sec"].shape
    nrow, ncol = rec["map"].shape
    out = bytearray()
    out += nlev.to_bytes(4, "little")
    out += nlon.to_bytes(4, "little")
    out += nrow.to_bytes(4, "little")
    out += ncol.to_bytes(4, "little")
    out += rec["sec"].tobytes()
    out += rec["iso"].tobytes()
    out += rec["isoc"].tobytes()
    out += rec["map"].tobytes()
    return bytes(out)


def write_day(iso, rec):
    import gzip
    path = os.path.join(DATA, "day_" + iso + ".bin.gz")
    tmp = path + ".tmp"
    with gzip.open(tmp, "wb", compresslevel=6) as fh:
        fh.write(pack_day(rec))
    os.replace(tmp, path)
    return path
