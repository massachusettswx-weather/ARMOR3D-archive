/* ARMOR3D subsurface temperature anomaly - equatorial Pacific */
"use strict";

/* NCEP 500 mb geopotential height anomaly palette - the WeatherBell table.
   Discrete 17 bands, cold extreme -> warm extreme; the white band is zero. */
const BAND_COLORS = [
  [0.078, 0.392, 0.824],   // deep blue
  [0.157, 0.510, 0.941],   // strong blue
  [0.235, 0.588, 0.961],   // blue
  [0.314, 0.647, 0.961],   // blue
  [0.471, 0.725, 0.980],   // light blue
  [0.588, 0.824, 0.980],   // light blue
  [0.706, 0.941, 0.980],   // pale cyan
  [0.882, 1.000, 1.000],   // very pale cyan
  [1.000, 1.000, 1.000],   // white (zero)
  [1.000, 0.980, 0.667],   // pale yellow
  [1.000, 0.910, 0.471],   // light yellow
  [1.000, 0.753, 0.235],   // yellow-orange
  [1.000, 0.627, 0.000],   // amber
  [1.000, 0.376, 0.000],   // orange
  [1.000, 0.196, 0.000],   // red-orange
  [0.882, 0.078, 0.000],   // red
  [0.647, 0.000, 0.000]    // dark red (warm extreme)
];
const NCOLD = 8;
const AMIN = -8.0, AMAX = 15.0;
const DEPTH_MAX = 500;

const C_TEXT = "#1f2937", C_MUTED = "#6b7280", C_LINE = "#374151";
const LAND_FILL = "#dcdcdc", LAND_EDGE = "#9a9a9a";

/* ------------------------------------------------------------------ state */
const state = {
  manifest: null,
  lut: null,
  depth: null,
  lons: null,
  mapLats: null,
  mapLons: null,
  day: 0,
  cache: new Map(),
  playing: false,
  timer: null,
  land: null,
  loading: true,
  palette: "ref",
  houseTable: null,
  refTable: null,
  mapView: "pacific",
  gifManual: false,
  gifReady: false
};

function bandEdges(vmin, vmax) {
  const h = 0.5 * Math.min(Math.abs(vmin), vmax) / NCOLD;
  const e = [];
  for (let i = 0; i <= NCOLD; i++) e.push(vmin + (-h - vmin) * i / NCOLD);
  for (let i = 0; i <= NCOLD; i++) e.push(h + (vmax - h) * i / NCOLD);
  return e;
}

/* The colour ramp.
   SMOOTH_PALETTE = true  - the 17 NCEP colours interpolated into a continuous
                            ramp, so the field reads as a graded field instead of
                            flat blocks; the white still sits on zero.
   SMOOTH_PALETTE = false - the hard 17 bands of the CPC table, which is what
                            WeatherBell draws.
   The colours are the same in both: the table sampled pixel by pixel from the
   CPC 500 mb geopotential height anomaly graphic. */
/* --------------------------------------------------------------- palettes */
/* Four colour maps for one field:
     ref   - the reference ramp: the colour bar we were given.  Magenta at the
             cold extreme, purple, indigo, violet, green, blue and pale cyan
             into a neutral band on zero, then yellow, tan, orange, red and
             dark red out to the brown tail.  The default.
     house - the house ramp, our own table for this archive.
     ncep  - the NCEP 500 mb geopotential height anomaly table (the one
             WeatherBell and the CPC draw), interpolated into a ramp.
     bands - that same table as the hard 17 bands.
   The value range, the encoding and the contours are identical for all
   four, so the colour map is a presentation choice and nothing else moves. */
const PALETTES = [
  { id: "ref",   label: "Reference ramp" },
  { id: "house", label: "House ramp" },
  { id: "ncep",  label: "NCEP 500 mb (smooth)" },
  { id: "bands", label: "NCEP 500 mb (hard bands)" }
];

/* Two windows on the same map, and the second one is the default: the
   equatorial Pacific the section covers, and the wide tropics behind it.
   The window is a crop of the stored map, so nothing is re-downloaded. */
const MAP_VIEWS = [
  { id: "tropics", label: "Tropics",
    lon0: 100, lon1: 290, lat0: -20, lat1: 20, latLabel: "20\u00b0S-20\u00b0N" },
  { id: "pacific", label: "Equatorial Pacific",
    lon0: 120, lon1: 280, lat0: -8, lat1: 8, latLabel: "8\u00b0S-8\u00b0N" }
];

function mapView() {
  return MAP_VIEWS.find(v => v.id === state.mapView) || MAP_VIEWS[1];
}

/* the rows and columns of the stored map that the window covers */
function mapCrop(v) {
  const lons = state.mapLons, lats = state.mapLats;
  const ncol = lons.length, nrow = lats.length;
  let c0 = 0, c1 = ncol, r0 = 0, r1 = nrow;
  for (let i = 0; i < ncol; i++) if (lons[i] >= v.lon0 - 1e-6) { c0 = i; break; }
  for (let i = ncol - 1; i >= 0; i--) if (lons[i] <= v.lon1 + 1e-6) { c1 = i + 1; break; }
  for (let i = 0; i < nrow; i++) if (lats[i] >= v.lat0 - 1e-6) { r0 = i; break; }
  for (let i = nrow - 1; i >= 0; i--) if (lats[i] <= v.lat1 + 1e-6) { r1 = i + 1; break; }
  return { r0: r0, r1: r1, c0: c0, c1: c1, flip: true };
}

/* the panel takes the window's own aspect, so the map is not stretched */
function mapAspect(v) {
  const c = mapCrop(v);
  return (c.r1 - c.r0) / (c.c1 - c.c0);
}

function rampNodes() {
  const nodes = [];
  for (let i = 0; i <= NCOLD; i++)
    nodes.push({ t: AMIN + (0 - AMIN) * i / NCOLD, c: BAND_COLORS[i] });
  for (let i = 1; i <= NCOLD; i++)
    nodes.push({ t: (AMAX - 0) * i / NCOLD, c: BAND_COLORS[NCOLD + i] });
  return nodes;
}

