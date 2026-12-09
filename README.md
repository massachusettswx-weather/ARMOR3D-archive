# ARMOR3D subsurface temperature anomaly - equatorial Pacific

A daily archive of the ARMOR3D reanalysis subsurface temperature anomaly over
the equatorial Pacific, from **1 January 2025** to the present, updating itself
from the Copernicus Marine NRT stream.

* **Site**: [`docs/`](docs) - the published page (GitHub Pages).
* **Product**: Copernicus Marine `MULTIOBS_GLO_PHY_TSUV_3D_MYNRT_015_012` (CLS ARMOR3D),
  1/8 deg, 50 depth levels, NRT daily stream, read straight from the public
  CloudFerro native store over HTTP range requests.
* **Domain**: 120E-80W, 5S-5N band mean, 0-500 m.
* **Baseline**: a 1993-2020 ARMOR3D monthly climatology, built from the
  multi-year monthly stream (the product ships no climatology field).
* **Colour table**: three maps for one field, switchable on the page. The default
  is the **house ramp**, our own table: deep petrol blue at the cold end, a warm
  white on zero, out through sand and orange to brick and a dark ember. Its
  anchors are ours and the ramp between them is interpolated in OKLab, so the
  steps stay perceptually even and the lightness falls away from zero on both
  sides - which is what makes the sign of the anomaly readable in greyscale
  and for a colour-blind reader. The other two are the NCEP 500 mb geopotential
  height anomaly palette - the table WeatherBell uses on its 500 mb height
  anomaly panels - once interpolated into a continuous ramp and once as its hard
  17 bands; its band colours were sampled pixel by pixel from the CPC's own
  "500 hPa Mean Height (contour) and Anomalies (shaded, m)" graphic, so they are
  exact. The house ramp lives in `data/palette_house.json` and the site and the
  figure share it, so the two cannot drift apart.

## What the page shows

1. A surface-anomaly map of the Pacific, with the coastlines, for the
   selected day.
2. The depth section for the selected day, with the 20 degC isotherm and the
   climatological 20 degC isotherm.
3. A date slider, play button and a "Latest" button.
4. A colour-map selector, and a GIF export: the user picks the stretch of
   the archive to animate, the speed and the size, and gets the animation
   back as a download.

## The GIF export

The page can hand the day-by-day picture back as an animated GIF. The user
picks the stretch of the archive to animate (a From and a To date), how fast
the frames run and how wide the frame is; the animation comes back as
`armor3d_<first>_<last>_<n>f.gif`.  Until the user sets a range of their own
it follows the day on screen, and a "follow the day" button puts it back.

The file is written in the browser by `docs/gif.js`, a small GIF89a writer
with its own LZW encoder - no library and no CDN, so the page keeps no
external dependency and the archive stays a static site. The palette is ours
(240 field colours and 16 for the chrome), the field is drawn with the
smoothing off so every field pixel is exactly one palette entry, and the
frames therefore go in as palette indices with nothing to quantise.

Two things are worth knowing if you touch the writer:

* **The LZW code size must grow one code later than it looks.** The encoder
  adds its new table entry one step before the decoder does, so the code size
  has to be raised when the code about to be handed out no longer fits in the
  current width, and the raise applies to the *following* emission. Getting
  that off by one desynchronises the decoder and the file reads as a broken
  data stream. `test_gif.js` writes a set of test GIFs and `check_gif.py`
  reads them back with Pillow, pixel for pixel.
* **The contour pass is what a GIF render spends its time on.** It used to
  walk the whole grid once per level; it now walks it once and tests every
  level on the same cell, which took a 24-frame render from 10 s to 5.5 s.

## The daily update

`.github/workflows/update.yml` runs at 12:23 and 20:23 UTC every day. The NRT
daily for a given date is posted around 09:30 UTC, six days later, so both runs
are safely after it; the second one catches late postings. The job lists the
NRT store, pulls any day that is not in the archive yet, rewrites the day's
record and commits it. GitHub Pages serves `docs/`, so the site updates itself
with no further action.

The published dataset directory carries a date stamp that Copernicus changes
when it republishes, so the job discovers the current version of the dataset
instead of hard-coding it.

The ARMOR3D NRT stream runs about a week behind real time, so the newest day
on the site is normally five to eight days old.

To refresh by hand:

    python update.py

## Layout

| path | what it is |
|---|---|
| `docs/` | the published site |
| `armor.py` | HTTP range reader and HDF5 chunk reader for the native store |
| `extract.py` | pulls a depth section or a surface window out of one file |
| `keys.py` | lists the object keys of the daily and monthly stores |
| `anom.py` | anomalies, band means, isotherm depths, land masks |
| `prep_static.py` | builds the compact climatology the site and the update job need |
| `build_site.py` | builds the day's records, the manifest and the Hovmöller |
| `armor_daily.py` | one NRT day -> a site-ready record |
| `build_maps.py` | rebuilds the surface map of the stored day records |
| `fix_isoc.py` | refreshes the climatological isotherm in the stored records |
| `update.py` | the daily update entry point |
| `build_clim.py`, `finalize_clim.py` | the 1993-2020 climatology build |
| `wbcolormap.py` | the anomaly colour tables |
| `docs/gif.js` | the GIF89a writer the page uses to build the animation |
| `plot_final.py` | the single-date figure (PNG and PDF) |

## Traps worth remembering

