"""Index of ARMOR3D object keys on the public native store."""
import json
import re
import requests
import os
import armor

LIST = "https://s3.waw3-1.cloudferro.com/mdl-native-12"


def list_keys(prefix):
    keys = []
    token = None
    while True:
        url = LIST + "?list-type=2&max-keys=1000&prefix=" + prefix
        if token:
            url += "&continuation-token=" + token
        r = requests.get(url, timeout=120)
        r.raise_for_status()
        text = r.text
        keys += re.findall(r"<Key>([^<]+)</Key>", text)
        m = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>", text)
        if m:
            token = m.group(1)
        else:
            break
    return keys


def index(prod, years):
    out = {}
    for y in years:
        for k in list_keys("native/MULTIOBS_GLO_PHY_TSUV_3D_MYNRT_015_012/%s/%04d/" % (prod, y)):
            out[k] = "https://s3.waw3-1.cloudferro.com/" + k
    return out


if __name__ == "__main__":
    import sys
    which = sys.argv[1]
    if which == "clim":
        idx = index(armor.MY_M, range(1993, 2021))
        json.dump(idx, open(os.path.join(ROOT, "data", "keys_clim.json"), "w"), indent=0)
        print("clim keys:", len(idx))
    elif which == "nrt":
        idx = index(armor.NRT_D, [2025, 2026])
        json.dump(idx, open(os.path.join(ROOT, "data", "keys_nrt.json"), "w"), indent=0)
        print("nrt keys:", len(idx))