function buildLUT(kind) {
  const lut = new Uint8Array(256 * 3);

  /* the reference ramp: the supplied bar, neutral band on zero */
  if (kind === "ref") {
    const t = (state.refTable && state.refTable.colors) || [];
    if (t.length < 256) return lut;
    for (let i = 0; i < 256; i++) {
      lut[i * 3] = t[i][0];
      lut[i * 3 + 1] = t[i][1];
      lut[i * 3 + 2] = t[i][2];
    }
    return lut;
  }

  /* the house ramp: our own table, built in OKLab */
  if (kind === "house") {
    const t = (state.houseTable && state.houseTable.colors) || [];
    if (t.length < 256) return lut;
    for (let i = 0; i < 256; i++) {
      lut[i * 3] = t[i][0];
      lut[i * 3 + 1] = t[i][1];
      lut[i * 3 + 2] = t[i][2];
    }
    return lut;
  }

  /* the NCEP table as the hard bands the reference draws */
  if (kind === "bands") {
    const edges = bandEdges(AMIN, AMAX);
    for (let i = 0; i < 256; i++) {
      const v = AMIN + (i / 255) * (AMAX - AMIN);
      let k = 0;
      while (k < edges.length - 2 && v > edges[k + 1]) k++;
      const c = BAND_COLORS[k];
      lut[i * 3] = Math.round(c[0] * 255);
      lut[i * 3 + 1] = Math.round(c[1] * 255);
      lut[i * 3 + 2] = Math.round(c[2] * 255);
    }
    return lut;
  }

  /* the same 17 colours interpolated into a continuous ramp */
  const nodes = rampNodes();
  for (let i = 0; i < 256; i++) {
    const v = AMIN + (i / 255) * (AMAX - AMIN);
    let k = 0;
    while (k < nodes.length - 2 && v > nodes[k + 1].t) k++;
    const a = nodes[k], b = nodes[k + 1];
    const f = Math.max(0, Math.min(1, (v - a.t) / (b.t - a.t)));
    for (let j = 0; j < 3; j++)
      lut[i * 3 + j] = Math.round((a.c[j] + (b.c[j] - a.c[j]) * f) * 255);
  }
  return lut;
}

function paletteLabel(kind) {
  const p = PALETTES.find(x => x.id === kind);
  return p ? p.label : kind;
}

/* what the footer says about the colour table in use */
function colourTableNote(kind) {
  if (kind === "ref") return "Colour table: reference ramp";
  if (kind === "house") return "Colour table: house ramp (built for this archive)";
  return "Colour table: NCEP 500 mb geopotential height anomaly palette";
}

function deq(q) {
  if (q === 255) return NaN;
  return q / 254 * (AMAX - AMIN) + AMIN;
}

function fmtDate(iso) {
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const y = iso.slice(0, 4), m = parseInt(iso.slice(4, 6), 10), d = parseInt(iso.slice(6, 8), 10);
  return d + " " + months[m - 1] + " " + y;
}

/* the archive's days are "20250101"; the date inputs want "2025-01-01" */
const isoToDate = iso => iso.slice(0, 4) + "-" + iso.slice(4, 6) + "-" + iso.slice(6, 8);
const dateToIso = v => (v || "").replace(/-/g, "");

/* ------------------------------------------------------ the GIF's range --
   Any stretch of the archive can be animated: the range is a pair of dates.
   Until the user sets one, the range follows the selected day. */
const GIF_DAYS = 24;                       /* the default length, in days */

function gifSetRange(a, b) {
  const d = state.manifest.days;
  a = Math.max(0, Math.min(d.length - 1, a));
  b = Math.max(0, Math.min(d.length - 1, b));
  document.getElementById("gifFrom").value = isoToDate(d[a]);
  document.getElementById("gifTo").value = isoToDate(d[b]);
}

function gifRange() {
  const d = state.manifest.days;
  let a = d.indexOf(dateToIso(document.getElementById("gifFrom").value));
  let b = d.indexOf(dateToIso(document.getElementById("gifTo").value));
  if (a < 0) a = 0;
  if (b < 0) b = d.length - 1;
  if (a > b) { const t = a; a = b; b = t; }
  return { a: a, b: b, count: b - a + 1 };
}

function gifShowEstimate() {
  const r = gifRange();
  const w = parseInt(document.getElementById("gifSize").value, 10) || 640;
  document.getElementById("gifEstimate").textContent =
    fmtDate(state.manifest.days[r.a]) + " \u2013 " +
    fmtDate(state.manifest.days[r.b]) + " \u00b7 " + gifEstimate(r.count, w);
}

/* the range follows the selected day until the user sets one of their own */
function gifSyncToDay(i) {
  if (!state.gifReady || state.gifManual) return;
  const d = state.manifest.days;
  const b = Math.max(0, Math.min(d.length - 1, i));
  gifSetRange(Math.max(0, b - GIF_DAYS + 1), b);
  gifShowEstimate();
}

/* ------------------------------------------------------------------ fetch */
async function getJSON(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(url + " -> " + r.status);
  return r.json();
}

async function getBin(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(url + " -> " + r.status);
  const buf = await r.arrayBuffer();
  if (buf.byteLength === 0) return new Uint8Array(0);
  if (url.endsWith(".gz")) {
    const ds = new DecompressionStream("gzip");
    const out = new Response(new Blob([buf]).stream().pipeThrough(ds)).arrayBuffer();
    return new Uint8Array(await out);
  }
  return new Uint8Array(buf);
}

async function getJSONgz(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(url + " -> " + r.status);
  const buf = await r.arrayBuffer();
  const ds = new DecompressionStream("gzip");
  const out = new Response(new Blob([buf]).stream().pipeThrough(ds)).arrayBuffer();
  return JSON.parse(new TextDecoder().decode(await out));
}

