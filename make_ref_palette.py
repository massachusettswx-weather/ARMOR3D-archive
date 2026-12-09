"""Build the reference colour ramp for the ARMOR3D archive.

The reference is the colour bar the user supplied (a screenshot, 2026-12-09):
magenta at the cold extreme, purple, indigo, violet, green, blue and pale
cyan into a neutral band on zero, then yellow, tan, orange, red and dark red
out to a brown tail and a pale warm end.

The bar carries no numbers, so the VALUE anchoring is ours:

  * the bar's neutral band sits on zero anomaly,
  * the bar's cold half covers our cold half (-8 .. 0 degC),
  * the bar's warm half covers our warm half (0 .. +15 degC).

Inside each half the reference's own proportions are kept, so the palette
reads the way the reference reads - and the reference's four hard breaks
(dark purple -> indigo, pale lavender -> pale green, dark green -> blue,
dark red -> brown) stay hard, because each side of a break is a separate
anchor.

The colours are the reference's own, read off the bar that was supplied.
The ramp between the anchors is interpolated in OKLab, so the steps stay
perceptually even.
"""
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))

VMIN, VMAX = -8.0, 15.0

# the fraction of the reference bar where the neutral band sits
F_NEUTRAL = 0.538

# fraction along the reference bar -> the colour there, cold end first
BAR = [
    (0.000, (231, 127, 228)),   # magenta            (cold extreme)
    (0.040, (159, 36, 152)),    # purple
    (0.115, (100, 20, 96)),     # dark purple
    (0.125, (43, 31, 158)),     # indigo             (break)
    (0.170, (57, 41, 173)),     # indigo
    (0.205, (96, 85, 206)),     # blue-violet
    (0.230, (125, 113, 227)),   # periwinkle
    (0.248, (157, 141, 248)),   # lavender
    (0.265, (190, 180, 250)),   # light lavender
    (0.283, (220, 220, 252)),   # pale lavender
    (0.292, (211, 253, 196)),   # pale green         (break)
    (0.318, (172, 243, 151)),   # light green
    (0.337, (153, 242, 131)),   # green
    (0.353, (129, 237, 104)),   # green
    (0.371, (107, 207, 84)),    # green
    (0.389, (85, 177, 60)),     # dark green
    (0.400, (73, 158, 48)),     # dark green
    (0.407, (47, 99, 203)),     # blue               (break)
    (0.433, (55, 108, 227)),    # blue
    (0.461, (85, 148, 238)),    # light blue
    (0.479, (102, 163, 239)),   # light blue
    (0.497, (135, 183, 244)),   # pale blue
    (0.514, (163, 208, 246)),   # pale blue
    (0.531, (193, 238, 248)),   # pale cyan
    (0.538, (221, 220, 221)),   # neutral            (break, zero)
    (0.556, (244, 244, 182)),   # pale yellow
    (0.577, (255, 255, 178)),   # yellow
    (0.603, (250, 227, 155)),   # yellow
    (0.622, (246, 198, 131)),   # tan
    (0.638, (244, 185, 120)),   # tan
    (0.657, (242, 171, 109)),   # tan
    (0.675, (241, 158, 98)),    # tan
    (0.693, (240, 144, 87)),    # orange
    (0.711, (237, 118, 66)),    # orange
    (0.728, (236, 93, 49)),     # orange-red
    (0.745, (214, 63, 34)),     # red
    (0.763, (194, 55, 29)),     # red
    (0.781, (174, 47, 25)),     # red
    (0.799, (152, 39, 20)),     # dark red
    (0.817, (132, 31, 16)),     # dark red
    (0.834, (112, 23, 11)),     # dark red
    (0.842, (92, 35, 29)),      # brown              (break)
    (0.869, (94, 62, 52)),      # brown
    (0.888, (115, 86, 60)),     # brown
    (0.907, (140, 112, 81)),    # tan-brown
    (0.924, (153, 127, 91)),    # tan-brown
    (0.942, (179, 147, 137)),   # pink-brown
    (0.959, (194, 162, 152)),   # pale pink-brown
    (0.977, (219, 198, 163)),   # pale
    (0.995, (237, 221, 211)),   # very pale
    (1.000, (242, 242, 242)),   # white              (warm extreme)
]


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def rgb_to_oklab(rgb):
    r, g, b = [srgb_to_linear(c / 255.0) for c in rgb]
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = [x ** (1 / 3) if x >= 0 else -((-x) ** (1 / 3)) for x in (l, m, s)]
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def oklab_to_rgb(lab):
    L, A, B = lab
    l_ = L + 0.3963377774 * A + 0.2158037573 * B
    m_ = L - 0.1055613458 * A - 0.0638541728 * B
    s_ = L - 0.0894841775 * A - 1.2914855480 * B
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return tuple(int(round(linear_to_srgb(c) * 255)) for c in (r, g, b))


