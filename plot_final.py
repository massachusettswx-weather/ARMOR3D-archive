"""ARMOR3D subsurface temperature anomaly figure (final layout)."""
import json
import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.path import Path
from matplotlib.patches import PathPatch
import matplotlib.patheffects as pe
from matplotlib.ticker import FixedLocator, FixedFormatter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import anom
import extract
import wbcolormap as wb

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "output")
C_TEXT = "#1f2937"
C_MUTED = "#6b7280"
C_LAND = "#dcdcdc"
C_EDGE = "#9a9a9a"

VMIN, VMAX, STEP = -8.0, 15.0, 0.5
MAP_X0, MAP_X1 = 100.0, 290.0          # 100E .. 70W, Pacific centred
MAP_LAT_SPAN = 40.0                       # 20S..20N, as on the site
SEC_X0, SEC_X1 = 120.0625, 280.0625    # 120E .. 80W


# ---------------------------------------------------------------- land -----
def land_paths(path, x0=MAP_X0, x1=MAP_X1):
    gj = json.load(open(path))
    verts = []
    codes = []

    def add_ring(ring):
        lons = np.array([p[0] for p in ring])
        lats = np.array([p[1] for p in ring])
        if len(lons) < 3:
            return
        xu = np.degrees(np.unwrap(np.radians(lons)))
        best, best_ov = None, 0.0
        for shift in (0.0, 360.0, -360.0):
            xs = xu + shift
            ov = min(xs.max(), x1) - max(xs.min(), x0)
            if ov > best_ov:
                best, best_ov = xs, ov
        if best is None or best_ov <= 0:
            return
        n = len(best)
        verts.extend(list(zip(best, lats)))
        codes.extend([Path.MOVETO] + [Path.LINETO] * (n - 2) + [Path.CLOSEPOLY])

    for feat in gj["features"]:
        geom = feat.get("geometry") or {}
        if geom.get("type") == "Polygon":
            for ring in geom["coordinates"]:
                add_ring(ring)
        elif geom.get("type") == "MultiPolygon":
            for poly in geom["coordinates"]:
                for ring in poly:
                    add_ring(ring)
    if not verts:
        return None
    return Path(verts, codes)


# ------------------------------------------------------------- helpers -----
def smooth_lon(y, k=5):
    """Running mean along longitude, NaN aware."""
    if k < 2:
        return y
    n = len(y)
    pad = k // 2
    yy = np.concatenate([np.full(pad, np.nan), y, np.full(pad, np.nan)])
    with np.errstate(invalid="ignore"):
        sm = np.array([np.nanmean(yy[i:i + k]) for i in range(n)])
    return sm


def lon_labels(ax, lons, ticks, x0=None, x1=None):
    lp = np.mod(lons, 360.0)
    if x0 is not None:
        lp = lp + 360.0 * (lp < x0 - 1e-6)
    ax.set_xlim(lp.min() if x0 is None else x0, lp.max() if x1 is None else x1)
    labels = []
    for t in ticks:
        if abs(t - 180.0) < 1e-6:
            labels.append("180$\degree$")
        elif 180.0 < t < 360.0:
            labels.append("%d$\degree$W" % (360 - t))
        else:
            labels.append("%d$\degree$E" % t)
    ax.xaxis.set_major_locator(FixedLocator(ticks))
    ax.xaxis.set_major_formatter(FixedFormatter(labels))