/* -------------------------------------------------------------- utilities */
function fitCanvas(cv) {
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth, h = cv.clientHeight;
  cv.width = Math.round(w * dpr);
  cv.height = Math.round(h * dpr);
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w, h };
}

function drawGrid(ctx, grid, nrows, ncols, lut, x0, y0, w, h, smooth, crop) {
  /* a crop is a window on the grid: the rows and columns to draw, and
     whether the rows are flipped (the map runs south to north, the section
     runs shallow to deep) */
  const cr = crop || { r0: 0, r1: nrows, c0: 0, c1: ncols, flip: false };
  const rows = cr.r1 - cr.r0, cols = cr.c1 - cr.c0;
  const off = document.createElement("canvas");
  off.width = cols; off.height = rows;
  const octx = off.getContext("2d");
  const img = octx.createImageData(cols, rows);
  const d = img.data;
  for (let r = 0; r < rows; r++) {
    const sr = cr.flip ? (cr.r1 - 1 - r) : (cr.r0 + r);
    for (let c = 0; c < cols; c++) {
      const q = grid[sr * ncols + (cr.c0 + c)];
      const i = (r * cols + c) * 4;
      if (q === 255) { d[i] = 255; d[i + 1] = 255; d[i + 2] = 255; d[i + 3] = 0; }
      else {
        const v = Math.max(0, Math.min(255, q));
        d[i] = lut[v * 3]; d[i + 1] = lut[v * 3 + 1]; d[i + 2] = lut[v * 3 + 2]; d[i + 3] = 255;
      }
    }
  }
  octx.putImageData(img, 0, 0);
  ctx.save();
  ctx.imageSmoothingEnabled = smooth !== false;
  ctx.drawImage(off, x0, y0, w, h);
  ctx.restore();
}

function contourSegments(grid, nrows, ncols, level) {
  const segs = [];
  const at = (r, c) => {
    if (r < 0 || c < 0 || r >= nrows || c >= ncols) return NaN;
    return deq(grid[r * ncols + c]);
  };
  for (let r = 0; r < nrows - 1; r++) {
    for (let c = 0; c < ncols - 1; c++) {
      const a = at(r, c), b = at(r, c + 1), d = at(r + 1, c), e = at(r + 1, c + 1);
      if (isNaN(a) || isNaN(b) || isNaN(d) || isNaN(e)) continue;
      const idx = (a > level ? 8 : 0) | (b > level ? 4 : 0) | (e > level ? 2 : 0) | (d > level ? 1 : 0);
      if (idx === 0 || idx === 15) continue;
      const lerp = (v1, v2) => (level - v1) / (v2 - v1);
      const top = [c + lerp(a, b), r];
      const right = [c + 1, r + lerp(b, e)];
      const bottom = [c + lerp(d, e), r + 1];
      const left = [c, r + lerp(a, d)];
      const push = (p, q) => segs.push([p[0], p[1], q[0], q[1]]);
      switch (idx) {
        case 1: case 14: push(left, bottom); break;
        case 2: case 13: push(bottom, right); break;
        case 3: case 12: push(left, right); break;
        case 4: case 11: push(top, right); break;
        case 6: case 9: push(top, bottom); break;
        case 7: case 8: push(left, top); break;
        case 5: push(left, top); push(bottom, right); break;
        case 10: push(left, bottom); push(top, right); break;
      }
    }
  }
  return segs;
}

/* Contour segments for every 1 degC level, computed once when the day is
   loaded: the section is on a 5 m grid now, so the lines are smooth, and
   they are reused for every redraw of that day.
   The grid is walked once and every level is tested on the same cell, which
   keeps a GIF render (a day per frame) quick. */
function buildContours(grid, nrows, ncols) {
  const levels = [];
  for (let lv = -7; lv <= 12; lv++) levels.push(lv);
  const out = levels.map(() => []);
  const n = nrows * ncols;

  /* the values, decoded once */
  const v = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const q = grid[i];
    v[i] = q === 255 ? NaN : q / 254 * (AMAX - AMIN) + AMIN;
  }

  for (let r = 0; r < nrows - 1; r++) {
    for (let c = 0; c < ncols - 1; c++) {
      const i0 = r * ncols + c;
      const a = v[i0], b = v[i0 + 1], d = v[i0 + ncols], e = v[i0 + ncols + 1];
      if (isNaN(a) || isNaN(b) || isNaN(d) || isNaN(e)) continue;
      for (let k = 0; k < levels.length; k++) {
        const level = levels[k];
        const idx = (a > level ? 8 : 0) | (b > level ? 4 : 0) |
                    (e > level ? 2 : 0) | (d > level ? 1 : 0);
        if (idx === 0 || idx === 15) continue;
        const segs = out[k];
        const lerp = (v1, v2) => (level - v1) / (v2 - v1);
        const top = [c + lerp(a, b), r];
        const right = [c + 1, r + lerp(b, e)];
        const bottom = [c + lerp(d, e), r + 1];
        const left = [c, r + lerp(a, d)];
        const push = (p, q) => segs.push([p[0], p[1], q[0], q[1]]);
        switch (idx) {
          case 1: case 14: push(left, bottom); break;
          case 2: case 13: push(bottom, right); break;
          case 3: case 12: push(left, right); break;
          case 4: case 11: push(top, right); break;
          case 6: case 9: push(top, bottom); break;
          case 7: case 8: push(left, top); break;
          case 5: push(left, top); push(bottom, right); break;
          case 10: push(left, bottom); push(top, right); break;
        }
      }
    }
  }
  return out;
}

/* The handle, on the graphic itself.  It is drawn with a light halo so it
   reads over any colour of the field. */
function drawHandle(ctx, x, y, fs) {
  const k = fs || 1;
  ctx.save();
  ctx.font = "bold " + (13 * k).toFixed(1) + "px Helvetica, Arial, sans-serif";
  ctx.textAlign = "right";
  ctx.textBaseline = "top";
  ctx.lineWidth = 3;
  ctx.strokeStyle = "rgba(255,255,255,0.85)";
  ctx.strokeText("@Massachusettswx", x, y);
  ctx.fillStyle = C_TEXT;
  ctx.fillText("@Massachusettswx", x, y);
  ctx.restore();
}

