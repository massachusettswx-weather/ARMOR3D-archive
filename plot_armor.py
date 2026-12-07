"""ARMOR3D subsurface temperature anomaly figure."""
import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FixedFormatter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import anom
import wbcolormap as wb

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "output")
C_TEXT = "#1f2937"
C_MUTED = "#6b7280"


def lon_labels(ax, lons):
    lp = np.mod(lons, 360.0)
    ticks = np.arange(120.0, 280.1, 20.0)
    labels = []
    for t in ticks:
        if t == 180.0:
            labels.append("180$\degree$")
        elif t < 180.0:
            labels.append("%d$\degree$E" % t)
        else:
            labels.append("%d$\degree$W" % (360 - t))
    ax.set_xlim(lp.min(), lp.max())
    ax.xaxis.set_major_locator(FixedLocator(ticks))
    ax.xaxis.set_major_formatter(FixedFormatter(labels))
    ax.set_xlabel("Longitude", color=C_TEXT, fontsize=10, labelpad=6)


def build(clim, date_str, clim_label, out_png, out_pdf):
    temp, depth, lat, lon = anom.load_daily()
    doy = int(np.datetime64(date_str).astype("datetime64[D]").astype(int) -
              np.datetime64(date_str[:4] + "-01-01").astype(int)) + 1
    w = np.cos(np.deg2rad(lat))[:, None]

    clim_m, cnts, nyears = anom.load_clim_parts()
    mask = anom.ocean_mask(cnts, nyears, frac=0.9)

    # per-cell anomaly first, then the band mean: the lat set that is ocean
    # changes from year to year along the coasts, so differencing the band
    # means instead would inject a step at every coastline.
    clim_day_cell = anom.clim_for_doy(clim_m, doy)                        # (nlev, nlat, nlon)
    A_cell = temp - clim_day_cell
    use = mask & ~np.isnan(A_cell)
    A_band = anom.band_mean_masked(A_cell, use, w)                        # (nlev, nlon)
    z, A = anom.regular_depth(depth, A_band, step=5.0, zmax=500.0)

    z20 = anom.isotherm_depth_cells(depth, temp, 20.0)
    z20c = anom.isotherm_depth_cells(depth, clim_day_cell, 20.0)
    iso20 = anom.band_mean_masked(z20, ~np.isnan(z20), w)
    iso20c = anom.band_mean_masked(z20c, ~np.isnan(z20c), w)

    lp = np.mod(lon, 360.0)
    vmin, vmax, step = -6.0, 12.0, 0.5
    cmap, norm, edges = wb.build(level_step=step, vmin=vmin, vmax=vmax)

    fig = plt.figure(figsize=(13.6, 7.9), dpi=200, facecolor="white")
    gs = fig.add_gridspec(2, 1, height_ratios=[1, 0.055], hspace=0.12,
                          left=0.062, right=0.985, top=0.855, bottom=0.135)
    ax = fig.add_subplot(gs[0])
    cax = fig.add_subplot(gs[1])

    pc = ax.pcolormesh(lp, z, A, cmap=cmap, norm=norm, shading="auto",
                        rasterized=True)
    cs = ax.contour(lp, z, A, levels=np.arange(-5.5, 11.5, 1.0),
                    colors="#111827", linewidths=0.45, alpha=0.30)
    ax.plot(lp, iso20, color="#0b0b0b", lw=2.0, zorder=5)
    ax.plot(lp, iso20c, color="#0b0b0b", lw=1.6, ls=(0, (5, 3)), zorder=5)

    ax.set_ylim(500, 0)
    ax.set_yticks([0, 100, 200, 300, 400, 500])
    ax.set_yticklabels(["0", "100", "200", "300", "400", "500"])
    ax.set_ylabel("Depth (m)", color=C_TEXT, fontsize=10)
    lon_labels(ax, lon)
    ax.tick_params(colors=C_TEXT, labelsize=9.5, length=4)
    for s in ax.spines.values():
        s.set_color("#374151")
        s.set_linewidth(0.9)
    ax.grid(False)

    cb = fig.colorbar(pc, cax=cax, orientation="horizontal", extend="both",
                      boundaries=edges, spacing="uniform", ticks=np.arange(-6, 12.1, 1))
    cb.outline.set_linewidth(0.8)
    cb.outline.set_edgecolor("#374151")
    cb.ax.tick_params(labelsize=9, colors=C_TEXT, length=3)
    cb.set_label("Subsurface temperature anomaly ($\degree$C)", color=C_TEXT, fontsize=10.5,
                 labelpad=6)
    for lbl, v in zip(cb.ax.get_xticklabels(), np.arange(-6, 12.1, 1)):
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

    fig.text(0.062, 0.955, "ARMOR3D Subsurface Temperature Anomaly",
             fontsize=17.5, fontweight="bold", color="#111827", va="top")
    fig.text(0.062, 0.905,
             "Equatorial Pacific $\\cdot$ 5$\degree$S-5$\degree$N band mean $\\cdot$ 0-500 m",
             fontsize=11.5, color=C_TEXT, va="top")
    fig.text(0.062, 0.877,
             "ARMOR3D daily mean for %s $\\cdot$ anomaly vs %s"
             % (date_str, clim_label),
             fontsize=10, color=C_MUTED, va="top")
    fig.text(0.985, 0.955, "120$\degree$E - 80$\degree$W", fontsize=12.5,
             fontweight="bold", color="#111827", ha="right", va="top")
    fig.text(0.985, 0.918, "Copernicus Marine / CLS\nARMOR3D reanalysis",
             fontsize=9.5, color=C_MUTED, ha="right", va="top")

    fig.text(0.062, 0.055,
             "Data: Copernicus Marine Service, ARMOR3D (CLS), product MULTIOBS_GLO_PHY_TSUV_3D_MYNRT_015_012 (DOI 10.48670/moi-00052)",
             fontsize=8.5, color=C_MUTED, va="center")
    fig.text(0.985, 0.055, "@Massachusettswx", fontsize=10, fontweight="bold",
             color="#111827", ha="right", va="center")
    fig.text(0.062, 0.028, "Colour table: NCEP/WeatherBell-style anomaly palette",
             fontsize=8.5, color=C_MUTED, va="center")

    os.makedirs(OUT, exist_ok=True)
    fig.savefig(out_png, dpi=200, facecolor="white")
    fig.savefig(out_pdf, facecolor="white")
    plt.close(fig)
    return {"anom_min": float(np.nanmin(A)), "anom_max": float(np.nanmax(A)),
            "iso20": iso20, "iso20c": iso20c, "A": A, "z": z, "lp": lp}


if __name__ == "__main__":
    info = build(None, "2026-11-30", "1993-2020 ARMOR3D monthly climatology",
                 os.path.join(OUT, "armor3d_subsurface_t_anom_20261130.png"),
                 os.path.join(OUT, "armor3d_subsurface_t_anom_20261130.pdf"))
    print("anomaly range %.2f .. %.2f" % (info["anom_min"], info["anom_max"]))
    print("iso20 west/central/east:",
          np.nanmean(info["iso20"][:200]), np.nanmean(info["iso20"][600:700]),
          np.nanmean(info["iso20"][-200:]))
    print("iso20c west/central/east:",
          np.nanmean(info["iso20c"][:200]), np.nanmean(info["iso20c"][600:700]),
          np.nanmean(info["iso20c"][-200:]))
