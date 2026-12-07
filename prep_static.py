"""Build the compact static assets the site (and the daily update job) need.

Everything the update job needs to turn a new ARMOR3D daily file into a
site-ready day record:
  clim_band  (12, nlev, nlon)  band-mean monthly climatology
  mask       (nlev, nlat, nlon) the fixed ocean-cell set (bit packed)
  clim_iso   (12, nlon)         monthly climatological 20 degC isotherm depth
  clim_surf  (12, nrow, ncol)   monthly surface climatology (int16 codes)
"""
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import anom

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(ROOT, "site")
DATA = os.path.join(SITE, "data")
CLIM_BAND_VMIN, CLIM_BAND_VMAX = -8.0, 12.0


def main():
    os.makedirs(DATA, exist_ok=True)
    clim, cnts, nyears = anom.load_clim_parts()
    mask3 = anom.ocean_mask(cnts, nyears, frac=0.9)          # (nlev, nlat, nlon)
    w = np.cos(np.deg2rad(np.linspace(-5.0, 5.0, mask3.shape[1])))[:, None]

    band = np.stack([anom.band_mean_masked(clim[m], mask3, w) for m in range(12)])
    np.savez_compressed(os.path.join(DATA, "clim_band.npz"),
                        band=band.astype(np.float32),
                        mask=np.packbits(mask3, axis=1),
                        mask_shape=np.array(mask3.shape, dtype=np.int32))

    # monthly climatological 20 degC isotherm depth (band mean of the cells)
    iso = np.full((12, clim.shape[3]), np.nan, dtype=np.float32)
    for m in range(12):
        z20 = anom.isotherm_depth_cells(anom.DEPTHS, clim[m], 20.0)
        iso[m] = anom.band_mean_masked(z20, ~np.isnan(z20), w)
    np.savez_compressed(os.path.join(DATA, "clim_iso.npz"), iso=iso)

    sc = np.load(os.path.join(ROOT, "data", "clim_surf12.npz"))["clim"]
    codes = np.round((sc - 20.0) / 0.001)
    codes = np.where(np.isnan(sc), -32768, codes).astype(np.int16)
    np.savez_compressed(os.path.join(DATA, "clim_surf.npz"), codes=codes)

    print("static assets written: clim_band, clim_iso, clim_surf")
    print("  band", band.shape, " mask", mask3.shape,
          " iso", iso.shape, " surf", codes.shape)


if __name__ == "__main__":
    main()