/* ----------------------------------------------------------------- drawing */
/* The section panel, drawn into any context.  The page canvas and the GIF
   frames share this code; only the size, the palette and the smoothing
   differ. */
function drawSectionInto(ctx, w, h, data, o) {
  const T = o.T, B = o.B;
  const ph = h - T - B;
  const fs = o.fs || 1;
  const nlev = state.depth.length, nlon = state.lons.length;
  const v = mapView();

  /* The panel's longitude window is the map's window, so the map above and
     the section below line up: the same x is the same longitude in both, and
     the section runs the full width of the panel. */
  const wlon0 = v.lon0, wlon1 = v.lon1;
  const xOf = lon => (lon - wlon0) / (wlon1 - wlon0) * w;

  /* the section's own data inside that window */
  const dlon0 = state.lons[0], dlon1 = state.lons[nlon - 1];
  const lo = Math.max(wlon0, dlon0), hi = Math.min(wlon1, dlon1);
  const hasData = hi > lo;
  const dx0 = hasData ? xOf(lo) : 0, dx1 = hasData ? xOf(hi) : 0;
  const c0 = hasData ? Math.max(0, Math.round((lo - dlon0) / (dlon1 - dlon0) * (nlon - 1))) : 0;
  const c1 = hasData ? Math.min(nlon, Math.round((hi - dlon0) / (dlon1 - dlon0) * (nlon - 1)) + 1) : 0;
  const xOfCol = c => xOf(dlon0 + c / (nlon - 1) * (dlon1 - dlon0));

  /* the field */
  if (hasData) {
    drawGrid(ctx, data.sec, nlev, nlon, o.lut, dx0, T, dx1 - dx0, ph, o.smooth,
             { r0: 0, r1: nlev, c0: c0, c1: c1, flip: false });
  }

  /* contour lines every 1 degC */
  ctx.save();
  ctx.beginPath();
  ctx.rect(dx0, T, dx1 - dx0, ph);
  ctx.clip();
  ctx.strokeStyle = "rgba(17,24,39,0.28)";
  ctx.lineWidth = 0.6;
  /* the contour segments are computed once per day, when the day is
     loaded, and reused for every redraw of that day */
  const cont = data.contours;
  for (let k = 0; k < cont.length; k++) {
    const segs = cont[k];
    ctx.beginPath();
    for (const s of segs) {
      const x0 = xOfCol(s[0]);
      const y0 = T + s[1] / (nlev - 1) * ph;
      const x1 = xOfCol(s[2]);
      const y1 = T + s[3] / (nlev - 1) * ph;
      ctx.moveTo(x0, y0); ctx.lineTo(x1, y1);
    }
    ctx.stroke();
  }
  ctx.restore();

  /* 20 degC isotherms */
  const zy = d => T + d / DEPTH_MAX * ph;
  const isoY = q => q === 255 ? NaN : q * 2;
  ctx.lineWidth = 2.0; ctx.strokeStyle = "#0b0b0b";
  drawIso(ctx, data.iso, nlon, xOfCol, zy, isoY, false);
  ctx.lineWidth = 1.6; ctx.setLineDash([5, 4]);
  drawIso(ctx, data.isoc, nlon, xOfCol, zy, isoY, true);
  ctx.setLineDash([]);

  /* frame: the panel is as wide as the map above it */
  ctx.strokeStyle = C_LINE; ctx.lineWidth = 1;
  ctx.strokeRect(0.5, T + 0.5, w - 1, ph - 1);

  /* depth axis, inside the panel: the field runs to the edge, so the labels
     sit on it with a light halo */
  ctx.font = (12 * fs).toFixed(1) + "px Helvetica, Arial, sans-serif";
  ctx.textAlign = "right"; ctx.textBaseline = "middle";
  ctx.lineWidth = 3; ctx.strokeStyle = "rgba(255,255,255,0.85)";
  for (let d = 0; d <= DEPTH_MAX; d += 100) {
    /* the end labels sit just inside the panel, not straddling its edge */
    const y = Math.max(T + 7, Math.min(T + ph - 7, zy(d)));
    ctx.strokeText(String(d), dx0 + 40, y);
    ctx.fillStyle = C_TEXT;
    ctx.fillText(String(d), dx0 + 40, y);
  }
  ctx.save();
  ctx.translate(dx0 + 10, T + ph / 2); ctx.rotate(-Math.PI / 2);
  ctx.textAlign = "center";
  ctx.strokeText("Depth (m)", 0, 0);
  ctx.fillStyle = C_TEXT; ctx.fillText("Depth (m)", 0, 0);
  ctx.restore();

  /* longitude axis */
  ctx.textBaseline = "top"; ctx.fillStyle = C_TEXT;
  for (let t = 120; t <= 280; t += 20) {
    const x = xOf(t);
    let lab = t === 180 ? "180°" : (t < 180 ? t + "°E" : (360 - t) + "°W");
    ctx.textAlign = (x < 34) ? "left" : (x > w - 34 ? "right" : "center");
    ctx.fillText(lab, x, T + ph + 4);
  }
  ctx.textAlign = "center";
  ctx.fillText("Longitude", (dx0 + dx1) / 2, T + ph + 19);

  /* colour bar */
  const cbY = T + ph + 40, cbH = 12;
  const bw = dx1 - dx0, n = o.lut.length / 3;
  for (let i = 0; i < n; i++) {
    ctx.fillStyle = "rgb(" + o.lut[i * 3] + "," + o.lut[i * 3 + 1] + "," + o.lut[i * 3 + 2] + ")";
    ctx.fillRect(dx0 + i / n * bw, cbY, bw / n + 1, cbH);
  }
  ctx.strokeStyle = C_LINE; ctx.lineWidth = 1;
  ctx.strokeRect(dx0 + 0.5, cbY + 0.5, bw - 1, cbH - 1);
  ctx.fillStyle = C_TEXT; ctx.font = (11 * fs).toFixed(1) + "px Helvetica, Arial, sans-serif";
  ctx.textBaseline = "top";
  for (let v = -8; v <= 15; v++) {
    const x = dx0 + (v - AMIN) / (AMAX - AMIN) * bw;
    ctx.textAlign = (v === -8) ? "left" : (v === 15 ? "right" : "center");
    ctx.fillText(String(v), x, cbY + cbH + 3);
  }
  ctx.textAlign = "center";
  ctx.fillText("Temperature anomaly (°C)", (dx0 + dx1) / 2, cbY + cbH + 18);

  /* the handle, under the colour bar's right end */
  drawHandle(ctx, w - 10, cbY + cbH + 16, fs);
}

