"""Arm angle is not in a TrackMan file. Fit it from release point, extension and (optionally) height -> armfit.json"""
import json, urllib.request, os
import numpy as np, pandas as pd
r = pd.read_parquet("season_2026.parquet", columns=["pitcher", "pitch_type", "arm_angle", "release_pos_z", "release_pos_x", "release_extension"])
f = r[r.pitch_type == "FF"].dropna().astype({c: float for c in ["arm_angle", "release_pos_z", "release_pos_x", "release_extension"]})
g = f.groupby("pitcher").agg(n=("arm_angle", "size"), arm=("arm_angle", "mean"), z=("release_pos_z", "mean"), x=("release_pos_x", "mean"), e=("release_extension", "mean"))
g["x"] = g.x.abs(); g = g[g.n >= 100].astype(float)
if not os.path.exists("heights.parquet"):
    H = {}; ids = list(g.index)
    for i in range(0, len(ids), 100):
        u = "https://statsapi.mlb.com/api/v1/people?personIds=" + ",".join(map(str, ids[i:i + 100]))
        for p in json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (stats-reader)"})))["people"]:
            ft, inch = p["height"].replace('"', "").split("' "); H[p["id"]] = int(ft) + int(inch) / 12
    pd.DataFrame({"h": pd.Series(H)}).to_parquet("heights.parquet")
g["h"] = pd.read_parquet("heights.parquet").h; g = g.dropna()
out = {}
for name, cols in (("h", ["z", "x", "e", "h"]), ("noh", ["z", "x", "e"])):
    X = np.c_[np.ones(len(g)), g[cols].values]; b = np.linalg.lstsq(X, g.arm.values, rcond=None)[0]; res = g.arm.values - X @ b
    out[name] = dict(b=[round(float(v), 4) for v in b], sd=round(float(res.std()), 2)); print(name, out[name], "R2", round(1 - res.var() / g.arm.var(), 3))
json.dump(out, open("armfit.json", "w"))