* **NaN -> int16 -> 0.** The monthly parts are stored as `(T - 20) / 0.001`,
  so a land cell (NaN) was cast to 0 and decoded as a fake 20.000 degC. A
  column is land or below the sea floor exactly where the trailing levels are
  0, so the deepest non-zero level marks the sea floor.
* **The coastline changes the band mean.** The set of ocean latitudes inside
  the 5S-5N band changes from year to year along the coasts, so differencing
  the band means of the analysis and the climatology injects a step at every
  coastline. The anomaly is therefore computed per cell and the band mean is
  taken of the anomaly; the 20 degC isotherm is computed per cell too.
* **The climatological isotherm needs the depth array.**
  `anom.isotherm_depth_cells(z, field, value)` interpolates the crossing depth
  between levels `z` and `z+1`. Handing it the climatology in the `z` slot
  returned the crossing in degrees Celsius instead of metres - a flat 20 m
  line along the top of every panel rather than the sloping climatological
  isotherm. `clim_iso.npz` is built from the real level depths.
* **The map and the section do not share a longitude window.** The section
  spans 120E-80W (1280 columns) but the surface map spans 100E-80W (1520
  columns) and carries its own longitude axis, so the surface has to be
  read over the wider window. Read over the section's window instead, the
  map comes out shifted by 20 degrees with its western edge empty.
* **The Hovmöller payload was day-major.** The page read
  `codes[day * 37 + level]`, so the file carried one 37-level column per day:
  the zonal mean of the band section. It was rebuilt from the day files
  themselves, so the update job needed no scratch state. The panel itself is
  gone now; the entry is here because the same shape of bug is easy to
  reintroduce.
### How the daily update is kept alive

The update job itself lives in this repo (`ARMOR3D archive update`): it pulls
any new ARMOR3D day, rewrites the manifest and commits into `docs/`, which is
what Pages serves. It has three daily cron slots (12:23, 18:23 and 00:23
UTC) and can also be started by hand from the Actions tab.

GitHub registers a brand-new repository's cron only after a delay, and it has
not registered this one, so there is a backstop: **`Forecast-charts`** carries
a small `armor3d archive ping` workflow that runs every six hours. It pushes
an empty commit to this repo's `update-trigger` branch over SSH, which starts
the update job here. The ping only pushes; all the work happens in this repo.

The ping authenticates with a **deploy key** scoped to this repo (the private
half is the `ARMOR3D_DEPLOY_KEY` secret in Forecast-charts, the public half is
a deploy key on ARMOR3D-archive) - not with a personal token. Delete the ping
file from Forecast-charts if you would rather rely on the cron alone.

Two things worth knowing if you touch this:

* **A push only starts a workflow if the workflow file exists on the pushed
  branch.** `update-trigger` therefore has to be kept in step with `main` -
  cut it from an older commit and the ping pushes will do nothing.
* **A run that finds no new day commits nothing**, so the six-hourly poll
  leaves the history clean.


### Nothing here fails the build

Every automatic workflow in this account is fail-proof by construction: the
job carries `continue-on-error: true`, the step retries and then reports a
warning, and the run still concludes green. A transient network error or a
refused push therefore ends as a line in the log, never as a failed run and
never as an email to the owner. The same construct covers the Forecast-charts
ping and the chart pipeline's nudge step below.

### The nudge step is what actually keeps it alive

The ping workflow above is the backstop. The primary trigger is now a step
inside the chart pipeline (`Forecast-charts/.github/workflows/update.yml`),
which runs on a schedule GitHub has been firing for months. It is the FIRST
step of that job, so it fires even when the chart pipeline breaks, and it
pushes the same empty trigger commit with the same deploy key. Three
independent paths now start this repo's update job:

* this repo's own cron (12:23, 18:23 and 00:23 UTC),
* the six-hourly `armor3d archive ping` in Forecast-charts,
* the chart pipeline's own schedule.

Each of them is idempotent: a run that finds no new day commits nothing, so
the extra triggers leave the history clean.

### The payload (what the page actually gets)

One file per day, `docs/data/day_YYYYMMDD.bin.gz`, and the same three panels
every time:

* **the surface map** at the source grid, 1/8 deg (1520 x 320 for 100E-80W,
  20S-20N). The value is rounded to 0.25 degC, which is finer than the
  narrowest colour band, so the picture is unchanged and the payload
  compresses well.
* **the section** on a regular 5 m grid from 0 to 500 m (101 rows x 1280
  columns for 120E-80W).
* **the 20 degC isotherm**, the day and the climatological one.

The colour table runs from **-8 to +15 degC**.

Two things this fixed, both worth knowing before touching the builder:

* **The section was stretched.** It used to carry the 37 native levels, which
  reach 1100 m, drawn evenly onto a panel labelled 0-500 m. Every row below
  500 m was real data sitting at the wrong depth, and the deep ocean was
  compressed into the bottom of the panel. The section is now interpolated
  onto a regular 5 m grid, the same treatment the static figure gets, so the
  depth axis is the real depth of every row.
* **The section was biased.** The stored numbers did not reproduce from the
  current climatology: they ran up to 7 degC away from the figure's own
  computation in the upper 200 m, where the zonal gradient is steepest.
  The archive was rebuilt from the source with the figure's own method, and
  the two now agree to 0.02 degC (the quantisation step).

The depth-time panel was removed from the page; it was the one thing on it
that was not a view of the day being shown.