function drawSection(data) {
  const cv = document.getElementById("sec");
  const cssW = cv.clientWidth;
  cv.style.height = Math.round(cssW * 0.34) + 96 + "px";
  const { ctx, w, h } = fitCanvas(cv);
  ctx.clearRect(0, 0, w, h);
  drawSectionInto(ctx, w, h, data, {
    lut: state.lut, smooth: true, fs: 1, T: 8, B: 86
  });
}

function drawIso(ctx, arr, nlon, xOfCol, zy, isoY, dashed) {
  ctx.beginPath();
  let started = false;
  for (let c = 0; c < nlon; c++) {
    const v = isoY(arr[c]);
    if (isNaN(v)) { started = false; continue; }
    const x = xOfCol(c);
    const y = zy(v);
    if (!started) { ctx.moveTo(x, y); started = true; }
    else ctx.lineTo(x, y);
  }
  ctx.stroke();
}

function drawMapInto(ctx, w, h, data, o) {
  const nrow = data.nrow || state.mapLats.length, ncol = data.ncol || state.mapLons.length;
  const v = mapView();
  drawGrid(ctx, data.map, nrow, ncol, o.lut, 0, 0, w, h, o.smooth, mapCrop(v));
  if (state.land) drawLand(ctx, w, h, v);
  ctx.strokeStyle = "rgba(17,24,39,0.55)"; ctx.lineWidth = 0.8;
  ctx.strokeRect(0.5, 0.5, w - 1, h - 1);

  /* the section's extent, when the map is wider than the section itself */
  const nlon = state.lons.length;
  const dlon0 = state.lons[0], dlon1 = state.lons[nlon - 1];
  if (dlon0 > v.lon0 + 1 || dlon1 < v.lon1 - 1) {
    const bx0 = (dlon0 - v.lon0) / (v.lon1 - v.lon0) * w;
    const bx1 = (dlon1 - v.lon0) / (v.lon1 - v.lon0) * w;
    ctx.strokeStyle = "rgba(17,24,39,0.8)"; ctx.lineWidth = 1.4;
    ctx.strokeRect(bx0 + 0.5, 0.5, bx1 - bx0 - 1, h - 1);
    ctx.font = (11 * (o.fs || 1)).toFixed(1) + "px Helvetica, Arial, sans-serif";
    ctx.textAlign = "right"; ctx.textBaseline = "top";
    ctx.lineWidth = 3; ctx.strokeStyle = "rgba(255,255,255,0.85)";
    ctx.strokeText("box = the section below", w - 6, 6);
    ctx.fillStyle = C_MUTED;
    ctx.fillText("box = the section below", w - 6, 6);
  }
}

function drawMap(data) {
  const cv = document.getElementById("map");
  const cssW = cv.clientWidth;
  cv.style.height = Math.round(cssW * mapAspect(mapView())) + "px";
  const { ctx, w, h } = fitCanvas(cv);
  ctx.clearRect(0, 0, w, h);
  drawMapInto(ctx, w, h, data, { lut: state.lut, smooth: true, fs: 1 });
  const v = mapView();
  document.getElementById("maptitle").textContent =
    "Surface temperature anomaly (0 m) \u00b7 " + v.latLabel;
}

function drawLand(ctx, w, h, v) {
  const x0 = v.lon0, x1 = v.lon1, y0 = v.lat0, y1 = v.lat1;
  const sx = w / (x1 - x0), sy = h / (y1 - y0);
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, w, h);
  ctx.clip();
  ctx.fillStyle = LAND_FILL;
  ctx.strokeStyle = LAND_EDGE;
  ctx.lineWidth = 0.5;
  for (const ring of state.land) {
    /* The rings come in mixed longitude frames - one coastline is west of
       Greenwich, the rest east of it - so they are put into the map's
       frame and unwrapped.  Without that, a coast that crosses Greenwich
       or the antimeridian is drawn as a streak across the panel, and a
       coast in the other frame is drawn off the edge of it. */
    const lons = [];
    for (let i = 0; i < ring.length; i++) {
      const x = ((ring[i][0] % 360) + 360) % 360;
      if (i === 0) { lons.push(x); continue; }
      let d = x - lons[i - 1];
      while (d > 180) d -= 360;
      while (d < -180) d += 360;
      lons.push(lons[i - 1] + d);
    }
    /* and shifted to wherever it overlaps the window */
    let best = null, bestOv = -Infinity;
    for (const s of [0, 360, -360, 720, -720]) {
      const xs = new Array(lons.length);
      let lo = Infinity, hi = -Infinity;
      for (let i = 0; i < lons.length; i++) {
        xs[i] = lons[i] + s;
        if (xs[i] < lo) lo = xs[i];
        if (xs[i] > hi) hi = xs[i];
      }
      const ov = Math.min(hi, x1) - Math.max(lo, x0);
      if (ov > bestOv) { bestOv = ov; best = xs; }
    }
    const px = i => (best[i] - x0) * sx;
    const py = i => h - (ring[i][1] - y0) * sy;
    /* clip to the polygon, then fill the whole frame: that is a real map
       clip, so land that runs off the edge of the window is cut cleanly */
    ctx.save();
    ctx.beginPath();
    for (let i = 0; i < ring.length; i++) {
      if (i === 0) ctx.moveTo(px(i), py(i)); else ctx.lineTo(px(i), py(i));
    }
    ctx.closePath();
    ctx.clip();
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
    ctx.beginPath();
    for (let i = 0; i < ring.length; i++) {
      if (i === 0) ctx.moveTo(px(i), py(i)); else ctx.lineTo(px(i), py(i));
    }
    ctx.stroke();
  }
  ctx.restore();
}

