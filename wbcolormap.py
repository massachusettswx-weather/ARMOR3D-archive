"""NCEP / WeatherBell anomaly colour table.

This is the classic NCEP 500 mb geopotential height anomaly palette - the one
WeatherBell uses on its 500 mb height anomaly panels and the CPC uses on its
own "500 hPa Mean Height (contour) and Anomalies (shaded, m)" graphics.  It is
a discrete 17-band diverging table:

    deep blue -> blue -> light blue -> pale cyan -> white
    -> pale yellow -> yellow -> amber -> orange -> red -> dark red

with the white band straddling zero and the darkest colours at the ends.  The
band colours were sampled pixel by pixel from the CPC graphic (see
data/cpc_500hgt_5dintvl.png), so they are exact rather than eyeballed.

The bands are laid out on the data range the way the reference lays them on its
own: eight equal bands below zero, the white band on zero, eight equal bands
above it.  The reference range is symmetric (-510 .. +510 m); ours is not
(-8 .. +15 degC), so the cold bands come out narrower than the warm ones.
"""
import numpy as np
from matplotlib.colors import ListedColormap, BoundaryNorm

# cold extreme -> warm extreme
BAND_COLORS = [
    "#1464d2",   # deep blue
    "#2882f0",   # strong blue
    "#3c96f5",   # blue
    "#50a5f5",   # blue
    "#78b9fa",   # light blue
    "#96d2fa",   # light blue
    "#b4f0fa",   # pale cyan
    "#e1ffff",   # very pale cyan
    "#ffffff",   # white  (zero)
    "#fffaaa",   # pale yellow
    "#ffe878",   # light yellow
    "#ffc03c",   # yellow-orange
    "#ffa000",   # amber
    "#ff6000",   # orange
    "#ff3200",   # red-orange
    "#e11400",   # red
    "#a50000",   # dark red (warm extreme)
]
NCOLD = 8                     # bands below zero
NBAND = len(BAND_COLORS)


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def band_edges(vmin, vmax):
    """The 18 band edges: 8 cold bands, the white band on zero, 8 warm bands."""
    h = 0.5 * min(abs(vmin), vmax) / NCOLD
    cold = np.linspace(vmin, -h, NCOLD + 1)
    warm = np.linspace(h, vmax, NCOLD + 1)
    return np.concatenate([cold, warm])


def band_centres(vmin, vmax):
    e = band_edges(vmin, vmax)
    return (e[:-1] + e[1:]) / 2.0


def band_index(v, vmin, vmax):
    e = band_edges(vmin, vmax)
    return np.clip(np.searchsorted(e, v, side="right") - 1, 0, NBAND - 1)


def build(level_step=0.5, vmin=-6.0, vmax=12.0):
    """Discrete colormap + norm on a regular bin grid.

    The colours are banded: every fine bin inside a band takes that band's
    colour, so the field and the colour bar read the way the reference does."""
    edges = np.arange(vmin, vmax + level_step * 0.5, level_step)
    centres = (edges[:-1] + edges[1:]) / 2.0
    cols = [_hex(c) for c in BAND_COLORS]
    out = [cols[i] for i in band_index(centres, vmin, vmax)]
    cmap = ListedColormap(out, name="wb500_anomaly")
    cmap.set_bad("#ffffff")
    return cmap, BoundaryNorm(edges, cmap.N), edges


def continuous(level_step=0.25, vmin=-6.0, vmax=12.0):
    """Smooth version of the same hues (for fills that should not band)."""
    from matplotlib.colors import LinearSegmentedColormap
    c = band_centres(vmin, vmax)
    cols = [_hex(x) for x in BAND_COLORS]
    return LinearSegmentedColormap.from_list(
        "wb500_anomaly_c", list(zip(c, cols)), vmin=vmin, vmax=vmax)


def house_ramp(path=None):
    """The house ramp: our own colour table for this archive.

    Deep petrol blue at the cold end, a warm white on zero, out through
    sand and orange to brick and a dark ember.  The anchors are ours and
    the ramp between them is interpolated in OKLab, so the steps stay
    perceptually even and the lightness falls away from zero on both sides.

    The table lives in data/palette_house.json and is the same table the
    site uses, so the page and the figure cannot drift apart.
    """
    import json
    import os
    from matplotlib.colors import ListedColormap
    if path is None:
        here = os.path.dirname(os.path.abspath(__file__))
        for cand in (os.path.join(here, 'data', 'palette_house.json'),
                     os.path.join(here, 'docs', 'data', 'palette_house.json')):
            if os.path.exists(cand):
                path = cand
                break
        else:
            raise IOError('palette_house.json not found')
    tab = json.load(open(path))
    cols = [(c[0] / 255.0, c[1] / 255.0, c[2] / 255.0) for c in tab['colors']]
    return ListedColormap(cols, name='house_ramp')

def ref_ramp(path=None):
    """The reference ramp: the colour bar we were given.

    Magenta at the cold extreme, purple, indigo, violet, green, blue and pale
    cyan into a neutral band on zero, then yellow, tan, orange, red and dark
    red out to the brown tail.  The bar carried no numbers, so the value
    anchoring is ours: the neutral band sits on zero and the two halves of
    the bar are stretched over our own cold and warm halves.

    The table lives in data/palette_rainbow.json and is the same table the
    site uses, so the page and the figure cannot drift apart.
    """
    import json
    import os
    from matplotlib.colors import ListedColormap
    if path is None:
        here = os.path.dirname(os.path.abspath(__file__))
        for cand in (os.path.join(here, 'data', 'palette_rainbow.json'),
                     os.path.join(here, 'docs', 'data', 'palette_rainbow.json')):
            if os.path.exists(cand):
                path = cand
                break
        else:
            raise IOError('palette_rainbow.json not found')
    tab = json.load(open(path))
    cols = [(c[0] / 255.0, c[1] / 255.0, c[2] / 255.0) for c in tab['colors']]
    return ListedColormap(cols, name='ref_ramp')


def smooth_ramp(vmin=-8.0, vmax=15.0):
    """The same 17 colours as a CONTINUOUS ramp.

    The hard bands are what the CPC table looks like, but on a field where
    neighbouring cells differ by a tenth of a degree they read as flat blocks
    with square-edged patches between them - the field looks coarse even
    though the data is not.  Interpolating the same colours between the same
    nodes keeps the palette (the deep blue at the cold end, the white on zero,
    the dark red at the warm end) and lets the field read as a graded field.
    """
    from matplotlib.colors import LinearSegmentedColormap
    cold = np.linspace(vmin, 0.0, NCOLD + 1)
    warm = np.linspace(0.0, vmax, NCOLD)[1:]
    pos = np.concatenate([cold, warm])
    pos = (pos - vmin) / (vmax - vmin)   # from_list wants 0..1
    cols = [_hex(BAND_COLORS[i]) for i in range(NCOLD + 1)]
    cols += [_hex(BAND_COLORS[NCOLD + i]) for i in range(1, NCOLD + 1)]
    # the norm carries the range; the colormap itself is only the hues
    return LinearSegmentedColormap.from_list("wb500_smooth", list(zip(pos, cols)), N=256)
