/* A small GIF89a writer.
 *
 * Enough for an indexed-colour animation: the palette is ours (the colour
 * ramp plus a few chrome colours), so every frame goes in as palette indices
 * and no colour quantisation is needed at all.
 *
 * LZW, GIF variant: clear code 256, end-of-information 257, codes start at
 * 258, and the bit stream is packed least-significant bit first.
 *
 * The one subtle rule is when the code size grows.  The encoder adds its new
 * table entry one step BEFORE the decoder does, so the encoder must raise the
 * code size when the code it is about to hand out no longer fits in the
 * current width - and the raise applies to the FOLLOWING emission, not to
 * the code just emitted.  Getting that off by one desynchronises the
 * decoder and the file reads as a broken data stream.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.GifWriter = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /* A byte buffer that grows: a 700 frame animation is tens of megabytes,
     and a plain array of numbers costs an order of magnitude more memory
     (and time) than the bytes it holds. */
  function Buf(cap) {
    this.b = new Uint8Array(cap || 65536);
    this.n = 0;
  }
  Buf.prototype.need = function (k) {
    if (this.n + k <= this.b.length) return;
    let cap = this.b.length;
    while (cap < this.n + k) cap *= 2;
    const nb = new Uint8Array(cap);
    nb.set(this.b.subarray(0, this.n));
    this.b = nb;
  };
  Buf.prototype.u8 = function (v) { this.need(1); this.b[this.n++] = v & 255; };
  Buf.prototype.u16 = function (v) { this.need(2); this.b[this.n++] = v & 255; this.b[this.n++] = (v >> 8) & 255; };
  Buf.prototype.raw = function (a) { this.need(a.length); this.b.set(a, this.n); this.n += a.length; };
  Buf.prototype.str = function (s) { this.need(s.length); for (let i = 0; i < s.length; i++) this.b[this.n++] = s.charCodeAt(i); };
  Buf.prototype.out = function () { return this.b.slice(0, this.n); };

  function lzwEncode(indices, minCodeSize) {
    const clearCode = 1 << minCodeSize;          // 256
    const eoiCode = clearCode + 1;               // 257
    let codeSize = minCodeSize + 1;
    let nextCode = eoiCode + 1;                  // 258
    let dict = new Map();
    const out = new Buf(indices.length + 64);
    let acc = 0, nbits = 0;

    function emit(code) {
      acc |= code << nbits;
      nbits += codeSize;
      while (nbits >= 8) { out.u8(acc); acc >>>= 8; nbits -= 8; }
    }
    function resetDict() {
      dict = new Map();
      nextCode = eoiCode + 1;
      codeSize = minCodeSize + 1;
    }

    emit(clearCode);
    let prefix = indices[0];
    for (let i = 1; i < indices.length; i++) {
      const k = indices[i];
      const key = (prefix << 8) | k;
      const found = dict.get(key);
      if (found !== undefined) { prefix = found; continue; }
      emit(prefix);
      if (nextCode >= 4096) {
        /* the table is full: tell the decoder to start again */
        emit(clearCode);
        resetDict();
      } else {
        /* the code we are about to add must still fit in the current width */
        if (nextCode >= (1 << codeSize) && codeSize < 12) codeSize++;
        dict.set(key, nextCode++);
      }
      prefix = k;
    }
    emit(prefix);
    emit(eoiCode);
    if (nbits > 0) out.u8(acc);
    return out.out();
  }

  /* frames: [{ indices: Uint8Array (w*h), delayMs: number }] */
  function encode(width, height, palette, frames, loop) {
    const out = new Buf(1 << 20);
    const ncol = 256;

    out.str("GIF89a");
    out.u16(width);
    out.u16(height);
    out.u8(0xf7); out.u8(0); out.u8(0);   // global colour table, 256 entries
    for (let i = 0; i < ncol; i++) {
      const c = palette[i] || [0, 0, 0];
      out.u8(c[0]); out.u8(c[1]); out.u8(c[2]);
    }

    // NETSCAPE2.0 looping extension
    out.u8(0x21); out.u8(0xff); out.u8(0x0b);
    out.str("NETSCAPE2.0");
    out.u8(0x03); out.u8(0x01);
    const lc = loop === undefined ? 0 : loop;
    out.u16(lc);
    out.u8(0x00);

    for (let f = 0; f < frames.length; f++) {
      const fr = frames[f];
      const delay = Math.max(2, Math.min(65535, Math.round((fr.delayMs || 100) / 10)));
      // graphic control extension: disposal 1, no transparency
      out.u8(0x21); out.u8(0xf9); out.u8(0x04); out.u8(0x04);
      out.u16(delay);
      out.u8(0x00); out.u8(0x00);
      // image descriptor
      out.u8(0x2c);
      out.u16(0); out.u16(0);
      out.u16(width); out.u16(height);
      out.u8(0x00);
      // image data
      out.u8(8);
      const data = lzwEncode(fr.indices, 8);
      let p = 0;
      while (p < data.length) {
        const n = Math.min(255, data.length - p);
        out.u8(n);
        out.raw(data.subarray(p, p + n));
        p += n;
      }
      out.u8(0x00);
    }
    out.u8(0x3b);
    return out.out();
  }

  return { encode: encode, lzwEncode: lzwEncode };
});