/* ------------------------------------------------------------- day loading */
async function loadDay(i) {
  const iso = state.manifest.days[i];
  if (state.cache.has(iso)) return state.cache.get(iso);
  const buf = await getBin("data/day_" + iso + ".bin.gz");
  const dv = new DataView(buf.buffer);
  let p = 0;
  const nlev = dv.getUint32(p, true); p += 4;
  const nlon = dv.getUint32(p, true); p += 4;
  const nrow = dv.getUint32(p, true); p += 4;
  const ncol = dv.getUint32(p, true); p += 4;
  const base = buf.byteOffset;
  const sec = new Uint8Array(buf.buffer, base + p, nlev * nlon); p += nlev * nlon;
  const iso1 = new Uint8Array(buf.buffer, base + p, nlon); p += nlon;
  const iso2 = new Uint8Array(buf.buffer, base + p, nlon); p += nlon;
  const map = new Uint8Array(buf.buffer, base + p, nrow * ncol); p += nrow * ncol;
  const rec = { sec, iso: iso1, isoc: iso2, map, nrow, ncol,
                contours: buildContours(sec, nlev, nlon) };
  state.cache.set(iso, rec);
  return rec;
}

async function show(i) {
  const days = state.manifest.days;
  i = Math.max(0, Math.min(days.length - 1, i));
  state.day = i;
  gifSyncToDay(i);
  const rec = await loadDay(i);
  const iso = days[i];
  document.getElementById("desc").textContent =
    "ARMOR3D daily mean, " + fmtDate(iso) + " · anomaly vs " + state.manifest.baseline;
  document.getElementById("stamp").textContent =
    "max " + state.manifest.latest_max + "  min " + state.manifest.latest_min;
  document.getElementById("slider").value = i;
  drawSection(rec);
  drawMap(rec);
}

function play(on) {
  state.playing = on;
  const b = document.getElementById("play");
  b.innerHTML = on ? "❚❚ Pause" : "▶ Play";
  if (state.timer) { clearInterval(state.timer); state.timer = null; }
  if (on) {
    state.timer = setInterval(() => {
      const days = state.manifest.days;
      show((state.day + 1) % days.length);
    }, 260);
  }
}

/* -------------------------------------------------------------- GIF export */
/* The animation is written in the browser by our own GIF89a writer: the
   palette is ours (240 field colours and 16 chrome colours), so every frame
   goes in as palette indices and nothing is quantised twice.
   The field is drawn with the smoothing off, so each field pixel is exactly
   one palette entry; the chrome (text, coastline, axes) is matched to the
   nearest palette colour. */
const GIF_RAMP = 240;
const GIF_CHROME = [
  [255, 255, 255],   /* 240 background, and missing data */
  [31, 41, 55],      /* 241 text */
  [11, 11, 11],      /* 242 isotherm */
  [220, 220, 220],   /* 243 land */
  [154, 154, 154],   /* 244 land edge */
  [107, 114, 128],   /* 245 muted */
  [199, 206, 214],   /* 246 axis ticks */
  [55, 65, 81],      /* 247 frame */
  [68, 76, 87],      /* 248 contours */
  [242, 244, 247],   /* 249 near white */
  [176, 184, 194],   /* 250 */
  [224, 228, 233],   /* 251 */
  [136, 146, 160],   /* 252 */
  [42, 52, 66],      /* 253 */
  [120, 130, 145],   /* 254 */
  [0, 0, 0]          /* 255 */
];

function gifPalette() {
  const pal = [];
  for (let i = 0; i < GIF_RAMP; i++) {
    const k = Math.round(i * 255 / (GIF_RAMP - 1));
    pal.push([state.lut[k * 3], state.lut[k * 3 + 1], state.lut[k * 3 + 2]]);
  }
  for (const c of GIF_CHROME) pal.push(c);
  return pal;
}

/* The field colours, addressed by the encoded value, so the pixels that go
   into the GIF are exact palette entries. */
function gifFieldLut(pal) {
  const lut = new Uint8Array(256 * 3);
  for (let q = 0; q < 255; q++) {
    const i = Math.round(q * (GIF_RAMP - 1) / 254);
    lut[q * 3] = pal[i][0];
    lut[q * 3 + 1] = pal[i][1];
    lut[q * 3 + 2] = pal[i][2];
  }
  lut[255 * 3] = 255; lut[255 * 3 + 1] = 255; lut[255 * 3 + 2] = 255;
  return lut;
}

function makeQuantizer(pal) {
  const exact = new Map();
  for (let i = 0; i < pal.length; i++) {
    const key = (pal[i][0] << 16) | (pal[i][1] << 8) | pal[i][2];
    if (!exact.has(key)) exact.set(key, i);
  }
  return { pal: pal, exact: exact, cube: new Int16Array(32768).fill(-1) };
}

function nearestPal(q, r, g, b) {
  let best = 0, bd = Infinity;
  const p = q.pal;
  for (let i = 0; i < p.length; i++) {
    const dr = p[i][0] - r, dg = p[i][1] - g, db = p[i][2] - b;
    const d = dr * dr * 3 + dg * dg * 6 + db * db;   /* green counts most */
    if (d < bd) { bd = d; best = i; }
  }
  return best;
}

