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
const AMIN = -8.0, AMAX = 12.0;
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
  hov: null,
  day: 0,
  cache: new Map(),
  playing: false,
  timer: null,
  land: null,
  loading: true
};

function bandEdges(vmin, vmax) {
  const h = 0.5 * Math.min(Math.abs(vmin), vmax) / NCOLD;
  const e = [];
  for (let i = 0; i <= NCOLD; i++) e.push(vmin + (-h - vmin) * i / NCOLD);
  for (let i = 0; i <= NCOLD; i++) e.push(h + (vmax - h) * i / NCOLD);
  return e;
}

function buildLUT() {
  const lut = new Uint8Array(256 * 3);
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

function drawGrid(ctx, grid, nrows, ncols, lut, x0, y0, w, h, smooth) {
  const off = document.createElement("canvas");
  off.width = ncols; off.height = nrows;
  const octx = off.getContext("2d");
  const img = octx.createImageData(ncols, nrows);
  const d = img.data;
  for (let r = 0; r < nrows; r++) {
    for (let c = 0; c < ncols; c++) {
      const q = grid[r * ncols + c];
      const i = (r * ncols + c) * 4;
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

/* ----------------------------------------------------------------- drawing */
function drawSection(data) {
  const cv = document.getElementById("sec");
  const cssW = cv.clientWidth;
  cv.style.height = Math.round(cssW * 0.28) + 96 + "px";
  const { ctx, w, h } = fitCanvas(cv);
  ctx.clearRect(0, 0, w, h);

  const L = 52, R = 10, T = 8, B = 86;
  const pw = w - L - R, ph = h - T - B;
  const nlev = state.depth.length, nlon = state.lons.length;

  drawGrid(ctx, data.sec, nlev, nlon, state.lut, L, T, pw, ph, true);

  /* contour lines every 1 degC */
  ctx.save();
  ctx.beginPath();
  ctx.rect(L, T, pw, ph);
  ctx.clip();
  ctx.strokeStyle = "rgba(17,24,39,0.28)";
  ctx.lineWidth = 0.6;
  for (let lv = -7; lv <= 11; lv++) {
    const segs = contourSegments(data.sec, nlev, nlon, lv);
    ctx.beginPath();
    for (const s of segs) {
      const x0 = L + s[0] / (nlon - 1) * pw;
      const y0 = T + s[1] / (nlev - 1) * ph;
      const x1 = L + s[2] / (nlon - 1) * pw;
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
  drawIso(ctx, data.iso, nlon, L, pw, ph, zy, isoY, false);
  ctx.lineWidth = 1.6; ctx.setLineDash([5, 4]);
  drawIso(ctx, data.isoc, nlon, L, pw, ph, zy, isoY, true);
  ctx.setLineDash([]);

  /* frame */
  ctx.strokeStyle = C_LINE; ctx.lineWidth = 1;
  ctx.strokeRect(L + 0.5, T + 0.5, pw - 1, ph - 1);

  /* depth axis */
  ctx.fillStyle = C_TEXT; ctx.font = "12px Helvetica, Arial, sans-serif";
  ctx.textAlign = "right"; ctx.textBaseline = "middle";
  for (let d = 0; d <= DEPTH_MAX; d += 100) {
    const y = zy(d);
    ctx.fillText(String(d), L - 8, y);
    ctx.strokeStyle = "#c7ced6";
    ctx.beginPath(); ctx.moveTo(L - 4, y); ctx.lineTo(L, y); ctx.stroke();
  }
  ctx.save();
  ctx.translate(16, T + ph / 2); ctx.rotate(-Math.PI / 2);
  ctx.textAlign = "center"; ctx.fillText("Depth (m)", 0, 0);
  ctx.restore();

  /* longitude axis */
  ctx.textAlign = "center"; ctx.textBaseline = "top";
  const lo0 = state.lons[0], lo1 = state.lons[nlon - 1];
  for (let t = 120; t <= 280; t += 20) {
    const x = L + (t - lo0) / (lo1 - lo0) * pw;
    let lab = t === 180 ? "180°" : (t < 180 ? t + "°E" : (360 - t) + "°W");
    ctx.fillText(lab, x, T + ph + 4);
  }
  ctx.fillText("Longitude", L + pw / 2, T + ph + 19);

  /* colour bar */
  const cbY = T + ph + 40, cbH = 12;
  const n = state.lut.length / 3;
  for (let i = 0; i < n; i++) {
    ctx.fillStyle = "rgb(" + state.lut[i * 3] + "," + state.lut[i * 3 + 1] + "," + state.lut[i * 3 + 2] + ")";
    ctx.fillRect(L + i / n * pw, cbY, pw / n + 1, cbH);
  }
  ctx.strokeStyle = C_LINE; ctx.lineWidth = 1;
  ctx.strokeRect(L + 0.5, cbY + 0.5, pw - 1, cbH - 1);
  ctx.fillStyle = C_TEXT; ctx.font = "11px Helvetica, Arial, sans-serif";
  ctx.textBaseline = "top"; ctx.textAlign = "center";
  for (let v = -8; v <= 12; v++) {
    const x = L + (v - AMIN) / (AMAX - AMIN) * pw;
    ctx.fillText(String(v), x, cbY + cbH + 3);
  }
  ctx.fillText("Temperature anomaly (°C)", L + pw / 2, cbY + cbH + 18);
}

function drawIso(ctx, arr, nlon, L, pw, ph, zy, isoY, dashed) {
  ctx.beginPath();
  let started = false;
  for (let c = 0; c < nlon; c++) {
    const v = isoY(arr[c]);
    if (isNaN(v)) { started = false; continue; }
    const x = L + c / (nlon - 1) * pw;
    const y = zy(v);
    if (!started) { ctx.moveTo(x, y); started = true; }
    else ctx.lineTo(x, y);
  }
  ctx.stroke();
}

function drawMap(data) {
  const cv = document.getElementById("map");
  const cssW = cv.clientWidth;
  cv.style.height = Math.round(cssW * (40.0 / 190.0)) + "px";
  const { ctx, w, h } = fitCanvas(cv);
  ctx.clearRect(0, 0, w, h);
  const nrow = state.mapLats.length, ncol = state.mapLons.length;
  drawGrid(ctx, data.map, nrow, ncol, state.lut, 0, 0, w, h, true);
  if (state.land) drawLand(ctx, w, h);
  ctx.strokeStyle = "rgba(17,24,39,0.55)"; ctx.lineWidth = 0.8;
  ctx.strokeRect(0.5, 0.5, w - 1, h - 1);
}

function drawLand(ctx, w, h) {
  const x0 = state.mapLons[0], x1 = state.mapLons[state.mapLons.length - 1];
  const y0 = state.mapLats[0], y1 = state.mapLats[state.mapLats.length - 1];
  const sx = w / (x1 - x0), sy = h / (y1 - y0);
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, w, h);
  ctx.clip();
  ctx.fillStyle = LAND_FILL;
  ctx.strokeStyle = LAND_EDGE;
  ctx.lineWidth = 0.5;
  for (const ring of state.land) {
    /* clip to the polygon, then fill the whole frame: that is a real map
       clip, so land that runs off the edge of the window is cut cleanly */
    ctx.save();
    ctx.beginPath();
    for (let i = 0; i < ring.length; i++) {
      const px = (ring[i][0] - x0) * sx, py = h - (ring[i][1] - y0) * sy;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.clip();
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
    ctx.beginPath();
    for (let i = 0; i < ring.length; i++) {
      const px = (ring[i][0] - x0) * sx, py = h - (ring[i][1] - y0) * sy;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.stroke();
  }
  ctx.restore();
}

function drawHov() {
  const cv = document.getElementById("hov");
  const cssW = cv.clientWidth;
  /* grow into whatever is left of the window, so the page does not end in
     a band of empty background */
  const base = Math.round(cssW * 0.20) + 44;
  /* grow into whatever is left of the window, so the page does not end in
     a band of empty background.  Measure from the canvas' own top, not from
     its current height: before the first draw the canvas still carries its
     intrinsic 2:1 ratio and is far taller than it will be. */
  const r = cv.getBoundingClientRect();
  const spare = window.innerHeight - (r.top + base) - 104;
  cv.style.height = base + Math.max(0, Math.min(spare, 280)) + "px";
  const { ctx, w, h } = fitCanvas(cv);
  ctx.clearRect(0, 0, w, h);
  const L = 52, R = 10, T = 8, B = 30;
  const pw = w - L - R, ph = h - T - B;
  const nDays = state.hov.days, nlev = state.hov.depth;
  const grid = new Uint8Array(nlev * nDays);
  for (let d = 0; d < nDays; d++)
    for (let z = 0; z < nlev; z++)
      grid[z * nDays + d] = state.hov.codes[d * nlev + z];
  const tmp = { sec: grid };
  drawGrid(ctx, grid, nlev, nDays, state.lut, L, T, pw, ph, true);

  /* marker */
  const x = L + (state.day + 0.5) / nDays * pw;
  ctx.strokeStyle = "#111827"; ctx.lineWidth = 1.4;
  ctx.beginPath(); ctx.moveTo(x, T); ctx.lineTo(x, T + ph); ctx.stroke();

  ctx.strokeStyle = C_LINE; ctx.lineWidth = 1;
  ctx.strokeRect(L + 0.5, T + 0.5, pw - 1, ph - 1);
  ctx.fillStyle = C_TEXT; ctx.font = "12px Helvetica, Arial, sans-serif";
  ctx.textAlign = "right"; ctx.textBaseline = "middle";
  for (let d = 0; d <= DEPTH_MAX; d += 100) {
    const y = T + d / DEPTH_MAX * ph;
    ctx.fillText(String(d), L - 8, y);
  }
  ctx.save();
  ctx.translate(16, T + ph / 2); ctx.rotate(-Math.PI / 2);
  ctx.textAlign = "center"; ctx.fillText("Depth (m)", 0, 0);
  ctx.restore();
  ctx.textAlign = "center"; ctx.textBaseline = "top";
  const nTicks = 6;
  for (let i = 0; i <= nTicks; i++) {
    const d = Math.round(i * (nDays - 1) / nTicks);
    const x = L + (d + 0.5) / nDays * pw;
    ctx.textAlign = i === 0 ? "left" : (i === nTicks ? "right" : "center");
    ctx.fillText(fmtDate(state.manifest.days[d]), x, T + ph + 6);
  }
  ctx.textAlign = "center";
  ctx.fillText("Time", L + pw / 2, T + ph + 20);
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
  const rec = { sec, iso: iso1, isoc: iso2, map };
  state.cache.set(iso, rec);
  return rec;
}

async function show(i) {
  const days = state.manifest.days;
  i = Math.max(0, Math.min(days.length - 1, i));
  state.day = i;
  const rec = await loadDay(i);
  const iso = days[i];
  document.getElementById("desc").textContent =
    "ARMOR3D daily mean, " + fmtDate(iso) + " · anomaly vs " + state.manifest.baseline;
  document.getElementById("stamp").textContent =
    "max " + state.manifest.latest_max + "  min " + state.manifest.latest_min;
  document.getElementById("slider").value = i;
  drawSection(rec);
  drawMap(rec);
  drawHov();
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

/* -------------------------------------------------------------------- init */
async function init() {
  state.lut = buildLUT();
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

  const hovBin = await getBin("data/hovmol.bin");
  const hv = new DataView(hovBin.buffer);
  state.hov = { days: hv.getUint32(0, true), depth: nlev, codes: new Uint8Array(hovBin.buffer, 4) };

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
  document.getElementById("d0").textContent = fmtDate(manifest.days[0]);
  document.getElementById("d1").textContent = fmtDate(manifest.days[manifest.days.length - 1]);
  document.getElementById("updated").textContent =
    "Archive " + manifest.days.length + " days, last updated " + manifest.updated;

  const hovEl = document.getElementById("hov");
  hovEl.addEventListener("click", e => {
    const r = hovEl.getBoundingClientRect();
    const L = 52, R = 10;
    const pw = r.width - L - R;
    const d = Math.floor((e.clientX - r.left - L) / pw * manifest.days.length);
    show(Math.max(0, Math.min(manifest.days.length - 1, d)));
  });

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