def build(date_str, clim_label, out_png, out_pdf, with_map=True):
    temp, depth, lat, lon = anom.load_daily()
    doy = int(np.datetime64(date_str).astype("datetime64[D]").astype(int) -
              np.datetime64(date_str[:4] + "-01-01").astype(int)) + 1
    w = np.cos(np.deg2rad(lat))[:, None]

    clim_m, cnts, nyears = anom.load_clim_parts()
    mask = anom.ocean_mask(cnts, nyears, frac=0.9)

    clim_day_cell = anom.clim_for_doy(clim_m, doy)
    A_cell = temp - clim_day_cell
    use = mask & ~np.isnan(A_cell)
    A_band = anom.band_mean_masked(A_cell, use, w)
    z, A = anom.regular_depth(depth, A_band, step=5.0, zmax=500.0)

    z20 = anom.isotherm_depth_cells(depth, temp, 20.0)
    z20c = anom.isotherm_depth_cells(depth, clim_day_cell, 20.0)
    iso20 = smooth_lon(anom.band_mean_masked(z20, ~np.isnan(z20), w), k=7)
    iso20c = smooth_lon(anom.band_mean_masked(z20c, ~np.isnan(z20c), w), k=7)

    lp = np.mod(lon, 360.0)
    cmap = wb.reference_ramp(VMIN, VMAX)
    norm = matplotlib.colors.Normalize(vmin=VMIN, vmax=VMAX)
    edges = None

    # ---- layout, sized in inches so the panels sit exactly where they
    # ---- are wanted and the map keeps its geographic aspect
    W, H = 13.6, 9.0
    LEFT, RIGHT = 0.062, 0.985
    TOP, BOTTOM = 0.870, 0.112
    w_in = (RIGHT - LEFT) * W
    gap_map_in, gap_sec_in, cb_h_in = 0.26, 0.28, 0.22
    map_h_in = w_in * (MAP_LAT_SPAN / 190.0)

    if with_map:
        HH = H
        avail_in = (TOP - BOTTOM) * HH
        sec_h_in = avail_in - map_h_in - cb_h_in - gap_map_in - gap_sec_in
        fig = plt.figure(figsize=(W, HH), dpi=200, facecolor="white")
        y = TOP * HH - map_h_in
        axm = fig.add_axes([LEFT, y / HH, RIGHT - LEFT, map_h_in / HH])
        y -= gap_map_in + sec_h_in
        ax = fig.add_axes([LEFT, y / HH, RIGHT - LEFT, sec_h_in / HH])
        y -= gap_sec_in + cb_h_in
        cax = fig.add_axes([LEFT, y / HH, RIGHT - LEFT, cb_h_in / HH])
    else:
        HH = 7.2
        avail_in = (TOP - BOTTOM) * HH
        sec_h_in = avail_in - cb_h_in - gap_sec_in
        fig = plt.figure(figsize=(W, HH), dpi=200, facecolor="white")
        y = TOP * HH - sec_h_in
        axm = None
        ax = fig.add_axes([LEFT, y / HH, RIGHT - LEFT, sec_h_in / HH])
        y -= gap_sec_in + cb_h_in
        cax = fig.add_axes([LEFT, y / HH, RIGHT - LEFT, cb_h_in / HH])

    # ---- map inset -------------------------------------------------------
    if axm is not None:
        sd = np.load(os.path.join(DATA, "surf_daily_20261130.npz"))
        svals, slat, slon = sd["vals"], sd["lat"], sd["lon"]
        sc = np.load(os.path.join(DATA, "clim_surf.npz"))["clim"]   # (2, nlat, nlon)
        frac = (doy - 319.0) / (349.5 - 319.0)
        s_clim = (1 - frac) * sc[0] + frac * sc[1]
        s_anom = svals - s_clim
        i0 = int(round((100.0 + 179.9375) / 0.125))
        seg_a = s_anom[:, i0:2880]
        seg_b = s_anom[:, 0:880]
        s_win = np.concatenate([seg_a, seg_b], axis=1)
        x = MAP_X0 + 0.125 * np.arange(s_win.shape[1])
        axm.pcolormesh(x, slat, s_win, cmap=cmap, norm=norm, shading="auto",
                       rasterized=True)
        pth = land_paths(os.path.join(DATA, "ne_50m_land.geojson"))
        if pth is not None:
            axm.add_patch(PathPatch(pth, facecolor=C_LAND, edgecolor=C_EDGE,
                                    lw=0.35, zorder=3))
        axm.plot([SEC_X0, SEC_X1, SEC_X1, SEC_X0, SEC_X0],
                 [-5, -5, 5, 5, -5], color="#111827", lw=1.1, zorder=4)
        axm.set_xlim(MAP_X0, MAP_X1)
        axm.set_ylim(-MAP_LAT_SPAN / 2 - 0.0625, MAP_LAT_SPAN / 2 + 0.0625)
        axm.set_autoscale_on(False)
        axm.set_yticks([-20, 0, 20])
        axm.set_yticklabels(["20$\degree$S", "0", "20$\degree$N"])
        axm.set_xticks([120, 160, 200, 240, 280])
        axm.set_xticklabels(["120$\degree$E", "160$\degree$E", "160$\degree$W",
                              "120$\degree$W", "80$\degree$W"])
        axm.tick_params(colors=C_TEXT, labelsize=9, length=3)
        for s in axm.spines.values():
            s.set_color("#374151")
            s.set_linewidth(0.9)
        halo = [pe.withStroke(linewidth=2.6, foreground="white")]
        axm.text(0.006, 0.90, "Surface temperature anomaly (0 m)",
                 transform=axm.transAxes, fontsize=10.5, fontweight="bold",
                 color="#111827", va="top", path_effects=halo)
        axm.text(0.994, 0.90, "box = the section below",
                 transform=axm.transAxes, fontsize=9, color=C_MUTED,
                 ha="right", va="top", path_effects=halo)

    # ---- section ---------------------------------------------------------
    pc = ax.pcolormesh(lp, z, A, cmap=cmap, norm=norm, shading="auto",
                        rasterized=True)
    ax.contour(lp, z, A, levels=np.arange(-7.5, 12.5, 1.0),
               colors="#111827", linewidths=0.45, alpha=0.28)
    ax.plot(lp, iso20, color="#0b0b0b", lw=2.0, zorder=5)
    ax.plot(lp, iso20c, color="#0b0b0b", lw=1.6, ls=(0, (5, 3)), zorder=5)
    ax.set_ylim(500, 0)
    ax.set_yticks([0, 100, 200, 300, 400, 500])
    ax.set_ylabel("Depth (m)", color=C_TEXT, fontsize=10)
    lon_labels(ax, lon, np.arange(120, 281, 20))
    ax.tick_params(colors=C_TEXT, labelsize=9.5, length=4)
    for s in ax.spines.values():
        s.set_color("#374151")
        s.set_linewidth(0.9)

    cb = fig.colorbar(pc, cax=cax, orientation="horizontal", extend="both",
                      ticks=np.arange(-8, 15.1, 1))
    cb.outline.set_linewidth(0.8)
    cb.outline.set_edgecolor("#374151")
    cb.ax.tick_params(labelsize=9, colors=C_TEXT, length=3)
    cb.set_label("Temperature anomaly ($\degree$C)", color=C_TEXT, fontsize=10.5,
                 labelpad=6)
    for lbl, v in zip(cb.ax.get_xticklabels(), np.arange(-8, 15.1, 1)):
        if abs(v) < 1e-9:
            lbl.set_fontweight("bold")
            lbl.set_color("#0b0b0b")

    h = [plt.Line2D([], [], color="#0b0b0b", lw=2.0),
         plt.Line2D([], [], color="#0b0b0b", lw=1.6, ls=(0, (5, 3)))]
    leg = ax.legend(h, ["20$\degree$C isotherm", "20$\degree$C isotherm (climatology)"],
                    loc="lower right", frameon=True, fontsize=9.5, borderpad=0.7,
                    handlelength=2.4, labelspacing=0.5)
    leg.get_frame().set_edgecolor("#9ca3af")
    leg.get_frame().set_linewidth(0.8)

    amax = float(np.nanmax(A))
    amin = float(np.nanmin(A))

    # ---- titles ----------------------------------------------------------
    fig.text(0.062, 0.962, "ARMOR3D Subsurface Temperature Anomaly",
             fontsize=18, fontweight="bold", color="#111827", va="top")
    fig.text(0.062, 0.917,
             "Equatorial Pacific $\\cdot$ 5$\\degree$S-5$\\degree$N band mean "
             "$\\cdot$ 0-500 m",
             fontsize=12, color=C_TEXT, va="top")
    fig.text(0.062, 0.893,
             "ARMOR3D daily mean, %s $\\cdot$ anomaly vs %s"
             % (date_str, clim_label),
             fontsize=9.8, color=C_MUTED, va="top")
    fig.text(0.985, 0.962, "120$\\degree$E - 80$\\degree$W", fontsize=13,
             fontweight="bold", color="#111827", ha="right", va="top")
    fig.text(0.985, 0.927, "Copernicus Marine Service\nCLS ARMOR3D reanalysis",
             fontsize=9.5, color=C_MUTED, ha="right", va="top")
    fig.text(0.985, 0.888, "max %+.1f $\degree$C   min %+.1f $\degree$C"
             % (amax, amin), fontsize=9.5, color="#111827", ha="right", va="top")

    fig.text(0.062, 0.048,
             "Data: Copernicus Marine Service, ARMOR3D (CLS), MULTIOBS_GLO_PHY_TSUV_3D_MYNRT_015_012 (DOI 10.48670/moi-00052)",
             fontsize=8.5, color=C_MUTED, va="center")
    fig.text(0.985, 0.048, "@Massachusettswx", fontsize=10, fontweight="bold",
             color="#111827", ha="right", va="center")
    fig.text(0.062, 0.024,
             "Colour table: reference ramp, sampled from a published equatorial Pacific graphic",
             fontsize=8.5, color=C_MUTED, va="center")

    os.makedirs(OUT, exist_ok=True)
    fig.savefig(out_png, dpi=200, facecolor="white")
    fig.savefig(out_pdf, facecolor="white")
    plt.close(fig)
    return {"anom_min": amin, "anom_max": amax, "A": A, "z": z, "lp": lp,
            "iso20": iso20, "iso20c": iso20c}


if __name__ == "__main__":
    import os.path as _p
    have_map = _p.exists(os.path.join(DATA, "clim_surf.npz"))
    info = build("2026-11-30", "1993-2020 ARMOR3D monthly climatology",
                 os.path.join(OUT, "armor3d_subsurface_t_anom_20261130.png"),
                 os.path.join(OUT, "armor3d_subsurface_t_anom_20261130.pdf"),
                 with_map=have_map)
    print("anomaly range %.2f .. %.2f   map inset: %s"
          % (info["anom_min"], info["anom_max"], have_map))
