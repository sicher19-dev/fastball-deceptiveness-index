"""season_<year>.parquet -> ff_<year>.parquet (one row per qualified four-seamer) + detail_<year>.json

No Brand Stuff+ follows the lever-card recipe exactly (same features, target, params, scale).
FDI = Stuff+ x (1 + 0.15 x HAVAA z + 0.10 x arm-angle IVB z), after Trafton O'Brien's design.
"""
import sys, json, urllib.request
import numpy as np, pandas as pd, lightgbm as lgb
from features import FEATS, build, denoised_target

SEASON = int(sys.argv[1])
MIN_FF = 200
BEST = {"FB": 109, "BR": 47, "OS": 94}          # lever-card best_iter.json
P = dict(objective='regression', learning_rate=0.03, num_leaves=31, min_data_in_leaf=1000, feature_fraction=0.85,
         bagging_fraction=0.8, bagging_freq=1, lambda_l2=5, verbose=-1, seed=7)

raw = pd.read_parquet(f"season_{SEASON}.parquet")
print("pitches", len(raw), raw.game_date.min(), raw.game_date.max())

# ---------- No Brand Stuff+ ----------
d = build(raw)
d["y"] = denoised_target(d)
for g in ["FB", "BR", "OS"]:
    m = d.grp == g
    bst = lgb.train(P, lgb.Dataset(d.loc[m, FEATS], d.loc[m, "y"]), max(150, 2 * BEST[g]))
    d.loc[m, "pred"] = bst.predict(d.loc[m, FEATS])
    if g == "FB":
        fb_model = bst
mu = d.pred.mean()
agg = d.groupby(["pitcher", "pitch_type"]).agg(n=("pred", "size"), pred=("pred", "mean")).reset_index()
sd = agg[agg.n >= 100].pred.std()
agg["stuff"] = 100 + 10 * (mu - agg.pred) / sd
stuff_ff = agg[agg.pitch_type == "FF"].set_index("pitcher").stuff
print("modeled", len(d), "mu", mu, "sd", sd)

# ---------- four-seam geometry ----------
ff = raw[(raw.pitch_type == "FF")].dropna(subset=["vy0", "vz0", "ay", "az", "plate_z", "plate_x", "pfx_z"]).copy()
yf = 17 / 12
vyf = -np.sqrt(ff.vy0 ** 2 - 2 * ff.ay * (50 - yf))
t = (vyf - ff.vy0) / ff.ay
vzf = ff.vz0 + ff.az * t
ff["vaa"] = -np.degrees(np.arctan(vzf / vyf))
ff["ivb"] = ff.pfx_z * 12
ff["hb"] = ff.pfx_x * 12 * np.where(ff.p_throws == "L", 1.0, -1.0)
# expected VAA at the same plate height (0.1 ft bins, thin bins pooled at the edges)
zb = ff.plate_z.clip(0.8, 4.6).round(1)
ff["vaa_exp"] = ff.vaa.groupby(zb).transform("mean")
ff["havaa"] = ff.vaa - ff.vaa_exp

SW = {"swinging_strike", "swinging_strike_blocked", "foul_tip", "foul", "hit_into_play", "foul_bunt", "missed_bunt"}
WH = {"swinging_strike", "swinging_strike_blocked", "foul_tip", "missed_bunt"}
for x in (raw, ff):
    x["swing"] = x.description.isin(SW)
    x["whiff"] = x.description.isin(WH)


def pa_stats(x):
    """K%, xwOBA on plate appearances ending on these pitches"""
    e = x[x.events.notna() & (x.events != "truncated_pa")]
    e = e[~e.events.isin(["intent_walk", "catcher_interf", "sac_bunt", "sac_bunt_double_play"])]
    k = e.events.isin(["strikeout", "strikeout_double_play"]).sum()
    xw = e.estimated_woba_using_speedangle.where(e.type == "X", e.woba_value)
    xw = xw[e.woba_denom.fillna(0) > 0].dropna()
    return len(e), (k / len(e) if len(e) else np.nan), (xw.mean() if len(xw) else np.nan)


