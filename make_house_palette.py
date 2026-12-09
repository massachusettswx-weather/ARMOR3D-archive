"""Build the house colour ramp: ours, not sampled from anyone's graphic.

The anchors are chosen by hand and the ramp between them is interpolated in
OKLab, so the steps stay perceptually even (and the lightness moves
monotonically away from zero on both sides, which is what makes an anomaly
map readable in greyscale and for a colour-blind reader).

Nothing here is taken from a published product: the anchor colours are ours.
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.abspath(__file__))

# value -> sRGB hex, cold end first.  Deep petrol blue through a warm white
# at zero, out to sand, orange, brick and a dark ember.
ANCHORS = [
    (-8.0, "#04304a"),
    (-6.0, "#08536f"),
    (-4.0, "#0e7c9d"),
    (-2.0, "#3fa6bd"),
    (-1.0, "#8ec9d8"),
    (0.0, "#e9e6de"),
    (1.0, "#f7d08c"),
    (3.0, "#f6ae52"),
    (5.0, "#ef8530"),
    (7.0, "#e05a18"),
    (10.0, "#c03a10"),
    (13.0, "#94210a"),
    (15.0, "#611205"),
]
VMIN, VMAX = -8.0, 15.0


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def hex_to_oklab(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    r, g, b = srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = [x ** (1 / 3) if x >= 0 else -((-x) ** (1 / 3)) for x in (l, m, s)]
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    A = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    B = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, A, B


def oklab_to_rgb(L, A, B):
    l_ = L + 0.3963377774 * A + 0.2158037573 * B
    m_ = L - 0.1055613458 * A - 0.0638541728 * B
    s_ = L - 0.0894841775 * A - 1.2914855480 * B
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return tuple(int(round(linear_to_srgb(c) * 255)) for c in (r, g, b))


lab = [(v, hex_to_oklab(h)) for v, h in ANCHORS]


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
    v = VMIN + (i / 255) * (VMAX - VMIN)
    ramp.append(list(oklab_to_rgb(*lab_at(v))))

# lightness has to fall away from zero on both sides, or the map reads badly
Ls = [hex_to_oklab(h)[0] for _, h in ANCHORS]
cold = [Ls[i] for i in range(len(ANCHORS)) if ANCHORS[i][0] <= 0]
warm = [Ls[i] for i in range(len(ANCHORS)) if ANCHORS[i][0] >= 0]
print("cold side L:", [round(x, 3) for x in cold], "monotone:", all(cold[i] < cold[i + 1] for i in range(len(cold) - 1)))
print("warm side L:", [round(x, 3) for x in warm], "monotone:", all(warm[i] > warm[i + 1] for i in range(len(warm) - 1)))

table = {
    "name": "house ramp",
    "vmin": VMIN, "vmax": VMAX,
    "anchors": [[v, h] for v, h in ANCHORS],
    "colors": ramp,
}
for path in (os.path.join(ROOT, "data", "palette_house.json"),
             os.path.join(ROOT, "site", "data", "palette_house.json")):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(table, open(path, "w"), indent=1)
    print("wrote", path)

# a preview strip
from PIL import Image, ImageDraw
im = Image.new("RGB", (1024, 150), (255, 255, 255))
d = ImageDraw.Draw(im)
for i in range(1024):
    c = ramp[min(255, int(i / 1024 * 256))]
    d.line([(i, 0), (i, 90)], fill=tuple(c))
for i in range(256):
    x = int(i / 255 * 1024)
    d.line([(x, 95), (x, 105)], fill=(120, 120, 120))
im.save(os.path.join(ROOT, "output", "house_ramp.png"))
print("preview written")
