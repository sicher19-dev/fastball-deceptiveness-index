"""ff_2025/ff_2026 + detail_2026 + grader + template.html -> ../index.html (single file, data baked in)"""
import json, math, datetime as dt
import numpy as np, pandas as pd

Y, Y0 = 2026, 2025
# No Brand arms shown in the clients section (MLBAM ids). Arms with no big-league four-seam sample are skipped.
CLIENTS = [694973, 696149, 669022, 643377, 691799, 690829, 702674, 695667, 681449, 687985, 695556, 677053]

A, B = pd.read_parquet(f"ff_{Y}.parquet"), pd.read_parquet(f"ff_{Y0}.parquet")
a, b = A[A.qual].copy(), B[B.qual].copy()
det = json.load(open(f"detail_{Y}.json"))
season = pd.read_parquet(f"season_{Y}.parquet", columns=["game_date"])
lo, hi = pd.to_datetime(season.game_date).min(), pd.to_datetime(season.game_date).max()


def r_ci(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]; n = len(x)
    r = float(np.corrcoef(x, y)[0, 1]); z = math.atanh(r); s = 1.96 / math.sqrt(n - 3)
    return dict(r=round(r, 3), lo=round(math.tanh(z - s), 3), hi=round(math.tanh(z + s), 3), n=int(n))


m = b.join(a, lsuffix="_0", how="inner")          # pitchers who qualified in both seasons
m = m.astype({c: float for c in ("era", "fip", "kbb")})
corr = dict(
    stab={k: r_ci(m[k + "_0"].values, m[k].values) for k in ("fdi", "stuff", "havaa_z", "aa_z")},
    out=[dict(k=k, lab=lab, fdi=r_ci(m.fdi_0.values, m[k].values), stuff=r_ci(m.stuff_0.values, m[k].values))
         for k, lab in (("whiff", "Four-seam whiff%"), ("kpct", "Four-seam K%"), ("xwoba", "Four-seam xwOBA"),
                        ("kbb", "K-BB% (all pitches)"), ("fip", "FIP"), ("era", "ERA"))],
)

R = {"usage": 4, "fdi": 2, "stuff": 1, "havaa": 3, "vaa": 2, "ivb": 1, "ivb_exp": 1, "hb": 1, "arm": 1, "velo": 1, "ext": 2,
     "relz": 2, "pz": 2, "up": 3, "whiff": 4, "kpct": 4, "xwoba": 3, "whiff_up": 3, "whiff_dn": 3, "havaa_z": 2, "aa_z": 2,
     "era": 2, "fip": 2, "kbb": 4, "ipn": 1, "fdi_p": 2, "stuff_p": 1, "havaa_z_p": 2, "aa_z_p": 2}


def rows_of(df, prev):
    df = df.join(prev[["fdi", "stuff", "havaa_z", "aa_z"]].add_suffix("_p")).sort_values("fdi", ascending=False)
    out = []
    for pid, r in df.iterrows():
        o = dict(id=int(pid), name=r["name"], team=r.team if isinstance(r.team, str) else "", hand=r.hand,
                 role=r.role if isinstance(r.role, str) else "", n=int(r.n))
        for k, nd in R.items():
            v = r[k]
            o[k] = None if v != v else round(float(v), nd)
        out.append(o)
    return out


rows = rows_of(a, b)
extra = rows_of(A[~A.qual & A.index.isin(CLIENTS)], B)       # clients under the 200-pitch cutoff
for o in extra:
    o["sm"] = 1
keep = {str(o["id"]) for o in rows + extra}

# what moves HAVAA: release height, extension, velocity, ride (qualified pool)
X = np.c_[np.ones(len(a)), a.relz, a.ext, a.velo, a.ivb]
cf = np.linalg.lstsq(X, a.havaa.values, rcond=None)[0]
res = a.havaa.values - X @ cf
print("havaa ~ relz, ext, velo, ivb:", np.round(cf, 4), "R2", round(1 - res.var() / a.havaa.var(), 3))

G = json.load(open(f"grader_{Y}.json")); G["armfit"] = json.load(open("armfit.json"))
G["hfit"] = [round(float(v), 5) for v in cf]
bfit, afit = np.polyfit(a.arm, a.ivb, 1)
today = dt.date.today()
data = dict(
    season=Y, prev=Y0, start=f"{lo:%B} {lo.day}", end=f"{hi:%B} {hi.day}", built=f"{today:%B} {today.day}, {today.year}",
    pitches=int(len(season)), nprev=int(len(b)),
    pool=dict(havaa_sd=round(float(a.havaa.std()), 3), ivb_sd=round(float(a.ivb.std()), 3), a=round(float(afit), 2),
              b=round(float(bfit), 4), sp=int((a.role == "SP").sum()), rp=int((a.role == "RP").sum())),
    lev=dict(relz=round(float(cf[1]), 4), ext=round(float(cf[2]), 4), velo=round(float(cf[3]), 4), ivb=round(float(cf[4]), 4)),
    clients=[c for c in CLIENTS if str(c) in keep],
    corr=corr, P=rows, X=extra, grid=det["grid"], pt=det["pt"], det={k: v for k, v in det["p"].items() if k in keep}, G=G,
)
html = open("template.html", encoding="utf-8").read()
html = html.replace("/*GRADER*/", open("grader.js", encoding="utf-8").read().split("if (typeof module")[0])
html = html.replace("/*DATA*/null", json.dumps(data, separators=(",", ":"), ensure_ascii=False))
open("../index.html", "w", encoding="utf-8").write(html)
print("index.html", round(len(html) / 1e6, 2), "MB", "| matched", len(m), "| clients", len(data["clients"]), "extra", len(extra))
