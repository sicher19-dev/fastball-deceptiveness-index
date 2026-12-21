# Fastball Deceptiveness Index — No Brand build

`index.html` is the finished single-file page (all data baked in, no runtime API calls).

FDI = No Brand Stuff+ × (1 + 0.15 × HAVAA z + 0.10 × arm-angle ride z). Index design and weights are
Trafton O'Brien's (https://www.traftonobrien.com/projects/fastball-deceptiveness-index); the inputs here are ours.

## Rebuild

```
cd pipeline
python -m venv .venv && .venv/Scripts/python -m pip install pybaseball pandas pyarrow numpy lightgbm scipy
.venv/Scripts/python pull.py 2026      # season_2026.parquet
.venv/Scripts/python pull.py 2025
.venv/Scripts/python model.py 2026     # ff_2026.parquet, detail_2026.json, grader_2026.json (trees for the browser)
.venv/Scripts/python model.py 2025
.venv/Scripts/python armfit.py         # armfit.json: arm angle from release point (+ height)
.venv/Scripts/python build.py          # template.html + grader.js + data -> ../index.html
node test_grader.mjs                   # browser grader vs the Python model (needs test/ files)
```

- `features.py` is copied from `lever-card` so Stuff+ follows the same recipe.
- Edit the page in `pipeline/template.html`, never in `index.html`.
- `grader.js` reads a TrackMan pitch CSV and grades its four-seamers in the browser; pen sessions are kept in the
  browser's local storage on that device only.
- The No Brand arms section is the `CLIENTS` list in `build.py`.