def bar_fraction_to_value(f):
    """Where a colour of the reference bar lands on our own value axis."""
    if f <= F_NEUTRAL:
        return VMIN + (0.0 - VMIN) * f / F_NEUTRAL
    return VMAX * (f - F_NEUTRAL) / (1.0 - F_NEUTRAL)


def hex_of(rgb):
    return "#%02x%02x%02x" % tuple(rgb)


# the anchors on our value axis, cold end first
anchors = []
for f, rgb in BAR:
    v = bar_fraction_to_value(f)
    anchors.append((v, rgb, f))
anchors.sort(key=lambda a: a[0])

# the ramp, sampled over our own range
lab = [(v, rgb_to_oklab(c)) for v, c, _ in anchors]


def lab_at(v):
    if v <= lab[0][0]:
        return lab[0][1]
    if v >= lab[-1][0]:
        return lab[-1][1]
    for (v0, c0), (v1, c1) in zip(lab, lab[1:]):
        if v0 <= v <= v1:
            f = (v - v0) / (v1 - v0)
            return tuple(c0[i] + (c1[i] - c0[i]) * f for i in range(3))
    raise ValueError(v)


ramp = []
for i in range(256):
    v = VMIN + (i / 255.0) * (VMAX - VMIN)
    ramp.append(list(oklab_to_rgb(lab_at(v))))

table = {
    "name": "reference ramp",
    "vmin": VMIN,
    "vmax": VMAX,
    "neutral_fraction": F_NEUTRAL,
    "anchors": [[round(v, 4), hex_of(c)] for v, c, _ in anchors],
    "colors": ramp,
}

for path in (os.path.join(ROOT, "data", "palette_rainbow.json"),
             os.path.join(ROOT, "site", "data", "palette_rainbow.json")):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(table, open(path, "w"), indent=1)
    print("wrote", path)

# a preview strip, next to the bar it was read from
from PIL import Image, ImageDraw

ref = Image.open(os.path.join(ROOT, "output", "refbar_new.png")).convert("RGB")
strip = Image.new("RGB", (1024, 180), (255, 255, 255))
d = ImageDraw.Draw(strip)
for i in range(1024):
    c = ramp[min(255, int(i / 1024 * 256))]
    d.line([(i, 0), (i, 110)], fill=tuple(c))
for v in range(-8, 16):
    x = int((v - VMIN) / (VMAX - VMIN) * 1024)
    d.line([(x, 115), (x, 130)], fill=(120, 120, 120))
    d.text((x + 2, 132), str(v), fill=(40, 40, 40))
x0 = int((0.0 - VMIN) / (VMAX - VMIN) * 1024)
d.line([(x0, 0), (x0, 110)], fill=(0, 0, 0))
strip.paste(ref, (0, 145))
d.text((300, 145), "the supplied reference bar (no numbers on it)", fill=(60, 60, 60))
strip.save(os.path.join(ROOT, "output", "ref_ramp.png"))
print("preview written")

print("neutral at value %.2f  cold end %.2f  warm end %.2f"
      % (bar_fraction_to_value(F_NEUTRAL), bar_fraction_to_value(0.0),
         bar_fraction_to_value(1.0)))
for v, c, f in anchors[::4]:
    print("  f=%.3f  v=%+6.2f  %s" % (f, v, hex_of(c)))