tot = raw.groupby("pitcher").size()
names = raw.groupby("pitcher").player_name.first()
hand = raw.groupby("pitcher").p_throws.first()
rows = []
for pid, x in ff.groupby("pitcher"):
    if len(x) < 50 or pid not in stuff_ff.index:
        continue
    npa, kpct, xw = pa_stats(x)
    up = x.plate_z >= 2.9
    rows.append(dict(
        id=int(pid), n=len(x), qual=len(x) >= MIN_FF, relx=(x.release_pos_x * np.where(x.p_throws == "L", 1.0, -1.0)).mean(), usage=len(x) / tot[pid], stuff=stuff_ff[pid],
        havaa=x.havaa.mean(), vaa=x.vaa.mean(), ivb=x.ivb.mean(), hb=x.hb.mean(), arm=x.arm_angle.mean(),
        velo=x.release_speed.mean(), ext=x.release_extension.mean(), relz=x.release_pos_z.mean(),
        pz=x.plate_z.mean(), up=up.mean(),
        whiff=x.whiff.sum() / max(1, x.swing.sum()), kpct=kpct, xwoba=xw, pa=npa,
        whiff_up=x[up].whiff.sum() / max(1, x[up].swing.sum()), whiff_dn=x[~up].whiff.sum() / max(1, x[~up].swing.sum()),
    ))
q = pd.DataFrame(rows).set_index("id")
q["name"] = [" ".join(reversed(names[i].split(", "))) for i in q.index]
q["hand"] = hand.reindex(q.index)

# standardized inputs: each qualified pitcher weighs the same
Q = q[q.qual]
hv_mu, hv_sd = Q.havaa.mean(), Q.havaa.std()
q["havaa_z"] = (q.havaa - hv_mu) / hv_sd
b, a = np.polyfit(Q.arm, Q.ivb, 1)
q["ivb_exp"] = a + b * q.arm
ivb_sd = Q.ivb.std()
q["aa_z"] = (q.ivb - q.ivb_exp) / ivb_sd
q["fdi"] = q.stuff * (1 + 0.15 * q.havaa_z + 0.10 * q.aa_z)
print(f"qualified {len(Q)}  havaa sd {hv_sd:.3f} deg  ivb~arm: {a:.2f} + {b:.3f}*arm  ivb sd {ivb_sd:.3f}")

# ---------- whole-pitcher line (MLB stats API) ----------
u = f"https://statsapi.mlb.com/api/v1/stats?stats=season&group=pitching&season={SEASON}&sportId=1&gameType=R&playerPool=ALL&limit=3000"
st = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (stats-reader)"})))
teams = json.load(urllib.request.urlopen(urllib.request.Request(
    f"https://statsapi.mlb.com/api/v1/teams?sportId=1&season={SEASON}", headers={"User-Agent": "Mozilla/5.0 (stats-reader)"})))
abbr = {t["id"]: t["abbreviation"] for t in teams["teams"]}


def ip(s):
    w, f = str(s).split(".") if "." in str(s) else (s, 0)
    return int(w) + int(f) / 3


L = {}
for sp in st["stats"][0]["splits"]:
    s = sp["stat"]; pid = sp["player"]["id"]
    r = dict(g=s["gamesPlayed"], gs=s["gamesStarted"], ip=ip(s["inningsPitched"]), er=s["earnedRuns"], k=s["strikeOuts"],
             bb=s["baseOnBalls"], hbp=s.get("hitByPitch", 0), hr=s["homeRuns"], bf=s["battersFaced"],
             team=abbr.get(sp.get("team", {}).get("id"), ""))
    if pid in L:                     # traded: sum the stints, keep the latest team
        o = L[pid]
        for k_ in ("g", "gs", "ip", "er", "k", "bb", "hbp", "hr", "bf"):
            r[k_] += o[k_]
    L[pid] = r
lg = pd.DataFrame(L).T
for c in ("ip", "er", "k", "bb", "hbp", "hr"):
    lg[c] = lg[c].astype(float)
core = 13 * lg.hr + 3 * (lg.bb + lg.hbp) - 2 * lg.k
cfip = 9 * lg.er.sum() / lg.ip.sum() - core.sum() / lg.ip.sum()
print("league ERA", round(9 * lg.er.sum() / lg.ip.sum(), 3), "FIP constant", round(cfip, 3))
for pid in q.index:
    r = L.get(pid)
    if not r or r["ip"] == 0:
        continue
    q.loc[pid, "team"] = r["team"]
    q.loc[pid, "role"] = "SP" if r["gs"] / r["g"] >= 0.5 else "RP"
    q.loc[pid, "ipn"] = r["ip"]
    q.loc[pid, "era"] = 9 * r["er"] / r["ip"]
    q.loc[pid, "fip"] = (13 * r["hr"] + 3 * (r["bb"] + r["hbp"]) - 2 * r["k"]) / r["ip"] + cfip
    q.loc[pid, "kbb"] = (r["k"] - r["bb"]) / r["bf"]
q.to_parquet(f"ff_{SEASON}.parquet")
pd.set_option("display.width", 220)
print(q[q.qual].sort_values("fdi", ascending=False).head(15)[["name", "team", "role", "n", "fdi", "stuff", "havaa_z", "aa_z", "velo", "ivb", "arm", "era", "fip"]].round(2).to_string())

