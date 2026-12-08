"""Version the static assets by content hash.

GitHub Pages serves everything with a short cache lifetime, so a browser can
hold a NEW index.html next to YESTERDAY's app.js - which is exactly how the
GIF exporter went missing from a page that showed its panel.  Hashing the
assets into their URLs makes the stale copies unreachable.
"""
import hashlib
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
ASSETS = ("app.js", "style.css", "gif.js")


def stamp(docs):
    h = hashlib.sha1()
    for name in ASSETS:
        p = os.path.join(docs, name)
        if os.path.exists(p):
            with open(p, "rb") as f:
                h.update(f.read())
    v = h.hexdigest()[:12]
    idx = os.path.join(docs, "index.html")
    s = open(idx, encoding="utf-8").read()
    # only the attributes, so the prose in the page is left alone
    s = re.sub(r'((?:src|href)="(?:app\.js|style\.css|gif\.js))(?:\?v=[0-9a-f]+)?',
               lambda m: m.group(1) + "?v=" + v, s)
    open(idx, "w", encoding="utf-8").write(s)
    return v


if __name__ == "__main__":
    print("asset stamp:", stamp(os.path.join(ROOT, "repo", "docs")))