function quantize(q, img, w, h) {
  const out = new Uint8Array(w * h);
  const d = img.data, exact = q.exact, cube = q.cube;
  for (let i = 0, p = 0; i < out.length; i++, p += 4) {
    const r = d[p], g = d[p + 1], b = d[p + 2];
    const key = (r << 16) | (g << 8) | b;
    let idx = exact.get(key);
    if (idx === undefined) {
      const ci = ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3);
      idx = cube[ci];
      if (idx < 0) { idx = nearestPal(q, r, g, b); cube[ci] = idx; }
    }
    out[i] = idx;
  }
  return out;
}

/* What an animation will cost.  Both numbers are measured on this page's
   own data, so they are close enough to plan with: a wide frame costs more
   bytes and more time per frame. */
const GIF_COST = { 480: 50, 640: 75, 800: 85, 1000: 95 };
const GIF_TIME = { 480: 0.14, 640: 0.20, 800: 0.24, 1000: 0.29 };

function fmtDuration(sec) {
  if (sec < 90) return Math.round(sec) + " seconds";
  return Math.round(sec / 60) + " minutes";
}

function gifEstimate(frames, width) {
  const kb = (GIF_COST[width] || 85) * frames;
  const sec = (GIF_TIME[width] || 0.24) * frames;
  const size = kb > 1024 ? (kb / 1024).toFixed(1) + " MB" : Math.round(kb) + " kB";
  return frames + " frames at " + width + " px ≈ " + size +
         ", about " + fmtDuration(sec);
}

function gifSize(w) {
  const headH = 44, mapH = Math.round(w * mapAspect(mapView())),
        secH = Math.round(w * 0.30) + 78, footH = 24;
  return { w: w, h: headH + mapH + secH + footH,
           headH: headH, mapH: mapH, secH: secH, footH: footH };
}

function drawGifFrame(ctx, S, data, iso, o) {
  const w = S.w, fs = o.fs;
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";

  /* header */
  ctx.fillStyle = C_TEXT;
  ctx.font = "bold " + (16 * fs).toFixed(1) + "px Helvetica, Arial, sans-serif";
  ctx.fillText("ARMOR3D subsurface temperature anomaly", 8, 20 * fs);
  ctx.textAlign = "right";
  ctx.font = (14 * fs).toFixed(1) + "px Helvetica, Arial, sans-serif";
  ctx.fillText(fmtDate(iso), w - 8, 20 * fs);
  ctx.textAlign = "left";
  ctx.fillStyle = C_MUTED;
  ctx.font = (11.5 * fs).toFixed(1) + "px Helvetica, Arial, sans-serif";
  ctx.fillText("Equatorial Pacific · 5°S-5°N band mean · 0-500 m", 8, 35 * fs);

  /* the surface map */
  ctx.save();
  ctx.translate(0, S.headH);
  drawMapInto(ctx, w, S.mapH, data, { lut: o.lut, smooth: false, fs: fs });
  ctx.restore();

  /* the section */
  ctx.save();
  ctx.translate(0, S.headH + S.mapH);
  drawSectionInto(ctx, w, S.secH, data, {
    lut: o.lut, smooth: false, fs: fs, T: 6, B: 78
  });
  ctx.restore();

  /* footer: where the data came from.  The handle is on the graphic itself,
     under the colour bar, so it is not repeated down here. */
  const fy = S.headH + S.mapH + S.secH;
  ctx.fillStyle = C_MUTED;
  ctx.font = (10.5 * fs).toFixed(1) + "px Helvetica, Arial, sans-serif";
  ctx.textAlign = "left";
  ctx.fillText("Data: Copernicus Marine Service, ARMOR3D (CLS)", 8, fy + 15 * fs);
}

async function buildGif(opts, onProgress) {
  const days = state.manifest.days;
  const start = Math.max(0, Math.min(days.length - 1, opts.start));
  const end = Math.max(start, Math.min(days.length - 1, opts.end));
  const count = end - start + 1;
  const S = gifSize(opts.width);
  const pal = gifPalette();
  const fieldLut = gifFieldLut(pal);
  const quant = makeQuantizer(pal);
  const cv = document.createElement("canvas");
  cv.width = S.w; cv.height = S.h;
  const ctx = cv.getContext("2d", { willReadFrequently: true });
  const frames = [];
  const t0 = performance.now();
  for (let k = 0; k < count; k++) {
    if (opts.signal && opts.signal.cancelled) return null;
    const i = start + k;
    const had = state.cache.has(days[i]);
    const rec = await loadDay(i);
    /* the day is only needed for this frame: the page's cache would
       otherwise hold a whole archive of them (a 700 frame animation is
       hundreds of megabytes of records) */
    if (!had && i !== state.day) state.cache.delete(days[i]);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, S.w, S.h);
    drawGifFrame(ctx, S, rec, days[i], {
      lut: fieldLut, fs: opts.width >= 800 ? 1.15 : 1
    });
    const img = ctx.getImageData(0, 0, S.w, S.h);
    frames.push({ indices: quantize(quant, img, S.w, S.h), delayMs: opts.delay });
    if (onProgress) onProgress(k + 1, count, (performance.now() - t0) / 1000);
    await new Promise(r => setTimeout(r, 0));
  }
  const bytes = GifWriter.encode(S.w, S.h, pal, frames, 0);
  return { bytes: bytes, w: S.w, h: S.h, frames: count,
           first: days[start], last: days[end] };
}

