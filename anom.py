"""Anomalies, band means and isotherm depths for the ARMOR3D section."""
import os
import re
import numpy as np
from scipy.interpolate import PchipInterpolator

ROOT = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(ROOT, "data", "clim_parts")
STAMP_RE = re.compile(r"([0-9]{8}T[0-9]{4}Z)")

DAYS_IN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

# the product's 50 levels; the site and the figure use the first 37 (0-1100 m)
DEPTHS = np.array([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 80, 90,
                    100, 125, 150, 175, 200, 225, 250, 275, 300, 350, 400, 450, 500,
                    550, 600, 700, 800, 900, 1000, 1100], dtype=np.float32)
# The site's section is drawn on a regular 5 m grid from 0 to 500 m, so the
# depth axis on the panel is exact instead of a stretched set of levels.
DEPTHS_FINE = np.arange(0.0, 500.0 + 1e-9, 5.0, dtype=np.float32)
MONTH_MID = []
_d = 0
for _nd in DAYS_IN:
    MONTH_MID.append(_d + _nd / 2.0 + 1.0)
    _d += _nd


def load_daily(path=None):
    if path is None:
        path = os.path.join(ROOT, "data", "daily_20261130.npz")
    z = np.load(path)
    return z["temp"], z["depth"], z["lat"], z["lon"]


def decode_part(path):
    """Decode a saved int16 part.

    The parts are stored as (T - 20) / 0.001, so a NaN (land / below the
    seafloor) cell was cast to 0 and would decode as a fake 20.000 degC.
    A column is land or below the sea floor exactly where the trailing
    levels are 0, so the deepest non-zero level marks the sea floor.
    """
    raw = np.load(path).astype(np.float32)
    nz = raw != 0
    nlev = raw.shape[0]
    any_nz = nz.any(axis=0)
    L = np.where(nz, np.arange(nlev)[:, None, None], -1).max(axis=0)
    deeper = np.arange(nlev)[:, None, None] > L[None, :, :]
    vals = raw * 0.001 + 20.0
    vals[deeper] = np.nan
    vals[:, ~any_nz] = np.nan
    return vals


def load_clim_parts(only=None):
    """Per-calendar-month mean over the available years.

    Returns (clim, cnt, nyears): monthly means, valid-cell counts and the
    number of years behind each calendar month.
    """
    cache = os.path.join(ROOT, "data", "clim_monthly.npz")
    if os.path.exists(cache):
        z = np.load(cache)
        return z["clim"], z["cnt"], z["nyears"]
    acc = {}
    cnt = {}
    for fn in sorted(os.listdir(PARTS)):
        if not fn.endswith(".npy"):
            continue
        stamp = STAMP_RE.search(fn).group(1)
        m = int(stamp[4:6]) - 1
        if only is not None and m not in only:
            continue
        vals = decode_part(os.path.join(PARTS, fn))
        good = ~np.isnan(vals)
        a = acc.setdefault(m, np.zeros(vals.shape, dtype=np.float64))
        c = cnt.setdefault(m, np.zeros(vals.shape, dtype=np.float32))
        a += np.where(good, vals, 0.0)
        c += good
    nlev = next(iter(acc.values())).shape[0]
    clim = np.full((12, nlev, 80, 1280), np.nan, dtype=np.float32)
    cnts = np.zeros((12, nlev, 80, 1280), dtype=np.float32)
    nyears = np.zeros(12, dtype=np.int32)
    for m, a in acc.items():
        clim[m] = np.where(cnt[m] > 0, a / np.maximum(cnt[m], 1), np.nan).astype(np.float32)
        cnts[m] = cnt[m]
        nyears[m] = int(cnt[m].max())
    return clim, cnts, nyears


def ocean_mask(cnts, nyears, frac=0.9):
    """Cells that are ocean in at least frac of the years, in every month."""
    need = np.maximum(1, np.round(frac * np.asarray(nyears, dtype=float)))[:, None, None, None]
    return (cnts >= need).all(axis=0)


def band_mean_masked(field, mask, w):
    """field (..., nlat, nlon) -> (..., nlon) over the masked, cos-lat weighted lats."""
    good = ~np.isnan(field)
    m = (mask & good).astype(np.float32)
    num = np.nansum(np.where(good, field, 0.0) * m * w, axis=-2)
    den = np.nansum(m * w, axis=-2)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = num / den
    return out


def band_mean(field, w=None):
    """field (..., nlat, nlon) -> (..., nlon), cos-lat weighted."""
    if w is None:
        lat = np.linspace(-5.0, 5.0, field.shape[-2])
        w = np.cos(np.deg2rad(lat))[:, None]
    num = np.nansum(field * w, axis=-2)
    den = np.nansum(np.where(np.isnan(field), 0.0, 1.0) * w, axis=-2)
    return num / den


def regular_depth(depth, field, step=5.0, zmax=500.0):
    """Interpolate (nlev, ...) onto a regular 0..zmax m grid."""
    znew = np.arange(0.0, zmax + 1e-9, step)
    out = np.empty((len(znew),) + field.shape[1:], dtype=np.float32)
    for j in range(field.shape[1]):
        f = PchipInterpolator(depth, field[:, j], extrapolate=False)
        out[:, j] = f(znew)
    return znew, out


def clim_for_doy(clim, doy):
    """Monthly means -> the value at a day of year (linear between month mids)."""
    mid = np.asarray(MONTH_MID, dtype=float)
    n = len(mid)
    d = doy
    if d < mid[0]:
        d = doy + 365.0
        i = n - 1
    elif d > mid[-1]:
        d = doy - 365.0
        i = n - 1
    else:
        i = int(np.searchsorted(mid, d) - 1)
        i = min(max(i, 0), n - 2)
    j = (i + 1) % n
    span = (mid[j] - mid[i]) % 365.0 or (365.0 - mid[i] + mid[0])
    frac = (d - mid[i]) / span
    frac = min(max(frac, 0.0), 1.0)
    return ((1.0 - frac) * clim[i] + frac * clim[j]).astype(np.float32)


def isotherm_depth_cells(z, field, value=20.0):
    """Shallowest crossing of value for every cell.  field (nlev, nlat, nlon)."""
    out = np.full(field.shape[1:], np.nan, dtype=np.float32)
    for k in range(field.shape[0] - 1):
        t0 = field[k]
        t1 = field[k + 1]
        with np.errstate(invalid="ignore", divide="ignore"):
            cross = (((t0 - value) * (t1 - value)) <= 0) & (t0 != t1) & \
                    ~np.isnan(t0) & ~np.isnan(t1)
            d = z[k] + (value - t0) * (z[k + 1] - z[k]) / (t1 - t0)
        new = cross & ~np.isfinite(out)
        out = np.where(new, d, out)
    return out


def isotherm_depth(z, temp, value=20.0):
    """Shallowest crossing of value per column (NaN where there is none)."""
    n = temp.shape[1]
    out = np.full(n, np.nan)
    for j in range(n):
        col = temp[:, j]
        for k in range(len(z) - 1):
            t0, t1 = col[k], col[k + 1]
            if np.isnan(t0) or np.isnan(t1):
                continue
            if (t0 - value) * (t1 - value) <= 0 and t0 != t1:
                out[j] = z[k] + (value - t0) * (z[k + 1] - z[k]) / (t1 - t0)
                break
    return out
