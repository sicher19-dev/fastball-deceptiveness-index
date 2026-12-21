"""Download a regular season of MLB pitch-level data in weekly chunks -> season_<year>.parquet"""
import pandas as pd, datetime as dt, os, glob, sys
from pybaseball import statcast, cache
cache.enable()
SEASON = int(sys.argv[1])
start = dt.date(SEASON, 3, 15)
end = min(dt.date.today(), dt.date(SEASON, 10, 5))
raw = f"raw{SEASON}"
os.makedirs(raw, exist_ok=True)
d = start
while d <= end:
    e = min(d + dt.timedelta(days=6), end)
    fn = f"{raw}/{d}_{e}.parquet"
    if not os.path.exists(fn):
        for attempt in range(4):
            try:
                df = statcast(str(d), str(e), verbose=False, parallel=True)
                break
            except Exception as ex:
                print("retry", d, ex, flush=True); df = None
        if df is not None and len(df):
            df.to_parquet(fn)
        print(d, e, 0 if df is None else len(df), flush=True)
    d = e + dt.timedelta(days=1)
df = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{raw}/*.parquet"))], ignore_index=True)
df = df[df.game_type == "R"].drop_duplicates(["game_pk", "at_bat_number", "pitch_number"])
df.to_parquet(f"season_{SEASON}.parquet")
print("regular-season pitches:", len(df), df.game_date.min(), df.game_date.max())