/* -------------------------------------------------------------------- init */
async function init() {
  try {
    state.houseTable = await getJSON("data/palette_house.json");
  } catch (e) { state.houseTable = null; }
  try {
    state.refTable = await getJSON("data/palette_rainbow.json");
  } catch (e) { state.refTable = null; }
  state.palette = "ref";
  state.lut = buildLUT(state.palette);
  const manifest = await getJSON("data/manifest.json");
  state.manifest = manifest;

  const st = await getBin("data/static.bin");
  const dv = new DataView(st.buffer);
  let p = 0;
  const nlev = dv.getUint32(p, true); p += 4;
  const nlon = dv.getUint32(p, true); p += 4;
  const nrow = dv.getUint32(p, true); p += 4;
  const ncol = dv.getUint32(p, true); p += 4;
  const sb = st.byteOffset;
  state.depth = new Float32Array(st.buffer, sb + p, nlev); p += nlev * 4;
  state.lons = new Float32Array(st.buffer, sb + p, nlon); p += nlon * 4;
  state.mapLats = new Float32Array(st.buffer, sb + p, nrow); p += nrow * 4;
  state.mapLons = new Float32Array(st.buffer, sb + p, ncol); p += ncol * 4;

  try {
    state.land = await getJSON("assets/land.json");
  } catch (e) { state.land = null; }

  const slider = document.getElementById("slider");
  slider.max = manifest.days.length - 1;
  slider.value = manifest.days.length - 1;
  slider.addEventListener("input", e => show(parseInt(e.target.value, 10)));
  document.getElementById("play").addEventListener("click", () => play(!state.playing));
  document.getElementById("prev").addEventListener("click", () => show(state.day - 1));
  document.getElementById("next").addEventListener("click", () => show(state.day + 1));
  document.getElementById("latest").addEventListener("click", () => show(manifest.days.length - 1));

  /* the colour map */
  const palSel = document.getElementById("palette");
  palSel.value = state.palette;
  palSel.addEventListener("change", () => {
    state.palette = palSel.value;
    state.lut = buildLUT(state.palette);
    document.getElementById("colortable").textContent = colourTableNote(state.palette);
    show(state.day);
  });

  /* the map window */
  const mapSel = document.getElementById("mapview");
  mapSel.value = state.mapView;
  mapSel.addEventListener("change", () => {
    state.mapView = mapSel.value;
    show(state.day);
  });

  /* the GIF */
  const gFrom = document.getElementById("gifFrom");
  const gTo = document.getElementById("gifTo");
  const gFollow = document.getElementById("gifFollow");
  const gSpeed = document.getElementById("gifSpeed");
  const gSpeedOut = document.getElementById("gifSpeedOut");
  const gSize = document.getElementById("gifSize");
  const gMake = document.getElementById("gifMake");
  const gStatus = document.getElementById("gifStatus");
  const gPreview = document.getElementById("gifPreview");
  const gDownload = document.getElementById("gifDownload");
  const speedOut = () => { gSpeedOut.textContent = gSpeed.value + " ms / frame"; };
  speedOut();
  gSpeed.addEventListener("input", speedOut);
  const gCancel = document.getElementById("gifCancel");
  const gEstimate = document.getElementById("gifEstimate");
  let signal = null;

  /* any stretch of the archive: the range is a pair of dates, and until the
     user sets one it follows the selected day */
  gFrom.min = gTo.min = isoToDate(manifest.days[0]);
  gFrom.max = gTo.max = isoToDate(manifest.days[manifest.days.length - 1]);
  const takeRange = () => {
    state.gifManual = true;
    gFollow.classList.add("on");
    gifShowEstimate();
  };
  gFrom.addEventListener("change", takeRange);
  gTo.addEventListener("change", takeRange);
  gFollow.addEventListener("click", () => {
    state.gifManual = false;
    gFollow.classList.remove("on");
    gifSyncToDay(state.day);
  });
  gSize.addEventListener("change", gifShowEstimate);
  state.gifReady = true;
  gifSyncToDay(state.day);

  gCancel.addEventListener("click", () => {
    if (signal) { signal.cancelled = true; gStatus.textContent = "cancelling…"; }
  });

  gMake.addEventListener("click", async () => {
    gMake.disabled = true;
    gCancel.classList.add("on");
    /* clear what is on screen first: a stale preview must never be
       mistaken for the one just rendered */
    gPreview.removeAttribute("src");
    gPreview.classList.remove("on");
    gDownload.classList.remove("on");
    gDownload.removeAttribute("href");
    const range = gifRange();
    const frames = range.count;
    const width = parseInt(gSize.value, 10) || 640;
    gStatus.textContent = "starting … " + gifEstimate(frames, width);
    signal = { cancelled: false };
    try {
      const res = await buildGif({
        start: range.a, end: range.b,
        delay: parseInt(gSpeed.value, 10) || 300,
        width: width,
        signal: signal
      }, (done, total, elapsed) => {
        const left = done > 0 ? (total - done) * (elapsed / done) : 0;
        gStatus.textContent = "rendering frame " + done + " of " + total +
          " · " + Math.round(elapsed) + " s elapsed" +
          (left > 2 ? " · about " + fmtDuration(left) + " to go" : "");
      });
      if (!res) { gStatus.textContent = "cancelled"; return; }
      const blob = new Blob([res.bytes], { type: "image/gif" });
      if (gPreview.dataset.url) URL.revokeObjectURL(gPreview.dataset.url);
      const url = URL.createObjectURL(blob);
      gPreview.dataset.url = url;
      gPreview.src = url;
      gPreview.classList.add("on");
      gDownload.classList.add("on");
      gDownload.href = url;
      gDownload.download = "armor3d_" + res.first + "_" + res.last + "_" + res.frames + "f.gif";
      gStatus.textContent = res.w + " × " + res.h + " px · " + res.frames +
        " frames · " + (blob.size / 1024).toFixed(0) + " kB";
    } catch (err) {
      gStatus.textContent = "failed: " + err.message;
    } finally {
      gMake.disabled = false;
      gCancel.classList.remove("on");
      signal = null;
    }
  });
  document.getElementById("d0").textContent = fmtDate(manifest.days[0]);
  document.getElementById("d1").textContent = fmtDate(manifest.days[manifest.days.length - 1]);
  document.getElementById("updated").textContent =
    "Archive " + manifest.days.length + " days, last updated " + manifest.updated;

  window.addEventListener("resize", () => show(state.day));
  document.addEventListener("keydown", e => {
    if (e.key === "ArrowLeft") show(state.day - 1);
    if (e.key === "ArrowRight") show(state.day + 1);
  });

  await show(manifest.days.length - 1);
  document.getElementById("loading").classList.add("done");
}

init().catch(err => {
  document.getElementById("loading").textContent = "failed: " + err.message;
  console.error(err);
});
