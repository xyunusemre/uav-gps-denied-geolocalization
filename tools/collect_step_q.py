"""Collect Step Q outage runs (lg_scratch/step_q/win) into results/step_q (no coordinates)."""
import glob, json, os, shutil, sys
import pandas as pd
src, dst = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(dst, "kareler"), exist_ok=True)
rows = []
for f in sorted(glob.glob(os.path.join(src, "*_ozet.json"))):
    d = json.load(open(f)); tag = os.path.basename(f)[:-len("_ozet.json")]
    d["kosu"] = tag; d["match_gsd_m"] = round(d["match_gsd_m"], 3); rows.append(d)
    shutil.copy(os.path.join(src, tag + ".csv"), os.path.join(dst, "kareler", tag + ".csv"))
df = pd.DataFrame(rows)
for c in ["window", "anchor"]:                       # added after the first Step Q runs (those used "nadir")
    df[c] = df[c].fillna("nadir") if c in df else "nadir"
cols = ["kosu", "dataset", "map", "relock", "window", "anchor", "calib_s", "start_offset_m", "outage_frames", "outage_s", "outage_path_m",
        "vo_correction_rot_deg", "vo_correction_scale", "map_updates", "max_inliers", "vo_failures",
        "mean_error_m", "max_error_m", "final_error_m", "final_error_pct_of_path", "fps", "match_gsd_m"]
extra = ["consensus", "consistent_updates", "geometry_updates", "final_correction_rot_deg", "final_correction_scale"]
cols = cols[:13] + [c for c in extra if c in df] + cols[13:]
df = df[cols].sort_values(["dataset", "relock", "map", "calib_s", "start_offset_m"])
df.to_csv(os.path.join(dst, "kesinti_ozet.csv"), index=False)
print(df.drop(columns=["kosu", "match_gsd_m", "fps"]).to_string(index=False))
