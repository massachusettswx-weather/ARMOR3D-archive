"""Extract fields from an ARMOR3D netCDF over HTTP ranges."""
import numpy as np
import armor

LAT0, LAT1 = 618, 698        # -4.9375 .. 4.9375 N  (80 rows)
LON_SEG = [(2400, 2880), (0, 800)]   # 120.0625E..179.9375E then 179.9375W..80.0625W
NLEV = 37                   # 0 m .. 1100 m on the product's 50 levels
FILL = 32767
BUCKET = "https://s3.waw3-1.cloudferro.com/mdl-native-12/"


def section(url, varname="to", nlev=NLEV, lat0=LAT0, lat1=LAT1, lon_seg=LON_SEG):
    """Return (temp_C[nlev, nlat, nlon], depth, lat, lon, nbytes) for one file."""
    rf, f, ds = armor.open_var(url, varname)
    try:
        depth, lat, lon = armor.geo(f)
        cdepth = ds.chunks[1]
        nlon = sum(b - a for a, b in lon_seg)
        out = np.full((nlev, lat1 - lat0, nlon), np.nan, dtype=np.float32)
        lon_out = np.concatenate([lon[a:b] for a, b in lon_seg])
        cz_list = sorted({(l // cdepth) for l in range(nlev)})
        xoff = 0
        for cx0, cx1 in lon_seg:
            for cz in cz_list:
                z0 = cz * cdepth
                z1 = min(z0 + cdepth, nlev)
                blk = ds[0, z0:z1, lat0:lat1, cx0:cx1]
                mask = blk == FILL
                vals = blk.astype(np.float32) * 0.001 + 20.0
                vals[mask] = np.nan
                out[z0:z1, :, xoff:xoff + (cx1 - cx0)] = vals
            xoff += cx1 - cx0
        return out, depth[:nlev], lat[lat0:lat1], lon_out, rf.bytes_fetched
    finally:
        try:
            f.close()
        except Exception:
            pass


def window(url, varname="to", level=0, lat0=None, lat1=None, lon0=0, lon1=2880):
    """One level over a lat/lon window -> (vals[nlat, nlon], lat, lon, nbytes)."""
    rf, f, ds = armor.open_var(url, varname)
    try:
        depth, lat, lon = armor.geo(f)
        if lat0 is None:
            lat0, lat1 = 0, len(lat)
        blk = ds[0, level:level + 1, lat0:lat1, lon0:lon1]
        mask = blk[0] == FILL
        vals = blk[0].astype(np.float32) * 0.001 + 20.0
        vals[mask] = np.nan
        return vals, lat[lat0:lat1], lon[lon0:lon1], rf.bytes_fetched
    finally:
        try:
            f.close()
        except Exception:
            pass


def key_url(key):
    if key.startswith("http"):
        return key
    return BUCKET + key


def find_key(keys, stamp):
    """stamp like 20261130T1200Z -> the exact object key."""
    hits = [k for k in keys if ("_" + stamp) in k]
    if len(hits) != 1:
        raise KeyError("stamp %s matched %d keys" % (stamp, len(hits)))
    return hits[0]
