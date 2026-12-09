"""Sync the built site and the pipeline sources into the GitHub repo copy.

The repo is the deployment target: GitHub Pages serves `docs/`, and the
daily workflow runs `update.py` from the repo root against `docs/`.
"""
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(ROOT, "site")
REPO = os.path.join(ROOT, "repo")
DOCS = os.path.join(REPO, "docs")

SOURCES = [
    "anom.py", "armor.py", "armor_daily.py", "build_clim.py", "build_land.py",
    "build_maps.py", "build_site.py", "build_surf.py", "build_surf_all.py",
    "extract.py", "finalize_clim.py", "finalize_surf.py", "keys.py",
    "make_house_palette.py", "make_ref_palette.py",
    "plot_final.py", "prep_static.py", "publish.py", "stamp_assets.py",
    "update.py", "wbcolormap.py",
]


def sync():
    os.makedirs(DOCS, exist_ok=True)
    for name in os.listdir(SITE):
        s = os.path.join(SITE, name)
        d = os.path.join(DOCS, name)
        if os.path.isdir(s):
            shutil.copytree(s, d, dirs_exist_ok=True)
        else:
            shutil.copy2(s, d)

    sdata = os.path.join(SITE, "data")
    ddata = os.path.join(DOCS, "data")
    # the repo copy mirrors the site: a payload file that is no longer part of
    # the site (an old day, the depth-time file, the stray band files) goes
    # away with it
    for name in os.listdir(ddata):
        if not os.path.exists(os.path.join(sdata, name)):
            os.remove(os.path.join(ddata, name))

    for name in SOURCES:
        p = os.path.join(ROOT, name)
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(REPO, name))

    # GitHub Pages must not run Jekyll over the payload
    open(os.path.join(DOCS, ".nojekyll"), "w").close()

    # version the static assets by content hash, so a browser can never
    # pair a new index.html with an old app.js
    import stamp_assets
    v = stamp_assets.stamp(DOCS)
    print("asset stamp %s" % v)

    days = [f for f in os.listdir(ddata) if f.startswith("day_")]
    print("synced %d day files -> %s" % (len(days), DOCS))


if __name__ == "__main__":
    sync()
