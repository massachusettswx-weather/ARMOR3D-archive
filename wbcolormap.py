"""NCEP / WeatherBell-family anomaly colour tables.

The WeatherBell "anomaly" palette family used on operational GFS-style charts
(violet -> blue -> white -> yellow -> orange -> red -> near-black) and the
NCEP temperature-anomaly table (magenta -> blue -> white -> yellow -> orange
-> brown -> red -> black) share the same structure, so they are built here as
one continuous diverging table with a discrete rendering.
"""
import numpy as np
from matplotlib.colors import ListedColormap, BoundaryNorm

# cold extreme -> warm extreme
ANOM_ANCHORS = [
    ("#f0a4f2", -6.00),   # magenta (coldest)
    ("#c96ad8", -5.00),   # purple
    ("#9a5cd2", -4.25),   # violet
    ("#4040a8", -3.50),   # indigo
    ("#1d63c9", -2.75),   # blue
    ("#3a8bdd", -2.00),   # mid blue
    ("#74b1e3", -1.25),   # light blue
    ("#b6d5ef", -0.60),   # pale blue
    ("#f2f4f5", 0.00),    # neutral
    ("#fbf8c9", 0.60),    # pale yellow
    ("#fde98d", 1.25),    # light yellow
    ("#f9d95c", 2.00),    # yellow
    ("#f6b634", 2.75),    # gold
    ("#ee8c1c", 3.50),    # orange
    ("#d96910", 4.25),    # dark orange
    ("#b27321", 5.00),    # brown
    ("#c79b58", 5.75),    # tan
    ("#ef8a5d", 6.50),    # salmon
    ("#e04a2c", 7.25),    # red
    ("#b51b19", 8.00),    # dark red
    ("#7d0d0e", 9.00),    # maroon
    ("#3b0808", 10.00),   # deep maroon
    ("#141414", 11.00),   # near black (warm extreme)
]


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def build(level_step=0.5, vmin=-6.0, vmax=12.0):
    """Discrete colormap + norm on a regular bin grid."""
    edges = np.arange(vmin, vmax + level_step * 0.5, level_step)
    centres = (edges[:-1] + edges[1:]) / 2.0
    pos = np.array([a[1] for a in ANOM_ANCHORS])
    cols = np.array([_hex(a[0]) for a in ANOM_ANCHORS])
    out = []
    for c in centres:
        if c <= pos[0]:
            out.append(cols[0])
        elif c >= pos[-1]:
            out.append(cols[-1])
        else:
            i = int(np.searchsorted(pos, c) - 1)
            f = (c - pos[i]) / (pos[i + 1] - pos[i])
            out.append(cols[i] * (1 - f) + cols[i + 1] * f)
    cmap = ListedColormap(out, name="wb_anomaly")
    cmap.set_bad("#ffffff")
    return cmap, BoundaryNorm(edges, cmap.N), edges


def continuous(level_step=0.25, vmin=-6.0, vmax=12.0):
    """Same hues, rendered continuously (for the map inset or smooth fills)."""
    from matplotlib.colors import LinearSegmentedColormap
    pos = np.array([a[1] for a in ANOM_ANCHORS])
    cols = np.array([_hex(a[0]) for a in ANOM_ANCHORS])
    order = np.argsort(pos)
    return LinearSegmentedColormap.from_list(
        "wb_anomaly_c", list(zip(pos[order], cols[order])),
        vmin=vmin, vmax=vmax,
    )
