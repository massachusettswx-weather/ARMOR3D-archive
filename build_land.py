"""Land polygons for the site map: unwrapped, shifted into the window."""
import json
import numpy as np

X0, X1 = 100.0, 290.0
SRC = "/workspace/armor3d/data/ne_110m_land.geojson"
DST = "/workspace/armor3d/site/assets/land.json"

gj = json.load(open(SRC))
rings = []
for feat in gj["features"]:
    geom = feat.get("geometry") or {}
    if geom.get("type") == "Polygon":
        groups = [geom["coordinates"]]
    elif geom.get("type") == "MultiPolygon":
        groups = geom["coordinates"]
    else:
        continue
    for group in groups:
        for ring in group:
            lons = np.array([p[0] for p in ring])
            lats = np.array([p[1] for p in ring])
            if len(lons) < 3:
                continue
            x = np.degrees(np.unwrap(np.radians(lons)))
            best, best_ov = None, 0.0
            for shift in (0.0, 360.0, -360.0):
                xs = x + shift
                ov = min(xs.max(), X1) - max(xs.min(), X0)
                if ov > best_ov:
                    best, best_ov = xs, ov
            if best is None or best_ov <= 0:
                continue
            rings.append([[float(best[i]), float(lats[i])] for i in range(len(best))])

json.dump(rings, open(DST, "w"))
print("land rings written:", len(rings))
