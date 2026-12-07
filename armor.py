"""ARMOR3D (Copernicus Marine MULTIOBS_GLO_PHY_TSUV_3D_MYNRT_015_012) reader.

Reads netCDF-4/HDF5 over HTTP range requests straight from the public
CloudFerro native store (no Copernicus login).  Only the HDF5 chunks that
cover the requested box are transferred.
"""
import io
import sys
import time
import zlib
import numpy as np

try:
    import h5py
except ImportError:  # pragma: no cover
    sys.path.insert(0, "/workspace/.home/.local/lib/python3.11/site-packages")
    import h5py

STORE = "https://s3.waw3-1.cloudferro.com/mdl-native-12/native/MULTIOBS_GLO_PHY_TSUV_3D_MYNRT_015_012"
NRT_D = "cmems_obs-mob_glo_phy_nrt_0.125deg_P1D-m_202511"
MY_M = "cmems_obs-mob_glo_phy_my_0.125deg_P1M-m_202511"


class RangeFile(io.RawIOBase):
    """Minimal seekable read-only file object backed by HTTP range GETs."""

    def __init__(self, url, block=1 << 21, retries=6, name=None):
        self.url = url
        self.block = block
        self.retries = retries
        self.pos = 0
        self.size = None
        self._cache = {}
        self._cache_order = []
        self.max_cached = 8
        self.bytes_fetched = 0
        self.n_requests = 0
        if name:
            self.name = name

    def _get(self, start, end):
        import requests
        last = None
        for attempt in range(self.retries):
            try:
                r = requests.get(
                    self.url,
                    headers={"Range": "bytes=%d-%d" % (start, end - 1)},
                    timeout=120,
                )
                if r.status_code not in (200, 206):
                    raise IOError("HTTP %s" % r.status_code)
                data = r.content
                if len(data) != end - start:
                    raise IOError("short read %d != %d" % (len(data), end - start))
                self.bytes_fetched += len(data)
                self.n_requests += 1
                return data
            except Exception as exc:
                last = exc
                time.sleep(1.5 * (attempt + 1))
        raise IOError("range GET %d-%d failed: %s" % (start, end, last))

    def head_size(self):
        if self.size is None:
            import requests
            r = requests.head(self.url, timeout=60, allow_redirects=True)
            self.size = int(r.headers["Content-Length"])
        return self.size

    def _block(self, idx):
        blk = self._cache.get(idx)
        if blk is None:
            start = idx * self.block
            end = min(start + self.block, self.head_size())
            blk = self._get(start, end)
            self._cache[idx] = blk
            self._cache_order.append(idx)
            while len(self._cache_order) > self.max_cached:
                old = self._cache_order.pop(0)
                self._cache.pop(old, None)
        return blk

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, off, whence=0):
        if whence == 0:
            self.pos = off
        elif whence == 1:
            self.pos += off
        else:
            self.pos = self.head_size() + off
        return self.pos

    def tell(self):
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.head_size() - self.pos
        if n == 0:
            return b""
        end = min(self.pos + n, self.head_size())
        out = bytearray()
        while self.pos < end:
            idx = self.pos // self.block
            off = self.pos - idx * self.block
            blk = self._block(idx)
            take = min(len(blk) - off, end - self.pos)
            if take <= 0:
                break
            out += blk[off:off + take]
            self.pos += take
        return bytes(out)

    def readinto(self, buf):
        data = self.read(len(buf))
        buf[: len(data)] = data
        return len(data)


def _unshuffle(raw, itemsize):
    if itemsize == 1:
        return raw
    b = np.frombuffer(raw, dtype=np.uint8)
    n = b.size // itemsize
    b = b.reshape(itemsize, n)
    return b.T.copy().tobytes()


def read_chunk(ds, cidx):
    """Read one HDF5 chunk and return its ndarray (filters undone)."""
    filt = getattr(ds, "_filters", None) or {}
    comp = filt.get("compression") or getattr(ds, "compression", None)
    shuffle = filt.get("shuffle") or getattr(ds, "shuffle", False)
    _, raw = ds.id.read_direct_chunk(cidx)
    if comp == "gzip":
        raw = zlib.decompress(raw)
    elif comp == "lzf":
        import lzf
        raw = lzf.decompress(raw)
    if shuffle:
        raw = _unshuffle(raw, ds.dtype.itemsize)
    arr = np.frombuffer(raw, dtype=ds.dtype)
    shape = []
    for i, s in enumerate(ds.shape):
        c = ds.chunks[i]
        shape.append(min(c, s - cidx[i] * c))
    return arr.reshape(shape)


def open_var(url, varname="to"):
    rf = RangeFile(url, name=url.split("/")[-1])
    f = h5py.File(rf, "r", driver="fileobj")
    return rf, f, f[varname]


def geo(f):
    depth = np.asarray(f["depth"][:], dtype=float)
    lat = np.asarray(f["latitude"][:], dtype=float)
    lon = np.asarray(f["longitude"][:], dtype=float)
    return depth, lat, lon