# ---------- per-pitcher detail: location grids + pitch mix by batter side ----------
GX, GZ = 14, 14
X0, X1, Z0, Z1 = -1.75, 1.75, 0.75, 4.25
PT = {"FF": "Four-Seamer", "SI": "Sinker", "FC": "Cutter", "SL": "Slider", "ST": "Sweeper", "CU": "Curveball", "KC": "Knuckle Curve",
      "SV": "Slurve", "CH": "Changeup", "FS": "Splitter", "FO": "Forkball", "SC": "Screwball", "KN": "Knuckleball", "CS": "Slow Curve"}
det = {}
sub = raw[raw.pitcher.isin(q.index) & raw.pitch_type.isin(PT)]
for pid, x in sub.groupby("pitcher"):
    o = {}
    for side in ("L", "R"):
        s = x[x.stand == side]
        if len(s) < 30:
            continue
        f = s[(s.pitch_type == "FF")].dropna(subset=["plate_x", "plate_z"])
        H, _, _ = np.histogram2d(f.plate_z, f.plate_x, bins=[GZ, GX], range=[[Z0, Z1], [X0, X1]])
        mix = []
        for pt, y in s.groupby("pitch_type"):
            if len(y) / len(s) < 0.03:
                continue
            npa, kp, xw = pa_stats(y)
            mix.append([pt, round(len(y) / len(s), 4), round(float(y.whiff.sum() / max(1, y.swing.sum())), 4),
                        None if (npa < 10 or xw != xw) else round(float(xw), 3), int(len(y))])
        mix.sort(key=lambda r: -r[1])
        o[side] = dict(n=int(len(f)), g=H.astype(int).flatten().tolist(), mix=mix)
    det[int(pid)] = o
json.dump(dict(grid=[GX, GZ, X0, X1, Z0, Z1], pt=PT, p=det), open(f"detail_{SEASON}.json", "w"), separators=(",", ":"))
print("detail written", len(det))

# ---------- browser grader: FB trees, scale, VAA-by-height table, arm angle from release point ----------
def flat(node, T):
    if "leaf_value" in node:
        T["v"].append(round(node["leaf_value"], 8)); return -len(T["v"])
    i = len(T["f"]); T["f"].append(node["split_feature"]); T["t"].append(round(node["threshold"], 6)); T["l"].append(0); T["r"].append(0)
    assert node["decision_type"] == "<="
    T["l"][i] = flat(node["left_child"], T); T["r"][i] = flat(node["right_child"], T)
    return i
trees = []
for ti in fb_model.dump_model()["tree_info"]:
    T = dict(f=[], t=[], l=[], r=[], v=[]); flat(ti["tree_structure"], T); trees.append(T)
# arm angle is not in a TrackMan file: estimate it from the release point (pitch level, all four-seamers)
A = ff.dropna(subset=["arm_angle", "release_pos_z", "release_pos_x", "release_extension"])
ax_ = A.release_pos_x.abs()
best = None
for sh in np.arange(3.6, 5.61, 0.05):
    ang = np.degrees(np.arctan2(A.release_pos_z - sh, ax_))
    k1, k0 = np.polyfit(ang, A.arm_angle, 1)
    r2 = 1 - ((A.arm_angle - (k0 + k1 * ang)) ** 2).sum() / ((A.arm_angle - A.arm_angle.mean()) ** 2).sum()
    if best is None or r2 > best[0]:
        best = (r2, sh, k0, k1)
print("arm angle from release point: R2 %.3f shoulder %.2f  arm = %.2f + %.3f*angle" % best)
res = A.arm_angle - (best[2] + best[3] * np.degrees(np.arctan2(A.release_pos_z - best[1], ax_)))
pr = res.groupby(A.pitcher).mean()
print("pitcher-level error: sd %.2f deg, 90%% within %.2f deg" % (pr.std(), pr.abs().quantile(.9)))
vt = ff.groupby(zb).vaa.mean()
json.dump(dict(feats=FEATS, trees=trees, mu=mu, sd=sd, vaa={f"{k:.1f}": round(v, 4) for k, v in vt.items()},
               hv_mu=hv_mu, hv_sd=hv_sd, ivb_a=a, ivb_b=b, ivb_sd=ivb_sd, arm=dict(sh=best[1], k0=best[2], k1=best[3])),
          open(f"grader_{SEASON}.json", "w"), separators=(",", ":"))
# check rows for the browser test: one pitcher's raw four-seamers
fb_model.save_model(f"fb_{SEASON}.txt")
