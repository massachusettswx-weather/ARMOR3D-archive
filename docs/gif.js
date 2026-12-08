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

  function lzwEncode(indices, minCodeSize) {
    const clearCode = 1 << minCodeSize;          // 256
    const eoiCode = clearCode + 1;               // 257
    let codeSize = minCodeSize + 1;
    let nextCode = eoiCode + 1;                  // 258
    let dict = new Map();
    const bytes = [];
    let acc = 0, nbits = 0;

    function emit(code) {
      acc |= code << nbits;
      nbits += codeSize;
      while (nbits >= 8) { bytes.push(acc & 255); acc >>>= 8; nbits -= 8; }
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
    if (nbits > 0) bytes.push(acc & 255);
    return bytes;
  }

  /* frames: [{ indices: Uint8Array (w*h), delayMs: number }] */
  function encode(width, height, palette, frames, loop) {
    const out = [];
    const ncol = 256;

    const pushStr = s => { for (let i = 0; i < s.length; i++) out.push(s.charCodeAt(i)); };

    pushStr("GIF89a");
    out.push(width & 255, (width >> 8) & 255);
    out.push(height & 255, (height >> 8) & 255);
    out.push(0xf7, 0, 0);                 // global colour table, 256 entries
    for (let i = 0; i < ncol; i++) {
      const c = palette[i] || [0, 0, 0];
      out.push(c[0] & 255, c[1] & 255, c[2] & 255);
    }

    // NETSCAPE2.0 looping extension
    out.push(0x21, 0xff, 0x0b);
    pushStr("NETSCAPE2.0");
    out.push(0x03, 0x01);
    const lc = loop === undefined ? 0 : loop;
    out.push(lc & 255, (lc >> 8) & 255);
    out.push(0x00);

    for (let f = 0; f < frames.length; f++) {
      const fr = frames[f];
      const delay = Math.max(2, Math.min(65535, Math.round((fr.delayMs || 100) / 10)));
      // graphic control extension: disposal 1, no transparency
      out.push(0x21, 0xf9, 0x04, 0x04, delay & 255, (delay >> 8) & 255, 0x00, 0x00);
      // image descriptor
      out.push(0x2c, 0, 0, 0, 0, width & 255, (width >> 8) & 255,
               height & 255, (height >> 8) & 255, 0x00);
      // image data
      out.push(8);
      const data = lzwEncode(fr.indices, 8);
      let p = 0;
      while (p < data.length) {
        const n = Math.min(255, data.length - p);
        out.push(n);
        for (let i = 0; i < n; i++) out.push(data[p + i]);
        p += n;
      }
      out.push(0x00);
    }
    out.push(0x3b);
    return new Uint8Array(out);
  }

  return { encode: encode, lzwEncode: lzwEncode };
});
